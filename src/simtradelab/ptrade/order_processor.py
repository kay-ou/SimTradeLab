# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025 Kay
#
# This file is part of SimTradeLab, dual-licensed under AGPL-3.0 and a
# commercial license. See LICENSE-COMMERCIAL.md or contact kayou@duck.com
#
"""
统一订单处理器

整合订单创建、验证、执行的完整流程
"""


from __future__ import annotations

import uuid
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from math import isfinite
from typing import Optional

import pandas as pd

from simtradelab.i18n import t

from .config_manager import config
from .market_profile import get_market_profile
from .object import Order


class OrderProcessor:
    """订单处理器

    统一管理订单的完整生命周期：
    1. 价格获取
    2. 涨跌停检查
    3. 订单创建
    4. 买卖执行
    """

    def __init__(self, context, data_context, get_stock_date_index_func, log, stats_collector=None):
        """初始化订单处理器

        Args:
            context: 上下文对象
            data_context: 数据上下文对象
            get_stock_date_index_func: 获取股票日期索引的函数
            log: 日志对象
            stats_collector: 统计收集器（可选）
        """
        self.context = context
        self.data_context = data_context
        self.get_stock_date_index = get_stock_date_index_func
        self.log = log
        self.stats_collector = stats_collector
        self.lot_size = 100

    @property
    def market(self) -> str:
        return getattr(getattr(self, "context", None), "market", "CN")

    def get_lot_size(self, stock: str) -> int:
        if self.market == "HK":
            metadata = self.data_context.stock_metadata
            if metadata is None or "board_lot" not in metadata or stock not in metadata.index:
                raise ValueError("HK trading requires stock_metadata.board_lot for " + stock)
            value = metadata.loc[stock, "board_lot"]
            if isinstance(value, bool) or not pd.api.types.is_number(value):
                raise ValueError("Invalid board_lot for " + stock)
            if not isfinite(value) or value <= 0 or value != int(value):
                raise ValueError("Invalid board_lot for " + stock)
            return int(value)
        if self.market == "TW" and self.context.taiwan_odd_lot:
            return 1
        return self.lot_size

    @staticmethod
    def round_tw_price(price: float, rounding: str) -> float:
        """TWSE ordinary-share tick table; Decimal avoids float boundary errors."""
        value = Decimal(str(price))
        tick = next((Decimal(step) for ceiling, step in (
            (10, "0.01"), (50, "0.05"), (100, "0.1"), (500, "0.5"), (1000, "1"),
        ) if value < ceiling), Decimal("5"))
        return float((value / tick).to_integral_value(rounding=rounding) * tick)

    def get_tw_price_limits(self, stock_df: pd.DataFrame, idx: int) -> Optional[tuple[float, float]]:
        reference = stock_df["reference_price"].iloc[idx] if "reference_price" in stock_df else None
        if pd.isna(reference) and idx > 0:
            reference = stock_df["close"].iloc[idx - 1]
        if pd.isna(reference) or reference <= 0:
            return None
        reference = Decimal(str(reference))
        upper = self.round_tw_price(float(reference * Decimal("1.1")), ROUND_FLOOR)
        lower = self.round_tw_price(float(reference * Decimal("0.9")), ROUND_CEILING)
        # Article 63: at least one tick of movement, with a minimum price of NT$0.01.
        upper = max(upper, self.round_tw_price(float(reference + Decimal("0.01")), ROUND_CEILING))
        lower = max(.01, min(lower, self.round_tw_price(float(reference - Decimal("0.01")), ROUND_FLOOR)))
        return upper, lower

    def _resolve_bar(self, stock: str, is_buy: bool = True) -> Optional[tuple[pd.DataFrame, int]]:
        """解析当前 bar 的 (stock_df, idx)，失败返回 None。

        数据源按 frequency 选择；1m 用 index.searchsorted，日线用 date_dict
        查找。卖出退市持仓（current_dt 超出数据最后交易日）回退最后一根
        bar 平仓；买入不适用该回退。
        """
        frequency = getattr(self.context, "frequency", "1d")
        if frequency == "1m" and self.data_context.stock_data_dict_1m is not None:
            data_source = self.data_context.stock_data_dict_1m
        else:
            data_source = self.data_context.stock_data_dict
        if stock not in data_source:
            return None
        stock_df = data_source[stock]
        if not isinstance(stock_df, pd.DataFrame):
            return None
        try:
            current_dt = self.context.current_dt
            if frequency == "1m":
                # 分钟数据：用 DatetimeIndex.searchsorted 避免 datetime64[us] vs ns 精度不匹配
                idx = stock_df.index.searchsorted(current_dt, side="right") - 1
                if idx < 0:
                    return None
                if stock_df.index[idx].date() != pd.Timestamp(current_dt).date():
                    return None
            else:
                # 日线数据：使用date_dict查找
                date_dict, _ = self.get_stock_date_index(stock)
                normalized_dt = pd.Timestamp(current_dt).normalize()
                idx = date_dict.get(normalized_dt.value)
                if idx is None:
                    try:
                        idx = stock_df.index.get_loc(normalized_dt)
                    except KeyError:
                        # 卖出退市持仓：current_dt 已超出该股数据最后交易日，
                        # 回退最后收盘价平仓；买入保持原语义返回 None。
                        if not is_buy and normalized_dt > stock_df.index[-1]:
                            idx = len(stock_df) - 1
                        else:
                            raise
            return stock_df, idx
        except Exception as e:
            self.log.warning(t("order.price_error", stock=stock, error=e))
            return None

    def get_execution_price(self, stock: str, limit_price: Optional[float] = None, is_buy: bool = True) -> Optional[float]:
        """获取交易执行价格（含滑点）

        使用当前 bar 收盘价及滑点估算成交价。限价取优：买入取 min(限价, 市价)、
        卖出取 max(限价, 市价)。东莞分钟回测由 API 层先检查限价是否匹配，
        未匹配的订单保留到后续 bar，不在此处直接成交。

        Args:
            stock: 股票代码
            limit_price: 限价
            is_buy: 是否买入（True买入向上滑点，False卖出向下滑点）

        Returns:
            执行价格，失败返回None
        """
        if self.market == "TW" and limit_price is not None and (
            not isfinite(limit_price) or limit_price <= 0 or self.round_tw_price(limit_price, ROUND_FLOOR) != limit_price
        ):
            raise ValueError("TW limit_price must be positive and on a valid tick")
        resolved = self._resolve_bar(stock, is_buy)
        if resolved is None:
            if limit_price is None:
                self.log.warning(t("order.price_no_data", stock=stock))
                return None
            # 无行情数据时保持限价单直接按限价成交的旧语义
            return limit_price
        stock_df, idx = resolved

        try:
            # 成交量检查：volume=0 表示停牌，Ptrade会拒绝订单
            if stock_df["volume"].values[idx] == 0:
                self.log.warning(t("order.volume_zero", stock=stock))
                return None
            market_price = float(stock_df["close"].values[idx])
        except Exception as e:
            self.log.warning(t("order.price_error", stock=stock, error=e))
            return None
        if pd.isna(market_price) or market_price <= 0:
            self.log.warning(t("order.price_abnormal", stock=stock, price=market_price))
            return None

        # 滑点作用于市价侧
        slippage = config.trading.slippage
        fixed_slippage = config.trading.fixed_slippage
        if slippage > 0:
            slip = market_price * slippage / 2
        elif fixed_slippage > 0:
            slip = fixed_slippage / 2
        else:
            slip = 0.0
        market_slipped = market_price + slip if is_buy else market_price - slip

        if self.market == "TW":
            market_slipped = self.round_tw_price(market_slipped, ROUND_CEILING if is_buy else ROUND_FLOOR)
            limits = self.get_tw_price_limits(stock_df, idx)
            if limits is not None:
                upper, lower = limits
                one_price = stock_df["open"].iloc[idx] == stock_df["high"].iloc[idx] == stock_df["low"].iloc[idx]
                if one_price and ((is_buy and market_price >= upper) or (not is_buy and market_price <= lower)):
                    return None
                market_slipped = min(upper, max(lower, market_slipped))

        if limit_price is None:
            return market_slipped
        return min(limit_price, market_slipped) if is_buy else max(limit_price, market_slipped)

    def _get_current_bar_volume(self, stock: str) -> Optional[int]:
        """Return current-bar volume, or None when no current bar exists."""
        resolved = self._resolve_bar(stock, is_buy=True)
        if resolved is None:
            return None
        stock_df, idx = resolved
        return int(stock_df["volume"].values[idx])

    def limit_fill_amount(
        self,
        stock: str,
        requested_amount: int,
        bar_volume: Optional[int] = None,
    ) -> int:
        """Apply the configured per-order volume cap to a positive share amount."""
        if bar_volume is None:
            bar_volume = self._get_current_bar_volume(stock)
        if bar_volume is None:
            return 0
        if config.trading.limit_mode != "LIMIT":
            return requested_amount

        capacity = int(bar_volume * config.trading.volume_ratio)
        lot_size = self.get_lot_size(stock)
        capacity = (capacity // lot_size) * lot_size
        return min(requested_amount, max(capacity, 0))

    def adjust_sell_amount_for_t1(self, stock: str, amount: int) -> int:
        """Apply a positive T+1 sellable-quantity cap before order creation."""
        if not self.context.t_plus_1:
            return amount
        position = self.context.portfolio.positions.get(stock)
        if position is None or position.enable_amount <= 0 or amount <= position.enable_amount:
            return amount

        lot_size = self.get_lot_size(stock)
        available = (position.enable_amount // lot_size) * lot_size
        if available <= 0 and self.market not in {"HK", "TW"}:
            available = position.enable_amount
        self.log.info(t("order.t1_truncate", stock=stock, amount=amount, available=available))
        return available

    def create_order(self, stock: str, amount: int, price: float) -> tuple[str, object]:
        """创建订单对象

        Args:
            stock: 股票代码
            amount: 交易数量
            price: 交易价格

        Returns:
            (order_id, order对象)
        """
        order_id = str(uuid.uuid4()).replace('-', '')
        order = Order(
            id=order_id,
            symbol=stock,
            amount=amount,
            dt=self.context.current_dt,
            limit=price
        )
        return order_id, order

    def calculate_commission(self, amount: int, price: float, is_sell: bool = False) -> float:
        """计算手续费

        Args:
            amount: 交易数量
            price: 交易价格
            is_sell: 是否卖出

        Returns:
            手续费总额
        """
        commission_ratio = config.trading.commission_ratio
        min_commission = config.trading.min_commission

        value = amount * price
        # 佣金费
        broker_fee = max(value * commission_ratio, min_commission)
        # 经手费
        transfer_fee = value * config.trading.transfer_fee_rate

        commission = broker_fee + transfer_fee

        # 港股买卖双向收取；其它市场保留卖出时收取的默认行为。
        if is_sell or config.trading.stamp_tax_on_buy:
            commission += value * config.trading.stamp_tax_rate

        if self.market in {"DE", "TW", "HK"}:
            value_decimal = Decimal(str(amount)) * Decimal(str(price))
            broker = max(value_decimal * Decimal(str(commission_ratio)), Decimal(str(min_commission)))
            unit = Decimal("1") if self.market == "TW" else Decimal("0.01")
            broker = broker.quantize(unit, rounding=ROUND_HALF_UP)
            transfer = (value_decimal * Decimal(str(config.trading.transfer_fee_rate))).quantize(unit, rounding=ROUND_HALF_UP)
            tax = Decimal("0")
            if is_sell or config.trading.stamp_tax_on_buy:
                tax = value_decimal * Decimal(str(config.trading.stamp_tax_rate))
                tax = tax.quantize(Decimal("1"), rounding=ROUND_CEILING if self.market == "HK" else ROUND_DOWN)
            transaction_fees = sum(
                (value_decimal * Decimal(str(rate))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                for rate in get_market_profile(self.market).transaction_fee_rates
            )
            return float(broker + transfer + tax + transaction_fees)

        return commission

    def execute_buy(self, stock: str, amount: int, price: float) -> bool:
        """执行买入操作

        Args:
            stock: 股票代码
            amount: 买入数量
            price: 买入价格

        Returns:
            是否成功
        """
        cost = amount * price
        commission = self.calculate_commission(amount, price, is_sell=False)
        total_cost = cost + commission

        if total_cost > self.context.portfolio._cash:
            if self.market != "CN":
                self.log.warning(t("order.buy_no_cash", stock=stock, cost="{:.2f}".format(total_cost), cash="{:.2f}".format(self.context.portfolio._cash)))
                return False
            daily_commission = getattr(self.context, '_daily_buy_commission', 0.0)
            if cost > self.context.portfolio._cash + daily_commission:
                self.log.warning(t("order.buy_no_cash", stock=stock, cost="{:.2f}".format(total_cost), cash="{:.2f}".format(self.context.portfolio._cash)))
                return False
            # 手续费导致的微负：Ptrade允许（当日已付手续费不计入后续订单可用现金）

        self.context.portfolio._cash -= total_cost

        # 记录手续费
        if not hasattr(self.context, 'total_commission'):
            self.context.total_commission = 0
        self.context.total_commission += commission
        self.context._daily_buy_commission = getattr(self.context, '_daily_buy_commission', 0.0) + commission

        # 建仓/加仓（含批次追踪），cost_basis含佣金（与Ptrade一致）
        cost_basis = total_cost / amount
        self.context.portfolio.add_position(stock, amount, cost_basis, self.context.current_dt)

        # 累计当日买入金额（gross，不含手续费）
        self.context._daily_buy_total += amount * price

        if self.stats_collector:
            self.stats_collector.collect_trade(
                self.context.current_dt, stock, "buy", amount, price, amount * price, commission
            )

        return True

    def execute_sell(self, stock: str, amount: int, price: float) -> bool:
        """执行卖出操作（FIFO：先进先出）

        Args:
            stock: 股票代码
            amount: 卖出数量（正数）
            price: 卖出价格

        Returns:
            是否成功
        """
        if stock not in self.context.portfolio.positions:
            self.log.warning(t("order.sell_no_position", stock=stock))
            return False

        position = self.context.portfolio.positions[stock]

        # T+1限制：只能卖出 enable_amount（前日持仓）
        if self.context.t_plus_1:
            if position.enable_amount <= 0:
                self.log.warning(t("order.sell_t1_limit", stock=stock))
                return False

            if amount > position.enable_amount:
                amount = self.adjust_sell_amount_for_t1(stock, amount)
                if amount == 0:
                    return False

        if position.amount < amount:
            self.log.warning(t("order.sell_insufficient", stock=stock, held=position.amount, amount=amount))
            return False

        # 计算手续费
        revenue = amount * price
        commission = self.calculate_commission(amount, price, is_sell=True)

        # 减仓/清仓（含FIFO分红税调整）
        tax_adjustment = self.context.portfolio.remove_position(stock, amount, self.context.current_dt)

        # 净收入
        net_revenue = revenue - commission - tax_adjustment

        # 记录手续费
        if not hasattr(self.context, 'total_commission'):
            self.context.total_commission = 0
        self.context.total_commission += commission

        # 更新价格（仅当position仍存在时）
        if stock in self.context.portfolio.positions:
            position = self.context.portfolio.positions[stock]
            position.last_sale_price = price
            if position.amount > 0:
                position.market_value = position.amount * price

        # 入账
        self.context.portfolio._cash += net_revenue

        # 累计当日卖出金额（gross，不含手续费）
        self.context._daily_sell_total += amount * price

        if self.stats_collector:
            self.stats_collector.collect_trade(
                self.context.current_dt, stock, "sell", amount, price, amount * price, commission
            )

        # 日志
        if tax_adjustment > 0:
            self.log.info(t("order.dividend_tax_pay", stock=stock, amount="{:.2f}".format(tax_adjustment)))
        elif tax_adjustment < 0:
            self.log.info(t("order.dividend_tax_refund", stock=stock, amount="{:.2f}".format(-tax_adjustment)))

        return True

    def process_order(self, stock: str, target_amount: int, limit_price: Optional[float] = None) -> bool:
        """处理订单的完整流程

        Args:
            stock: 股票代码
            target_amount: 目标数量
            limit_price: 限价

        Returns:
            是否成功
        """
        # 1. 获取执行价格
        price = self.get_execution_price(stock, limit_price)
        if price is None:
            self.log.warning(t("order.no_price", stock=stock))
            return False

        # 2. 计算交易数量
        current_amount = 0
        if stock in self.context.portfolio.positions:
            current_amount = self.context.portfolio.positions[stock].amount

        delta = target_amount - current_amount

        if delta == 0:
            return True  # 无需交易

        # 3. 执行交易
        fill_amount = self.limit_fill_amount(stock, abs(delta))
        if fill_amount == 0:
            return False
        if delta > 0:
            return self.execute_buy(stock, fill_amount, price)
        else:
            return self.execute_sell(stock, fill_amount, price)

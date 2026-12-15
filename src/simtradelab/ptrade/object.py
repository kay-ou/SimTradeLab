# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025 Kay
#
# This file is part of SimTradeLab, dual-licensed under AGPL-3.0 and a
# commercial license. See LICENSE-COMMERCIAL.md or contact kayou@duck.com
#
"""
回测核心类和数据结构

包含Portfolio, Position, Order, Context等核心对象
"""


from __future__ import annotations

import logging
from collections import OrderedDict
from datetime import datetime
from functools import wraps
from typing import Any, Optional, Union

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from pydantic import BaseModel, Field, PrivateAttr
from tqdm import tqdm

from ..utils.performance_config import get_performance_config
from .cache_manager import cache_manager
from .lifecycle_controller import LifecyclePhase


def _get_load_map():
    """获取数据类型到加载函数的映射（延迟导入避免循环依赖）"""
    from . import storage
    return {
        'stock': storage.load_stock,
        'stock_1m': storage.load_stock_1m,
        'valuation': storage.load_valuation,
        'fundamentals': storage.load_fundamentals,
        'exrights': lambda data_dir, k: storage.load_exrights(data_dir, k).get('exrights_events', pd.DataFrame())
    }


# ==================== 多进程worker函数 ====================
def _load_data_chunk(data_dir, data_type, keys_chunk) -> dict[str, Any]:
    """多进程worker：加载一批数据

    Args:
        data_dir: 数据目录路径
        data_type: 数据类型（'stock', 'valuation', 'fundamentals', 'exrights'）
        keys_chunk: 要加载的key列表

    Returns:
        dict: {key: dataframe}
    """
    load_func = _get_load_map()[data_type]
    result: dict[str, Any] = {}

    for key in keys_chunk:
        try:
            df = load_func(data_dir, key)
            if not df.empty:
                result[key] = df
        except (OSError, ValueError, KeyError) as exc:
            logging.getLogger(__name__).warning(
                "Failed to load %s data for %s from %s: %s", data_type, key, data_dir, exc
            )

    return result


def ensure_data_loaded(func):
    """装饰器：确保数据已加载后再访问"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        self._ensure_data_loaded()
        return func(self, *args, **kwargs)
    return wrapper


class BacktestContext:
    """回测上下文配置（封装共享依赖）"""
    def __init__(self, stock_data_dict=None, get_stock_date_index_func=None,
                 check_limit_func=None, log_obj=None, context_obj=None, data_context=None):
        self.stock_data_dict = stock_data_dict
        self.get_stock_date_index = get_stock_date_index_func
        self.check_limit = check_limit_func
        self.log = log_obj
        self.context = context_obj
        self.data_context = data_context

class LazyDataDict:
    """延迟加载数据字典（可选全量加载，支持多进程加速）"""
    def __init__(self, data_dir, data_type, all_keys_list, max_cache_size=6000, preload=False, use_multiprocessing=True):
        """初始化延迟加载数据字典

        Args:
            data_dir: 数据根目录路径
            data_type: 数据类型（'stock', 'valuation', 'fundamentals', 'exrights'）
            all_keys_list: 所有可用的key列表
            max_cache_size: 最大缓存数量
            preload: 是否预加载所有数据
            use_multiprocessing: 是否使用多进程加载
        """
        self.data_dir = data_dir
        self.data_type = data_type

        # 使用公共加载映射
        self._load_map = _get_load_map()
        self._cache = OrderedDict()  # 使用OrderedDict实现LRU
        self._all_keys = all_keys_list
        self._all_keys_set = set(all_keys_list)  # O(1) 查找
        self._max_cache_size = max_cache_size  # 最大缓存数量
        self._preload = preload
        self._access_count = 0  # 访问计数器
        self._lru_update_interval = 100  # 每N次访问才重新排序

        # 如果启用预加载，一次性加载所有数据到内存
        if preload:
            config = get_performance_config()

            # 判断是否使用多进程
            enable_mp = (use_multiprocessing and
                        config.enable_multiprocessing and
                        len(all_keys_list) >= config.min_batch_size)

            if enable_mp:
                # 多进程并行加载
                num_workers = config.num_workers
                chunk_size = max(50, len(all_keys_list) // (num_workers * 2))
                chunks = [all_keys_list[i:i+chunk_size]
                         for i in range(0, len(all_keys_list), chunk_size)]

                from simtradelab.i18n import t
                print(t("data.parallel_loading", workers=num_workers, count=len(all_keys_list)))
                import time
                start_time = time.perf_counter()

                # 多进程加载
                results = Parallel(n_jobs=num_workers, backend='loky', verbose=0)(
                    delayed(_load_data_chunk)(self.data_dir, self.data_type, chunk)
                    for chunk in chunks
                )

                # 合并结果
                for chunk_result in results:
                    self._cache.update(chunk_result)

                elapsed = time.perf_counter() - start_time
                print(t("data.parallel_done", time="{:.1f}".format(elapsed)))
            else:
                # 串行加载（带进度条）
                load_func = self._load_map[self.data_type]
                for key in tqdm(all_keys_list, desc='  加载', ncols=80, ascii=True,
                              bar_format='{desc}: {percentage:3.0f}%|{bar}| {n:4d}/{total:4d} [{elapsed}<{remaining}]'):
                    try:
                        self._cache[key] = load_func(self.data_dir, key)
                    except KeyError as exc:
                        logging.getLogger(__name__).warning(
                            "Failed to load %s data for %s from %s: %s", self.data_type, key, self.data_dir, exc
                        )

    def __contains__(self, key):
        return key in self._all_keys_set

    def __getitem__(self, key):
        if key in self._cache:
            # LRU优化：每N次访问才重新排序（减少move_to_end开销）
            if not self._preload:
                self._access_count += 1
                if self._access_count % self._lru_update_interval == 0:
                    self._cache.move_to_end(key)
            return self._cache[key]

        # 预加载模式下，缓存中没有说明数据不存在
        if self._preload:
            raise KeyError(f"Stock {key} not found")

        # 延迟加载模式：缓存未命中，从存储加载
        try:
            load_func = self._load_map[self.data_type]
            value = load_func(self.data_dir, key)

            # 添加到缓存
            self._cache[key] = value

            # LRU淘汰：如果超过最大缓存，删除最旧的
            if len(self._cache) > self._max_cache_size:
                self._cache.popitem(last=False)  # 删除最早的项

            return value
        except KeyError as error:
            raise KeyError(f'Stock {key} not found') from error

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def keys(self):
        return self._all_keys

    def items(self):
        for key in self._all_keys:
            yield key, self[key]

    def clear_cache(self):
        """手动清空缓存"""
        self._cache.clear()



class StockData:
    """单个股票的数据对象，支持mavg和vwap方法"""
    def __init__(self, stock, current_date, bt_ctx):
        """
        Args:
            stock: 股票代码
            current_date: 当前日期
            bt_ctx: BacktestContext实例
        """
        self.stock = stock
        self.current_date = current_date
        self._stock_df = None
        self._current_idx = None
        self._bt_ctx = bt_ctx
        self._data: Optional[dict[str, Any]] = None  # 延迟加载标记
        self._cached_phase = None  # 缓存的phase,用于判断是否需要重新加载
        self._cached_idx = None  # 缓存的idx,用于判断是否需要重新加载

        if bt_ctx and bt_ctx.stock_data_dict and stock in bt_ctx.stock_data_dict:
            self._stock_df = bt_ctx.stock_data_dict[stock]

    def _ensure_data_loaded(self):
        """确保数据已加载（延迟加载）"""
        # 优化:只在phase或idx变化时重新加载
        # 因为同一个Data对象在before_trading_start和handle_data之间共享
        # 需要判断当前phase,如果phase变化则重新加载

        # 首次访问时才计算_current_idx（此时phase已正确设置）
        if (
            self._stock_df is not None and isinstance(self._stock_df, pd.DataFrame)
            and self._bt_ctx and self._bt_ctx.get_stock_date_index
        ):
            date_dict, sorted_i8 = self._bt_ctx.get_stock_date_index(self.stock)
            if self._bt_ctx.context and self._bt_ctx.context.frequency == '1m':
                dt_value = self.current_date.value
            else:
                dt_value = self.current_date.normalize().value

            # 通过LifecycleController判断当前阶段
            controller = self._bt_ctx.context._lifecycle_controller if self._bt_ctx.context else None
            current_phase = controller.current_phase if controller else None

            is_before_trading = (current_phase == LifecyclePhase.BEFORE_TRADING_START)

            if is_before_trading:
                # before_trading_start阶段：返回前一交易日数据
                # searchsorted(side='left') 等价于 bisect_left: 当 dt_value 在数组中时
                # 返回该元素位置，pos-1 得到前一交易日
                pos = sorted_i8.searchsorted(dt_value, side='left')
                if pos > 0:
                    self._current_idx = date_dict[sorted_i8[pos - 1]]
            else:
                # handle_data阶段：返回当日数据
                if dt_value in date_dict:
                    self._current_idx = date_dict[dt_value]

            # 优化:只有phase或idx变化时才重新加载
            if (self._cached_phase != current_phase or
                self._cached_idx != self._current_idx or
                self._data is None):
                self._data = self._load_data()
                self._cached_phase = current_phase
                self._cached_idx = self._current_idx

        if self._data is None:
            raise ValueError("股票 %s 在 %s 无可用数据" % (self.stock, self.current_date))

    def _load_data(self):
        """加载股票当日数据并应用前复权"""
        if self._current_idx is None or self._stock_df is None:
            raise ValueError(f"股票 {self.stock} 在 {self.current_date} 数据加载失败")

        row = self._stock_df.iloc[self._current_idx]
        data = {
            'close': row['close'],
            'open': row['open'],
            'high': row['high'],
            'low': row['low'],
            'volume': row['volume']
        }

        return data

    @ensure_data_loaded
    def __getitem__(self, key):
        if key not in self._data:
            raise KeyError(f"股票 {self.stock} 数据中没有字段 {key}")
        return self._data[key]

    @property
    def dt(self):
        """时间"""
        return self.current_date

    @property
    @ensure_data_loaded
    def open(self):
        """开盘价"""
        return self._data.get('open', np.nan)

    @property
    @ensure_data_loaded
    def close(self):
        """收盘价"""
        return self._data.get('close', np.nan)

    @property
    @ensure_data_loaded
    def price(self):
        """结束时价格（同close）"""
        return self._data.get('close', np.nan)

    @property
    @ensure_data_loaded
    def low(self):
        """最低价"""
        return self._data.get('low', np.nan)

    @property
    @ensure_data_loaded
    def high(self):
        """最高价"""
        return self._data.get('high', np.nan)

    @property
    @ensure_data_loaded
    def volume(self):
        """成交量"""
        return self._data.get('volume', 0)

    @property
    @ensure_data_loaded
    def money(self):
        """成交金额"""
        return self._data['close'] * self._data['volume']

    @ensure_data_loaded
    def mavg(self, window):
        """计算移动平均线（带全局缓存）"""
        cache_key = (self.stock, self.current_date, window)

        # 检查全局缓存
        cached_value = cache_manager.get('ma_cache', cache_key)
        if cached_value is not None:
            return cached_value

        if self._current_idx is None or self._stock_df is None:
            raise ValueError(f"股票 {self.stock} 无法计算mavg({window})")

        start_idx = max(0, self._current_idx - window + 1)
        close_prices = self._stock_df.iloc[start_idx:self._current_idx + 1]['close'].values
        result = np.nanmean(close_prices)

        # 更新全局缓存
        cache_manager.put('ma_cache', cache_key, result)

        return result

    @ensure_data_loaded
    def vwap(self, window):
        """计算成交量加权平均价（带全局缓存）"""
        cache_key = (self.stock, self.current_date, window)

        # 检查全局缓存
        cached_value = cache_manager.get('vwap_cache', cache_key)
        if cached_value is not None:
            return cached_value

        if self._current_idx is None or self._stock_df is None:
            raise ValueError(f"股票 {self.stock} 无法计算vwap({window})")

        start_idx = max(0, self._current_idx - window + 1)
        slice_df = self._stock_df.iloc[start_idx:self._current_idx + 1]
        volumes = slice_df['volume'].values
        closes = slice_df['close'].values
        total_volume = np.sum(volumes)

        if total_volume == 0:
            raise ValueError(f"股票 {self.stock} 计算vwap({window})时成交量为0")

        result = np.sum(closes * volumes) / total_volume

        # 更新全局缓存
        cache_manager.put('vwap_cache', cache_key, result)

        return result


class Data(dict):
    """模拟data对象，支持动态获取股票数据（带LRU缓存限制）"""
    MAX_CACHE_SIZE = 200  # 减小最大缓存股票数，降低内存占用

    def __init__(self, current_date, bt_ctx=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_date = current_date
        self._bt_ctx = bt_ctx
        self._access_order = OrderedDict()  # 使用OrderedDict实现O(1) LRU

    def __getitem__(self, stock):
        """动态获取股票数据，返回StockData对象"""
        # 如果已经缓存，直接返回并更新LRU
        if stock in self:
            if stock in self._access_order:
                self._access_order.move_to_end(stock)  # O(1)操作
            return super().__getitem__(stock)

        # 创建StockData对象并缓存
        stock_data = StockData(stock, self.current_date, self._bt_ctx)
        super().__setitem__(stock, stock_data)
        self._access_order[stock] = None

        # LRU淘汰：如果超过上限，删除最旧的
        if len(self) > self.MAX_CACHE_SIZE:
            oldest, _ = self._access_order.popitem(last=False)
            if oldest in self:
                super().__delitem__(oldest)

        return stock_data

class Blotter:
    """模拟blotter对象"""
    def __init__(self, current_dt, bt_ctx=None):
        self.current_dt = current_dt
        self.open_orders = []
        self.all_orders = []
        self.filled_orders = []
        self._order_id_counter = 0
        self._bt_ctx = bt_ctx

    def create_order(self, stock, amount):
        """创建订单"""
        self._order_id_counter += 1
        order = Order(
            id=self._order_id_counter,
            symbol=stock,
            amount=amount,
            dt=self.current_dt,
            limit=None
        )
        self.open_orders.append(order)
        self.all_orders.append(order)
        return order

    def cancel_order(self, order, status="cancelled"):
        """取消订单"""
        target = order
        if order not in self.open_orders:
            target = next(
                (
                    open_order
                    for open_order in self.open_orders
                    if str(open_order.id) == str(order)
                ),
                None,
            )
        if target in self.open_orders:
            self.open_orders.remove(target)
            target.status = status
            return True
        return False

class Order(BaseModel):
    """订单对象"""
    id: Union[int, str] = Field(..., description="订单号（支持整数或UUID字符串）")
    dt: Optional[datetime] = Field(None, description="订单产生时间")
    symbol: str = Field(..., description="标的代码")
    amount: int = Field(..., description="下单数量（正数=买入，负数=卖出）")
    limit: Optional[float] = Field(None, description="指定价格")
    filled: int = Field(default=0, description="成交数量")
    entrust_no: str = Field(default='', description="委托编号")
    priceGear: Optional[int] = Field(default=None, description="盘口档位")
    status: str = Field(default='0', description="订单状态：'0'未报, '1'待报, '2'已报")
    _trading_fee: float = PrivateAttr(default=0.0)
    _execution_price: Optional[float] = PrivateAttr(default=None)
    _execution_dt: Optional[datetime] = PrivateAttr(default=None)

    model_config = {"arbitrary_types_allowed": True}

    @property
    def created(self) -> Optional[datetime]:
        """订单生成时间（dt的别名，保持API兼容性）"""
        return self.dt


class Portfolio:
    """模拟portfolio对象"""
    def __init__(self, initial_capital=100000.0, bt_ctx=None, context_obj=None):
        self._cash = initial_capital
        self.starting_cash = initial_capital
        self.positions = {}
        self.positions_value = 0.0
        self._bt_ctx = bt_ctx
        self._context = context_obj
        # 日内缓存
        self._cached_portfolio_value = None
        self._cache_date = None
        # 每日收盘价缓存（避免重复 DataFrame 查找）
        self._close_price_cache = {}
        self._close_price_cache_date = None
        # 持股批次追踪（用于分红税FIFO计算）
        self._position_lots = {}

    def _invalidate_cache(self):
        """清空 portfolio_value 缓存（持仓变化时调用）

        注意：不清空 _close_price_cache，因为同一天收盘价不变
        """
        self._cached_portfolio_value = None

    def add_position(self, stock, amount, price, date):
        """买入建仓/加仓"""
        if stock not in self.positions:
            t_plus_1 = self._context.t_plus_1 if self._context else True
            self.positions[stock] = Position(stock, amount, price, t_plus_1=t_plus_1)
            self._position_lots[stock] = [{'date': date, 'amount': amount, 'dividends': [], 'dividends_total': 0.0}]
        else:
            # 可变模式：直接修改现有position
            position = self.positions[stock]
            new_amount = position.amount + amount
            new_cost = (position.amount * position.cost_basis + amount * price) / new_amount
            position.amount = new_amount
            position.cost_basis = new_cost
            t_plus_1 = self._context.t_plus_1 if self._context else True
            if not t_plus_1:
                position.enable_amount = new_amount
            position.market_value = new_amount * new_cost
            self._position_lots[stock].append({'date': date, 'amount': amount, 'dividends': [], 'dividends_total': 0.0})
        self._invalidate_cache()

    def remove_position(self, stock, amount, sell_date):
        """卖出减仓/清仓（FIFO扣减批次）"""
        if stock not in self.positions:
            return 0.0

        position = self.positions[stock]

        # 边界检查：卖出数量不能超过持仓
        if amount > position.amount:
            raise ValueError(
                f'卖出数量 {amount} 超过持仓 {position.amount}: {stock}'
            )

        # FIFO计算税务调整
        tax_adjustment = self._calculate_dividend_tax(stock, amount, sell_date)

        # 更新持仓
        if position.amount == amount:
            del self.positions[stock]
            if stock in self._position_lots:
                del self._position_lots[stock]
        else:
            position.amount -= amount
            position.enable_amount -= amount
            position.market_value = position.amount * position.cost_basis
            remaining = amount
            retained_lots = []
            for lot in self._position_lots.get(stock, []):
                if remaining >= lot['amount']:
                    remaining -= lot['amount']
                    continue
                if remaining > 0:
                    ratio = (lot['amount'] - remaining) / lot['amount']
                    lot['amount'] -= remaining
                    lot['dividends'] = [dividend * ratio for dividend in lot['dividends']]
                    lot['dividends_total'] = sum(lot['dividends'])
                    remaining = 0
                retained_lots.append(lot)
            self._position_lots[stock] = retained_lots

        self._invalidate_cache()
        return tax_adjustment

    def add_dividend(self, stock, dividend_per_share):
        """记录分红到各批次"""
        if stock in self._position_lots:
            for lot in self._position_lots[stock]:
                lot_div = dividend_per_share * lot['amount']
                lot['dividends'].append(lot_div)
                lot['dividends_total'] = lot.get('dividends_total', 0.0) + lot_div

    def _calculate_dividend_tax(self, stock, amount, sell_date):
        """计算分红税调整（FIFO）

        Ptrade行为：分红时预扣20%，卖出时不做税务调整
        """
        return 0.0

    @property
    def cash(self):
        """当前可用资金"""
        return self._cash

    @property
    def available_cash(self):
        """当前可用资金（别名）"""
        return self._cash

    @property
    def capital_used(self):
        """已使用的现金"""
        return self.starting_cash - self._cash

    @property
    def returns(self):
        """当前收益比例"""
        if self.starting_cash > 0:
            return (self.portfolio_value - self.starting_cash) / self.starting_cash
        return 0.0

    @property
    def pnl(self):
        """浮动盈亏"""
        return self.portfolio_value - self.starting_cash

    @property
    def start_date(self):
        """开始时间"""
        return self._context.current_dt if self._context else None

    @property
    def portfolio_value(self):
        """计算总资产（现金+持仓市值）带日内缓存

        优化：收盘价按日缓存，交易后重算只做算术，不重复 DataFrame 查找
        """
        current_date = self._context.current_dt if self._context else None
        if current_date is not None and current_date == self._cache_date and self._cached_portfolio_value is not None:
            return self._cached_portfolio_value

        total = self._cash

        # 日切时清空收盘价缓存
        if current_date != self._close_price_cache_date:
            self._close_price_cache = {}
            self._close_price_cache_date = current_date

        positions_value = 0.0
        for stock, position in self.positions.items():
            if position.amount <= 0:
                continue

            # 从日缓存获取收盘价
            if stock in self._close_price_cache:
                current_price = self._close_price_cache[stock]
            else:
                current_price = position.cost_basis
                if self._bt_ctx and self._bt_ctx.get_stock_date_index:
                    stock_df = self._bt_ctx.stock_data_dict.get(stock)
                    if stock_df is not None and isinstance(stock_df, pd.DataFrame) and self._context:
                        date_dict, _ = self._bt_ctx.get_stock_date_index(stock)
                        lookup_dt = pd.Timestamp(self._context.current_dt)
                        if getattr(self._context, 'frequency', '1d') != '1m':
                            lookup_dt = lookup_dt.normalize()
                        idx = date_dict.get(lookup_dt.value)
                        if idx is None and getattr(self._context, 'frequency', '1d') == '1m':
                            candidate = stock_df.index.searchsorted(lookup_dt, side='right') - 1
                            if candidate >= 0:
                                idx = candidate
                        if idx is not None:
                            price = stock_df['close'].values[idx]
                            if not np.isnan(price) and price > 0:
                                current_price = price
                self._close_price_cache[stock] = current_price

            position.last_sale_price = current_price
            position.market_value = position.amount * current_price
            positions_value += position.amount * current_price

        self.positions_value = positions_value
        result = total + positions_value

        if current_date is not None:
            self._cache_date = current_date
            self._cached_portfolio_value = result

        return result

    @property
    def total_value(self):
        """总资产（portfolio_value 的别名）"""
        return self.portfolio_value

class Position:
    """模拟持仓对象"""
    def __init__(self, stock: str, amount: float, cost_basis: float, t_plus_1: bool = False):
        self.stock = stock
        self.sid = stock  # 别名，保持兼容
        self.amount = amount
        self.cost_basis = cost_basis
        self.enable_amount = 0 if t_plus_1 else amount
        self.last_sale_price = cost_basis
        self.today_amount = 0
        self.business_type = 'STOCK'
        self.market_value = amount * cost_basis

# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025 Kay
#
# This file is part of SimTradeLab, dual-licensed under AGPL-3.0 and a
# commercial license. See LICENSE-COMMERCIAL.md or contact kayou@duck.com
#
"""
市场配置文件

定义不同市场（A股、美股等）的交易规则和默认参数
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MarketProfile:
    code: str
    name: str
    t_plus_1: bool
    has_price_limit: bool
    lot_size: int
    commission_ratio: float
    min_commission: float
    stamp_tax_rate: float
    transfer_fee_rate: float
    default_benchmark: str
    default_slippage: float
    data_dir_name: str
    currency: str = "CNY"
    timezone: str = "Asia/Shanghai"
    stamp_tax_on_buy: bool = False
    transaction_fee_rates: tuple[float, ...] = ()


CN_PROFILE = MarketProfile(
    code="CN",
    name="A股",
    t_plus_1=True,
    has_price_limit=True,
    lot_size=100,
    commission_ratio=0.0003,
    min_commission=5.0,
    stamp_tax_rate=0.001,
    transfer_fee_rate=0.0000487,
    default_benchmark="000300.SS",
    default_slippage=0.001,
    data_dir_name="cn",
)

US_PROFILE = MarketProfile(
    code="US",
    name="美股",
    t_plus_1=False,
    has_price_limit=False,
    lot_size=1,
    commission_ratio=0.001,
    min_commission=0.0,
    stamp_tax_rate=0.0,
    transfer_fee_rate=0.0,
    default_benchmark="SPX.US",
    default_slippage=0.001,
    data_dir_name="us",
    currency="USD",
    timezone="America/New_York",
)

# Daily-bar simulation defaults; broker-specific and historical fees are not modeled.
DE_PROFILE = MarketProfile(
    code="DE", name="Germany", t_plus_1=False, has_price_limit=False,
    lot_size=1, commission_ratio=0.001, min_commission=0.0,
    stamp_tax_rate=0.0, transfer_fee_rate=0.0, default_benchmark="^GDAXI",
    default_slippage=0.001, data_dir_name="de", currency="EUR", timezone="Europe/Berlin",
)
TW_PROFILE = MarketProfile(
    code="TW", name="Taiwan", t_plus_1=False, has_price_limit=True,
    lot_size=1000, commission_ratio=0.001425, min_commission=20.0,
    stamp_tax_rate=0.003, transfer_fee_rate=0.0, default_benchmark="^TWII",
    default_slippage=0.001, data_dir_name="tw", currency="TWD", timezone="Asia/Taipei",
)
HK_PROFILE = MarketProfile(
    code="HK", name="Hong Kong", t_plus_1=False, has_price_limit=False,
    lot_size=1, commission_ratio=0.001, min_commission=0.0,
    stamp_tax_rate=0.001, transfer_fee_rate=0.0, default_benchmark="^HSI",
    default_slippage=0.001, data_dir_name="hk", currency="HKD", timezone="Asia/Hong_Kong",
    stamp_tax_on_buy=True,
    # HKEX trading fee, SFC levy and AFRC levy; each component rounds to cents.
    transaction_fee_rates=(0.0000565, 0.000027, 0.0000015),
)
_PROFILES = {p.code: p for p in (CN_PROFILE, US_PROFILE, DE_PROFILE, TW_PROFILE, HK_PROFILE)}


def get_market_profile(market: str) -> MarketProfile:
    profile = _PROFILES.get(market.upper())
    if profile is None:
        raise ValueError("Unknown market: %s (available: %s)" % (market, ", ".join(_PROFILES)))
    return profile

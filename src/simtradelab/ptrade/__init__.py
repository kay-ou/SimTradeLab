# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025 Kay
#
# This file is part of SimTradeLab, dual-licensed under AGPL-3.0 and a
# commercial license. See LICENSE-COMMERCIAL.md or contact kayou@duck.com
#
"""
SimTradeLab PTrade API Module

Complete simulation of PTrade platform API interface for local backtesting and research
"""


# Core context and modes
# API simulator
from .api import PtradeAPI

# Modern infrastructure
from .cache_manager import cache_manager
from .config_manager import config
from .context import (
    Context,
    PTradeMode,
    create_backtest_context,
    create_research_context,
    create_trading_context,
)

# Lifecycle configuration
from .lifecycle_config import (
    API_LIFECYCLE_RESTRICTIONS,
    LIFECYCLE_PHASES,
)

# Lifecycle control
from .lifecycle_controller import (
    LifecycleController,
    LifecyclePhase,
    PTradeLifecycleError,
)

# Core objects
from .object import (
    BacktestContext,
    Blotter,
    Data,
    LazyDataDict,
    Order,
    Portfolio,
    Position,
    StockData,
)

# Strategy execution engine
from .strategy_engine import (
    StrategyExecutionEngine,
    StrategyExecutionError,
)

__all__ = [
    # Lifecycle configuration
    "API_LIFECYCLE_RESTRICTIONS",
    "LIFECYCLE_PHASES",
    # Core objects
    "BacktestContext",
    "Blotter",
    # Context related
    "Context",
    "Data",
    "LazyDataDict",
    # Lifecycle control
    "LifecycleController",
    "LifecyclePhase",
    "Order",
    "PTradeLifecycleError",
    "PTradeMode",
    "Portfolio",
    "Position",
    # API simulator
    "PtradeAPI",
    "StockData",
    # Strategy execution engine
    "StrategyExecutionEngine",
    "StrategyExecutionError",
    "cache_manager",
    # Modern infrastructure
    "config",
    "create_backtest_context",
    "create_research_context",
    "create_trading_context",
]

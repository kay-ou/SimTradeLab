"""Original-document version inventory and source-backed behavioral test evidence."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_DOCUMENTS = json.loads((ROOT / "tests/fixtures/ptrade_version_documents.json").read_text(encoding="utf-8"))[
    "versions"
]

# A passed scenario is evidence for this version, not proof of the entire API.
VERSION_BEHAVIOR_CASES = {
    "test_documented_history_example": ("get_history",),
    "test_documented_history_containers": ("get_history",),
    "test_documented_history_dictionary": ("get_history",),
    "test_documented_price_containers_and_current_day_cutoff": ("get_price",),
    "test_documented_price_dictionary": ("get_price",),
    "test_documented_price_period_and_count_constraints": ("get_price",),
    "test_documented_metadata_and_calendar_queries": (
        "get_stock_info",
        "get_stock_name",
        "get_stock_blocks",
        "get_industry_stocks",
        "get_index_stocks",
        "get_stock_status",
        "get_stock_exrights",
        "get_Ashares",
        "get_trade_days",
        "get_all_trades_days",
        "get_trading_day",
        "get_trading_day_by_date",
    ),
    "test_documented_market_queries": ("get_market_list", "get_market_detail"),
    "test_documented_configuration_orders_and_queries": (
        "set_universe",
        "set_benchmark",
        "set_commission",
        "set_slippage",
        "set_fixed_slippage",
        "set_volume_ratio",
        "set_limit_mode",
        "order",
        "order_target",
        "order_value",
        "order_target_value",
        "get_order",
        "get_orders",
        "get_trades",
        "get_position",
        "get_positions",
        "get_open_orders",
        "cancel_order",
        "is_trade",
    ),
    "test_documented_seed_positions_and_csv": ("set_yesterday_position", "convert_position_from_csv"),
    "test_documented_directory_returns": ("create_dir", "get_research_path"),
    "test_documented_current_day_trade_export": ("get_trades_file",),
    "test_documented_indicator_call_forms": ("get_MACD", "get_KDJ", "get_RSI", "get_CCI"),
    "test_documented_frequency_business_type_and_bar_count": (
        "get_frequency",
        "get_business_type",
        "get_current_kline_count",
    ),
    "test_documented_status_filter": ("filter_stock_by_status",),
    "test_documented_fundamental_query": ("get_fundamentals",),
    "test_documented_daily_scheduler": ("run_daily",),
    "test_documented_strategy_parameters": ("set_parameters",),
    "test_documented_price_limit_states": ("check_limit",),
}

DATA_OR_MODEL_GAPS = {
    "set_parameters": "The local API stores values, but platform switches such as holiday/tick/callback controls are not applied by the engine.",
    "get_reits_list": "The local metadata heuristic has no verified historical broker REITs catalogue.",
    "get_trend_data": "The local minute/daily approximation does not verify auction-only fields and timestamps.",
    "get_user_name": "The local simulated account does not verify a broker funding-account identity.",
    "get_opt_objects": "Local empty-list placeholder; no option-data backend.",
    "get_opt_last_dates": "Local empty-list placeholder; no option-data backend.",
    "get_opt_contracts": "Local empty-list placeholder; no option-data backend.",
    "get_contract_info": "Local identifier-only placeholder; no option-data backend.",
}

KNOWN_CONTRACT_LIMITS = {
    "get_history": "The signature says field='close', while parameter prose says all default fields; this conflict is retained. Python 3.5 shapes are not simulated.",
    "get_fundamentals": "Main and financial-table documents differ in positional parameters and valuation-date semantics; only explicit date/field scenarios are verified.",
    "get_positions": "Explicit long/short code queries are verified; unfiltered dictionary alias lookup is not verified.",
    "cancel_order": "Dongguan minute backtests expose cancellable resting limits; other broker/frequency combinations use synchronous fills. This does not verify the complete platform order lifecycle.",
    "get_open_orders": "Dongguan minute backtests expose resting limits; other broker/frequency combinations use synchronous fills. This does not verify the complete platform order lifecycle.",
}

UNIMPLEMENTED_DOCUMENTED_APIS = {
    "community": {
        "check_strategy",
        "fund_transfer",
        "get_crdt_fund",
        "get_lucky_info",
        "market_fund_transfer",
        "set_email_info",
    },
    "guosheng": set(),
    "dongguan": set(),
    "shanxi": {
        "check_strategy",
        "fund_transfer",
        "get_all_positions",
        "get_crdt_fund",
        "get_lucky_info",
        "get_underlying_code",
        "market_fund_transfer",
        "set_email_info",
    },
}

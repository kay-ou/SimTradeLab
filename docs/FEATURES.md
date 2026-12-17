# 功能与回归矩阵

本清单使用固定 `LAB-*` 标识，记录当前行为、实现入口、回归证据和限制。
修改前定位受影响的标识；行为、支持范围或回归入口改变时更新对应行。
保持契约不变的内部修改只需检查清单，无需人为改动文档。
删除功能时保留标识并说明迁移方式。

PTrade API 的支持等级继续由[支持矩阵](PTrade_Backtest_API_Support_Matrix.md)和
`tests/ptrade_api_contracts.py` 维护；券商版本依据见[版本契约](../tests/ptrade_version_contracts.py)。
本清单负责 LAB 功能层面的覆盖，不重复列举每个 PTrade API。
测试通过只证明指定场景，不代表真实券商平台或全部参数组合已验证。
原文来源、版本对照、当前测试结果和每次修改的核对步骤见[PTrade 原文对照](PTRADE_DOCUMENT_COMPARISON.md)。

完整性分为两层：源码模块、公开导出、配置字段和 CLI 入口必须全部归属有效功能；
业务行为是否验证则由回归证据决定。前者由自动检查保证当前清单无遗漏，后者不能由清单存在或测试可收集性推断。

## 功能清单

| 标识 | 功能 | 需要保护的行为 | 实现入口 | 回归入口 | 已知限制 |
| --- | --- | --- | --- | --- | --- |
| LAB-01 | 回测配置 | 拒绝未知市场、频率和无效日期；市场大小写归一化；CN 日线/分钟线，US/DE/TW/HK 日线 | [config.py](../src/simtradelab/backtest/config.py) | `tests/unit/test_backtest_config.py::test_supported_market_frequency_combinations`；`tests/unit/test_backtest_config.py::test_unsupported_frequency_is_rejected`；`tests/unit/test_regional_markets.py::test_daily_market_loads_local_stock_and_benchmark` | 非 CN 分钟线明确拒绝；时区、夏令时和提前收盘未验证 |
| LAB-02 | 回测编排与失败 | 策略异常终止执行且不生成成功报告；执行器抛出原因；取消保持空结果约定 | [runner.py](../src/simtradelab/backtest/runner.py) | `tests/unit/test_trade_flow_regressions.py::test_runner_raises_execution_failure_without_generating_report` | 验证失败和无交易日仍返回空结果；异常通过 Python 调用方处理 |
| LAB-03 | 生命周期与调度 | 日线任务先于盘后回调；分钟任务在对应 bar 执行；定时任务和回调失败终止 | [strategy_engine.py](../src/simtradelab/ptrade/strategy_engine.py) | `tests/unit/test_trade_flow_regressions.py::test_daily_run_daily_executes_before_after_trading_end_and_fires_callbacks`；`tests/unit/test_trade_flow_regressions.py::test_strategy_callback_failure_stops_backtest` | 日线忽略任务指定时刻；分钟时段仅为 A 股常规交易时段 |
| LAB-04 | 取消 | 分钟 bar 之间及最后一根 bar 后检查取消，取消不记为完整交易日 | [strategy_engine.py](../src/simtradelab/ptrade/strategy_engine.py) | `tests/unit/test_trade_flow_regressions.py::test_minute_cancellation_is_checked_between_bars` | 无法中断正在执行的用户回调 |
| LAB-05 | 行情加载与路径 | CN/US 保留旧扁平目录兼容；DE/TW/HK 独立目录且不跨市场回退；路径/市场变化重载；保留软链接源文件 | [data_server.py](../src/simtradelab/service/data_server.py) | `tests/integration/test_runner_data_loading.py::test_runner_switches_market_and_default_benchmark`；`tests/integration/test_runner_data_loading.py::test_loading_flat_data_through_symlink_preserves_files`；`tests/unit/test_regional_markets.py::test_missing_local_market_does_not_read_flat_or_foreign_data` | Parquet 输入；下载与更新由外部数据项目负责 |
| LAB-06 | 常驻数据与缓存 | 相同数据复用；按需补载；原地更新后刷新常驻数据及日期索引 | [data_server.py](../src/simtradelab/service/data_server.py)、[storage.py](../src/simtradelab/ptrade/storage.py) | `tests/integration/test_runner_data_loading.py::test_runner_reuses_unchanged_data_and_date_index`；`tests/unit/test_data_server.py::test_data_server_reloads_after_in_place_data_update` | 文件清单/大小/修改时间/变更时间指纹；JSON 内容参与指纹；不是逐文件内容校验；回测期间数据必须固定；单例不支持并发市场隔离 |
| LAB-07 | 撮合与成交限制 | 成交更新现金、持仓和查询记录；T+1；成交量比例与无限制模式；停牌拒单 | [order_processor.py](../src/simtradelab/ptrade/order_processor.py)、[api.py](../src/simtradelab/ptrade/api.py) | `tests/unit/test_trade_flow_regressions.py::test_order_value_propagates_to_cash_holdings_and_query_records`；`tests/unit/test_trade_flow_regressions.py::test_t_plus_one_real_orders_and_daily_rollover`；`tests/unit/test_trade_flow_regressions.py::test_volume_ratio_limits_daily_buy_fill` | 使用当前 bar 收盘价估计成交；成交量上限按每笔订单应用 |
| LAB-08 | 券商挂单差异 | 东莞分钟回测限价未匹配时挂单；后续分钟匹配；每日到期取消 | [api.py](../src/simtradelab/ptrade/api.py) | `tests/unit/test_trade_flow_regressions.py::test_dongguan_minute_loop_fills_resting_order_before_next_handle_data`；`tests/unit/test_trade_flow_regressions.py::test_dongguan_minute_loop_expires_orders_before_the_next_trading_day` | 其他券商/日线仍采用即时成交；详细等级沿用支持矩阵 |
| LAB-09 | 统计与报告 | 初始资金及初始持仓为收益基线；首日收益；基准收益对齐；费用导出保留实际收费 | [stats.py](../src/simtradelab/backtest/stats.py)、[backtest_stats.py](../src/simtradelab/backtest/backtest_stats.py) | `tests/unit/test_stats_optimizer_regressions.py::test_stats_collector_reports_single_day_post_trading_return`；`tests/unit/test_stats_optimizer_regressions.py::test_report_aligns_first_strategy_day_with_previous_benchmark_close`；`tests/unit/test_trade_flow_regressions.py::test_trade_export_keeps_charged_fees_after_configuration_changes` | PNG 和独立 CSV 导出的整体覆盖尚不完整 |
| LAB-10 | 优化与滚动窗口 | 训练/测试闭区间不重叠；失败试验为 FAIL 且保存原因，不作为低分结果缓存 | [optimizer_framework.py](../src/simtradelab/backtest/optimizer_framework.py) | `tests/unit/test_stats_optimizer_regressions.py::test_walk_forward_windows_use_non_overlapping_closed_intervals`；`tests/unit/test_stats_optimizer_regressions.py::test_optimizer_failed_backtest_is_not_scored_or_cached` | 需要 optimizer extra；单线程；默认 CN 日线；无完整窗口会失败 |
| LAB-11 | 优化持久化 | 策略、数据、引擎及数值依赖变化使结果缓存和断点续传研究失效 | [optimizer_framework.py](../src/simtradelab/backtest/optimizer_framework.py) | `tests/unit/test_stats_optimizer_regressions.py::test_optimizer_cache_key_includes_strategy_and_backtest_configuration`；`tests/unit/test_stats_optimizer_regressions.py::test_optimizer_cache_invalidates_when_data_or_engine_changes`；`tests/unit/test_stats_optimizer_regressions.py::test_optimizer_resume_is_scoped_to_current_environment` | 历史文件保留；旧研究不自动迁入新研究；数据指纹边界同 LAB-06 |
| LAB-12 | PTrade 兼容与策略环境 | API 支持分类与版本证据；受限策略 namespace 的文档一致性 | [支持矩阵](PTrade_Backtest_API_Support_Matrix.md)、[运行边界](STRATEGY_RUNTIME_BOUNDARIES.md) | `tests/unit/test_ptrade_support_contracts.py::test_ptrade_support_inventory_matches_documented_matrix`；`tests/unit/test_ptrade_support_contracts.py::test_strategy_runtime_boundaries_match_sandbox_implementation` | namespace 限制不提供操作系统安全隔离；真实平台仍需独立验证 |
| LAB-13 | CLI 与包入口 | `--help`、`--version`；构建安装入口；锁定依赖和 Python 版本 CI | [cli.py](../src/simtradelab/cli.py)、[test.yml](../.github/workflows/test.yml) | `tests/unit/test_cli.py::test_cli_version`；`tests/unit/test_release_workflow.py::test_reusable_test_workflow_keeps_release_checks` | CLI 当前只提供帮助和版本；不提供回测命令 |
| LAB-14 | 性能说明与基准 | 保留此前部分策略对比得到的 100–160 倍估计；补充固定合成行情与策略基准，记录首次加载和常驻复用耗时 | [benchmark_backtest.py](../script/benchmark_backtest.py)、[性能基准](PERFORMANCE.md) | 手动：`python script/benchmark_backtest.py` | 实际性能随机器和策略变化；本地合成基准与此前策略的平台对比是不同工作负载 |
| LAB-15 | 批量回测 | 同一策略多个区间，复用 runner 和汇总结果 | [batch.py](../src/simtradelab/backtest/batch.py) | 待补充整体行为测试 | 独立批量入口的行为证据不完整 |
| LAB-16 | 独立 CSV 导出 | 导出每日资产、盈亏、买卖金额及历史持仓；日期文件名与 UTF-8 BOM；返回输出路径 | [export.py](../src/simtradelab/backtest/export.py) | 待补充整体行为测试 | 与 PTrade 交易明细导出是不同入口；空交易日输入未验证 |
| LAB-17 | 策略校验与依赖分析 | 策略生命周期/API 静态校验；Python 3.5 与 f-string 检查/修正；AST 推断行情及财务数据需求 | [strategy_validator.py](../src/simtradelab/ptrade/strategy_validator.py)、[strategy_data_analyzer.py](../src/simtradelab/ptrade/strategy_data_analyzer.py) | `tests/test_strategy_data_analyzer.py::TestPriceDataDetection::test_get_history_triggers_price`；`tests/test_strategy_data_analyzer.py::TestErrorHandling::test_invalid_syntax` | 部分证据：已有依赖分析测试；自动修正写回与完整策略验证链仍缺少整体行为证据；静态分析不能覆盖所有动态调用 |
| LAB-18 | 国际化 | 简体中文、英文、德文、台湾/香港繁体翻译资源；系统语言保留地区；市场默认语言与显式覆盖；线程隔离和缺失键回退 | [i18n.py](../src/simtradelab/i18n.py)、[config.py](../src/simtradelab/backtest/config.py) | `tests/unit/test_i18n.py::test_regional_resources_cover_all_keys_and_preserve_format_fields`；`tests/unit/test_i18n.py::test_tw_and_hk_use_distinct_financial_terms`；`tests/unit/test_i18n.py::test_backtest_auto_locale_follows_market_and_explicit_choice_wins`；`tests/unit/test_i18n.py::test_locale_selection_is_isolated_between_threads`；`tests/unit/test_i18n.py::test_unknown_locale_and_missing_key_keep_existing_fallback` | 支持 zh/en/de/zh-TW/zh-HK；不宣称未接入翻译函数的第三方或策略消息已本地化 |
| LAB-19 | 复权、分红与持仓批次 | 前后复权缓存；日切前处理除权除息；持仓 FIFO 批次和分红税 | [adj_cache.py](../src/simtradelab/ptrade/adj_cache.py)、[strategy_engine.py](../src/simtradelab/ptrade/strategy_engine.py)、[object.py](../src/simtradelab/ptrade/object.py) | `tests/unit/test_trade_flow_regressions.py::test_partial_sell_deducts_fifo_lots_and_dividends`；`tests/unit/test_data_server.py::test_supplementing_adjustment_data_initializes_all_caches` | 部分证据：批次扣减与缓存绑定已测，不能据此证明全部公司行为的端到端正确性 |
| LAB-20 | 配置传递 | 手续费、滑点、成交比例和市场税费进入实际成交；缓存与多进程参数集中管理 | [config_manager.py](../src/simtradelab/ptrade/config_manager.py)、[performance_config.py](../src/simtradelab/utils/performance_config.py) | `tests/unit/test_trading_config_propagation.py::test_set_commission_controls_cash_cost_basis_and_trade_commission`；`tests/unit/test_trading_config_propagation.py::test_volume_ratio_and_limit_mode_control_the_actual_fill` | 各交易字段的等级沿用该测试文件中的契约；commission_type 尚未被分类型费率消费；缓存/性能字段的实际传递证据不完整 |
| LAB-21 | pandas 日期兼容 | 混合日期字符串解析；保留缺失值；无效日期按 errors 参数处理 | [pandas_compat.py](../src/simtradelab/utils/pandas_compat.py) | `tests/unit/test_pandas_compat.py::test_mixed_date_strings_keep_dates_and_missing_values`；`tests/unit/test_pandas_compat.py::test_invalid_date_raises_by_default` | 日期解析测试不代表全部 pandas 版本行为；版本组合仍由依赖 CI 验证 |
| LAB-22 | 本地私有策略回归 | 用户指定策略集、配置与数据指纹；结果数值容差和性能上限；保存回归历史 | [local_strategy_regression.py](../script/local_strategy_regression.py) | `tests/unit/test_local_strategy_regression.py::test_configuration_fingerprint_is_deterministic_and_includes_strategy_source`；`tests/unit/test_local_strategy_regression.py::test_compare_correctness_checks_exact_values_and_numeric_tolerances` | 工具契约已有测试；真实私有策略集需要用户配置和数据，不能由单元测试代替实际运行 |

## 多市场日线回测（LAB-01、LAB-05、LAB-07、LAB-20）

支持 CN、US、DE、TW、HK。新增市场仅支持日线，分钟线明确拒绝。
各市场独立使用 cn/us/de/tw/hk 数据目录；新增市场缺失时不回退到其它市场或旧扁平数据。
金额使用市场本币（CNY/USD/EUR/TWD/HKD），不执行汇率转换。
报告包含 `market`、`currency`、`timezone`；日志、金额图表和独立 CSV 明确标示币种。时区字段是市场说明，日线日期不转换为 UTC。
回测 `locale=None/'auto'` 按市场选择 CN→zh、US→en、DE→de、TW→zh-TW、HK→zh-HK；显式语言优先，也可跨市场选择。系统环境中的 zh_TW/zh_HK 与 zh-Hant-TW/zh-Hant-HK 保留繁体地区，不折叠为简体 zh。
DE/TW/HK 默认基准分别为 Yahoo 的 ^GDAXI、^TWII、^HSI；交易日来自数据包的交易日历。
港股普通股票印花税按买卖双向计算，向上取整至港元；交易费 0.00565%、SFC 征费 0.0027%、AFRC 征费 0.00015% 分项四舍五入至分。
DE/HK 模拟佣金四舍五入至分，TW 模拟佣金四舍五入至元，TW 卖出税向下取整至元；最低佣金仍使用市场默认值，可由 `set_commission` 覆盖。
费用使用固定费率，不提供历史税率、证券税费豁免、券商清算费及投资者税务身份的精确复现。
港股从 `hk/metadata/stock_metadata.parquet` 读取 `symbol` 和正整数 `board_lot`，以个股每手股数约束所有下单入口、资金调整和成交量上限；缺失或无效值明确报错。普通整手市场不模拟零股清仓，剩余零股保留。
台股默认 1000 股整手；`BacktestConfig(taiwan_odd_lot=True)` 为独立零股日线模拟，单笔 1–999 股，原始申报超限即拒绝，不因资金或持仓调整变为有效申报。该开关仅允许 TW，不混用两个市场的成交量模型。
台股普通股票使用 TWSE 报价档位，滑点后买价向上、卖价向下取整；非合法档位的限价报错。10% 涨跌停价格向区间内取整，一字涨停禁止买入、一字跌停禁止卖出；普通滑点成交价限定在涨跌停范围内。
日线可提供 `reference_price` 作为当天开盘竞价参考价，用于除权除息后的涨跌停计算；当天值未填写时使用前一个行情交易日收盘价。首次行情无参考价时不能确定涨跌停范围。
HK 和普通 TW 模拟启用 T+1 后，可卖数量仍向下取整到整手；不足一手不成交，也不产生零数量订单。CN 的零股卖出和显式 TW 零股模式保留原有可卖数量行为。
新上市免涨跌停期、转板、ETF 等特殊报价规则及零股独立竞价行情尚未建模；不将普通股票模拟视为券商实盘兼容保证。
DE/TW/HK 现金分红按输入的税前金额到账，不套用 CN 的 20% 预扣；不模拟投资者个别预扣税或实际支付日期。
证据：`tests/unit/test_regional_markets.py::test_daily_market_loads_local_stock_and_benchmark`、
`tests/unit/test_regional_markets.py::test_missing_local_market_does_not_read_flat_or_foreign_data`、
`tests/unit/test_regional_markets.py::test_market_fee_defaults_cover_hong_kong_buy_tax`、
`tests/unit/test_regional_markets.py::test_market_switch_discards_previous_market_cache`。
新增撮合与金额证据：`tests/unit/test_regional_markets.py::test_hk_board_lot_controls_all_order_entry_points`、
`tests/unit/test_regional_markets.py::test_hk_volume_cap_and_partial_sell_use_symbol_board_lot`、
`tests/unit/test_regional_markets.py::test_tw_tick_rounded_limits_block_unfillable_orders`、
`tests/unit/test_regional_markets.py::test_tw_market_slippage_uses_valid_tick_and_limit`、
`tests/unit/test_regional_markets.py::test_tw_odd_lot_mode_is_explicit_and_limits_each_order`、
`tests/unit/test_regional_markets.py::test_regional_daily_round_trip_matches_fixed_cash_baseline`、
`tests/unit/test_regional_markets.py::test_regional_dividends_do_not_inherit_cn_withholding`。
固定金额回归使用合成 Parquet 数据与完整 runner，不代替真实行情或真实交易平台核验。

规则来源（2026-12-17 核对）：[TWSE Operating Rules](https://twse-regulation.twse.com.tw/ENG/EN/law/DAT0201.aspx?FLCODE=FL007304) 第 60–63、67 条；
[TWSE Odd-lot Regulations](https://twse-regulation.twse.com.tw/ENG/EN/law/DAT0201.aspx?FLCODE=FL007115) 第 2、3、7、8 条；
[HKEX 交易机制](https://www.hkex.com.hk/Services/Trading/Securities/Overview/Trading-Mechanism?sc_lang=en) 与
[HKEX 交易费用](https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/Securities-(Hong-Kong)/Trading/Transaction?sc_lang=en)。

## 源码模块归属

范围为 `src/simtradelab` 核心库及 `script` 维护工具中的全部 Python 模块，不包括研究脚本和示例策略。
每个模块必须有一个主要功能归属；横向约束可以同时影响其它功能。
新增、删除或移动模块会使清单检查失败，必须更新映射并审阅相关行为行。

| 模块 | 主要功能 |
| --- | --- |
| `src/simtradelab/__init__.py` | LAB-13 |
| `src/simtradelab/cli.py` | LAB-13 |
| `src/simtradelab/i18n.py` | LAB-18 |
| `src/simtradelab/backtest/__init__.py` | LAB-02 |
| `src/simtradelab/backtest/backtest_stats.py` | LAB-09 |
| `src/simtradelab/backtest/batch.py` | LAB-15 |
| `src/simtradelab/backtest/config.py` | LAB-01 |
| `src/simtradelab/backtest/export.py` | LAB-16 |
| `src/simtradelab/backtest/optimizer_framework.py` | LAB-10 |
| `src/simtradelab/backtest/run_backtest.py` | LAB-02 |
| `src/simtradelab/backtest/runner.py` | LAB-02 |
| `src/simtradelab/backtest/stats.py` | LAB-09 |
| `src/simtradelab/ptrade/__init__.py` | LAB-12 |
| `src/simtradelab/ptrade/adj_cache.py` | LAB-19 |
| `src/simtradelab/ptrade/api.py` | LAB-12 |
| `src/simtradelab/ptrade/broker_profile.py` | LAB-08 |
| `src/simtradelab/ptrade/cache_manager.py` | LAB-06 |
| `src/simtradelab/ptrade/config_manager.py` | LAB-20 |
| `src/simtradelab/ptrade/context.py` | LAB-03 |
| `src/simtradelab/ptrade/data_context.py` | LAB-06 |
| `src/simtradelab/ptrade/lifecycle_config.py` | LAB-03 |
| `src/simtradelab/ptrade/lifecycle_controller.py` | LAB-03 |
| `src/simtradelab/ptrade/market_profile.py` | LAB-01 |
| `src/simtradelab/ptrade/object.py` | LAB-07 |
| `src/simtradelab/ptrade/order_processor.py` | LAB-07 |
| `src/simtradelab/ptrade/storage.py` | LAB-05 |
| `src/simtradelab/ptrade/strategy_data_analyzer.py` | LAB-17 |
| `src/simtradelab/ptrade/strategy_engine.py` | LAB-03 |
| `src/simtradelab/ptrade/strategy_validator.py` | LAB-17 |
| `src/simtradelab/service/__init__.py` | LAB-05 |
| `src/simtradelab/service/data_server.py` | LAB-06 |
| `src/simtradelab/utils/config.py` | LAB-05 |
| `src/simtradelab/utils/fstring_fixer.py` | LAB-17 |
| `src/simtradelab/utils/pandas_compat.py` | LAB-21 |
| `src/simtradelab/utils/paths.py` | LAB-05 |
| `src/simtradelab/utils/perf.py` | LAB-14 |
| `src/simtradelab/utils/performance_config.py` | LAB-20 |
| `src/simtradelab/utils/plot.py` | LAB-09 |
| `src/simtradelab/utils/py35_compat_checker.py` | LAB-17 |
| `script/benchmark_backtest.py` | LAB-14 |
| `script/check_broker_api_compat.py` | LAB-12 |
| `script/check_broker_api_signatures.py` | LAB-12 |
| `script/check_ptrade_api_coverage.py` | LAB-12 |
| `script/check_ruff_baseline.py` | LAB-13 |
| `script/local_ci.py` | LAB-13 |
| `script/local_strategy_regression.py` | LAB-22 |
| `script/ptrade_contract_probe.py` | LAB-12 |
| `script/release.py` | LAB-13 |

## 公开包导出

以下表格覆盖各包 `__all__` 中的全部导出；从具体模块直接导入的入口归属上面的源码模块。
PTrade API 方法的完整入口清单继续由 `tests/ptrade_api_test_inventory.py` 及现有守卫维护。

| 导出 | 主要功能 |
| --- | --- |
| `simtradelab::__version__` | LAB-13 |
| `simtradelab.ptrade::API_LIFECYCLE_RESTRICTIONS` | LAB-03 |
| `simtradelab.ptrade::LIFECYCLE_PHASES` | LAB-03 |
| `simtradelab.ptrade::BacktestContext` | LAB-02 |
| `simtradelab.ptrade::Blotter` | LAB-07 |
| `simtradelab.ptrade::Context` | LAB-03 |
| `simtradelab.ptrade::Data` | LAB-05 |
| `simtradelab.ptrade::LazyDataDict` | LAB-06 |
| `simtradelab.ptrade::LifecycleController` | LAB-03 |
| `simtradelab.ptrade::LifecyclePhase` | LAB-03 |
| `simtradelab.ptrade::Order` | LAB-07 |
| `simtradelab.ptrade::PTradeLifecycleError` | LAB-03 |
| `simtradelab.ptrade::PTradeMode` | LAB-03 |
| `simtradelab.ptrade::Portfolio` | LAB-07 |
| `simtradelab.ptrade::Position` | LAB-07 |
| `simtradelab.ptrade::PtradeAPI` | LAB-12 |
| `simtradelab.ptrade::StockData` | LAB-05 |
| `simtradelab.ptrade::StrategyExecutionEngine` | LAB-03 |
| `simtradelab.ptrade::StrategyExecutionError` | LAB-02 |
| `simtradelab.ptrade::cache_manager` | LAB-06 |
| `simtradelab.ptrade::config` | LAB-20 |
| `simtradelab.ptrade::create_backtest_context` | LAB-02 |
| `simtradelab.ptrade::create_research_context` | LAB-12 |
| `simtradelab.ptrade::create_trading_context` | LAB-12 |

## 配置入口映射

每个 `BacktestConfig`、`BatchConfig`、`TradingConfig`、`CacheConfig` 和 `PerformanceConfig` 字段必须对应一个有效功能；新增/移除字段时同步更新。
下表不带类名前缀的字段属于 `BacktestConfig`。

| 字段 | 主要功能 |
| --- | --- |
| `strategy_name` | LAB-02 |
| `start_date` | LAB-01 |
| `end_date` | LAB-01 |
| `data_path` | LAB-05 |
| `strategies_path` | LAB-02 |
| `initial_capital` | LAB-09 |
| `use_data_server` | LAB-06 |
| `frequency` | LAB-01 |
| `benchmark_code` | LAB-09 |
| `enable_multiprocessing` | LAB-05 |
| `num_workers` | LAB-05 |
| `enable_charts` | LAB-09 |
| `enable_logging` | LAB-02 |
| `enable_export` | LAB-09 |
| `market` | LAB-01 |
| `taiwan_odd_lot` | LAB-07 |
| `broker_profile` | LAB-08 |
| `t_plus_1` | LAB-07 |
| `optimization_mode` | LAB-10 |
| `locale` | LAB-18 |
| `strategy_file` | LAB-02 |
| `BatchConfig.strategy_name` | LAB-15 |
| `BatchConfig.date_ranges` | LAB-15 |
| `BatchConfig.initial_capital` | LAB-15 |
| `BatchConfig.frequency` | LAB-15 |
| `BatchConfig.benchmark_code` | LAB-15 |
| `BatchConfig.enable_charts` | LAB-15 |
| `BatchConfig.enable_export` | LAB-15 |
| `TradingConfig.commission_ratio` | LAB-20 |
| `TradingConfig.min_commission` | LAB-20 |
| `TradingConfig.slippage` | LAB-20 |
| `TradingConfig.fixed_slippage` | LAB-20 |
| `TradingConfig.volume_ratio` | LAB-20 |
| `TradingConfig.limit_mode` | LAB-20 |
| `TradingConfig.commission_type` | LAB-20 |
| `TradingConfig.transfer_fee_rate` | LAB-20 |
| `TradingConfig.stamp_tax_rate` | LAB-20 |
| `TradingConfig.stamp_tax_on_buy` | LAB-20 |
| `CacheConfig.global_ma_vwap_cache_size` | LAB-06 |
| `CacheConfig.lazy_dict_cache_size` | LAB-06 |
| `CacheConfig.fundamentals_cache_size` | LAB-06 |
| `CacheConfig.exrights_cache_size` | LAB-06 |
| `CacheConfig.data_cache_size` | LAB-06 |
| `CacheConfig.history_cache_size` | LAB-06 |
| `PerformanceConfig.use_multiprocessing` | LAB-20 |
| `PerformanceConfig.num_processes` | LAB-20 |
| `PerformanceConfig.enable_tqdm` | LAB-20 |
| `PerformanceConfig.preload_all_stocks` | LAB-20 |

## 每次修改的检查

1. 记录受影响的 `LAB-*` 标识，检查正常、无效输入、失败、取消、旧数据及券商差异。
2. 先补能复现问题的行为测试；更新对应行为、边界和回归入口。
3. 运行相关测试，再运行 `make check-features` 和全量 `pytest tests/`；检查 Ruff。
4. 涉及 API 支持范围时更新现有支持契约；涉及性能时按[基准说明](PERFORMANCE.md)记录结果。
5. 在交付说明记录实际验证结果及未验证范围；这份清单不授权 Git 或发布操作。

[test_feature_inventory.py](../tests/unit/test_feature_inventory.py) 自动检查功能编号、全部源码模块归属、
公开包导出、五类配置字段、CLI 选项、相对链接及回归测试可收集性。
该检查进入普通测试 CI 和文档 CI；不能检测已有函数内部的所有行为变化，不能替代行为测试。

当前待补充的整体证据包括：批量回测、独立 CSV 导出、国际化、完整策略校验/自动修正链、
全部公司行为和缓存/性能配置传递。修改这些功能时应先补具体场景的行为测试，不能直接按“已有测试全部通过”判定安全。

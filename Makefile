.PHONY: ci check-features benchmark

ci:
	uv run --locked --all-extras python script/local_ci.py

check-features:
	uv run --locked --extra optimizer pytest tests/unit/test_feature_inventory.py tests/unit/test_ptrade_support_contracts.py -q

benchmark:
	uv run --locked python script/benchmark_backtest.py

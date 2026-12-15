.PHONY: ci

ci:
	uv run --locked --all-extras python script/local_ci.py

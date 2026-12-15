"""Run as a new Ptrade strategy to capture query results; submits no orders.

The JSON artifact is saved under get_research_path() and its path is logged.
Compatible with Python 3.5. Run one backtest bar using an available stock/date.
"""

import datetime
import json

SECURITY = "600570.SS"


def _encode(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return dict((str(key), _encode(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return [_encode(item) for item in value]
    if hasattr(value, "columns") and hasattr(value, "to_json"):
        return {
            "type": type(value).__name__,
            "dtypes": dict((str(key), str(item)) for key, item in value.dtypes.items()),
            "data": json.loads(value.to_json(orient="split", date_format="iso")),
        }
    if hasattr(value, "items") and not callable(value.items):
        return {"type": type(value).__name__, "items": dict((str(key), _encode(value[key])) for key in value.items)}
    if hasattr(value, "tolist"):
        return {"type": type(value).__name__, "dtype": str(value.dtype), "data": _encode(value.tolist())}
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return {
        "type": type(value).__name__,
        "fields": dict((name, _encode(getattr(value, name))) for name in
                       ("id", "status", "amount", "filled", "created", "limit") if hasattr(value, name)),
    }


def _capture(function):
    try:
        value = function()
        return {"type": type(value).__name__, "result": _encode(value)}
    except Exception as error:
        return {"error": type(error).__name__, "message": str(error)}


def initialize(context):
    globals()["g"].contract_probe_ran = False


def handle_data(context, data):
    state = globals()["g"]
    if state.contract_probe_ran:
        return
    state.contract_probe_ran = True
    date = context.current_dt.strftime("%Y%m%d")
    prior_date = (context.current_dt - datetime.timedelta(days=1)).strftime("%Y%m%d")
    queries = [
        ("history_string", "get_history", lambda: get_history(3, field=["open", "close"], security_list=SECURITY)),  # noqa: F821 - injected Ptrade API
        ("history_list", "get_history", lambda: get_history(3, field=["open", "close"], security_list=[SECURITY])),  # noqa: F821 - injected Ptrade API
        ("price_string", "get_price", lambda: get_price(SECURITY, count=3, fields=["open", "close"], end_date=date)),  # noqa: F821 - injected Ptrade API
        ("price_list", "get_price", lambda: get_price([SECURITY], count=3, fields=["open", "close"], end_date=date)),  # noqa: F821 - injected Ptrade API
        ("financial_default", "get_fundamentals", lambda: get_fundamentals(SECURITY, "valuation", fields=["total_value", "float_value"])),  # noqa: F821 - injected Ptrade API
        ("financial_today", "get_fundamentals", lambda: get_fundamentals(SECURITY, "valuation", fields=["total_value", "float_value"], date=date)),  # noqa: F821 - injected Ptrade API
        ("financial_prior", "get_fundamentals", lambda: get_fundamentals(SECURITY, "valuation", fields=["total_value", "float_value"], date=prior_date)),  # noqa: F821 - injected Ptrade API
        ("open_orders", "get_open_orders", lambda: get_open_orders()),  # noqa: F821 - injected Ptrade API
        ("orders", "get_orders", lambda: get_orders()),  # noqa: F821 - injected Ptrade API
    ]
    report = {"broker": "dongguan", "date": date, "security": SECURITY, "queries": {}}
    for label, name, function in queries:
        report["queries"][label] = {"api": name, "observation": _capture(function)}
        message = {"label": label, "date": date, "security": SECURITY,
                   "broker": "dongguan", "query": report["queries"][label]}
        globals()["log"].info("PTRADE_CONTRACT_PROBE_RESULT=" + json.dumps(message, ensure_ascii=True))
    content = json.dumps(report, ensure_ascii=True, indent=2)
    try:
        directory = globals()["get_research_path"]()
        filename = "ptrade_contract_probe_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".json"
        path = directory.rstrip("/\\") + "/" + filename
        with open(path, "w", encoding="utf-8") as output:
            output.write(content)
        globals()["log"].info("PTRADE_CONTRACT_PROBE_FILE=" + path)
    except Exception as error:
        globals()["log"].info("PTRADE_CONTRACT_PROBE_EXPORT_ERROR=" + str(error))
        globals()["log"].info("PTRADE_CONTRACT_PROBE_JSON=" + content)

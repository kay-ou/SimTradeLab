"""Date parsing compatible with all supported pandas versions."""

import pandas as pd

_MIXED_FORMAT = None if pd.__version__.startswith("1.") else "mixed"


def to_datetime_mixed(values, errors="raise"):
    """Parse mixed date strings using pandas 1.5's inference or pandas 2+ mixed mode."""
    return pd.to_datetime(values, format=_MIXED_FORMAT, errors=errors)

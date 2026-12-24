# Expanding-window walk-forward splits with purging, for targets dated t that measure
# GDP growth from t to t+h (the convention in univariate_qr.py).
# At a forecast origin T (end of quarter T) the target of row t is only known once GDP
# for t+h is published, at the end of quarter t+h+gdp_lag. So a row can train the model
# only if t + h + gdp_lag <= T. That drops the last h + gdp_lag - 1 rows before T, one
# more than the README's h - 1, because INSEE publishes GDP about a month after the quarter.

from pathlib import Path

import pandas as pd

LAGS = Path(__file__).resolve().parents[1] / "data/reference/publication_lags.csv"
GDP_LAG = int(pd.read_csv(LAGS, index_col="column").loc["gdp", "lag_quarters"])


def walk_forward(index, h, first_origin, gdp_lag=GDP_LAG):
    """Yield (train_index, origin) for every origin in index from first_origin on."""
    first_origin = pd.Period(first_origin, freq=index.freq)
    for origin in index[index >= first_origin]:
        yield index[index + (h + gdp_lag) <= origin], origin

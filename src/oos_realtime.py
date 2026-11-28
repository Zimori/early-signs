# Exploratory: src/oos_univariate.py again, with GDP as it was published at the time.
# At each forecast origin T, the training targets come from the last OECD edition out by
# the end of quarter T (walk_forward already purges every target not published by then),
# and each forecast is scored against both the first release and today's figure.
# Predictors are unchanged: revised data shifted by publication lags. Market prices are
# never revised, but debt is, so this is only the GDP half of the real-time step.
# Quarter-on-quarter target only. The editions start in 1999 but each one holds the full
# history, so training can still start in 1993.
# Run from the repo root: python src/oos_realtime.py

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm

from gdp_revisions import growth  # q/q growth: quarters x OECD editions (yyyymm)
from oos_univariate import COVID, FIRST, FIRST_ORIGIN, kupiec, lagged
from univariate_qr import QUANTILE
from walk_forward import walk_forward

H = 1


def edition_at_end_of(quarter):
    """Newest edition published by the end of the quarter."""
    last_month = quarter.end_time.year * 100 + quarter.end_time.month
    return growth.columns[growth.columns <= last_month].max()


# target dated t = q/q growth of t+1, as in univariate_qr.py
latest = growth[growth.columns.max()].shift(-1)
first_release = growth.apply(lambda row: row.dropna().iloc[0] if row.notna().any() else np.nan, axis=1).shift(-1)
index = latest[latest.index >= FIRST].dropna().index

forecasts = {}
for name in ["(none)", *lagged]:
    x_all = pd.Series(0.0, index=index) if name == "(none)" else lagged[name].reindex(index)
    f = {}
    for train, origin in walk_forward(index, H, FIRST_ORIGIN):
        if np.isnan(x_all[origin]):
            continue
        y = growth[edition_at_end_of(origin)].shift(-1)[train]  # the history known at the origin
        # OECD editions can trail INSEE by a month or two (2007Q1 only appears in the July
        # 2007 edition), so the newest target may be missing: train on what the edition has
        assert not y[y.isna()].index.min() < y.last_valid_index(), f"{origin}: hole inside the history"
        y = y.dropna()
        x = x_all[y.index]
        keep = x.notna()  # a lagged series can start a few quarters after 1993
        if name == "(none)":
            f[origin] = sm.QuantReg(y, np.ones(len(y))).fit(q=QUANTILE).params.iloc[0]
        else:
            fit = sm.QuantReg(y[keep], sm.add_constant(x[keep])).fit(q=QUANTILE, max_iter=5000)
            f[origin] = fit.params.iloc[0] + fit.params.iloc[1] * x_all[origin]  # const, slope
    forecasts[name] = pd.Series(f)

rows = []
for truth_name, truth in [("first_release", first_release), ("latest", latest)]:
    for period in ["all", "pre_covid"]:
        losses = {}
        for name, f in forecasts.items():
            keep = f.index + H < COVID if period == "pre_covid" else f.index == f.index
            actual, f_ = truth[f.index][keep], f[keep]
            losses[name] = (actual - f_) * (QUANTILE - (actual < f_))
            hits = int((actual < f_).sum())
            rows.append({"scored_on": truth_name, "period": period, "predictor": name, "forecasts": int(keep.sum()),
                         "pinball": losses[name].mean(), "hits": hits, "kupiec_p": kupiec(hits, int(keep.sum()))})
        for row in rows[-len(forecasts):]:
            # one-sided Diebold-Mariano against no predictor; q/q targets don't overlap
            d = losses["(none)"] - losses[row["predictor"]]
            row["dm_p"] = None if row["predictor"] == "(none)" else norm.sf(
                sm.OLS(d.values, np.ones(len(d))).fit(cov_type="HAC", cov_kwds={"maxlags": 0}).tvalues[0])
            row["gain_vs_none_%"] = 100 * (1 - row["pinball"] / losses["(none)"].mean())

out = pd.DataFrame(rows)
revised = pd.read_csv("report/oos_univariate_h1.csv").query("target == 'qoq'").set_index(["period", "predictor"])
out["gain_if_trained_on_revised_%"] = [revised["gain_vs_none_%"].get((p, n)) if s == "latest" else None
                                       for s, p, n in zip(out["scored_on"], out["period"], out["predictor"])]
out = out.sort_values(["scored_on", "period", "pinball"])
for (s, period), g in out.groupby(["scored_on", "period"], sort=False):
    print(f"\nscored on {s}, {period}: {g['forecasts'].iloc[0]} forecasts from {FIRST_ORIGIN}, trained on real-time GDP")
    print(g.drop(columns=["scored_on", "period", "forecasts"]).head(8).round(3).to_string(index=False))
out.to_csv("report/oos_realtime_h1.csv", index=False)

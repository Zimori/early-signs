# Exploratory, before the LASSO step: do the univariate rankings survive out of sample?
# For each predictor, a 5% quantile regression is refitted at every forecast origin on an
# expanding window (src/walk_forward.py: purged, GDP published a quarter late) and
# forecasts the quarter ahead. Predictors are shifted by their publication lag
# (data/reference/publication_lags.csv), so each forecast only uses values that were
# out at the time. Still revised data, not real-time vintages (step 3 of the README).
# Score: pinball loss against the same walk-forward with no predictor (the unconditional
# 5% quantile) with a one-sided Diebold-Mariano p-value, and the hit rate, which should
# be about 5%, with Kupiec's test.
# Run from the repo root: python src/oos_univariate.py

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2, norm

from univariate_qr import QUANTILE, pinball, predictors, targets
from walk_forward import walk_forward

FIRST = pd.Period("1993Q1", freq="Q")  # the note's start
FIRST_ORIGIN = "2003Q1"  # 10 years of training before the first forecast
COVID = pd.Period("2020Q1", freq="Q")
RECESSION = pd.period_range("2008Q2", "2009Q2", freq="Q")  # CDCEF: the quarter after the peak to the trough

lags = pd.read_csv("data/reference/publication_lags.csv", index_col="column")["lag_quarters"]


def source(name):
    # "credit_gap" -> credit_gap, "brent (annual)" -> brent, "gdp_growth_annual" -> gdp
    column = name.split(" ")[0]
    return "gdp" if column.startswith("gdp_growth") else column


# transforms (diff, pct_change, levels) commute with a shift, so lagging the transformed
# predictor is the same as transforming the lagged series
lagged = {name: series.shift(lags[source(name)]) for name, series in predictors.items()}


def kupiec(hits, n, p=QUANTILE):
    # likelihood-ratio test that the hit rate equals p
    x = hits
    if x in (0, n):
        loglik = n * np.log(1 - p) if x == 0 else n * np.log(p)
        return chi2.sf(-2 * loglik, 1)
    rate = x / n
    lr = -2 * ((n - x) * np.log(1 - p) + x * np.log(p) - (n - x) * np.log(1 - rate) - x * np.log(rate))
    return chi2.sf(lr, 1)


# guarded so src/oos_realtime.py can import the lagged predictors and kupiec()
if __name__ == "__main__":
    rows = []
    for h, target_name, target in targets:
        if h != 1:
            continue  # 20-quarter targets leave too few independent out-of-sample points
        y_all = target[target.index >= FIRST].dropna()
        for name in ["(none)", *lagged]:
            x_all = pd.Series(0.0, index=y_all.index) if name == "(none)" else lagged[name].reindex(y_all.index)
            forecasts = {}
            for train, origin in walk_forward(y_all.index, h, FIRST_ORIGIN):
                if origin not in x_all.index or np.isnan(x_all[origin]):
                    continue
                y, x = y_all[train], x_all[train]
                keep = x.notna()
                if name == "(none)":
                    fit = sm.QuantReg(y, np.ones(len(y))).fit(q=QUANTILE)
                    forecasts[origin] = fit.params.iloc[0]
                else:
                    fit = sm.QuantReg(y[keep], sm.add_constant(x[keep])).fit(q=QUANTILE, max_iter=5000)
                    forecasts[origin] = fit.params.iloc[0] + fit.params.iloc[1] * x_all[origin]  # const, slope
            f = pd.Series(forecasts)
            actual = y_all[f.index]
            loss = (actual - f) * (QUANTILE - (actual < f))  # pinball loss per forecast
            if name == "(none)":
                base_loss = loss
            # gains compare average losses, so every model must forecast the same quarters
            assert loss.index.equals(base_loss.index), f"{name} misses forecast dates"
            # yoy targets of neighbouring quarters share 3 quarters, so their losses are correlated
            overlap = 3 if target_name == "yoy" else 0
            pre_covid = f.index + h < COVID
            # the last one shows how much of the pre-Covid gain is the 2008-09 recession alone
            for period, mask in [("all", f.index == f.index), ("pre_covid", pre_covid),
                                 ("pre_covid_no_2008", pre_covid & ~(f.index + h).isin(RECESSION))]:
                hits = int((actual[mask] < f[mask]).sum())
                # Diebold-Mariano: is the loss lower than with no predictor? One-sided, HAC errors
                d = (base_loss - loss)[mask].dropna()
                dm_p = None if name == "(none)" else norm.sf(
                    sm.OLS(d.values, np.ones(len(d))).fit(cov_type="HAC", cov_kwds={"maxlags": overlap}).tvalues[0])
                rows.append({"target": target_name, "predictor": name, "period": period,
                             "forecasts": int(mask.sum()), "pinball": loss[mask].mean(),
                             "hits": hits, "kupiec_p": kupiec(hits, int(mask.sum())), "dm_p": dm_p})

    out = pd.DataFrame(rows)
    base = out[out["predictor"] == "(none)"].set_index(["target", "period"])["pinball"].rename("base")
    out = out.join(base, on=["target", "period"])
    out["gain_vs_none_%"] = 100 * (1 - out["pinball"] / out.pop("base"))
    insample = {t: pd.read_csv(f"report/univariate_qr_h1_{t}.csv").set_index("predictor")["rank"] for t in ("qoq", "yoy")}
    out["insample_rank"] = [insample[t].get(p) for t, p in zip(out["target"], out["predictor"])]
    out = out.sort_values(["target", "period", "pinball"])
    for (t, period), g in out.groupby(["target", "period"], sort=False):
        print(f"\n{t}, {period}: {g['forecasts'].iloc[0]} forecasts, {FIRST_ORIGIN} on")
        print(g.drop(columns=["target", "period", "forecasts"]).round(3).to_string(index=False))
    out.to_csv("report/oos_univariate_h1.csv", index=False)

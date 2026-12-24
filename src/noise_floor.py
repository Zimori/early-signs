# Noise floor for the univariate ranking: how much in-sample pinball gain does a
# predictor that is pure noise get? At the 5% quantile with ~110 quarters, any extra
# regressor lowers the in-sample loss, so a real predictor only means something if it
# beats most noise draws. Persistent noise fits persistent (overlapping) targets better,
# so each predictor is compared with AR(1) noise of its own lag-1 autocorrelation.
# "noise_share" = share of noise draws that do at least as well: a simulated p-value
# that, unlike QuantReg's, doesn't assume independent errors.
# Same sample, targets and fit settings as src/univariate_qr.py.
# Run from the repo root: python src/noise_floor.py

import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tools.sm_exceptions import IterationLimitWarning

from univariate_qr import FIRST, LAST, QUANTILE, pinball, predictors, targets

DRAWS = 500
rng = np.random.default_rng(468)  # fixed, so the CSV is reproducible


def ar1(n, rho):
    x = np.empty(n)
    x[0] = rng.standard_normal() / np.sqrt(1 - rho**2)  # start in the stationary distribution
    for t in range(1, n):
        x[t] = rho * x[t - 1] + rng.standard_normal()
    return x


rows = []
not_converged = 0
for h, target_name, target in targets:
    # same sample as univariate_qr.py
    table = pd.DataFrame(predictors)
    table["target"] = target
    table = table.loc[FIRST:LAST]
    table = table[table.index <= pd.Period(LAST, freq="Q") - h]
    y = table["target"]
    baseline_loss = pinball(y, sm.QuantReg(y, pd.Series(1.0, index=y.index)).fit(q=QUANTILE).fittedvalues)

    real = pd.read_csv(f"report/univariate_qr_h{h}_{target_name}.csv")
    # self-check: same sample and baseline as the committed ranking, else the floor is meaningless
    top = real.iloc[0]
    fit = sm.QuantReg(y, sm.add_constant(table[top["predictor"]])).fit(q=QUANTILE, max_iter=5000)
    assert np.isclose(pinball(y, fit.fittedvalues), top["pinball"], rtol=1e-6), "sample differs from univariate_qr.py"

    for _, r in real.iterrows():
        rho = float(np.clip(table[r["predictor"]].autocorr(1), 0, 0.99))  # negative -> plain i.i.d.
        gains = []
        for _ in range(DRAWS):
            x = sm.add_constant(pd.Series(ar1(len(y), rho), index=y.index, name="noise"))
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", IterationLimitWarning)
                loss = pinball(y, sm.QuantReg(y, x).fit(q=QUANTILE, max_iter=5000).fittedvalues)
            not_converged += any(issubclass(w.category, IterationLimitWarning) for w in caught)
            gains.append(100 * (1 - loss / baseline_loss))
        gains = np.array(gains)
        rows.append({
            "h": h, "target": target_name, "rank": r["rank"], "predictor": r["predictor"],
            "gain_vs_baseline_%": r["gain_vs_baseline_%"], "autocorr": rho,
            "noise_gain_p50_%": np.percentile(gains, 50), "noise_gain_p95_%": np.percentile(gains, 95),
            "noise_share": (gains >= r["gain_vs_baseline_%"]).mean(),
            "mechanical": r["mechanical"],
        })

out = pd.DataFrame(rows)
for (h, name), g in out.groupby(["h", "target"], sort=False):
    print(f"\nh={h} {name} ({DRAWS} noise draws per predictor)")
    print(g.drop(columns=["h", "target"]).round(3).to_string(index=False))
print(f"\n{not_converged} of {len(out) * DRAWS} noise fits hit the iteration limit")
out.to_csv("report/noise_floor.csv", index=False)

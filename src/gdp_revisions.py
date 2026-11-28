# How much does French GDP growth get revised, and does it matter in the bad tail?
# First release = the q/q growth in the first OECD edition (ORDR, monthly since Feb 1999)
# that contains the quarter; latest = the newest edition. Levels change base and units
# between editions, so growth is computed inside each edition before comparing.
# Run from the repo root: python src/gdp_revisions.py

import glob

import numpy as np
import pandas as pd
import statsmodels.api as sm

raw = pd.read_csv(sorted(glob.glob("data/raw/vintages_oecd_*.csv"))[-1], usecols=["EDITION", "TIME_PERIOD", "OBS_VALUE"])
raw["quarter"] = pd.PeriodIndex(raw["TIME_PERIOD"].str.replace("-", ""), freq="Q")
levels = raw.pivot_table(index="quarter", columns="EDITION", values="OBS_VALUE")  # editions as yyyymm
growth = 100 * (levels / levels.shift(1) - 1)

# guarded so src/oos_realtime.py can import the growth of every edition
if __name__ == "__main__":
    d = pd.DataFrame({
        "first_edition": growth.apply(lambda row: row.first_valid_index(), axis=1),
        "first": growth.apply(lambda row: row.dropna().iloc[0] if row.notna().any() else np.nan, axis=1),
        "latest": growth[growth.columns.max()],
    }).dropna()
    d = d[d.index >= pd.Period("1999Q1", freq="Q")]
    d["revision"] = d["latest"] - d["first"]

    # self-check: the newest edition is the same series as the revised INSEE data the models use
    revised = pd.read_csv("data/processed/quarterly_revised.csv", index_col="quarter")
    revised.index = pd.PeriodIndex(revised.index, freq="Q")
    insee = 100 * revised["gdp"].pct_change(fill_method=None)
    assert (d["latest"] - insee.reindex(d.index)).abs().max() < 0.01, "OECD latest edition differs from INSEE"

    pre_covid = d[d.index < pd.Period("2020Q1", freq="Q")]  # recent quarters aren't fully revised yet anyway
    print(f"1999Q1-2019Q4, {len(pre_covid)} quarters: mean revision {pre_covid['revision'].mean():+.2f} pp, "
          f"mean absolute {pre_covid['revision'].abs().mean():.2f} pp, sign changed {int((np.sign(pre_covid['first']) != np.sign(pre_covid['latest'])).sum())} times")

    # Select bad quarters on the first release, what a forecaster saw at the time. Selecting on
    # today's values would make them look revised down by construction.
    weak = pre_covid["first"] <= pre_covid["first"].quantile(0.10)
    print(f"weakest 10% of first releases: revised by {pre_covid.loc[weak, 'revision'].mean():+.2f} pp on average "
          f"(down {int((pre_covid.loc[weak, 'revision'] < 0).sum())} of {int(weak.sum())}); the other quarters by {pre_covid.loc[~weak, 'revision'].mean():+.2f}")
    # revision = a + b * first release; b > 0 means first releases understate moves in both directions.
    # HAC errors because revisions of neighbouring quarters come in the same annual benchmark.
    fit = sm.OLS(pre_covid["revision"], sm.add_constant(pre_covid["first"])).fit(cov_type="HAC", cov_kwds={"maxlags": 4})
    print(f"revision = {fit.params['const']:+.3f} {fit.params['first']:+.3f} x first release (slope p = {fit.pvalues['first']:.3f})")
    print(f"5% quantile of q/q growth: first releases {pre_covid['first'].quantile(0.05):+.2f}, today {pre_covid['latest'].quantile(0.05):+.2f}")
    print(pre_covid[weak].round(2).to_string())
    d.round(4).to_csv("report/gdp_revisions.csv", index_label="quarter")

# Roadmap

Only the first steps are planned in detail. Each one starts when the step before it gives a usable result, and what it finds can change the steps after it.

## 1. Check the data (before writing any model code)

- [x] Map each predictor in Banque de France Eco Notepad 468 to a public series: debt-to-GDP for households and firms, credit gap, VIX, CISS, financial conditions index, policy uncertainty, geopolitical risk, house and commodity prices, equity returns.
- [x] Record each series' source and start date ([data-map.md](data-map.md)).
- [x] Measure each series' publication delay (can finish during step 2). Done in whole quarters from the 15 Nov snapshot: [publication_lags.csv](../data/reference/publication_lags.csv).
- [x] Check which revised series (GDP, debt, credit) have real-time vintages in the OECD revisions database and the Dallas Fed dataset.
- [x] Encode the CDCEF recession dates with their source. Covid trough still to check.
- [x] Decide what to do with predictors that have no public source: replace, approximate, or drop and say so ([data-map.md](data-map.md), gaps and decisions).

Exit: a table of series with source, start date, vintage status and publication lag. If too many key predictors are missing, the plan gets revised here, before any code.

## 2. Data pipeline

- [x] Download scripts with a manifest (URL, date, checksum) for every raw file (`data/raw/manifest_<date>.csv`).
- [x] Build the quarterly dataset on revised data first (`src/build_dataset.py`, levels only for now).
- [x] Data checks: no gaps, no future dates, publication lags applied (asserts in `src/build_dataset.py`).
- [x] Replace the version-1 `requirements.txt` with the real dependencies and a lock file (`requirements-lock.txt`).

Exit: one command rebuilds the dataset from raw downloads.

## 3. Replicate the note in-sample

- [x] Univariate quantile regressions at 5%, at 1 quarter, ranked by fit as in the note's Chart 1 (`src/univariate_qr.py`). Run on two targets, since the note doesn't define its own (see the [README](../README.md#target)).
- [x] The same at 20 quarters (in-sample only, see [scope](scope.md)). One target, average annual growth over five years (see the [README](../README.md#target)).
- [x] Noise floor (`src/noise_floor.py`, `report/noise_floor.csv`). In-sample, any extra regressor lowers the pinball loss, and persistent ones lower it more on overlapping targets. So each predictor is compared with 500 draws of AR(1) noise that has its own lag-1 autocorrelation, and `noise_share` is the share of draws that do at least as well (a simulated p-value that doesn't assume independent errors, unlike QuantReg's). Year on year at 1 quarter: household and private debt clear it easily (0.004), corporate debt too (0.03), the VIX is borderline (0.05), and the credit gap doesn't (0.09): with an autocorrelation of 0.95, noise like it gains 7.7% at the median. Quarter on quarter: US and French shares and the VIX clear 5%, debt doesn't. At 20 quarters nothing does (10-year rate 0.11, credit gap 0.33). These are 20 tests per target, so about one false positive is expected at 5%.
- [ ] LASSO-penalised quantile regression with current values and four lags, at both horizons, as in Chart 2.
- [ ] Write down where the results match the note and where they differ.

Exit: a replication table next to the note's chart.

## After that

The goal stays the one in the [README](../README.md): out-of-sample forecasts, real-time vintages, coverage backtests, and a boosted-tree challenger. How to get there will be planned once the replication works and the data's limits are known.

A first exploratory look, run before the LASSO step (`src/oos_univariate.py`, `report/oos_univariate_h1.csv`): each univariate model refitted every quarter on an expanding window from 1993 (purged splits in `src/walk_forward.py`), predictors shifted by their publication lag, revised data, forecasts from 2003Q1. On the quarter-on-quarter target before Covid (67 forecasts), market prices do better than debt out of sample, but almost only because of the 2008-09 recession (table below). US shares cut the pinball loss by 24% against no predictor (one-sided Diebold-Mariano p = 0.05), French and euro-area shares by 20% and 16% (p = 0.07 and 0.09), the VIX by 26% but noisily (p = 0.14) and with 10 breaches where about 3 are expected (Kupiec p = 0.002). Household, private and corporate debt and the credit gap gain −5% to +7%, none close to significant. With Covid included, every gain shrinks. The year-on-year target already contains three published quarters at the forecast date, so its out-of-sample scores are partly a nowcast and aren't comparable. Caveats: 67 forecasts, 20 predictors tested, revised data. The real-time vintages are the real test.

The same gains without the five quarters of the 2008-09 recession (forecasts for 2008Q2 to 2009Q2, CDCEF dates), rows `pre_covid_no_2008` in the CSV:

| Predictor | Gain before Covid (67 forecasts) | Without the 2008-09 recession (62) |
|---|---|---|
| VIX | 26% | −18% |
| US shares | 24% | 6% |
| French shares | 20% | 1% |
| Euro-area shares | 16% | −2% |

None of the gains in the last column is significant (US shares, the best one: p = 0.35). So equities and the VIX helped in one recession, and outside it there is little or no gain. With only one recession in the test period before Covid, I can't say if it would work in the next one.

How much the real-time step should matter (`src/gdp_revisions.py`, `report/gdp_revisions.csv`, OECD revisions database, first release vs the November 2026 edition, which matches the INSEE series exactly). Over 1999–2019, French q/q GDP growth was revised by +0.07 pp on average (0.23 pp in absolute value), and its sign changed 10 times in 84 quarters. Revisions aren't noise around the first release: they are proportional to it (revision ≈ 0.24 × first release, HAC p = 0.001), so first releases understate moves in both directions. The weakest 10% of first releases were revised down by 0.18 pp on average (7 of 9), and the 5% quantile of growth is −0.25% in first releases but −0.44% today. In real time, the bad tail looked about half as deep as it does now. A model trained on real-time targets will see a milder tail than the one it is scored against with revised data, so step 3 should score against both.

The out-of-sample check again with GDP as it was published (`src/oos_realtime.py`, `report/oos_realtime_h1.csv`). At each origin, the training targets come from the OECD edition out by the end of that quarter. Those editions sometimes trail INSEE by a month or two, so the newest target can be missing, which makes this conservative. Each forecast is scored against both the first release and today's figure. Predictors are unchanged, so debt is still revised: this is only the GDP half of step 3. Before Covid (67 forecasts), scored on today's figures, equities keep most of their gain but lose significance: euro-area shares 18% (p = 0.08), French 16% (p = 0.07), US 15% (p = 0.11). **The VIX's gain falls from 26% to 2%**, so most of it came from training on revised GDP. Debt still adds nothing. The no-predictor quantile trained in real time is breached 7 times in 67 against today's figures, but 4 times against first releases: a model calibrated on what was published under-covers the revised tail, as the revision analysis above predicts.

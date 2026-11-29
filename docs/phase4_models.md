# Phase 4 model methodology

Run `python -m src.run_phase4` from the project directory. Use `--destination` to reproduce the publication in an independent folder. The models use the validated Phase 1A Parquet files and the reconciled Phase 1B and 1C evidence. Six new model and index claims extend the ledger in `outputs/phase4/`. The published historical dashboard retains its five Phase 1 executive claims. EvidenceStore verifies both the extension's files and its link to the Phase 1 manifest and ledger.

## Capacity Strain Index

CSI combines annual region-level performance with the same region's Q4 survey. The fixed reference uses complete calendar years 2018 and 2019. Each indicator's z-score uses its pooled region-year mean and population standard deviation. Reverse the z-score for ED four-hour performance, clip to [−3, 3], and scale with `50 + (50/3) × z`. A higher value indicates greater operational pressure. A zero reference standard deviation or an absent component yields no composite score. Country scores and contributions use population weights across eligible regions.

| Weight set | ICU | Elective waits | ED deficit | Vacancy | Burnout |
| --- | ---: | ---: | ---: | ---: | ---: |
| Primary | 25% | 25% | 20% | 15% | 15% |
| Equal | 20% | 20% | 20% | 20% | 20% |
| Access focused | 20% | 35% | 25% | 10% | 10% |
| Workforce focused | 20% | 20% | 10% | 25% | 25% |

Classes use cut points of 35, 55, and 70. These define lower, moderate, elevated, and high pressure on this project's reference scale. Spearman rho and rank displacement compare like observations within each year and grain. In 2024, the three comparisons ranged from 0.956 to 0.973 at country level and 0.940 to 0.975 at region level. An individual region shifted as many as 68 places under the workforce-focused weights.

## Healthcare Recovery Index

HRI first measures each country's adverse gap from its original baseline in the indicator's source units. The performance baseline is the official 2018 Q1–2020 Q1 phase average. The workforce baseline is the average of the 2018 and 2019 Q4 surveys. The adverse gap reverses ED so higher gaps always mean greater disruption.

For each indicator, the worst observed disruption is the maximum adverse gap among 2020–2024 annual observations. Require a gap of at least 1 percentage point for ICU and ED, 0.5 weeks for elective waits, 0.5 percentage points for vacancy, or 2 index points for burnout to score recovery. Recovery is `100 × (1 − current gap / worst gap)`. Zero is the worst observed disruption, 100 is baseline return, and values above 100 indicate improvement beyond baseline. The composite averages the available recovery percentages equally when at least three qualify. A baseline-return flag remains available for all observed indicators. This is a retrospective trajectory.

The archetypes apply in order. Mark incomplete observations, broad baseline return across all five measures, limited meaningful disruption if fewer than three indicators qualify, and less than half reversed if HRI is below 50%. Then identify a lead of at least 20 percentage points for acute care over elective access or for workforce over acute care. Use the mean of eligible measures within each domain. Remaining countries have mixed recovery. These are descriptive rules. In 2024, broad baseline return requires official full elective recovery. The reported elective classifications are read directly from the previously verified 2024 comparison with each country's 2019 wait. HRI values alone do not change those classes.

## Resource Efficiency Index

REI is observed minus expected service performance within an income group. Observed performance averages four signed z-scores equally using the peer group's 2018–2019 reference. Higher ED performance increases the composite. Longer waits, stays and higher readmissions decrease it.

Fit a separate ridge regression per income group using region-year observations through 2022. Inputs are log2 nominal spending per capita, doctors, nurses, beds, respiratory illness, diabetes, cardiovascular prevalence and recorded cancer incidence. Standardize predictors in training only and freeze the model for 2023 and 2024. Ranks use the corresponding peer group and year. Country residuals use regional population weights. Model diagnostics compare residual MAE, RMSE, bias, R² and correlation with predicted values. The comparator fixes the historical training peer mean.

In 2024, the fitted model had lower MAE than that comparator in three income groups. In the low-income group, model MAE was 0.974 versus 0.500 for the peer mean, with R² of −3.40 across 16 regional observations. The interface shows fit diagnostics and descriptive peer benchmarks when out-of-time R² is nonpositive or MAE is at least as high as the training peer mean. The source lacks patient volumes, case mix and comparable purchasing-power costs. Lower spending or shorter stays by themselves do not establish efficiency.

## Next-quarter forecasting

Evaluate elective waits, four-hour ED performance and ICU occupancy. Reuse the Phase 1A feature panel. Each prediction uses the last completed quarter's performance, the preceding four quarters of elective waits, and the previous calendar year's workforce survey. Training is bounded by 2018–2022. Four prior quarters and a prior survey are required, so eligible targets begin in 2019 Q1. Fit and scale on the training partition only. Use 2023 for model choice and calibration and 2024 for the held-out rolling one-quarter evaluation.

Compare persistence, ridge (alpha 10), random forest (120 trees, depth 9, minimum leaf size 8, 80% of features), and gradient boosting (120 stages, depth 2, minimum leaf size 12, learning rate 0.05). All random seeds are fixed. Require at least a 5% validation MAE reduction and no RMSE deterioration against persistence. Among eligible models, prefer the simpler candidate whose validation MAE is within 2% of the best eligible value. The published models are fixed after validation. No pandemic phase labels enter the predictors.

| Target | Chosen model | 2024 MAE / RMSE | Persistence MAE / RMSE | Empirical 90% interval coverage |
| --- | --- | --- | --- | --- |
| Elective waits (weeks) | Gradient boosting | 1.0908 / 1.4010 | 1.0938 / 1.4417 | 92.7% |
| ED four-hour performance (percentage points) | Last observation | 2.6828 / 3.4092 | 2.6828 / 3.4092 | 93.8% |
| ICU occupancy (percentage points) | Ridge | 3.3630 / 4.2882 | 3.5006 / 4.3795 | 88.1% |

The selected wait model improved held-out MAE by about 0.3% over persistence. The ICU model improved it by about 3.9%. Central 90% empirical prediction intervals add the 5th and 95th percentiles of 2023 regional residuals to point forecasts, then enforce measurement bounds. The estimates describe coverage in the 2024 scenario. Country series report point estimates because these regional quantiles do not calibrate the aggregated country mean.

The forward estimate targets 2025 Q1 from finalized 2024 Q4 inputs. Its observed outcome is missing by design. The model has no data for later origins. Errors are computed across individual region-quarters, including within country and income cuts.

## Evidence and scope

The published ledger records formulas, units, weighting, assumptions, limitations and supporting tables. Use Model Confidence and Robustness to inspect rank changes and region-level model diagnostics. The project blueprint was unavailable, so implementation follows the official brief, data dictionary, existing architecture, and phase instructions.

The interface and model publication satisfy the historical capacity, recovery and resource-comparison requirement BR-27. The final board report and recommendations, supply availability, procurement, waste, and environmental scenarios remain outstanding.

The unified Phase 1 command writes its own analytical checklist when directed at the project folders. Run it with `--output <separate-folder>` when verifying Phase 1 independently of the Phase 3 and 4 checklist annotations.

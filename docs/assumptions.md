# Assumptions and limitations

- The source files describe a synthetic scenario. Health system regions are fictional and metrics do not describe real countries' observed performance. The Word brief contains an unfilled scope placeholder. The explicit dates in its scenario section and the date dimension define the analysis period.
- The general baseline is the nine quarters of the pre-pandemic phase. Use the 2019 annual mean for comparisons that explicitly specify 2019. A mean of regional median waits is an aggregate of those reported medians.
- Population weights use the fixed regional reference populations. They are proxies for the population represented by each estimate. Patient, emergency visit, discharge and ICU bed counts are unavailable for more specific weighting. A quarterly annualized rate stays in annualized units after averaging.
- A workforce observation is one region's Q4 survey. Within-year associations use a region-year join. Forecasts use prior survey years, with no same-year survey information.
- Inventory records, direct procurement and waste records, and environmental measurements are absent. Scenario inputs for those areas must be explicitly hypothetical and scenario returns must remain separate from historical findings.
- ICU occupancy above 85% is a project-defined surge flag. Thresholds of 80% and 90% are alternatives for sensitivity analysis. These thresholds are analytical choices.

## Phase 1A preprocessing

- Treat the brief and dictionary counts as expectations. An unexpected count or missing panel slot is reported with its observed value. A usable partial panel can be exported with a warning. A malformed schema, duplicate key, broken relationship, invalid date label or out-of-range value blocks export. The quality report includes source hashes, missing-cell counts, and observed numeric ranges in their original units.
- The source uses the filename fact_health_performance.csv. The data dictionary calls the file health_performance.csv. The pipeline uses the delivered filename.
- Annual performance uses the mean of observed quarters within each region and year. Each row carries the number of available quarters. Missing metrics are omitted from that metric's denominator and remain null when every contribution is missing. Annualized indicators are averaged in their original units. The annual average of the quarterly excess mortality indicator remains a quarterly rate.
- The workforce join keeps one row per observed performance region-year and uses at most one Q4 survey from the same region and year. An unmatched survey or performance year is counted in the quality report. Missing survey fields remain null. Country benchmarks independently weight performance and workforce regional values by the supplied regional population. Each valid metric uses the population of regions with that metric.
- Forecast features require four consecutive prior quarters and a Q4 survey from the previous calendar year. The forecast origin is the end of the quarter before the target. The pipeline assumes the prior-year survey became available at its quarter end and excludes any row whose survey is dated later than its forecast origin. Parquet field metadata identifies the outcome and predictors separately.
- The outlier export uses 1.5 × IQR within income group and observation period for each metric. A group needs at least four valid values and a positive IQR. Flags are review leads. The pipeline keeps flagged values in all eligible datasets.
- Phase 1A checklist statuses apply to validation of the study scope and fact relationships. The checklist also retains the earlier analytical evidence and statuses. Requirements outside the current stage are marked pending in the Phase 1A column.

## Statistical methods

### Phase 1B additions

- Phase 1B reads the complete, hash-verified Phase 1A snapshot. A standalone blueprint was unavailable in the project materials. The architecture and definitions documented by the challenge and the existing project were used.
- Recovery of elective waits is evaluated against the 2019 country benchmark. Full recovery requires a 2024 mean at or below the baseline. Near recovery requires improvement from 2021 and a positive gap of at most one week. Partial recovery requires improvement from 2021 with a gap above one week. No recovery covers the remaining above-baseline cases. The ranking uses the unrounded fraction of the increase reversed. ICU occupancy recovery describes the ICU measure alone.
- Four-phase acute-care comparisons use equal-quarter, population-weighted country summaries. Percentage points subtract two rates on a 0–100 scale. Relative percentage change divides that difference by the positive pre-pandemic rate. ICU surge proportions give each valid region-quarter equal weight and use strict exceedance at each threshold.
- Workforce associations use one Phase 1A region-year observation per Q4 survey. Pooled and income-group OLS models cover elective waits, emergency department performance, readmissions, and length of stay. The controlled terms include beds, log2 spending, workforce measures and four recorded disease indicators. Local prices, service volumes, unrecorded disease, and individual case mix are unavailable.
- Quarterly ICU lags use 1, 2 and 4 previous quarters with country and target-quarter effects. Annual lags use the previous one or two calendar years' average ICU occupancy against Q4 workforce outcomes, with country and target-year effects. The lag families use separate Holm corrections. Observed peaks identify timing in the constructed series.
- Null diagnostics use region-clustered joint tests for area type and calendar quarter. The full quarter screen uses country and joint year-phase effects. Separate complete pre-pandemic and post-pandemic years test consistency. The data dictionary specifies no designed seasonality. Post-pandemic quarter effects are consistent with continuing recovery trends, and the screens do not establish a recurring seasonal pattern. The four diagnostic questions share a Holm adjustment across their tested cuts.
- Regional operational pressure compares stays and readmissions with other countries in the same income group and year. First weight each peer country's regions by population, then give peer countries equal weight. This comparison lacks patient volumes and case mix. Longer stays or higher readmissions do not establish avoidable waste.
- All Phase 1A outlier flags are retained. Flag rates use the count of valid metric values as the denominator. Pandemic phases for annual workforce flags use their Q4 observation date.

### Definitions shared with the earlier analysis

- Equal-country comparisons first weight regions by population within country. Then they average the represented countries equally. Region-level correlations, regressions and backtest errors give each eligible row equal weight. The ledger records the aggregation for individual findings. Changes between two rates use percentage points, and percentage changes use the earlier value as the denominator.
- For the elective wait comparison, similar changes are within one week of the median country change. The analysis also reports results at half a week and two weeks. Recorded respiratory illness returned to baseline at the first post-acute quarter at or below its pre-pandemic phase mean.
- Pearson and Spearman estimates use paired region-block bootstrap intervals with 499 resamples and a fixed seed. Controlled regressions use country and year fixed effects and region-clustered t intervals. Global country-clustered estimates are a sensitivity check, and the full model is repeated within each income group. Exploratory interval estimates are pointwise. The dataset omits case mix, service volumes, staffing hours, and differences in local costs.
- Lag comparisons describe when the global quarterly signals and annual workforce survey extrema were observed. They are not estimates of the timing of an individual facility's response. The outlier rule flags observations outside 1.5 interquartile ranges from the quartiles within income group and year and retains all flagged rows.
- The one-quarter-ahead backtest fits ridge preprocessing and weights on observations through 2022. It selects a model on 2023 validation and scores held-out 2024 targets. Selection requires a 5% validation MAE gain from ridge with no RMSE increase. Each forecast origin can use the preceding finalized quarter and the prior year's Q4 survey. Validation residual quantiles provide an empirical interval. The test output reports its realized coverage.

## Project-developed indices

- Capacity strain is a weighted sum of pre-pandemic standardized ICU occupancy, elective wait, and reversed ED performance. Reference means and population standard deviations use pooled region-quarters from 2018 Q1 to 2020 Q1. Complete scores are population-weighted to country and period. Weights in the primary measure are 0.40 for ICU occupancy, 0.30 for reversed ED performance, and 0.30 for waits.
- Recovery is 100 × (acute strain − post-pandemic strain) ÷ (acute strain − pre-pandemic strain). A country is scored when acute strain exceeded its own baseline by more than 0.10 composite points. Values can fall outside 0–100. The absolute post-pandemic gap is shown alongside the percentage recovered.
- Resource efficiency compares standardized service outcomes with a linear resource benchmark within each supplied income group. The primary score averages ED performance, reversed elective waits, reversed length of stay, and reversed readmissions with weights of 0.25, 0.30, 0.20, and 0.25. The model relates this score to spending on a log2 scale, doctors, and nurses in 2018–2019. It subtracts predicted from observed scores for 2024 and weights region scores by population within each country. Efficiency comparisons stay within the income group.
- The indices use consistent reference periods for all weight alternatives. Missing components and zero reference variation yield missing composite scores. The rank stability table reports Spearman correlations for balanced and alternative emphasis weights. The complete weights appear in `src/indices.py`. The scores are analytical constructs for this scenario.

## Resource and sustainability boundary

- Bed-days per 100 stays scale the aggregate length of stay to a common reference volume. This is a resource-pressure proxy without actual patient volumes. A freed bed-day that is filled by another patient expands capacity. An observed reduction in resource use would require facility measurements. Readmissions remain a separate quality signal, and neither a long stay nor a readmission can be assumed avoidable.
- The supply example uses a hypothetical ten-day window and first-expiry-first-out consumption. It requires viable time to use the transferred stock, a donor reserve, full donor demand coverage in the transfer option and a mass-balanced stock record. The scenario file documents all quantities, pricing, delivery dates, and the hypothetical gross packed mass factor. It does not estimate downstream emissions, electricity or water use.
- The earlier demonstration contains scenario-based visualizations. Canonical brief items BR-21, BR-22 and BR-23 remain pending at Phase 1C because the supplied source data lack observed inventory, procurement, waste and environmental measurements, and scenario implementation is outside the current phase. A real pilot would need independently recorded stock, expiry, ordering, consumption and environmental data.

## Phase 1A reproduction

Run `python -m src.run_phase1a` to regenerate the processed datasets, data quality reports, and Phase 1A checklist statuses. Run `python -m pytest -q tests/test_data.py tests/test_phase1a.py` for the foundational checks and independent recomputations. `outputs/data_quality_report.json` records the source and Parquet hashes, validation results, units, and processed dataset dimensions.

## Phase 1B reproduction

Run `python -m src.run_phase1b` against the validated Phase 1A outputs, then `python -m pytest -q` for the full test suite. `outputs/phase1b/catalog.json` records the period, units, aggregation, filters, and limitations for the tables and figures. The Phase 1B checklist columns preserve provisional finding IDs and evidence locations.

## Phase 1C reconciliation

- The canonical ledger uses `outputs/phase1b/provisional_findings.json` as its sole claim source. Independently rebuilt values and refitted coefficients validate the published claims. Earlier demonstration evidence is stored in `outputs/archive/legacy_demo/`.
- The executive pack uses five verified claims and publishes the underlying value separately from display formatting. Country-level lookup returns findings explicitly attributed to that country. Country profiles supply the fuller series without recomputing aggregate values.
- A standalone blueprint was unavailable. The official brief, dictionary, verified Phase 1A and 1B artifacts, and documented project architecture provided the basis for implementation.
- Run `python -m src.run_phase1` for all three phases and `python -m pytest -q` for independent regression checks. See [methodology](methodology.md) and the [brief audit](../outputs/brief_compliance_report.md) for scope boundaries.

## Phase 3 workspace assumptions

- A filtered historical view uses the selected observation scope. Published model estimates, cross-country headline findings and named peer benchmarks retain their original scope. Their supporting evidence records the period and weighting.
- The map uses quarter averages for performance and Q4 survey averages for workforce. In a year and phase combination without a Q4 survey, staffing has no observation to display.
- ICU exceedance intensity is the amount above the selected threshold in percentage points, calculated only for verified observations that exceed it. See the [workspace guide](phase3_workspaces.md) for chart inputs and filters.

## Phase 4 models

- The earlier index and forecast definitions above describe the archived demonstration. The current application uses the validated [Phase 4 methodology](phase4_models.md).
- The CSI class cut points and HRI practical disruption thresholds and archetype rules are project choices. Recovery trajectories use the worst observed disruption retrospectively.
- The REI point scores are exploratory. For peer groups with nonpositive out-of-time R² or model MAE at least as high as the training peer mean, including low-income 2024, the app shows fit diagnostics and descriptive benchmarks in place of model rankings.
- Forecast interval coverage is empirical at region level. The source ends in 2024 Q4, so the only forward estimate uses that origin to predict 2025 Q1.

## Phase 5 capacity scenarios

- General bed occupancy and annual admissions are unobserved. The default projection assumes 80% general occupancy and uses a 365-day year.
- The peer-median stay is a comparison point. Readmissions, case mix, demand, staffing and the availability of follow-up services need review before adopting operational changes. Reinvesting released bed-days assumes demand and the supporting resources to treat more patients.
- The published analytical ledger retains measured and modeled findings. The Evidence Inspector records scenario inputs and projections in an independent ledger. See the [capacity methodology](phase5_capacity_recovery.md) for selection, formulas and exports.

## Phase 6 sustainability and procurement

- The capacity default closes 25% of the positive peer gap. Full benchmark attainment is an exploratory upper bound.
- The Capacity Recovery Engine accepts closure percentages from 0% to 100%. Its default assumption and published record stay at 25%. A country's concentration is highlighted when it accounts for over half of the projected release. Percentage contributions are undefined when the projected total is zero.
- Environmental projections apply marginal factors to unallocated bed-days. All default intensities and the grid factor are illustrative. Full reinvestment uses the released capacity for patients.
- Supply scenarios use explicit day-level assumptions for a generic consumable. The challenge contains no inventory or environmental measurements. See the [Phase 6 methodology](phase6_sustainability.md).

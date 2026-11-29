# APEX HealthIQ methodology

All performance, workforce, and spending figures are simulated. Region names describe fictional health systems. Country names and selected reference attributes provide the scenario's context.

## Source structure and analytical periods

Quarterly performance is recorded once per region-quarter. Staffing is observed once per region-year in Q4. The Phase 1A loader validates primary keys, calendar boundaries, country links, and source units. Annual workforce analysis joins surveys once to annual performance by region and calendar year.

| Pandemic phase | Inclusive quarters |
| --- | --- |
| Pre-Pandemic | 2018 Q1–2020 Q1 |
| Acute Pandemic | 2020 Q2–2021 Q3 |
| Recovery | 2021 Q4–2022 Q4 |
| Post-Pandemic | 2023 Q1–2024 Q4 |

Use the entire pre-pandemic phase for general recovery comparisons. Use the 2019 annual average for elective comparisons required by the brief.

## Aggregation and recovery

- Country summaries use regional population weights when event-specific denominators are unavailable. Country comparisons across groups give each country equal weight. The weighted mean of regional median waits is a summary of regional medians.
- Each claim carries a weighting label. An equal-country average gives each country one vote after population-weighting its own regions. Equal-region analyses give eligible region observations equal weight at the stated grain. A global population-weighted average would pool all regions and weight them by population. The executive findings use their published weighting labels.
- Region-year performance averages available quarters equally and retains annualized units for annualized source rates. Region-quarter surge proportions use the count of valid records as their denominator. An occupancy value must be strictly above the analytical threshold to qualify.
- Rate differences subtract percentages to obtain percentage points. Relative change divides the difference by the positive baseline. Final KPI formatting rounds for display after reconciliation.
- Full recovery on elective waiting times requires a 2024 annual average at or below the country's 2019 annual average. Near recovery requires improvement from 2021 and a remaining positive gap of at most one week. Partial recovery uses the same improvement criterion with a larger gap. No recovery covers the remaining above-baseline cases. ICU occupancy recovery describes that indicator separately from elective access and overall system recovery.
- Resource-pressure benchmarks exclude the region's own country and use other countries in the same income group and year. Stays, readmissions, beds and occupancy describe operational pressure. They lack a measured mapping to waste, capacity released or supply shortages.

## Association and uncertainty

Report Pearson and Spearman correlations on complete paired region-year observations. Region-block bootstrap intervals keep a region's surveys together and use the configured random seed. Controlled OLS uses equal observations, country and time effects, and region-clustered standard errors. Country-clustered checks and fits within income groups show sensitivity. Spending coefficients use a log2 transformation and describe a doubling of nominal annualized USD.

Quarterly lags use preceding calendar quarters, while workforce lag analyses use preceding calendar-year ICU means and annual Q4 staffing outcomes. Lag diagnostics use Holm adjustment within measurement frequency. The null-diagnostic family uses Holm adjustment across its tests. Full-period seasonality screens use joint year-phase groups to avoid redundant indicators and examine separate stable pre- and post-pandemic quarters. Inconclusive associations can be compatible with a range of effects.

The data dictionary specifies no designed seasonality. Observed post-pandemic calendar-quarter effects are consistent with continued recovery trends. The effects do not establish a recurring seasonal pattern. The ICU peak, ED trough, and peaks in the Q4 burnout and vacancy surveys are observed timing landmarks. Neither their ordering nor the lagged associations identifies a causal effect.

Recorded respiratory illness and cancer incidence reflect reporting, access, and detection. Crude cardiovascular and cancer rates also reflect population age. The diabetes indicator is age-adjusted in the source. Patient volumes, individual case mix, and purchasing-power-adjusted care costs were unavailable.

## Evidence classes and reconciliation

| Class | Meaning |
| --- | --- |
| Measured | Calculated directly from synthetic source observations |
| Model estimate | Estimated from a statistical model fitted to those observations |
| Scenario projection | Computed from explicit hypothetical assumptions and identified separately |

Phase 1C checks every claim in the authoritative [Phase 1B publication](../outputs/phase1b/provisional_findings.json). Independent code rebuilds the measured panels and bootstrap intervals, then refits the regressions and checks clustered intervals, null diagnostics and lag statistics. The [reconciliation report](../outputs/reconciliation_report.md) identifies the coverage and tolerances. Phase 1B publications and dashboard inputs have SHA-256 fingerprints.

## Evidence and dashboard access

Import `EvidenceStore` from `src.evidence_store`. `get_claim()` retrieves a full record and `supporting_calculation()` returns its value, method, units, sources, applicability, and evidence classification. `findings()` filters by category, directly attributed country, measurement-window overlap, and evidence class. A selected period identifies coverage of a claim's published window. For specific quarter or year values, use `table()` and its time filters.

`executive()`, `country_profile()`, `global_comparisons()`, and `table()` use the same published files. Country profiles reuse the underlying quarterly, annual, phase, recovery, spending and resource-pressure tables. The data access contract applies no additional statistical transformations.

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

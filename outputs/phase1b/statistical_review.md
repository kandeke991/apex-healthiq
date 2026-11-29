# APEX HealthIQ Phase 1B statistical review

The scenario covers 212 fictional health system regions in 32 countries. Country names and reference attributes are drawn from public sources. All performance, workforce and spending figures are simulated. The files contain no direct inventory, procurement, waste, energy, water or emissions measurements.

## Ten verified discoveries

1. **F-02 · Measured** Average ICU occupancy rose from 71.0% before the pandemic to 81.2% during the acute phase.
2. **PB-03 · Measured** ICU occupancy fell back to 70.9% in the post-pandemic phase, -0.1 percentage points from baseline. Egypt had the largest acute increase at 20.1 points.
3. **PB-09 · Measured** Elective waits peaked in 2021 Q3 at 17.9 weeks, 2 quarters after the ICU peak. The ED trough followed the ICU peak by 6 quarters.
4. **F-05 · Measured** Elective waits averaged 9.5 weeks in 2019 and 17.8 in 2021. In 2024, 32 of 32 countries were still above their own 2019 level.
5. **PB-04 · Measured** Sweden reversed the largest share of its 2019–2021 increase (99.5%). The weakest recovery was in the UK (-27.2% reversed, still 7.6 weeks above baseline).
6. **F-08 · Measured** The UK's 2024 elective wait was 15.4 weeks, 7.6 weeks above its 2019 annual baseline.
7. **PB-05 · Measured** During the acute phase, 63.5% of region-quarters exceeded 80% ICU occupancy, 35.5% exceeded 85%, and 8.9% exceeded 90%.
8. **F-13 · Measured** Across 1,484 region-surveys, vacancy and burnout were positively associated (Pearson 0.58, Spearman 0.60).
9. **PB-12 · Model estimate** Ten points higher ICU occupancy in the prior quarter corresponded to -0.58 points in four-hour ED performance (95% CI -0.98 to -0.18). 6 of 10 lag estimates had Holm-adjusted p < 0.05 within their frequency.
10. **PB-08 · Measured** In 2024, 83 of 212 regions had longer stays than their income-group peer benchmark, including 44 that also had higher readmissions.

![ICU and ED across quarters](figures/capacity.png)

![Timing relative to ICU peak](figures/peak_timing.png)

![Remaining wait gaps](figures/elective_gap.png)

## Recovery and timing details

Elective recovery by country is Full recovery (0), Near recovery (7), Partial recovery (24), No recovery (1). Full recovery requires a 2024 mean at or below 2019. The equal-country 2024 mean was 12.2 weeks.

ICU occupancy recovery describes that indicator only. The quarter offsets compare observed ICU and ED extrema and Q4 survey peaks. Neither the chronology nor the lagged associations identifies a causal effect.

- **F-03** Four-hour ED performance bottomed at 63.0% in 2022 Q3.
- **F-04** Recorded respiratory illness first returned to its pre-pandemic mean by 2023 Q1.
- **F-06** 7 countries were within one week of the median country increase of 8.0 weeks.
- **PB-07** The vacancy rate peaked at 11.7% in the 2022 Q4 survey. From 2018 to 2024, doctor availability changed by +0.16 and nurse availability by +0.42 per 1,000 people.
- **PB-10** After country, year and case-indicator adjustment, a doubling of spending corresponded to -1.45 percentage points in four-hour ED performance (95% CI -7.97 to +5.06). An additional bed per 1,000 corresponded to -0.13 days in length of stay.
- **PB-11** A one-point increase in recorded respiratory illness corresponded to -0.25 percentage points in four-hour ED performance (95% CI -0.84 to +0.35).

[Four-phase comparisons](tables/acute_phase_comparison.csv) · [ICU sensitivity](tables/icu_surge_sensitivity.csv) · [Recovery rankings](tables/elective_recovery_rank.csv) · [Separate quarterly and annual lag models](tables/lagged_operational_associations.csv)

## Spending, staffing and recorded disease

Full-period annualized spending ranged from 26 USD per person in Ethiopia to 11,617 in United States.

Staff burnout peaked in the Q4 2022 survey at 72.2 points on the supplied 0–100 scale.

![United Kingdom and EU comparisons](figures/uk_eu.png)

![Vacancy and burnout by region-year](figures/workforce.png)

![Recorded disease trends](figures/disease.png)

[Country spending](tables/spending_by_country.csv) · [Income-group and financing-model comparisons](tables/spending_peer_groups.csv) · [Staffing trends](tables/staffing_annual_trends.csv) · [Disease and operational associations](tables/disease_operational_associations.csv)

## Null findings and sensitivity

Area type cleared the diagnostic threshold in 0 of 5 outcomes. 0 of 4 metrics showed adjusted calendar-quarter signals in both stable periods.

The data dictionary specifies no designed seasonality. Post-pandemic calendar-quarter effects are consistent with continuing recovery trends. The observed effects do not establish a recurring seasonal pattern.

- **Beds versus readmissions** -0.059 percentage points per beds per 1,000 population (95% CI -0.480 to +0.362; Holm p=1; n=1,484; inconclusive).
- **Doctors versus burnout** +0.930 index points per doctors per 1,000 population (95% CI -0.136 to +1.997; Holm p=1; n=1,484; inconclusive).
- A doubling of spending had an inconclusive adjusted association with elective waits (95% CI -1.54 to +4.98).

[All diagnostic tests](tables/null_diagnostics.csv) · [Category contrast estimates](tables/null_category_contrasts.csv) · [Controlled relationships and income-group sensitivity](tables/controlled_estimates.csv)

## Phase 1A data review

Phase 1A flagged 3,262 metric values. The largest metric count was 766 for health spend per capita usd. Every flag matched a retained source observation.

The forecast-ready panel has 5,088 observations from 2019 Q1 through 2024 Q4. The 848 exclusions are the 2018 region-quarters without four prior quarters and a previous-year Q4 survey.

Flagging used 1.5 interquartile ranges within each income-group and observation-period comparison. The Phase 1B counts use valid metric values as their denominator. Phase labels for annual staff flags use the survey's Q4 observation date.

![Metrics with the most flags](figures/outlier_metrics.png)

[Outlier counts and denominators by metric, country, income group and phase](tables/outlier_summary.csv) · [Forecast feature eligibility by year](tables/feature_eligibility.csv)

## Methods and limits

- Equal-country averages give every country one vote after population-weighting its regions. Models and region-quarter surge counts give each eligible region observation equal weight. A global population-weighted mean pools regions and weights all of them by population. The executive findings use their published labels rather than global population weighting.
- Annual workforce samples are Q4 observations joined once to annual performance. Quarterly operational lag models and annual workforce lag models use different time scales.
- Regression intervals are pointwise. Main fits use region-clustered errors with country and time controls. A country-clustered check and income strata test sensitivity. Lag and diagnostic p values use Holm adjustment.
- Recorded disease depends on access, diagnosis, and reporting. Cardiovascular prevalence and cancer incidence are crude measures affected by age. The source diabetes indicator is age-adjusted.
- Elective waits aggregate reported regional medians. Spending is nominal annualized USD. Health financing labels are simplified. Case mix and visit counts are unavailable.
- Peer resource gaps use other countries in the same income group and year. Beds, occupancy, length of stay and readmissions characterize pressure. Procurement, inventory, waste and environmental outcomes have no direct measurements in the source.

The [provisional findings](provisional_findings.json) preserve methods, sample sizes and limitations. The [output catalog](catalog.json) documents 32 tables and the figures.

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

# APEX HealthIQ

## Executive summary

The scenario covers 212 fictional health system regions in 32 countries. Country names and reference attributes are drawn from public sources. All performance, workforce and spending figures are simulated. The files contain no direct inventory, procurement, waste, energy, water or emissions measurements.

**Board recommendation** Prioritize regional capacity reviews where emergency access and elective waits remain below or behind their own baseline. Confirm the staffing bottleneck with local operating data before committing capital, and pilot a controlled stock-transfer workflow with the procurement and clinical safety teams.

- **Measured · F-02** Average ICU occupancy rose from 71.0% before the pandemic to 81.2% during the acute phase.
- **Measured · F-03** Four-hour ED performance bottomed at 63.0% in 2022 Q3.
- **Measured · F-05** Elective waits averaged 9.5 weeks in 2019 and 17.8 in 2021. In 2024, 32 of 32 countries were still above their own 2019 level.
- **Measured · F-08** The UK's 2024 elective wait was 15.4 weeks, 7.6 weeks above its 2019 annual baseline.

## Acute care and recovery timing

![Acute care and recovery timing](figures/capacity.png)

- **Measured · F-02** Average ICU occupancy rose from 71.0% before the pandemic to 81.2% during the acute phase.
- **Measured · F-03** Four-hour ED performance bottomed at 63.0% in 2022 Q3.
- **Measured · F-04** Recorded respiratory illness first returned to its pre-pandemic mean by 2023 Q1.
- **Measured · F-31** 452 of 1,272 region-quarter observations exceeded 85% ICU occupancy during the acute phase.
- **Measured · F-32** ICU occupancy peaked in 2021 Q1. Relative to that quarter, the ED trough was +6 quarters, the observed burnout peak +7, and the observed vacancy peak +7.

[Country ICU comparisons](tables/acute_icu_by_country.csv) · [Quarterly signals](tables/quarterly_signals.csv) · [Respiratory phases](tables/respiratory_phases.csv) · [ICU surge sensitivity](tables/icu_surge.csv) · [Peak timing](tables/signal_peak_timing.csv)

## Elective waiting times

![Elective waiting times](figures/elective_recovery.png)

- **Measured · F-05** Elective waits averaged 9.5 weeks in 2019 and 17.8 in 2021. In 2024, 32 of 32 countries were still above their own 2019 level.
- **Measured · F-06** 7 countries were within one week of the median country increase of 8.0 weeks.
- **Measured · F-07** Germany's elective wait changed from 14.6 weeks in 2022 Q1 to 9.0 in 2024 Q4.

[Annual waits by country](tables/elective_wait_by_country.csv) · [Specified recovery trajectories](tables/elective_recovery_quarters.csv)

## United Kingdom and EU peers

![United Kingdom and EU peers](figures/uk_eu.png)

- **Measured · F-08** The UK's 2024 elective wait was 15.4 weeks, 7.6 weeks above its 2019 annual baseline.
- **Measured · F-09** The 2024 UK–EU elective wait gap was +3.9 weeks.
- **Measured · F-10** Over 2018–2024, average UK and EU annualized spending was 4,758 and 5,544 USD per person, respectively.
- **Measured · F-11** The 2024 UK–EU spending gap was -855 USD per person.
- **Measured · F-14** The 2024 UK–EU staff vacancy gap was +6.2 percentage points.

[Annual UK and EU comparisons](tables/uk_eu_annual.csv)

## Workforce pressure

![Workforce pressure](figures/workforce.png)

- **Measured · F-12** Staff burnout peaked in the Q4 2022 survey at 72.2 points on the supplied 0–100 scale.
- **Measured · F-13** Across 1,484 region-surveys, vacancy and burnout were positively associated (Pearson 0.58, Spearman 0.60).
- **Measured · F-15** From 2022 to 2024, burnout changed by -4.3 points in the UK and -8.7 in the other high-income countries.

[Annual burnout and vacancies](tables/workforce_annual.csv) · [Correlation intervals](tables/vacancy_burnout_correlations.csv) · [High-income burnout comparison](tables/burnout_high_income.csv) · [Region-year scatter points](tables/vacancy_burnout_points.csv)

## Long-running disease trends

![Long-running disease trends](figures/disease.png)

- **Measured · F-16** The largest absolute 2018–2024 change in recorded cardiovascular disease was +1.14 percentage points in the South-East Asia Region.
- **Measured · F-17** The largest absolute 2018–2024 change in recorded diabetes was +0.77 percentage points in the South-East Asia Region.
- **Measured · F-18** Recorded cancer incidence changed by +24.4 in high-income countries and -8.6 in low-income countries per 100,000 people from 2018 to 2024.

[WHO-region series](tables/disease_by_who_region.csv) · [Cancer series](tables/cancer_by_income.csv)

Recorded incidence is influenced by detection and recording. The supplied crude cancer and cardiovascular rates are affected by population age. Diabetes prevalence is age-adjusted.

## Spending, staffing and bed-day pressure

- **Model estimate · F-28** A one-percentage-point higher vacancy rate was associated with +0.06 weeks of elective wait after adjustment (95% CI -0.03 to +0.14).
- **Model estimate · F-37** The length-of-stay coefficient per doubling of spending changed from -0.27 days with basic adjustment to -0.26 days with workforce and illness covariates.
- **Model estimate · F-29** A doubling of spending had an inconclusive adjusted association with elective waits (95% CI -1.56 to +4.92).
- **Measured · F-36** The 2024 mean length of stay scales to 696 bed-days per 100 stays as a standardized resource-pressure proxy.
- **Measured · F-33** The exploratory review flagged 554 metric observations for inspection. All remain in the analysis.

[Controlled estimates and robustness checks](tables/controlled_estimates.csv) · [Bed-day pressure proxy](tables/bed_day_pressure_proxy.csv) · [Outlier flags](tables/outlier_flags.csv)

## Capacity, recovery and resource-efficiency indices

- **Measured · F-27** Brazil ranked highest on 2024 capacity strain and Germany recovered the largest share of its acute increase in strain.
- **Model estimate · F-35** The Resource Efficiency Index identifies higher service-performance scores relative to recorded spending and staffing within each income group.

[Index scores by weight set](tables/index_scores.csv) · [Rank stability](tables/index_rank_stability.csv)

The minimum Spearman rank correlation across weight alternatives was **0.40**. Use the stability table to identify the index and peer group driving each change. The three indices are project-developed measures.

## Forecast backtest

- **Model estimate · F-34** The validation-selected last observed quarter forecast had a held-out 2024 MAE of 1.09 weeks.

[Validation and test metrics](tables/forecast_metrics.csv) · [2024 forecasts and observed outcomes](tables/forecast_backtest.csv)

On the 848 held-out forecasts, RMSE was 1.44 weeks and the nominal 90% empirical interval covered 93.2% of outcomes. The forecast used only previously observed quarters and Q4 surveys from prior years.

## Supply, procurement and waste scenario

![Supply, procurement and waste scenario](figures/resource_scenario.png)

- **Scenario projection · F-21** The transfer scenario reduced the receiving hospital's stockout days from 2 to 0.
- **Scenario projection · F-22** Expired packs fell from 60 to 10 and purchased packs fell from 80 to 30 in the transfer scenario.
- **Scenario projection · F-23** Modeled discarded pack mass fell from 4.8 to 0.8 kg.

[Scenario results and quality guardrails](tables/resource_scenario.csv)

The discarded mass uses a hypothetical gross packaged weight of 0.08 kg per pack. Direct stock levels, waste, energy, water and emissions measurements were unavailable.

## Method notes

The phase baseline uses all nine pre-pandemic quarters. The 2019 comparisons use the 2019 annual mean. A country wait summarizes regional medians using population weights. The dataset supplies no national patient-level median, discharge counts, visit counts or ICU bed denominators.

| Finding | Measure and aggregation | Period and filter | n |
| --- | --- | --- | ---: |
| F-02 | Mean country phase occupancy, then acute mean minus pre-pandemic mean. Population-weighted regions within each country, then equal-country across countries. | 2018 Q1–2021 Q3. Pre-Pandemic and Acute Pandemic. | 32 |
| F-03 | Minimum quarterly equal-country mean and change from pre-phase mean. Population-weighted regions within each country, then equal-country across countries. | 2018 Q1–2024 Q4. All 28 quarters. | 28 |
| F-05 | Equal-quarter annual country mean, then equal-country mean and paired count. Population-weighted regions within each country, then equal-country across countries. | 2019, 2021 and 2024. All 32 countries. | 32 |
| F-08 | Annual equal-quarter mean minus the 2019 mean. Population-weighted regions within each country, then equal-country across countries. | 2018–2024. United Kingdom. | 7 |

The full ledger records units, dataset sources, filters, periods, sample sizes, confidence intervals where appropriate, and reproduction commands.

[Claim ledger CSV](legacy_evidence/claim_ledger.csv) · [Claim ledger JSON](legacy_evidence/claim_ledger.json) · [Brief checklist](brief_checklist.csv) · [Assumptions and limitations](../../../docs/assumptions.md)

## Actions for the board

1. Review acute and elective recovery separately for systems that remain under strain. Ask operational teams to verify staffed beds, service volumes and waiting lists before allocating additional capacity.
2. Review bed-day pressure alongside readmissions and case mix. A released bed-day that serves another patient adds capacity. Quantifying energy, water or waste reductions requires actual measurements.
3. Pilot transfers with real expiry dates, stock consumption, transport cost and a donor reserve. Record stockouts, clinically usable units, units discarded and their measured mass before and after the pilot. Have clinical and procurement leads approve each transfer policy.

The controlled models describe associations in this scenario. They do not establish causes or the impact of an intervention.

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

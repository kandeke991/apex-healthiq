# APEX HealthIQ verified findings summary

The scenario covers 212 fictional health system regions in 32 countries. Country names and reference attributes are drawn from public sources. All performance, workforce and spending figures are simulated. The files contain no direct inventory, procurement, waste, energy, water or emissions measurements.

## Five executive findings

### Acute ICU occupancy

**81.2%** · F-02 · Measured

Average ICU occupancy rose from 71.0% before the pandemic to 81.2% during the acute phase.

The acute phase put substantially greater pressure on intensive care across the scenario.

**Period** 2018 Q1–2021 Q3. **Weighting** Equal-country average of population-weighted regional estimates. **Aggregation** Population-weighted regions within each country, then equal-country across countries. **Limitations** Regional populations substitute for missing ICU bed denominators.

### Countries above their 2019 elective wait

**32 countries** · F-05 · Measured

Elective waits averaged 9.5 weeks in 2019 and 17.8 in 2021. In 2024, 32 of 32 countries were still above their own 2019 level.

Elective access had yet to return to the 2019 benchmark by the end of the scenario.

**Period** 2019, 2021 and 2024. **Weighting** Equal-country average of population-weighted regional estimates. **Aggregation** Population-weighted regions within each country, then equal-country across countries. **Limitations** Each country value aggregates regional median elective waits.

### ED trough after ICU peak

**6 quarters** · PB-09 · Measured

Elective waits peaked in 2021 Q3 at 17.9 weeks, 2 quarters after the ICU peak. The ED trough followed the ICU peak by 6 quarters.

Emergency access continued to deteriorate after ICU occupancy had reached its highest point.

**Period** 2018 Q1–2024 Q4. **Weighting** Equal-country average of population-weighted regional estimates. **Aggregation** Population-weighted regions within each country, then equal-country across countries. **Limitations** Q4 survey extrema mark observation times. The chronology does not identify causation.

### Vacancy and burnout association

**0.58 Pearson r** · F-13 · Measured

Across 1,484 region-surveys, vacancy and burnout were positively associated (Pearson 0.58, Spearman 0.60).

Vacancies and reported burnout tended to move together across region-year surveys.

**Period** 2018–2024. **Weighting** Equal-region observations. **Aggregation** Equal-region observations at the stated time grain. **Limitations** Pooled association includes between-region and time differences. It does not identify a causal effect.

### Regions above both peer pressure benchmarks

**44 regions** · PB-08 · Measured

In 2024, 83 of 212 regions had longer stays than their income-group peer benchmark, including 44 that also had higher readmissions.

Joint gaps in stays and readmissions identify regions for further operational review.

**Period** 2018–2024; 2024 headline. **Weighting** Equal-region counts against equal-country peer benchmarks. **Aggregation** Equal-region counts after country-weighted benchmarks. **Limitations** Case mix and discharge volumes are unavailable. Bed-days scaled to 100 stays describe pressure, not waste or released capacity. The table also carries beds per 1,000 and descriptive surge frequency.

## Null findings

Area type cleared the diagnostic threshold in 0 of 5 outcomes. 0 of 4 metrics showed adjusted calendar-quarter signals in both stable periods.
A doubling of spending had an inconclusive adjusted association with elective waits (95% CI -1.54 to +4.98).

The data dictionary specifies no designed seasonality. Post-pandemic calendar-quarter effects are consistent with continuing recovery trends. The observed effects do not establish a recurring seasonal pattern.

The adjusted bed-availability association with readmissions and doctor-availability association with burnout were inconclusive. The diagnostic table includes effect estimates, intervals, and adjusted p values.

[Findings Pack](../outputs/findings_pack.json) · [Claim ledger](../outputs/claim_ledger.csv) · [Null diagnostics](../outputs/phase1b/tables/null_diagnostics.csv) · [Methodology](methodology.md)

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

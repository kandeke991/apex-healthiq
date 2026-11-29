# APEX HealthIQ executive intelligence briefing

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

## Board recommendation

Start with a small discharge and elective-access pilot in a high-strain region. Review case mix, staffing and readmissions before setting a stay target. Track waits, ED performance and discharge quality alongside capacity before deciding whether to expand.

## Five verified discoveries

- **Acute ICU occupancy** · Average ICU occupancy rose from 71.0% before the pandemic to 81.2% during the acute phase. (F-02 · 2018 Q1–2021 Q3 · Equal-country average of population-weighted regional estimates)
- **Countries above their 2019 elective wait** · Elective waits averaged 9.5 weeks in 2019 and 17.8 in 2021. In 2024, 32 of 32 countries were still above their own 2019 level. (F-05 · 2019, 2021 and 2024 · Equal-country average of population-weighted regional estimates)
- **ED trough after ICU peak** · Elective waits peaked in 2021 Q3 at 17.9 weeks, 2 quarters after the ICU peak. The ED trough followed the ICU peak by 6 quarters. (PB-09 · 2018 Q1–2024 Q4 · Equal-country average of population-weighted regional estimates)
- **Vacancy and burnout association** · Across 1,484 region-surveys, vacancy and burnout were positively associated (Pearson 0.58, Spearman 0.60). (F-13 · 2018–2024 · Equal-region observations)
- **Regions above both peer pressure benchmarks** · In 2024, 83 of 212 regions had longer stays than their income-group peer benchmark, including 44 that also had higher readmissions. (PB-08 · 2018–2024; 2024 headline · Equal-region counts against equal-country peer benchmarks)

## What to investigate

### Protect staffed capacity and address the elective backlog

Select a region for a discharge and elective-access review. Audit scheduled capacity, transfer delays, case mix and community follow-up. Compare waits and four-hour ED performance alongside readmissions.

The timing and recovery measures describe the synthetic panel. They do not establish the effects of an intervention.

Evidence · F-02, F-05, PB-09, P4-CSI, P4-HRI

### Review workforce coverage before reinvesting capacity

Review funded vacancies, rota gaps and burnout alongside waits. Ask whether staffing and follow-up services could support additional patients under a reinvestment scenario.

The vacancy–burnout correlation and the adjusted vacancy–wait estimate are observational.

Evidence · F-13, F-28

### Validate resource and supply opportunities before scaling

Audit discharge bottlenecks and dated stock at pilot sites. Check expiry, donor reserve and delivery constraints before any stock transfer. Meter occupancy-linked resource use before reporting savings.

Peer gaps can reflect case mix. The REI model has weak fit in some groups. Supply and environmental calculations use explicit assumptions and need site evidence to estimate effects.

Evidence · PB-08, P4-REI, PB-13

## Scenario projections

- Capacity · 25% gap closure across 28 regions projects 301,727,156 annual bed-days released at fixed volume (P5-B61F3A61BA42647E). Use it to scope the pilot and test assumptions about discharge, staffing and demand.
- Environment · Fixed-volume electricity reduction is 1,206,908,623 kWh under illustrative factors (P6-6BBB7EF806B8D9BF). Validate local intensities, grid factors and fixed loads before reporting savings.
- Supply · The illustrated transfer changes receiver stockout days from 2 to 0 and network expiry from 60 to 10 units (P6-A8B2C2E96ED1A4E6). Verify lot eligibility and donor reserve.

These are synthetic planning projections. Realized environmental and procurement outcomes require site data.

## Reproduction

Run `python -m src.run_phase1`, `python -m src.run_phase4`, and `python -m src.run_phase7` against the documented source snapshot. Evidence Inspector includes the complete calculation records.

# Phase 3 analytical workspaces

Run `streamlit run app.py` from the project folder with the project Python environment active. Run `python -m pytest -q` for the full suite, or add `tests/test_phase3.py` for workspace checks only.

| Workspace | Views and controls | Evidence inputs |
| --- | --- | --- |
| Global Intelligence | Select a shaded country or search by name, compare up to three countries, and rank or export the selected measure. Filter by year, pandemic phase, WHO region, income group or healthcare model. | Phase 1A country benchmark and Phase 1B country-quarter estimates |
| Capacity and Recovery | Compare ICU, ED, elective waits and beds, and inspect ICU surge shares and how far occupancy exceeded the threshold. Review elective recovery categories, Nordic and German trajectories, UK–EU elective access, and the observed peak/trough sequence. | Published surge, phase, elective recovery, peer and peak timing tables, plus validated region-quarter occupancy |
| Workforce Intelligence | Compare annual Q4 workforce and recruitment indicators, region-year vacancy and burnout, published correlations, UK vacancy and burnout benchmarks, and adjusted service associations. | Phase 1A country benchmark and published staffing, peer, correlation and controlled estimate tables |
| Resource Efficiency | Inspect spending and service measures, published income and financing benchmark series, UK–EU spending, regional stay and readmission gaps, adjusted associations, and null diagnostics. | Phase 1A country benchmark and published spending, peer pressure, model and diagnostics tables |
| Disease Intelligence | Compare WHO-region prevalence, recorded cancer incidence by income, respiratory phases and country profiles, and inspect published operational associations. | Phase 1A country benchmark and published disease, respiratory, country-quarter and controlled estimate tables |

Published findings and comparisons retain their documented scope. The workspaces use the Findings Pack for interpretations and the Claim Ledger for calculation details. Local filters apply to the corresponding charts, counts and exports. Fixed peer comparisons and full-period models are labeled. The scope for any selected model is its published income-group cut and adjustment specification.

## Display calculations

- The world map ranks the selected measurement from high to low. Map values average eligible country quarters for performance or eligible annual observations for workforce. Workforce phase membership follows the actual Q4 survey quarter. Country profiles use the selected year or the latest applicable year.
- Country estimates use the verified population-weighted regional aggregates. Filtered peer views that summarize country data give each eligible country equal weight within the period. Published phase and peer estimates are reused where they match the selection.
- ICU surge frequency uses the published counts at the selected threshold. Intensity measures percentage points above that threshold among exceedances only, computed from the validated region-quarter observations. The thresholds are analytical choices.
- Recovery classes and gaps come directly from the published 2019, 2021 and 2024 benchmark. Timing differences are observed sequences. Workforce landmarks identify annual survey quarters.
- Regional resource gaps use comparisons excluding the region's own country. Positive gaps describe higher values than published peer benchmarks. They do not measure avoidable waste, cost-effectiveness, or causal effects.

## Map source

The local `static/world_110m.json` file contains geographic outlines. Performance values come from the verified challenge bundle. The basemap file is served by Streamlit so the map can load without an external network request. [Plotly geographic data](https://github.com/plotly/plotly.js/blob/master/dist/topojson/world_110m.json) · [Plotly basemap provenance](https://plotly.com/blog/improved-map-accuracy-plotlyjs-un-geodata/)

## Brief status

Phase 3 presents previously verified results in interactive workspaces. The checklist continues to distinguish complete analysis requirements from the final report, recommendations, custom indices, and supply, procurement and environmental deliverables that remain pending or partial.

| Verified interface | Brief requirements |
| --- | --- |
| Capacity and Recovery | BR-02, BR-03, BR-05–BR-09, BR-20, BR-27 |
| Workforce Intelligence | BR-12–BR-15, BR-28 |
| Resource Efficiency | BR-10, BR-11, BR-27–BR-29 |
| Disease Intelligence | BR-04, BR-16–BR-18 |
| Shared evidence and disclosures | BR-24, BR-26 |

The full Phase 1 command regenerates the analytical checklist. This table retains the Phase 3 interface references independently of that command.

# Phase 2 interface

Run `streamlit run app.py` from the project folder. The sidebar organizes the historical workspaces, future decision tools, and governance pages. The welcome screen gets coverage counts from claim F-01 and the year count from the verified country-year chart table.

| Workspace | Published inputs |
| --- | --- |
| Executive Dashboard | Executive findings JSON, quarterly signals, country-quarter and country-year views, pandemic-phase comparison, elective recovery ranks and claim F-05, annual Q4 staffing trends |
| Global Intelligence | Country annual overview |
| Capacity and Recovery | Quarterly signals, country-quarter and pandemic-phase views, elective recovery ranks and claim F-05 |
| Workforce Intelligence | Annual staffing trends, country annual overview, region-year survey pairs |
| Resource Efficiency | Regional operational pressure against same-income peers |
| Disease Intelligence | WHO-region prevalence and income-group cancer incidence |
| Evidence Inspector and Methodology | Verified claim ledger, supporting references, and repository methodology |

The UI caches the EvidenceStore and chart tables by bundle and file revision. EvidenceStore checks source fingerprints and published row counts when reading a table. Chart controls select and display published rows. KPI cards keep the published scope. In the Evidence Inspector, a country filter selects claims explicitly tagged to that country, and measurement windows match overlapping claim periods. Weighting definitions are available in Methodology.

## Components for later phases

| Existing code | Candidate for reuse | Verification needed before release |
| --- | --- | --- |
| [`src/indices.py`](../src/indices.py) | Pre-pandemic standardization, weighted strain and recovery, same-income resource benchmarking, and rank sensitivity across alternative weights | Independently review definitions, missingness, sensitivity, and cross-country comparability before publishing scores. |
| [`src/forecast.py`](../src/forecast.py) | Chronological train/validation/test splits, persistence baselines, train-only ridge preprocessing, held-out errors, and empirical interval coverage | Reuse the verified lagged features from Phase 1A. Revalidate forecast performance, feature availability at each origin, and interval calibration. |
| [`src/scenario.py`](../src/scenario.py) | First-expiry-first-out stock use, procurement and expiry accounting, donor safeguards, and transfer timing checks | Provide measured facility inputs or label each input as hypothetical. Verify stock balance, supply guardrails, costs, and any environmental conversion assumptions. |

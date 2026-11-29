# APEX HealthIQ — Mandatory Development and Analytical Rules

Apply these rules throughout the development of APEX HealthIQ.

## A. Brief Compliance

- Convert CHALLENGE_BRIEF.docx into docs/challenge_brief.md, preserving its original requirements.
- Create docs/brief_checklist.csv mapping every specific brief requirement to a requirement ID, finding ID, implementation location and completion status.
- Flag incomplete requirements and explain why they could not be completed.
- Do not silently omit official requirements.

## B. Analytical Definitions

Use the exact pandemic phases defined in the data dictionary:

- Pre-Pandemic: 2018 Q1–2020 Q1.
- Acute Pandemic: 2020 Q2–2021 Q3.
- Recovery: 2021 Q4–2022 Q4.
- Post-Pandemic: 2023 Q1–2024 Q4.

Additional rules:

- Use the pre-pandemic phase mean as the general recovery baseline.
- Use the 2019 annual average wherever specifically required by the official brief.
- Use population weights from health_system.population_thousands where methodologically appropriate.
- Clearly label every aggregation as equal-country, equal-region or population-weighted.
- Do not present averages of regional medians as national patient-level medians.
- For workforce-linked analysis, aggregate quarterly performance to region-year before joining workforce records.
- For forecasting, use only workforce data available at the prediction date. Use the previous survey year as the conservative default.
- Keep percentage changes and percentage-point changes separate.
- Preserve original measurement units and distinguish annualized figures from quarterly measurements.

## C. Statistical Standards

- Use region-clustered standard errors where appropriate.
- Consider country fixed effects, time effects and alternative clustering strategies where justified.
- Report effect sizes, confidence intervals and sample sizes.
- Calculate Pearson and Spearman correlations.
- Repeat key spending, beds and length-of-stay analyses within income groups.
- Investigate potential confounding variables.
- Flag outliers without automatically removing them.
- Report meaningful null results alongside positive findings.
- Never interpret correlation as proof of causation.
- Investigate whether emergency department deterioration, burnout and vacancy peaks occurred after the ICU occupancy peak.
- Respect the different measurement frequencies when conducting lag analysis.
- Add an ICU surge flag for occupancy above 85%. Count observations and calculate proportions by country and pandemic phase.
- Document 85% as a chosen analytical threshold rather than a universal clinical standard.
- Test the sensitivity of surge results using alternative thresholds such as 80% and 90%.

## D. Findings Pack and Claim Ledger

Every major finding must be computed programmatically and recorded in a structured claim ledger.

Include:

- claim_id
- requirement_id
- finding_description
- calculated_value
- unit
- evidence_tier
- formula
- dataset_source
- period
- filters
- aggregation_method
- n
- confidence_interval
- assumptions
- limitations
- script_and_function
- reproduce_command
- validation_status

Use three evidence classifications:

1. Measured — directly calculated from the provided synthetic dataset.
2. Model estimate — generated through an evaluated statistical or predictive model.
3. Scenario projection — calculated using explicitly stated hypothetical assumptions.

Use null or not applicable for confidence intervals when they are not statistically appropriate.

Export the findings and claim ledger in both CSV and JSON formats.

The application, report and presentation must consume the same verified findings.

## E. Reproducibility

- Provide a single command that runs the complete analytical pipeline, such as python -m src.run_phase1.
- Use fixed random seeds wherever randomness is involved.
- Preserve the original datasets.
- Make transformations reproducible and document them.
- Tests must independently recompute important statistics rather than merely check that output files exist.
- Never hardcode analytical findings or dashboard KPI values.
- Verify that dataset joins do not introduce unintended duplicate records.
- Run automated tests and report actual results.
- Record assumptions, unresolved issues and incomplete requirements in docs/assumptions.md.
- Never claim a test passed unless it was executed successfully.

## F. Predictive Model Integrity

- Use chronological training, validation and testing splits.
- Fit preprocessing transformations on training data only.
- Prevent future information leakage.
- Compare advanced models against simple forecasting baselines.
- Report MAE, RMSE and other appropriate evaluation metrics.
- Retain the simpler model if advanced models do not demonstrate meaningful improvement.
- Report prediction uncertainty where methodologically defensible.
- Do not present predictions as observed historical facts.

## G. Custom Index Validation

For the Capacity Strain Index, Healthcare Recovery Index and Resource Efficiency Index:

- Document all formulas, weights and normalization methods.
- Use consistent reference-period normalization.
- Handle missing values and zero denominators safely.
- Test alternative weighting configurations.
- Measure ranking stability using Spearman rank correlation.
- Compare efficiency within appropriate peer groups.
- Clearly identify all indices as project-developed analytical measures rather than established clinical standards.

## H. Sustainability and Resource Integrity

The supplied datasets do not directly measure medical inventory, procurement quantities, clinical waste, electricity consumption, water consumption or carbon emissions.

Therefore:

- Never fabricate missing measurements.
- Use clearly defined operational resource-pressure proxies.
- Keep measured indicators separate from model estimates and scenario projections.
- Document all environmental conversion factors and their sources.
- Use dimensionally correct mathematical formulas.
- Distinguish capacity released for additional patients from actual reductions in resource consumption.
- Do not assume that longer hospital stays or readmissions automatically represent avoidable waste.
- Preserve patient safety and quality-of-care constraints in all intervention scenarios.

## I. Application Data Transparency

Define shared disclosure text in src/config.py and reuse it throughout the application.

Global footer:

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

Standard chart caption:

Source: 10Alytics Simulated Health Dataset (2018–2024)

Place detailed explanations of the synthetic dataset, assumptions and limitations on the Welcome and Methodology pages.

Maintain a professional enterprise interface without repetitive simulation badges or unnecessary warning banners.

Clearly distinguish historical findings, forecasts and projected scenario outcomes.

## J. Implementation Discipline

Execute Phase 1 in three separate stages:

- Phase 1A: Project setup, brief conversion, data loading, validation, preprocessing and foundational tests.
- Phase 1B: Official statistical analysis, controlled comparisons and additional analytical discoveries.
- Phase 1C: Findings Pack, Claim Ledger, brief compliance verification and complete pipeline reproducibility.

Complete and verify each stage before proceeding.

At the end of each stage, report:

- Implemented functionality.
- Files created or modified.
- Actual test results.
- Verified findings, where applicable.
- Assumptions and limitations.
- Outstanding tasks.
- Commands required to reproduce the results.

Prioritize correctness, maintainability, statistical integrity and compliance with the competition brief.
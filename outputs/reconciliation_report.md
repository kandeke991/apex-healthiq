# APEX HealthIQ statistical reconciliation

**Status** Passed

- Compared 5,936 quarterly performance rows and 1,484 annual surveys with the preserved CSVs.
- Independently rebuilt 1,484 region-years, 224 country-years, and 896 country-quarters.
- Independently recomputed all 30 measured claims (F-01, F-02, F-03, F-04, F-05, F-06, F-07, F-08, F-09, F-10, F-11, F-12, F-13, F-14, F-15, F-16, F-17, F-18, F-31, F-32, F-36, PB-01, PB-02, PB-03, PB-04, PB-05, PB-06, PB-07, PB-08, PB-09). Reproduced the correlation intervals with a separate region-block bootstrap.
- Independently refitted the tables behind all 7 model claims. Compared coefficients, clustered standard errors, intervals, p values, sample sizes, diagnostics and lag periods.
- Verified the numeric fields and original units in the processed tables. The executive values retain full precision and use the published decimal settings for display.

## Resolved discrepancies

- The app previously read superseded demonstration outputs. Active views and the evidence bundle now use the verified Phase 1B publication. The historic outputs are archived separately.
- The UK-only elective comparison F-08 previously inherited the pooled equal-country label. It is now identified as a population-weighted within-country series.
- Elective recovery and ICU occupancy recovery are tracked separately. Post-pandemic quarter effects are consistent with continuing recovery in a dataset with no designed seasonality.
- The data dictionary names the performance file health_performance.csv. The pipeline uses the supplied fact_health_performance.csv and retains that source name in the ledger.
- The independent comparisons agreed within tolerance (1e−11 for descriptive values; 1e−7 relative and 1e−8 absolute for refitted models). Case mix, service volumes and direct sustainability measurements remain unavailable.

## Evidence classification

- 30 directly calculated synthetic-data findings.
- 7 estimates from statistical models.
- 0 hypothetical scenario projections in the current pack.

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

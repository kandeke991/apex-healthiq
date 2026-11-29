# APEX HealthIQ Phase 1A data quality

**Status** Passed

## Source files

| Source | Expected | Observed | Schema | Original hash match |
| --- | ---: | ---: | --- | --- |
| country.csv | 32 | 32 | True | True |
| date.csv | 28 | 28 | True | True |
| health_system.csv | 212 | 212 | True | True |
| fact_health_performance.csv | 5,936 | 5936 | True | True |
| workforce.csv | 1,484 | 1484 | True | True |

## Validation

- Schema — passed.
- Primary keys — passed.
- Natural keys — passed.
- Foreign keys — passed.
- Numeric ranges — passed.
- Quarter labels and pandemic phases — passed.
- Q4 workforce dates — passed.
- Join cardinality — passed.
- Missing source cells among audited columns — 0.

All five source counts match the challenge expectations. No validation discrepancies were detected.

## Coverage and alignment

The observed date dimension runs from 2018 Q1 to 2024 Q4. Quarter counts by phase are Pre-Pandemic (9), Acute Pandemic (6), Recovery (5), Post-Pandemic (8).

There are 0 missing region-quarters and 0 missing region-year surveys. Annual performance has 0 partial region-years.

## Processed datasets

| Parquet file | Rows | Columns | Key |
| --- | ---: | ---: | --- |
| quarterly_performance.parquet | 5,936 | 39 | system_id, date_id |
| annual_performance.parquet | 1,484 | 30 | system_id, year |
| annual_workforce_performance.parquet | 1,484 | 38 | system_id, year |
| country_benchmark.parquet | 224 | 31 | country_id, year |
| forecast_features.parquet | 5,088 | 19 | system_id, year_quarter |

Field-level units and dataset aggregation notes are stored in the Parquet schema. Annualized source measures remain annualized. An annual mean of quarterly excess mortality still describes a typical quarter. Country wait values are population-weighted aggregates of regional medians.

Forecast targets span 2019 Q1 to 2024 Q4. The feature builder left out 848 source region-quarters without enough eligible historical data. Predictors are dated at or before the forecast origin.

## Outlier flags

3,262 metric-level flags are available in [data_quality_outliers.csv](data_quality_outliers.csv). All source observations remain in the processed data where eligible.

Flag values outside Q1 − 1.5 × IQR or Q3 + 1.5 × IQR within income group and quarter for performance, or income group and survey year for workforce. Use at least four valid values and a positive IQR.

## Source notes

- The dictionary calls the performance file health_performance.csv. The supplied file is named fact_health_performance.csv.
- The 85% default ICU surge threshold is an analytical choice. This run flags occupancy strictly above 85%.
- Workforce was surveyed annually in Q4. The feature export treats Q4 survey data as available at quarter-end.

APEX HealthIQ • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) — Simulated figures for analytical evaluation.

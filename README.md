# APEX HealthIQ

APEX HealthIQ is a 10Alytics Global Hackathon Health Track project. It helps a regional health authority compare pandemic recovery, identify capacity strain, and examine how spending and workforce pressure relate to delays in care.

The organizer's challenge data spans 32 countries, 212 fictional health system regions, and 28 quarters from 2018 to 2024. All performance, workforce, and spending figures are synthetic. The supplied data covers capacity, health outcomes, workforce, and spending. Any later analysis of stockouts, procurement, waste, or environmental impact needs additional observations or an explicitly labeled simulation.

## Launch the application

From the project folder, create an environment with a maintained Python 3.12 release.

    python -m venv .venv

Activate it with `.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` on macOS or Linux. Then install and verify the dependencies.

    python -m pip install -r requirements.txt
    python -m pip check
    python -m streamlit run app.py

The app reads the bundled evidence from `outputs/` and the validated panels from `data/processed/`. The Executive Dashboard includes a downloadable board briefing and up to five countries in its interactive comparisons. Country filters apply to charts. The five discoveries and default pilot scenarios retain their published study scope.

Use the sidebar to open the historical workspaces, Predictive Intelligence, Model Confidence and Robustness, the Capacity Recovery Engine, Sustainability and Procurement, and the Evidence Inspector. See the [workspace guide](docs/phase3_workspaces.md), [model methodology](docs/phase4_models.md), [capacity methodology](docs/phase5_capacity_recovery.md), and [sustainability and procurement methodology](docs/phase6_sustainability.md).

## Release status

The app is prepared for a local competition demonstration. Public deployment requires organizer confirmation that the raw challenge data and derived exports may be redistributed. The project has no verified redistribution grant for these materials. See the [briefing](outputs/phase7/executive_briefing.md), [current brief compliance report](docs/phase7_brief_compliance.md), and [verification report and screenshots](docs/phase7_quality_assurance.md).

## Reproduce the intelligence models

With the verified Phase 1 outputs available, run:

    python -m src.run_phase4
    python -m pytest -q

The command publishes 12 model tables and the extended Claim Ledger and Findings Pack under `outputs/phase4/`. EvidenceStore checks that this publication belongs to the current Phase 1 snapshot. The UI reads the tables directly and trains no models during navigation.

## Reproduce the full analytical foundation

Activate the project environment and write a separate reproduction bundle.

    python -m src.run_phase1 --output ./reproduction
    python -m src.run_phase4 --output ./reproduction --processed ./reproduction/processed
    python -m src.run_phase7 --output ./reproduction --processed ./reproduction/processed
    python -m pytest -q

The unified command executes Phase 1A, Phase 1B, and Phase 1C in order. The hash-verified `outputs/phase1b/provisional_findings.json` is the authoritative Phase 1 claim source. Phase 1C independently checks each claim. Phase 4 rebuilds the model evidence extension, and Phase 7 exports the same default capacity, environmental, and procurement scenarios used by the interface. A separate destination preserves the current competition checklist.

- [Findings summary](docs/findings_summary.md) and [methodology](docs/methodology.md)
- [Findings Pack](outputs/findings_pack.json), [executive findings](outputs/executive_findings.json), and [claim ledger](outputs/claim_ledger.json)
- [Official brief audit](outputs/brief_compliance_report.md) and [statistical reconciliation](outputs/reconciliation_report.md)
- [Dashboard data manifest](outputs/dashboard_data/manifest.json) and [EvidenceStore](src/evidence_store.py)

## Run Phase 1A

Use Python 3.12 and open PowerShell in the project folder.

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    python -m src.run_phase1a
    python -m pytest -q tests/test_data.py tests/test_phase1a.py

## Phase 1A outputs

| Parquet file in data/processed/ | Grain and contents |
| --- | --- |
| quarterly_performance.parquet | Source region-quarter observations with reference attributes and an ICU surge flag |
| annual_performance.parquet | Region-year observations with equal-quarter means and observed quarter counts |
| annual_workforce_performance.parquet | Region-year performance with the same region's annual Q4 workforce survey |
| country_benchmark.parquet | Country-year population-weighted means, with coverage counts and a companion CSV |
| forecast_features.parquet | Region-target-quarter rows with a labeled wait target, lagged predictors, and source dates |

The pipeline publishes a [data quality report](outputs/data_quality_report.md), a [machine-readable report](outputs/data_quality_report.json), and [outlier flags](outputs/data_quality_outliers.csv). Count and panel discrepancies are reported with actual observations. Invalid schemas, keys, dates, or ranges stop export and produce a failed validation report. Valid partial panels retain their observed rows and coverage counts.

Start with the [Markdown challenge brief](docs/challenge_brief.md) and [data dictionary](docs/DATA_DICTIONARY.md). The [brief checklist](docs/brief_checklist.csv) includes Phase 1A-specific status and evidence columns. The [assumptions](docs/assumptions.md) document units, benchmark weights, forecast timing, and source limitations.

## Run Phase 1B

With the Phase 1A data quality report and Parquet exports available, run from the project folder with the project Python environment active.

    python -m src.run_phase1b
    python -m pytest -q

Phase 1B reads and checks the Phase 1A Parquet files against their validation hashes. It writes a [statistical review](outputs/phase1b/statistical_review.md), [provisional findings](outputs/phase1b/provisional_findings.json), and an [output catalog](outputs/phase1b/catalog.json) under `outputs/phase1b/`. Tables cover pandemic shock and recovery, spending, staffing, disease trends, delayed operational pressure, peer comparisons, and null diagnostics. The Phase 1B columns of the [brief checklist](docs/brief_checklist.csv) link the statistical requirements to their evidence.

## Project layout

| Path | Purpose |
| --- | --- |
| data/raw/ | The five original challenge CSVs |
| data/processed/ | Phase 1A Parquet datasets and the benchmark CSV |
| assets/ | APEX Intelligence robot artwork |
| docs/ | Official challenge brief and data dictionary |
| notebooks/ | Exploratory analysis |
| src/ | Reusable data preparation and model code |
| src/ui/ | Streamlit views, shared styling, Plotly charts, and cached evidence access |
| pages/ | Executive Dashboard, Evidence Inspector, and Methodology entry points |
| tests/ | Checks for derived measures and data processing |
| app.py | Streamlit entry point |
| outputs/ | Phase 1A quality reports and the existing analysis artifacts |
| outputs/phase1b/ | Statistical review, provisional findings, chart files, and analysis tables |

The [original Word brief](docs/CHALLENGE_BRIEF.docx) remains in the project documentation. The [superseded analytical report](outputs/archive/legacy_demo/analytical_report.md), [superseded board briefing](outputs/archive/legacy_demo/board_briefing.html), and their supporting files are in the historical archive. The existing application reads the canonical evidence bundle. To regenerate the historical demonstration separately, use `python -m src.legacy_phase1`.

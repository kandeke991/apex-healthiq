from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from .config import OUTPUT, PROCESSED, SCHEMAS
from .data import ORIGINAL_HASHES, PreparedData
from .run_phase1a import OUTLIER_FILE


@dataclass(frozen=True)
class Phase1AInputs:
    data: PreparedData
    country_year: pd.DataFrame
    outliers: pd.DataFrame
    forecast_features: pd.DataFrame
    receipt: dict


def _read_parquet(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected["sha256"]:
        raise ValueError(f"{path.name} disagrees with the Phase 1A manifest. Regenerate Phase 1A.")
    frame = pd.read_parquet(path)
    if frame.shape != (expected["rows"], expected["columns"]) or frame.duplicated(expected["key"]).any():
        raise ValueError(f"{path.name} has an invalid shape or duplicate key.")
    return frame


def load_phase1a(processed: Path = PROCESSED, quality: Path = OUTPUT) -> Phase1AInputs:
    receipt = json.loads((quality / "data_quality_report.json").read_text(encoding="utf-8"))
    hashes = {name: source["sha256"] for name, source in receipt["sources"].items()}
    if receipt["status"] != "Passed" or hashes != ORIGINAL_HASHES:
        raise ValueError("Phase 1B requires the complete, validated challenge snapshot from Phase 1A.")

    tables = {name: _read_parquet(processed / f"{name}.parquet", meta)
              for name, meta in receipt["processed"].items()}
    quarter = tables["quarterly_performance"]
    annual = tables["annual_performance"]
    linked = tables["annual_workforce_performance"]
    feature = tables["forecast_features"]
    if not linked["year"].eq(linked["survey_year"]).all() or len(linked) != len(annual):
        raise ValueError("Phase 1A workforce rows must be aligned at exactly one observation per region-year.")

    flags = pd.read_csv(quality / OUTLIER_FILE, encoding="utf-8-sig",
                        dtype={"period": "str", "dataset": "str", "metric": "str"})
    if len(flags) != receipt["outliers"]["flag_count"] or flags.duplicated(["dataset", "record_id", "metric"]).any():
        raise ValueError("The Phase 1A outlier file does not match its quality receipt.")

    data = PreparedData(
        quarterly=quarter.to_dict("records"), annual=annual.to_dict("records"),
        workforce=linked.to_dict("records"), region_year=linked.to_dict("records"),
        countries=quarter[list(SCHEMAS["country.csv"])].drop_duplicates().to_dict("records"),
        dates=quarter[list(SCHEMAS["date.csv"])].drop_duplicates().to_dict("records"),
        regions=quarter[list(SCHEMAS["health_system.csv"])].drop_duplicates().to_dict("records"),
        raw_hashes=hashes,
        row_counts={name: source["observed_rows"] for name, source in receipt["sources"].items()},
        missing_metrics={},
    )
    return Phase1AInputs(data, tables["country_benchmark"], flags, feature, receipt)

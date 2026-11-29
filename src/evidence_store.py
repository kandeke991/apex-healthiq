from copy import deepcopy
from pathlib import Path
import re

import pandas as pd

from .capacity_scenario import scenario_identifier
from .config import OUTPUT, PHASES
from .evidence import SCENARIO
from .phase1c_sources import checked_path, digest, read_json


_PERIOD = r"(?:19|20)\d{2}(?: Q[1-4])?"
_RANGE = re.compile(rf"({_PERIOD})\s*[-–—]\s*({_PERIOD})")
_LABEL = re.compile(_PERIOD)


def _quarter(label: str, end: bool = False) -> int:
    return int(label[:4]) * 4 + (int(label[-1]) if " Q" in label else (4 if end else 1))


def _windows(period):
    ranges = [(_quarter(match[1]), _quarter(match[2], end=True)) for match in _RANGE.finditer(period)]
    remainder = _RANGE.sub("", period)
    return ranges + [(_quarter(label), _quarter(label, end=True)) for label in _LABEL.findall(remainder)]


def _period_matches(measurement, period):
    if measurement.casefold() == period.casefold():
        return True
    phase = next((bounds for name, bounds in PHASES.items() if name.casefold() == period.casefold()), None)
    requested = [(_quarter(phase[0]), _quarter(phase[1], end=True))] if phase else _windows(period)
    if not requested:
        raise ValueError(f"Unknown analytical period: {period}")
    return any(start <= right and left <= end for start, end in requested for left, right in _windows(measurement))


class EvidenceStore:
    """Read the reconciled evidence exports and chart inputs without calculating new statistics."""

    def __init__(self, output: Path = OUTPUT, *, include_models=True):
        self.output = Path(output).resolve()
        self._manifest = read_json(self.output / "dashboard_data" / "manifest.json")
        publication = self._manifest["authoritative_claim_source"]
        source = checked_path(self.output, publication["file"])
        if digest(source) != publication["sha256"]:
            raise ValueError("Phase 1B evidence has changed. Run python -m src.run_phase1 to reconcile the bundle.")
        path = self.output / "phase4" / "manifest.json"
        self._models = read_json(path) if include_models and path.is_file() else None
        if self._models and (
            self._models["base_manifest_sha256"] != digest(self.output / "dashboard_data" / "manifest.json")
            or self._models["base_claim_ledger_sha256"] != digest(self.output / "claim_ledger.json")
        ):
            self._models = None
        base_rows = self._evidence_json("claim_ledger.json")
        rows = read_json(self._model_path("claim_ledger.json")) if self._models else base_rows
        if self._models and (rows[:len(base_rows)] != base_rows or
                             [row["claim_id"] for row in rows[len(base_rows):]] != self._models["claims_added"]):
            raise ValueError("Phase 4 publication does not extend the verified Phase 1 claim ledger.")
        self._claims = {row["claim_id"]: row for row in rows}
        if len(self._claims) != len(rows) or any("category" not in row for row in rows):
            raise ValueError("The current ledger is missing Phase 1C metadata. Run python -m src.run_phase1.")
        self._countries = {row["iso3"]: row for row in self._manifest["countries"]}
        self._lookup = {label.casefold(): row["iso3"] for row in self._countries.values()
                        for label in (row["iso3"], row["country_name"])}

    @property
    def categories(self) -> tuple[str, ...]:
        return tuple(sorted({row["category"] for row in self._claims.values()}))

    def get_claim(self, claim_id: str) -> dict:
        """Return a full claim, or raise KeyError for an unknown ID."""
        return deepcopy(self._claims[claim_id])

    def findings(self, *, category=None, country=None, period=None, evidence_tier=None) -> list[dict]:
        """Filter published claims by topic, directly attributed country, and measurement window."""
        code = self._country_code(country) if country else None
        return deepcopy([
            row for row in self._claims.values()
            if (category is None or row["category"].casefold() == category.casefold())
            and (code is None or code in row["country_codes"])
            and (period is None or _period_matches(row["period"], str(period)))
            and (evidence_tier is None or row["evidence_tier"].casefold() == evidence_tier.casefold())
        ])

    def supporting_calculation(self, claim_id: str) -> dict:
        row = self.get_claim(claim_id)
        keys = ("claim_id", "calculated_value", "unit", "formula", "dataset_source", "period", "filters",
                "aggregation_method", "weighting_label", "n", "confidence_interval", "assumptions", "limitations", "evidence_tier",
                "supporting_outputs", "script_and_function", "validation_status")
        return {key: row[key] for key in keys}

    def executive(self) -> list[dict]:
        return self._evidence_json(self._manifest["executive_file"])

    def findings_pack(self) -> list[dict]:
        """Return the verified interpretation and evidence summary for each published claim."""
        return read_json(self._model_path("findings_pack.json")) if self._models else self._evidence_json("findings_pack.json")

    @property
    def has_models(self):
        return self._models is not None

    def _model_path(self, name):
        path = checked_path(self.output / "phase4", name)
        if digest(path) != self._models["files"][name]:
            raise ValueError(f"Phase 4 file differs from the published snapshot: {name}")
        return path

    def ledger_csv(self):
        path = self._model_path("claim_ledger.csv") if self._models else self.output / "claim_ledger.csv"
        return path.read_bytes()

    def scenario_calculation(self, scenario_id, records):
        """Retrieve a scenario ledger entry without merging it into published findings."""
        row = deepcopy(records[scenario_id])
        payload = {key: value for key, value in row.items() if key != "scenario_id"}
        if row["evidence_tier"] != SCENARIO or row["scenario_id"] != scenario_id or scenario_id != scenario_identifier(payload):
            raise ValueError("Scenario ledger entry does not match its classification or input fingerprint.")
        return row

    def model_table(self, name):
        if self._models is None:
            raise ValueError("Generate a Phase 4 publication for this Phase 1 snapshot.")
        result = pd.read_csv(self._model_path(f"{name}.csv"), keep_default_na=True)
        if len(result) != self._models["rows"][name]:
            raise ValueError(f"Unexpected Phase 4 row count: {name}")
        return result

    def _evidence_json(self, name):
        path = checked_path(self.output, name)
        if digest(path) != self._manifest["evidence_hashes"][name]:
            raise ValueError(f"Evidence JSON differs from the verified bundle: {name}")
        return read_json(path)

    def table_metadata(self, name: str) -> dict:
        return deepcopy(self._manifest["tables"][name])

    def table(self, name: str, *, country=None, year=None, quarter=None, phase=None) -> pd.DataFrame:
        entry = self.table_metadata(name)
        source = checked_path(self.output, entry["file"])
        if digest(source) != entry["sha256"]:
            raise ValueError(f"Chart table differs from the verified bundle: {name}")
        frame = pd.read_csv(source, encoding="utf-8-sig")
        if len(frame) != entry["rows"]:
            raise ValueError(f"Chart table row count differs from the bundle: {name}")
        country_code = self._country_code(country, global_allowed=True) if country is not None else None
        filters = {"iso3": country_code, "year": year, "year_quarter": quarter, "pandemic_phase": phase}
        for column, value in filters.items():
            if value is not None:
                if column not in frame:
                    raise ValueError(f"{name} does not support filtering by {column}")
                frame = frame.loc[frame[column].astype(str).str.casefold().eq(str(value).casefold())]
        return frame.reset_index(drop=True)

    def country_profile(self, country: str) -> dict:
        code = self._country_code(country)
        return {
            **deepcopy(self._countries[code]),
            "tables": {section: self.table(name, country=code)
                       for section, name in self._manifest["profile_tables"].items()},
        }

    def global_comparisons(self) -> dict[str, pd.DataFrame]:
        return {section: self.table(name, country="ALL" if section == "pandemic_phases" else None)
                for section, name in self._manifest["global_tables"].items()}

    def _country_code(self, country, *, global_allowed=False):
        label = country.strip().casefold()
        if global_allowed and label == "all":
            return "ALL"
        if label not in self._lookup:
            raise KeyError(f"Unknown country: {country}")
        return self._lookup[label]

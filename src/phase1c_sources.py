from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from .config import FOOTER
from .phase1b_inputs import Phase1AInputs, load_phase1a


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def checked_path(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"Evidence file is outside the bundle or missing: {relative}")
    return path


@dataclass(frozen=True)
class EvidenceSources:
    phase1a: Phase1AInputs
    provisional: dict
    catalog: dict
    tables: dict[str, pd.DataFrame]


def load_sources(output: Path, processed: Path) -> EvidenceSources:
    phase1a = load_phase1a(processed, output)
    phase1b = output / "phase1b"
    catalog = read_json(phase1b / "catalog.json")
    if catalog["data_disclosure"] != FOOTER:
        raise ValueError("Phase 1B data disclosure differs from the shared disclosure.")
    provisional_path = phase1b / "provisional_findings.json"
    if digest(provisional_path) != catalog["provisional_findings_sha256"]:
        raise ValueError("The Phase 1B findings do not match the publication hash.")

    tables = {}
    for name, entry in catalog["tables"].items():
        file = checked_path(phase1b, entry["file"])
        if digest(file) != entry["sha256"]:
            raise ValueError(f"Phase 1B table hash mismatch: {name}")
        table = pd.read_csv(file, encoding="utf-8-sig")
        if len(table) != entry["rows"]:
            raise ValueError(f"Phase 1B table row count mismatch: {name}")
        tables[name] = table
    for name, entry in catalog["figures"].items():
        file = checked_path(phase1b, f"figures/{name}")
        if digest(file) != entry["sha256"]:
            raise ValueError(f"Phase 1B figure hash mismatch: {name}")
    return EvidenceSources(phase1a, read_json(provisional_path), catalog, tables)

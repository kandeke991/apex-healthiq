"""Generate the board briefing and verify the default decision scenarios."""

import argparse
from pathlib import Path

import pandas as pd

from .board_briefing import executive_report
from .capacity_scenario import default_record, profiles
from .config import OUTPUT, PROCESSED
from .environmental_scenario import EnvironmentalFactors, environmental_record
from .evidence_store import EvidenceStore
from .phase1b_inputs import load_phase1a
from .phase1b_export import write_json
from .procurement import Procurement, Transfer, procurement_record


def build_scenarios(store, inputs):
    annual = pd.DataFrame(inputs.data.region_year)
    rows, cutoffs = profiles(annual, inputs.country_year, store.model_table("csi_scores"))
    capacity = default_record(rows, cutoffs)
    records = [capacity, environmental_record(capacity, 0., EnvironmentalFactors()),
               procurement_record(Procurement(), Transfer())]
    ledger = {row["scenario_id"]: row for row in records}
    for code in ledger:
        store.scenario_calculation(code, ledger)
    return records


def run(output=OUTPUT, processed=PROCESSED, destination=None):
    store = EvidenceStore(Path(output))
    records = build_scenarios(store, load_phase1a(Path(processed), Path(output)))
    target = Path(destination) if destination else Path(output) / "phase7"
    target.mkdir(parents=True, exist_ok=True)
    write_json(target / "default_scenarios.json", records)
    (target / "executive_briefing.md").write_text(executive_report(store, records[0], records[1:]),
                                                  encoding="utf-8", newline="\n")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--processed", type=Path, default=PROCESSED)
    parser.add_argument("--destination", type=Path)
    args = parser.parse_args()
    records = run(args.output, args.processed, args.destination)
    print("Verified default scenarios:", ", ".join(row["scenario_id"] for row in records))


if __name__ == "__main__":
    main()

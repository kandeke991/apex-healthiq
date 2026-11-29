"""Unified Phase 1A, Phase 1B, and Phase 1C analytical pipeline."""

import argparse
import csv
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from . import run_phase1a, run_phase1b
from .archive_outputs import archive_legacy_outputs
from .brief import convert_brief
from .config import DOCS, OUTPUT, PROCESSED, RAW, ROOT


def _publish(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for item in sorted(source.rglob("*")):
        if item.is_file():
            target = destination / item.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            # Stage each replacement on the destination volume.
            with TemporaryDirectory(prefix=".phase1-publish-", dir=target.parent) as directory:
                pending = Path(directory) / target.name
                copyfile(item, pending)
                pending.replace(target)


def _seed_checklist(path):
    """Keep the brief's wording as input. Recompute every derived status on each run."""
    with (DOCS / path.name).open(encoding="utf-8-sig", newline="") as source:
        requirements = list(csv.DictReader(source))
    fields = ["requirement_id", "requirement", "finding_id", "implementation_location",
              "completion_status", "incomplete_reason"]
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        for row in requirements:
            writer.writerow({"requirement_id": row["requirement_id"], "requirement": row["requirement"],
                             "completion_status": "Pending"})


def run_pipeline(output=OUTPUT, processed=None):
    from . import run_phase1c

    output = Path(output).resolve()
    processed = Path(processed).resolve() if processed is not None else (
        PROCESSED if output == OUTPUT else output / "processed"
    )
    for path in (output, processed):
        if path in (ROOT, RAW, DOCS) or RAW in path.parents or DOCS in path.parents:
            raise ValueError("The Phase 1 output and processed folders must be outside raw data and source docs.")
    if output == processed or processed in output.parents:
        raise ValueError("Choose separate output and processed folders.")
    use_project_docs = (output, processed) == (OUTPUT, PROCESSED)
    output.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(prefix=".phase1-unified-", dir=output.parent) as directory:
        stage = Path(directory)
        reports = stage / "outputs"
        dataset_stage = stage / "processed"
        docs_stage = stage / "docs"
        docs_stage.mkdir()
        checklist = docs_stage / "brief_checklist.csv"
        _seed_checklist(checklist)

        print("Phase 1A | Validating source data and building analytical datasets", flush=True)
        quality = run_phase1a.run(RAW, reports, dataset_stage)
        run_phase1a.update_phase1a_checklist(quality, checklist)
        copyfile(DOCS / "CHALLENGE_BRIEF.docx", docs_stage / "CHALLENGE_BRIEF.docx")
        convert_brief(docs_stage)
        print(f"Phase 1A | {quality['status']}", flush=True)

        print("Phase 1B | Running descriptive and controlled statistical analyses", flush=True)
        statistics = run_phase1b.run(reports / "phase1b", dataset_stage, reports, checklist_path=checklist)
        print(f"Phase 1B | {statistics['findings']} provisional findings and {statistics['tables']} tables", flush=True)

        print("Phase 1C | Reconciling, auditing and packaging the evidence", flush=True)
        evidence = run_phase1c.run(reports, dataset_stage, docs_stage=docs_stage)
        print(f"Phase 1C | {evidence['claims']} verified claims, including {evidence['executive']} executive findings", flush=True)

        if use_project_docs:
            archived = archive_legacy_outputs(output)
            if archived:
                print(f"Phase 1C | Archived {archived} superseded demonstration files", flush=True)
        _publish(dataset_stage, processed)
        _publish(reports, output)
        if use_project_docs:
            result_docs = stage / "deliverable-docs"
            result_docs.mkdir()
            for name in ("challenge_brief.md", "brief_checklist.csv", "findings_summary.md"):
                copyfile(docs_stage / name, result_docs / name)
            _publish(result_docs, DOCS)
    return evidence


run = run_pipeline


def main():
    parser = argparse.ArgumentParser(description="Run Phase 1A, Phase 1B and Phase 1C from original challenge data.")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--processed", type=Path, help="Optional separate destination for the Phase 1A Parquet files.")
    args = parser.parse_args()
    try:
        result = run_pipeline(args.output, args.processed)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Phase 1 failed: {error}\n")
    print(f"Brief compliance: {result['brief_status']}")
    print(f"Artifacts written to {args.output.resolve()}.")


if __name__ == "__main__":
    main()

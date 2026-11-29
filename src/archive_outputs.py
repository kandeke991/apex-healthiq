from pathlib import Path

from .phase1c_sources import digest


LEGACY_ARTIFACTS = (
    "analytical_report.md", "board_briefing.html", "brief_checklist.csv", "findings.csv", "findings.json",
    "validation.json", "figures", "tables", "legacy_evidence", "legacy_demo",
)


def archive_legacy_outputs(output: Path) -> int:
    """Move the inspected demo outputs into one fixed archive, keeping relative layout."""
    output = output.resolve()
    archive = (output / "archive" / "legacy_demo").resolve()
    if not archive.is_relative_to(output):
        raise ValueError("Legacy archive must stay within the output directory.")
    moves, folders = [], []
    for name in LEGACY_ARTIFACTS:
        source = output / name
        if not source.exists():
            continue
        entries = [source, *source.rglob("*")] if source.is_dir() else [source]
        for entry in entries:
            target = archive / entry.relative_to(output)
            if entry.is_symlink() or not entry.resolve().is_relative_to(output) or not target.resolve().is_relative_to(archive):
                raise ValueError(f"Unexpected legacy path: {entry}")
            if entry.is_dir():
                folders.append(entry)
                continue
            if target.exists() and digest(target) != digest(entry):
                raise ValueError(f"Different historical file already archived: {target}")
            moves.append((entry, target))

    for source, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            source.unlink()  # Identical contents are already present in the archive.
        else:
            source.replace(target)
    for folder in sorted(folders, key=lambda path: len(path.parts), reverse=True):
        folder.rmdir()
    report = archive / "analytical_report.md"
    if report.is_file():
        text = report.read_text(encoding="utf-8")
        updated = text.replace("](../docs/brief_checklist.csv)", "](brief_checklist.csv)").replace(
            "](../docs/assumptions.md)", "](../../../docs/assumptions.md)",
        )
        if updated != text:
            report.write_text(updated, encoding="utf-8", newline="\n")
    return len(moves)

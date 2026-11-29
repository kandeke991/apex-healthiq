import ast
from collections import Counter
import csv
from pathlib import Path

from .config import BRAND_NAME, FOOTER, ROOT
from .phase1c_evidence import EXECUTIVE_IDS
from .phase1c_sources import checked_path


INPUT_TEST = "tests/test_phase1a.py::test_expected_input_counts_and_exported_grains"
JOIN_TEST = "tests/test_phase1a.py::test_workforce_merge_and_benchmark_independently_recomputed"
PHASE_TEST = "tests/test_phase1b.py::test_four_phase_differences_and_country_comparisons"
RECOVERY_TEST = "tests/test_phase1b.py::test_wait_recovery_and_rank_recomputed_by_country"
UK_EU_TEST = "tests/test_phase1b.py::test_uk_eu_wait_spending_and_vacancies_independently_recomputed"
CORRELATION_TEST = "tests/test_phase1b.py::test_pearson_and_spearman_from_unduplicated_survey_pairs"
MODEL_TEST = "tests/test_phase1b.py::test_controls_and_clustered_regression_output_consistency"
CATALOG_TEST = "tests/test_phase1b.py::test_catalog_charts_report_and_checklist_consistency"
SOURCE_TEST = "tests/test_phase1c.py::test_independent_reconciliation_and_headlines"
GAP_TEST = "tests/test_phase1c.py::test_brief_compliance_has_valid_evidence_or_an_explicit_gap"
LEDGER_TEST = "tests/test_phase1c.py::test_claim_ledger_and_pack_contract"
RETRIEVAL_TEST = "tests/test_phase1c.py::test_evidence_store_filters_and_chart_data"
NULL_TEST = "tests/test_phase1b.py::test_null_adjustment_and_all_prespecified_questions"
TESTS = {
    "BR-01": (INPUT_TEST,), "BR-02": (PHASE_TEST,), "BR-03": (SOURCE_TEST,), "BR-04": (SOURCE_TEST,),
    "BR-05": (RECOVERY_TEST,), "BR-06": (RECOVERY_TEST,), "BR-07": (SOURCE_TEST,),
    "BR-08": (UK_EU_TEST,), "BR-09": (UK_EU_TEST,), "BR-10": (UK_EU_TEST, SOURCE_TEST,),
    "BR-11": (UK_EU_TEST,), "BR-12": (SOURCE_TEST,), "BR-13": (CORRELATION_TEST, CATALOG_TEST),
    "BR-14": (UK_EU_TEST,), "BR-15": (SOURCE_TEST,),
    "BR-16": (SOURCE_TEST,), "BR-17": (SOURCE_TEST,), "BR-18": (SOURCE_TEST,),
    "BR-19": (SOURCE_TEST, GAP_TEST), "BR-20": (CATALOG_TEST,), "BR-21": (GAP_TEST,),
    "BR-22": (GAP_TEST,), "BR-23": (GAP_TEST,), "BR-24": (LEDGER_TEST, RETRIEVAL_TEST),
    "BR-25": (GAP_TEST,), "BR-26": (CATALOG_TEST, RETRIEVAL_TEST),
    "BR-27": (PHASE_TEST, RECOVERY_TEST, SOURCE_TEST), "BR-28": (MODEL_TEST,),
    "BR-29": (NULL_TEST,), "BR-30": (JOIN_TEST,),
}
PENDING = {
    "BR-21": "No inventory or stockout observations are supplied. A later product phase can model explicitly hypothetical scenarios.",
    "BR-22": "No procurement quantities or measured waste are supplied. The final report and scenario work remain pending.",
    "BR-23": "No environmental measurements are supplied. A final scenario or observed environmental assessment remains pending.",
    "BR-25": "The final board-facing intervention recommendations and their supporting evidence remain pending.",
}


def _check_tests():
    paths = {}
    for ref in set(ref for refs in TESTS.values() for ref in refs):
        file, function = ref.split("::")
        if file not in paths:
            source = ast.parse((ROOT / file).read_text(encoding="utf-8"))
            paths[file] = {node.name for node in ast.walk(source) if isinstance(node, ast.FunctionDef)}
        if function not in paths[file]:
            raise ValueError(f"Validation test not found: {ref}")


def audit(checklist: Path, output: Path, ledger: list[dict]):
    _check_tests()
    by_id = {row["claim_id"]: row for row in ledger}
    with checklist.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        columns = list(reader.fieldnames)
    expected = [f"BR-{i:02d}" for i in range(1, 31)]
    if sorted(row["requirement_id"] for row in rows) != expected or set(TESTS) != set(expected):
        raise ValueError("The official brief checklist is incomplete or contains duplicate IDs.")
    new_fields = ("implementation_functions", "supporting_outputs", "validation_tests")
    columns += [name for name in new_fields if name not in columns]
    for row in rows:
        key = row["requirement_id"]
        state, reason, supplemental = "Complete", "", []
        ids = row.get("phase1b_finding_ids", "").split(" | ") if row.get("phase1b_finding_ids") else []
        if key in PENDING:
            state, reason, ids = "Pending", PENDING[key], []
        elif key in ("BR-01", "BR-30"):
            if row.get("phase1a_status") != "Complete":
                raise ValueError(f"Prior validation missing for {key}")
            ids = ["F-01"]
        elif key == "BR-19":
            state = "Partial"
            reason = "Five executive findings are verified. The final board recommendation and submission report remain pending."
            ids = list(EXECUTIVE_IDS)
            supplemental = ["executive_findings.json"]
        elif key == "BR-27":
            state = "Partial"
            reason = "Capacity recovery and resource-pressure comparisons are verified. Custom indices remain pending."
        elif row.get("phase1b_status") != "Complete":
            raise ValueError(f"Phase 1B did not verify {key}")

        if state != "Pending" and not ids:
            raise ValueError(f"Missing claim mapping for {key}")
        claims = [by_id[value] for value in ids]
        functions = sorted({claim["script_and_function"] for claim in claims})
        support = sorted({file for claim in claims for file in claim["supporting_outputs"]} | set(supplemental))
        if state != "Pending":
            support.extend(file.removeprefix("outputs/") for file in row["phase1b_output"].split(" | ")
                           if file and file.startswith("outputs/phase1b/"))
        if key == "BR-19":
            functions.append("src.phase1c_evidence.executive_findings")
        if key == "BR-24":
            functions.append("src.phase1c_evidence.assemble_ledger")
            support.append("claim_ledger.json")
        for file in set(support):
            checked_path(output, file)
        if key == "BR-24":
            docs_support = "docs/methodology.md"
            if not (ROOT / docs_support).is_file():
                raise ValueError(f"Missing method documentation: {docs_support}")
        else:
            docs_support = None
        locations = sorted({"outputs/" + file for file in support} | ({docs_support} if docs_support else set()))
        row.update({
            "finding_id": " | ".join(ids),
            "implementation_location": " | ".join(locations),
            "implementation_functions": " | ".join(sorted(set(functions))),
            "supporting_outputs": " | ".join(locations),
            "validation_tests": " | ".join(TESTS[key]),
            "completion_status": state,
            "incomplete_reason": reason,
        })
    return columns, rows


def write_checklist(path, headers, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def brief_report(rows, output):
    counts = Counter(row["completion_status"] for row in rows)
    lines = [f"# {BRAND_NAME} brief compliance audit", "",
             f"**{counts['Complete']} complete · {counts['Partial']} partial · {counts['Pending']} pending**", "",
             "Completed statuses cover verified data and analytical requirements. Submission and product deliverables "
             "retain their current status in the checklist.", "",
             "| Requirement | Scope | Status | Findings | Evidence | Validation test |",
             "| --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        locations = row["supporting_outputs"].split(" | ") if row["supporting_outputs"] else []
        links = [f"[{Path(file).stem}]({file.removeprefix('outputs/') if file.startswith('outputs/') else '../' + file})"
                 for file in locations]
        tests = row["validation_tests"].replace(" | ", "<br>")
        lines.append(f"| {row['requirement_id']} | {row['requirement']} | {row['completion_status']} | "
                     f"{row['finding_id'].replace(' | ', ', ') or '—'} | {' · '.join(links) or '—'} | {tests} |")
    lines.extend(("", "## Partial and pending requirements", ""))
    for row in rows:
        if row["incomplete_reason"]:
            lines.append(f"- **{row['requirement_id']}** {row['incomplete_reason']}")
    lines.extend(("", "The [checklist CSV](phase1c_brief_checklist.csv) includes the implementing functions, supporting file paths, "
                  "test IDs, prior phase evidence, and reasons for open requirements.", "", FOOTER, ""))
    output.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return dict(counts)

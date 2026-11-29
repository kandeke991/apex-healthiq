"""Capacity accounting for hypothetical operational changes in the challenge panel."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite
from numbers import Real

import pandas as pd

from .evidence import SCENARIO

DAYS = 365
DEFAULT_OCCUPANCY = .80
DEFAULT_GAP_CLOSURE = .25
GAP_OPTIONS = (.25, .50, .75, 1.)
UPPER_QUARTILE = .75
LOS = "avg_length_of_stay_days"
READMISSION = "readmission_30d_pct"
PEER_METRICS = (LOS, READMISSION, "vacancy_rate_pct", "burnout_index", "ed_4hr_pct",
                "elective_wait_weeks", "beds_per_1000")
REGION_INPUTS = ("system_id", "system_name", "system_code", "iso3", "country_name", "income_group",
                 "year", "population_thousands", *PEER_METRICS, "doctors_per_1000", "nurses_per_1000",
                 "international_recruit_pct")
PRIORITIES = ("Priority Review", "Investigate", "Optimize", "Monitor")
PEER_METHOD = ("Compare the region with the median of other countries in its income group and year. "
               "Each country value is already population-weighted across its regions.")
SELECTION_METHOD = "Include all positive stay gaps at or above the 75th percentile of positive gaps, including ties."
PRIORITY_METHOD = ("High strain starts at the 75th percentile of eligible CSI scores. High potential starts "
                   "at the 75th percentile of positive bed-day improvement percentages at 25% closure. Cutoffs use the full latest-year panel.")
LIMITATIONS = ("General bed occupancy, admissions, avoidable days and demand are unobserved. "
               "Peer differences may reflect case mix and local conditions. Readmission is quality context, "
               "with no modeled change. Reinvestment assumes sufficient demand, staffing and support services. "
               "Investigate operational delays while preserving medically necessary stays and discharge readiness.")
SOURCES = {"annual region and workforce": "data/processed/annual_workforce_performance.parquet",
           "peer country inputs": "data/processed/country_benchmark.parquet",
           "primary regional CSI": "outputs/phase4/csi_scores.csv"}
FORMULAS = {
    "estimated_beds": "Beds per 1,000 × population in thousands",
    "annual_admissions": "(Estimated beds + added beds for expansion) × assumed general occupancy × 365 ÷ applicable stay",
    "bed_days_released": "Baseline admissions × max(0, current stay − target stay)",
    "occupied_bed_equivalent": "Bed-days released ÷ 365",
    "bed_capacity_equivalent": "Bed-days released ÷ (365 × assumed general occupancy), when positive",
    "additional_admissions": "Bed-days released ÷ target stay for reinvestment, or added beds × occupancy × 365 ÷ current stay for expansion",
    "bed_day_improvement_pct": "100 × bed-days released ÷ baseline occupied bed-days, when positive",
    "throughput_change_pct": "100 × additional admissions ÷ baseline admissions, when positive",
}


@dataclass(frozen=True)
class CapacityInputs:
    population_thousands: float
    beds_per_1000: float
    current_stay: float


@dataclass(frozen=True)
class CapacityAssumptions:
    target_stay: float
    occupancy: float = DEFAULT_OCCUPANCY
    additional_beds: int = 0
    improvement_cost: float | None = None
    expansion_cost: float | None = None


def _validate(source, assumed):
    numeric = (source.population_thousands, source.beds_per_1000, source.current_stay,
               assumed.target_stay, assumed.occupancy, assumed.additional_beds)
    costs = tuple(cost for cost in (assumed.improvement_cost, assumed.expansion_cost) if cost is not None)
    if any(not isinstance(value, Real) or isinstance(value, bool) or not isfinite(value) or value < 0
           for value in (*numeric, *costs)):
        raise ValueError("Capacity inputs and entered costs must be finite and nonnegative.")
    if (source.current_stay <= 0 or not 0 < assumed.target_stay <= source.current_stay or
            not 0 <= assumed.occupancy <= 1 or int(assumed.additional_beds) != assumed.additional_beds):
        raise ValueError("Use positive stays, an improvement target no longer than the current stay, occupancy from 0 to 100%, and whole additional beds.")


def compare_capacity(source: CapacityInputs, assumed: CapacityAssumptions):
    _validate(source, assumed)
    beds = source.population_thousands * source.beds_per_1000
    budget = beds * assumed.occupancy * DAYS
    baseline = budget / source.current_stay
    released = baseline * max(0., source.current_stay - assumed.target_stay)
    redeployed = released / assumed.target_stay
    added = assumed.additional_beds * assumed.occupancy * DAYS

    # All four rows are independent uses of the same baseline.
    values = [
        ("Existing performance", beds, source.current_stay, budget, 0., 0., 0., None),
        ("Peer improvement", beds, assumed.target_stay, budget - released, released, released, 0.,
         assumed.improvement_cost),
        ("Improvement + reinvestment", beds, assumed.target_stay, budget, released, 0., redeployed,
         assumed.improvement_cost),
        ("Infrastructure expansion", beds + assumed.additional_beds, source.current_stay, budget + added,
         0., 0., added / source.current_stay, assumed.expansion_cost),
    ]
    rows = {}
    for label, available, stay, occupied, freed, unallocated, extra, cost in values:
        rows[label] = {
            "estimated_beds": available, "average_stay_days": stay, "annual_admissions": baseline + extra,
            "occupied_bed_days": occupied, "bed_days_released": freed, "unallocated_bed_days": unallocated,
            "occupied_bed_equivalent": freed / DAYS,
            "bed_capacity_equivalent": freed / (DAYS * assumed.occupancy) if assumed.occupancy else None,
            "additional_admissions": extra, "bed_day_improvement_pct": 100 * freed / budget if budget else None,
            "throughput_change_pct": 100 * extra / baseline if baseline else None,
            "assumed_cost_usd": cost,
        }
    return rows


def _compare_peers(country):
    reference = []
    for row in country.itertuples():
        peers = country.loc[country["income_group"].eq(row.income_group) & country["iso3"].ne(row.iso3)]
        reference.append({"iso3": row.iso3, "peer_countries": int(peers[LOS].count()),
                          **{f"peer_{name}": peers[name].median() for name in PEER_METRICS}})
    return pd.DataFrame(reference)


def classify(high_strain, high_opportunity):
    return PRIORITIES[(0 if high_strain else 2) + (0 if high_opportunity else 1)]


def profiles(annual, country, csi):
    year = int(annual["year"].max())
    national = country.loc[country["year"].eq(year)]
    region = annual.loc[annual["year"].eq(year), list(REGION_INPUTS)]
    scores = csi.loc[csi["year"].eq(year) & csi["grain"].eq("Region") & csi["weights"].eq("Primary"),
                     ["system_id", "year", "iso3", "score"]].rename(columns={"score": "csi"})
    rows = region.merge(_compare_peers(national), on="iso3", how="left", validate="many_to_one").merge(
        scores, on=["system_id", "year", "iso3"], how="left", validate="one_to_one")
    rows = rows.dropna(subset=["csi", LOS, f"peer_{LOS}", "beds_per_1000", "population_thousands"]).copy()
    rows = rows.loc[rows[LOS].gt(0) & rows[f"peer_{LOS}"].gt(0) & rows["population_thousands"].ge(0) &
                    rows["beds_per_1000"].ge(0)].copy()
    if rows.empty:
        raise ValueError("No latest-year regions have complete capacity and peer inputs.")
    rows["stay_gap_days"] = rows[LOS] - rows[f"peer_{LOS}"]
    rows["readmission_gap_pp"] = rows[READMISSION] - rows[f"peer_{READMISSION}"]
    rows["quality_flag"] = rows["stay_gap_days"].gt(0) & rows["readmission_gap_pp"].gt(0)
    rows["default_target_stay"] = target_stay(rows[LOS], rows["stay_gap_days"].clip(lower=0), DEFAULT_GAP_CLOSURE)

    projected = [compare_capacity(capacity_inputs(row), CapacityAssumptions(row.default_target_stay))
                 for row in rows.itertuples()]
    for name in ("estimated_beds", "annual_admissions", "bed_days_released", "bed_day_improvement_pct",
                 "occupied_bed_equivalent", "bed_capacity_equivalent"):
        rows[name] = [item["Peer improvement"][name] for item in projected]
    rows["reinvestment_admissions"] = [item["Improvement + reinvestment"]["additional_admissions"]
                                        for item in projected]
    gap = rows.loc[rows["stay_gap_days"].gt(0), "stay_gap_days"].quantile(UPPER_QUARTILE)
    strain = rows["csi"].quantile(UPPER_QUARTILE)
    improvement = rows.loc[rows["bed_day_improvement_pct"].gt(0), "bed_day_improvement_pct"].quantile(UPPER_QUARTILE)
    rows["default_selected"] = rows["stay_gap_days"].gt(0) & rows["stay_gap_days"].ge(gap)
    rows["priority"] = [classify(high, potential) for high, potential in zip(
        rows["csi"].ge(strain), rows["bed_day_improvement_pct"].gt(0) & rows["bed_day_improvement_pct"].ge(improvement)
    )]
    rows["areas_for_review"] = [" · ".join(item["area"] for item in recommendations(row)) for row in rows.itertuples()]
    rows = rows.sort_values(["bed_days_released", "csi", "system_id"], ascending=[False, False, True]).reset_index(drop=True)
    rows.insert(0, "opportunity_rank", range(1, len(rows) + 1))
    return rows, {"stay_gap_days": _finite_or_none(gap), "csi": float(strain),
                  "bed_day_improvement_pct": _finite_or_none(improvement)}


def capacity_inputs(row):
    return CapacityInputs(float(row.population_thousands), float(row.beds_per_1000), float(getattr(row, LOS)))


def target_stay(current, positive_gap, closure):
    return current - positive_gap * closure


def _finite_or_none(value):
    return float(value) if pd.notna(value) else None


def recommendations(row):
    """Surface peer differences as operational review questions."""
    actions = []
    def add(area, why, review):
        actions.append({"area": area, "trigger": why, "investigate": review})
    if row.vacancy_rate_pct > row.peer_vacancy_rate_pct or row.burnout_index > row.peer_burnout_index:
        add("Workforce capacity planning",
            f"Vacancy {row.vacancy_rate_pct:.1f}% vs {row.peer_vacancy_rate_pct:.1f}% and burnout {row.burnout_index:.1f} vs {row.peer_burnout_index:.1f} peer points.",
            "Review rota gaps, skill mix, staffing coverage and open funded posts alongside demand.")
    if row.stay_gap_days > 0:
        context = f" Readmissions are {row.readmission_gap_pp:+.1f} pp versus peers." if pd.notna(row.readmission_gap_pp) else ""
        add("Discharge coordination review", f"Average stays are {row.stay_gap_days:.2f} days above the peer median." + context,
            "Audit discharge readiness, transport and placement delays. Review case mix and readmissions before considering changes.")
    if row.elective_wait_weeks > row.peer_elective_wait_weeks:
        add("Elective backlog management",
            f"Elective wait {row.elective_wait_weeks:.1f} vs {row.peer_elective_wait_weeks:.1f} peer weeks.",
            "Review waiting-list mix, cancellations and scheduling constraints.")
    if row.ed_4hr_pct < row.peer_ed_4hr_pct:
        add("Emergency department process improvement",
            f"Four-hour performance {row.ed_4hr_pct:.1f}% vs {row.peer_ed_4hr_pct:.1f}% for peers.",
            "Examine arrival patterns, handovers, inpatient access and the timing of transfers.")
    if row.beds_per_1000 < row.peer_beds_per_1000:
        add("Infrastructure capacity review",
            f"Bed density {row.beds_per_1000:.2f} vs {row.peer_beds_per_1000:.2f} per 1,000 for peers.",
            "Check staffed-bed availability, physical space, and demand before evaluating expansion.")
    if not actions:
        add("Resource allocation review", f"CSI is {row.csi:.1f}/100. The selected peer signals did not trigger a focused review.",
            "Verify service volumes and capacity measures, then monitor changes over time.")
    return actions


def sensitivity(source, assumed):
    occupancy = sorted({max(0., assumed.occupancy - .10), assumed.occupancy, min(1., assumed.occupancy + .10)})
    current = source.current_stay
    targets = [("Half the change", (current + assumed.target_stay) / 2),
               ("Configured target", assumed.target_stay), ("Current stay", current)]
    return [{"occupancy_pct": level * 100, "stay_case": label, "target_stay": target,
             "bed_days_released": compare_capacity(source, CapacityAssumptions(target, level))["Peer improvement"]["bed_days_released"]}
            for level in occupancy for label, target in targets]


def _payload_value(value):
    if pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def scenario_identifier(payload):
    encoded = json.dumps(payload, sort_keys=True, allow_nan=False).encode("utf-8")
    prefix = "P6" if payload.get("schema_version") == 2 else "P5"
    return f"{prefix}-{sha256(encoded).hexdigest()[:16].upper()}"


def scenario_record(label, year, source, assumptions, outputs, *, formulas, limitations, sources, units=None):
    record = {
        "schema_version": 2 if units is not None else 1, "title": label, "evidence_tier": SCENARIO,
        "data_year": int(year) if year is not None else None,
        "input_sources": sources, "dataset_inputs": source, "assumptions": assumptions,
        "formulas": formulas, "calculated_outcomes": outputs, "limitations": limitations,
    }
    if units is not None:
        record["units"] = units
    return {"scenario_id": scenario_identifier(record), **record}


def _record(label, year, source, assumptions, outputs):
    return scenario_record(label, year, source, assumptions, outputs,
                           formulas=FORMULAS, limitations=LIMITATIONS, sources=SOURCES)


def regional_record(row, assumed):
    dataset = {name: _payload_value(getattr(row, name)) for name in (*REGION_INPUTS, "csi", "peer_countries",
                                                                  *(f"peer_{name}" for name in PEER_METRICS))}
    dataset.update(peer_definition=PEER_METHOD, readmission_quality_flag=bool(row.quality_flag))
    return _record(row.system_name, row.year, dataset, asdict(assumed),
                   compare_capacity(capacity_inputs(row), assumed))


def default_record(rows, cutoffs, closure=DEFAULT_GAP_CLOSURE):
    if isinstance(closure, bool) or not isinstance(closure, Real) or not 0 <= closure <= 1:
        raise ValueError("Gap closure must be a fraction from zero to one.")
    selected = rows.loc[rows["default_selected"]].copy()
    selected["default_target_stay"] = target_stay(selected[LOS], selected["stay_gap_days"], closure)
    for index, row in selected.iterrows():
        result = compare_capacity(capacity_inputs(row), CapacityAssumptions(row.default_target_stay))
        peer = result["Peer improvement"]
        for field in ("bed_days_released", "occupied_bed_equivalent", "bed_capacity_equivalent"):
            selected.at[index, field] = peer[field]
        selected.at[index, "reinvestment_admissions"] = result["Improvement + reinvestment"]["additional_admissions"]
    fields = ("system_code", "country_name", "population_thousands", "beds_per_1000", LOS, f"peer_{LOS}",
              "default_target_stay", "stay_gap_days", READMISSION, f"peer_{READMISSION}", "csi", "quality_flag", "priority")
    output = {field: float(selected[field].sum()) for field in ("annual_admissions", "bed_days_released",
              "occupied_bed_equivalent", "bed_capacity_equivalent", "reinvestment_admissions")}
    budget = float((selected["estimated_beds"] * DEFAULT_OCCUPANCY * DAYS).sum())
    output["bed_day_improvement_pct"] = 100 * output["bed_days_released"] / budget if budget else None
    output["country_contributions"] = [
        {"country": name, "regions": len(group), "bed_days_released": float(group["bed_days_released"].sum()),
         "potential_added_admissions": float(group["reinvestment_admissions"].sum())}
        for name, group in selected.groupby("country_name")
    ]
    output["reinvestment_throughput_change_pct"] = (
        100 * output["reinvestment_admissions"] / output["annual_admissions"] if output["annual_admissions"] else None
    )
    output["regions"] = len(selected)
    output["quality_flags"] = int(selected["quality_flag"].sum())
    output["priority_review_regions"] = int(rows["priority"].eq("Priority Review").sum())
    inputs = [{name: _payload_value(value) for name, value in item.items()}
              for item in selected[list(fields)].to_dict("records")]
    return _record(f"Capacity cohort · {closure:.0%} gap closure", rows["year"].iat[0],
                   {"regions": inputs, "benchmark": PEER_METHOD, "cutoffs": cutoffs},
                   {"occupancy": DEFAULT_OCCUPANCY, "gap_closure": float(closure), "selection": SELECTION_METHOD,
                    "priority": PRIORITY_METHOD, "full_attainment": "Exploratory upper bound"},
                   output)

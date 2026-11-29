from .evidence import COUNTRY_AGG, REGION_AGG


EQUAL_COUNTRY = "Equal-country average of population-weighted regional estimates"
WITHIN_COUNTRY = "Population-weighted regions within each country"
EQUAL_REGION = "Equal-region observations"
GLOBAL_POPULATION = "Global population-weighted average across regions"
UNWEIGHTED_COUNTS = "Unweighted record or metric counts"
PEER_COUNTS = "Equal-region counts against equal-country peer benchmarks"
SURVEY_CHART = "Equal-region survey points and equal-country annual averages"

FIGURE_WEIGHTS = {
    "capacity.png": EQUAL_COUNTRY, "elective_recovery.png": WITHIN_COUNTRY,
    "uk_eu.png": EQUAL_COUNTRY, "workforce.png": SURVEY_CHART, "disease.png": EQUAL_COUNTRY,
    "surge_sensitivity.png": EQUAL_REGION, "elective_gap.png": WITHIN_COUNTRY,
    "outlier_metrics.png": UNWEIGHTED_COUNTS, "peak_timing.png": EQUAL_COUNTRY,
}


def weighting_label(aggregation):
    if aggregation.startswith(COUNTRY_AGG):
        return EQUAL_COUNTRY
    if aggregation.startswith(REGION_AGG) or aggregation.startswith("Equal-region observations"):
        return EQUAL_REGION
    if aggregation.startswith("Population-weighted region"):
        return WITHIN_COUNTRY
    if aggregation.startswith("Equal-region counts"):
        return PEER_COUNTS
    if aggregation.startswith("Count at each input"):
        return UNWEIGHTED_COUNTS
    if aggregation == GLOBAL_POPULATION:
        return GLOBAL_POPULATION
    raise ValueError(f"Unclassified aggregation: {aggregation}")


def table_weighting(name, aggregation):
    if name in {"outlier_summary", "feature_eligibility"}:
        return UNWEIGHTED_COUNTS
    if name == "resource_pressure_by_region":
        return PEER_COUNTS
    return weighting_label(aggregation)

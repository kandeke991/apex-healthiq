from .analysis import descriptive
from .data import ORIGINAL_HASHES, PreparedData, load_data
from .evidence import Study
from .forecast import forecast
from .indices import indices
from .models import statistical_models
from .scenario import resource_scenario


def build_study(data: PreparedData | None = None) -> Study:
    data = load_data() if data is None else data
    if data.raw_hashes != ORIGINAL_HASHES:
        raise ValueError("Challenge source files differ from the original SHA-256 manifest")
    study = Study()
    descriptive(data, study)
    statistical_models(data, study)
    forecast(data, study)
    indices(data, study)
    resource_scenario(study)
    return study


if __name__ == "__main__":
    result = build_study()
    print(f"Computed {len(result.claims)} findings and {len(result.tables)} evidence tables.")
    for claim in result.claims:
        print(f"{claim.claim_id} [{claim.evidence_tier}] {claim.finding_description}")

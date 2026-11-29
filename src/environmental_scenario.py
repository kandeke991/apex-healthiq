"""Conditional resource changes from unallocated occupied bed-days."""

from dataclasses import asdict, dataclass

from .capacity_scenario import SOURCES, scenario_record
from .procurement import nonnegative


@dataclass(frozen=True)
class EnvironmentalFactors:
    electricity_kwh_per_bed_day: float = 20.
    water_l_per_bed_day: float = 200.
    clinical_waste_kg_per_bed_day: float = 1.
    electricity_kg_co2e_per_kwh: float = .4
    electricity_marginal_fraction: float = .20
    water_marginal_fraction: float = .30
    waste_marginal_fraction: float = .50


UNITS = {"released_bed_days": "bed-days", "reinvested_bed_days": "bed-days", "unallocated_bed_days": "bed-days",
         "electricity_kwh": "kWh", "water_l": "L", "clinical_waste_kg": "kg",
         "electricity_emissions_kg_co2e": "kg CO₂e"}
FORMULAS = {
    "unallocated bed-days": "Released bed-days × (1 − reinvestment fraction)",
    "electricity, water and clinical waste": "Unallocated bed-days × corresponding intensity per occupied bed-day × corresponding marginal fraction",
    "electricity emissions": "Electricity saved (kWh) × electricity emissions factor (kg CO₂e/kWh)",
}
LIMITS = ("Illustrative factors are neither hospital measurements nor grid-specific estimates. "
          "Only the modeled marginal portion changes. Full reinvestment consumes the released bed-days and yields zero savings here. "
          "Electricity emissions exclude fuels, supply chains, transport, water and waste treatment. No lifecycle effects are estimated.")
FACTOR_SOURCE = "Illustrative defaults or user entries. Replace with documented facility intensities and applicable grid factor for local use."


def environmental_impact(released, reinvestment, factors=EnvironmentalFactors()):
    nonnegative(released, reinvestment, *asdict(factors).values())
    fractions = (reinvestment, factors.electricity_marginal_fraction, factors.water_marginal_fraction,
                 factors.waste_marginal_fraction)
    if any(value > 1 for value in fractions):
        raise ValueError("Reinvestment and marginal fractions must be between zero and one.")
    free = released * (1 - reinvestment)
    power = free * factors.electricity_kwh_per_bed_day * factors.electricity_marginal_fraction
    return {"released_bed_days": released, "reinvested_bed_days": released * reinvestment,
            "unallocated_bed_days": free, "electricity_kwh": power,
            "water_l": free * factors.water_l_per_bed_day * factors.water_marginal_fraction,
            "clinical_waste_kg": free * factors.clinical_waste_kg_per_bed_day * factors.waste_marginal_fraction,
            "electricity_emissions_kg_co2e": power * factors.electricity_kg_co2e_per_kwh}


def environmental_record(capacity, reinvestment, factors):
    released = capacity["calculated_outcomes"]["bed_days_released"]
    return scenario_record("Environmental impact · " + capacity["title"], capacity["data_year"],
                           {"capacity_scenario_id": capacity["scenario_id"], "released_bed_days": released,
                            "capacity_inputs": capacity["dataset_inputs"], "capacity_assumptions": capacity["assumptions"]},
                           {**asdict(factors), "reinvestment_fraction": reinvestment},
                           environmental_impact(released, reinvestment, factors), formulas=FORMULAS,
                           limitations=LIMITS, sources={**SOURCES, "conversion factors": FACTOR_SOURCE}, units=UNITS)

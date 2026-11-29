from dataclasses import dataclass, field
from typing import Any

import pandas as pd


MEASURED = "Measured"
MODEL = "Model estimate"
SCENARIO = "Scenario projection"
REPRODUCE = "python -m src.legacy_phase1"
PERF_SOURCE = "fact_health_performance.csv, health_system.csv, country.csv, date.csv"
STAFF_SOURCE = "workforce.csv, health_system.csv, country.csv, date.csv"
LINKED_SOURCE = "fact_health_performance.csv, workforce.csv, health_system.csv, country.csv, date.csv"
COUNTRY_AGG = "Population-weighted regions within each country, then equal-country across countries"
REGION_AGG = "Equal-region observations at the stated time grain"
PERIOD = "2018 Q1–2024 Q4"


@dataclass(frozen=True)
class Claim:
    claim_id: str
    requirement_id: str
    finding_description: str
    calculated_value: Any
    unit: str
    evidence_tier: str
    formula: str
    dataset_source: str
    period: str
    filters: str
    aggregation_method: str
    n: int
    confidence_interval: Any
    assumptions: str
    limitations: str
    script_and_function: str
    reproduce_command: str = REPRODUCE
    validation_status: str = "Computed"


@dataclass
class Study:
    claims: list[Claim] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)

    def add(self, claim_id, requirement, description, value, unit, *, formula, source,
            period, filters, aggregation, n, function, tier=MEASURED, interval=None,
            assumptions="", limitations=""):
        self.claims.append(Claim(
            claim_id, requirement, description, value, unit, tier, formula, source, period, filters,
            aggregation, int(n), interval, assumptions, limitations, function,
        ))

    def save_table(self, name: str, table: pd.DataFrame) -> pd.DataFrame:
        self.tables[name] = table
        return table

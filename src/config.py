from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
DOCS = ROOT / "docs"
OUTPUT = ROOT / "outputs"
PHASE1B_OUTPUT = OUTPUT / "phase1b"
ASSETS = ROOT / "assets"
BRAND_NAME = "APEX HealthIQ"
BRAND_PALETTE = {"primary": "#FF6500", "text": "#17233B", "background": "#F8FAFC", "secondary": "#235AC8"}
SEED = 20261128

PHASES = {
    "Pre-Pandemic": ("2018 Q1", "2020 Q1"),
    "Acute Pandemic": ("2020 Q2", "2021 Q3"),
    "Recovery": ("2021 Q4", "2022 Q4"),
    "Post-Pandemic": ("2023 Q1", "2024 Q4"),
}
BASELINE = "Pre-Pandemic"
BRIEF_ANNUAL_BASELINE_YEAR = 2019
STUDY_START = PHASES[BASELINE][0]
STUDY_END = PHASES["Post-Pandemic"][1]
EXPECTED_QUARTERS = tuple(
    (year, quarter)
    for year in range(int(STUDY_START[:4]), int(STUDY_END[:4]) + 1)
    for quarter in range(1, 5)
    if STUDY_START <= f"{year} Q{quarter}" <= STUDY_END
)
SURGE_THRESHOLD = 85
SURGE_SENSITIVITY = (80, 85, 90)
FOOTER = (
    f"{BRAND_NAME} • Data Source: 10Alytics 2026 Synthetic Scenario (2018–2024) "
    "— Simulated figures for analytical evaluation."
)
CHART_CAPTION = "Source: 10Alytics Simulated Health Dataset (2018–2024)"
SYNTHETIC_EXPLANATION = (
    "The scenario covers 212 fictional health system regions in 32 countries. "
    "Country names and reference attributes are drawn from public sources. All performance, "
    "workforce and spending figures are simulated. The files contain no direct inventory, "
    "procurement, waste, energy, water or emissions measurements."
)

PERFORMANCE = {
    "beds_per_1000": "beds per 1,000 population",
    "icu_occupancy_pct": "%",
    "ed_4hr_pct": "%",
    "elective_wait_weeks": "weeks",
    "excess_mortality_per_100k": "quarterly deaths per 100,000 population",
    "mortality_per_1000": "annualized deaths per 1,000 population",
    "readmission_30d_pct": "%",
    "avg_length_of_stay_days": "days",
    "cardiovascular_prevalence_pct": "%",
    "diabetes_prevalence_pct": "%",
    "cancer_incidence_per_100k": "annualized diagnoses per 100,000 population",
    "respiratory_illness_pct": "%",
    "health_spend_per_capita_usd": "annualized USD per person",
}
WORKFORCE = {
    "doctors_per_1000": "doctors per 1,000 population",
    "nurses_per_1000": "nurses and midwives per 1,000 population",
    "vacancy_rate_pct": "%",
    "burnout_index": "index points",
    "international_recruit_pct": "%",
}
MEASUREMENT_UNITS = {
    **PERFORMANCE, **WORKFORCE, "population_millions": "million people",
    "population_thousands": "thousand people", "hospitals_count": "hospitals",
}

SCHEMAS = {
    "country.csv": (
        "country_id", "iso3", "country_name", "who_region", "income_group", "is_oecd_member",
        "is_eu_member", "healthcare_model", "population_millions",
    ),
    "date.csv": (
        "date_id", "quarter_start_date", "quarter_end_date", "year", "quarter", "year_quarter",
        "uk_fiscal_year", "pandemic_phase", "is_acute_pandemic",
    ),
    "health_system.csv": (
        "system_id", "country_id", "system_code", "system_name", "area_type",
        "population_thousands", "hospitals_count",
    ),
    "fact_health_performance.csv": ("perf_id", "system_id", "country_id", "date_id", *PERFORMANCE),
    "workforce.csv": ("workforce_id", "system_id", "country_id", "date_id", "survey_year", *WORKFORCE),
}
EXPECTED_SOURCE_ROWS = {
    "country.csv": 32, "date.csv": 28, "health_system.csv": 212,
    "fact_health_performance.csv": 5936, "workforce.csv": 1484,
}
NATURAL_KEYS = {
    "country.csv": ("iso3",),
    "date.csv": ("year", "quarter"),
    "health_system.csv": ("system_code",),
    "fact_health_performance.csv": ("system_id", "date_id"),
    "workforce.csv": ("system_id", "survey_year"),
}
INTEGER_COLUMNS = {
    "country_id", "date_id", "system_id", "workforce_id", "perf_id", "year", "quarter",
    "survey_year", "population_thousands", "hospitals_count",
}
BOOLEAN_COLUMNS = {"is_oecd_member", "is_eu_member", "is_acute_pandemic"}

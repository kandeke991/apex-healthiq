from pathlib import Path

from matplotlib import pyplot as plt

from .config import BRAND_PALETTE, PHASES
from .figures import STYLE, _acute, _disease, _elective, _save, _uk_eu, _workforce


FIGURE_TABLES = {
    "capacity.png": "quarterly_signals",
    "elective_recovery.png": "elective_recovery_quarters",
    "uk_eu.png": "uk_eu_annual",
    "workforce.png": "vacancy_burnout_points",
    "disease.png": "disease_by_who_region",
    "surge_sensitivity.png": "icu_surge_sensitivity",
    "elective_gap.png": "elective_recovery_rank",
    "outlier_metrics.png": "outlier_summary",
    "peak_timing.png": "signal_peak_timing",
}

FIGURE_COMPANIONS = {"workforce.png": ("workforce_annual",), "disease.png": ("cancer_by_income",)}
FIGURE_FILTERS = {
    "elective_gap.png": "The eight smallest and eight largest 2024 gaps to 2019.",
    "outlier_metrics.png": "The ten metrics with the most flags.",
}
METRIC_LABELS = {
    "health_spend_per_capita_usd": "Spending per person",
    "avg_length_of_stay_days": "Average length of stay",
    "beds_per_1000": "Beds per 1,000 people",
    "diabetes_prevalence_pct": "Recorded diabetes prevalence",
    "ed_4hr_pct": "ED within four hours",
    "elective_wait_weeks": "Elective wait",
    "readmission_30d_pct": "30-day readmissions",
    "excess_mortality_per_100k": "Quarterly excess mortality",
    "icu_occupancy_pct": "ICU occupancy",
    "mortality_per_1000": "Annualized all-cause mortality",
}


def _surges(tables, folder):
    table = tables["icu_surge_sensitivity"]
    palette = [BRAND_PALETTE["secondary"], BRAND_PALETTE["primary"], "#14796b", "#7251ad"]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    fig.subplots_adjust(left=.09, right=.96, top=.83, bottom=.24)
    for phase, color in zip(PHASES, palette, strict=True):
        rows = table[table["pandemic_phase"].eq(phase)].sort_values("threshold_pct")
        ax.plot(rows["threshold_pct"], 100 * rows["surge_proportion"], color=color,
                label=phase, marker="o", linewidth=2.3)
    ax.set(xlabel="ICU occupancy threshold (%)", ylabel="Region-quarters above threshold (%)",
           xticks=sorted(table["threshold_pct"].unique()))
    ax.legend()
    _save(fig, folder / "surge_sensitivity.png", "ICU surges under alternative occupancy thresholds")


def _wait_gap(tables, folder):
    table = tables["elective_recovery_rank"].sort_values("recovery_gap_weeks").reset_index(drop=True)
    plotted = table.iloc[sorted(set(range(8)) | set(range(len(table)-8, len(table))))].copy()
    colors = plotted["recovery_status"].map({"Near recovery": BRAND_PALETTE["secondary"],
                                             "No recovery": BRAND_PALETTE["primary"],
                                             "Full recovery": "#14796b"}).fillna("#64748b")
    fig, ax = plt.subplots(figsize=(9.8, 7.6))
    fig.subplots_adjust(left=.22, right=.98, top=.88, bottom=.21)
    ax.barh(plotted["country_name"], plotted["recovery_gap_weeks"], color=colors)
    ax.axvline(0, color="#17233b", linewidth=1)
    ax.set_xlabel("Elective wait in 2024 minus the 2019 average (weeks)")
    _save(fig, folder / "elective_gap.png", "Largest and smallest remaining elective wait gaps")


def _outliers(tables, folder):
    table = tables["outlier_summary"].query("dimension == 'metric'").nlargest(10, "flagged_metric_values")
    table = table.sort_values("flagged_metric_values")
    fig, ax = plt.subplots(figsize=(10, 5.8))
    fig.subplots_adjust(left=.33, right=.94, top=.86, bottom=.20)
    names = table["category"].map(METRIC_LABELS).fillna(table["category"].str.replace("_", " ").str.capitalize())
    bars = ax.barh(names, table["flagged_metric_values"], color=BRAND_PALETTE["secondary"])
    ax.bar_label(bars, padding=4)
    ax.margins(x=.13)
    ax.set_xlabel("Flagged metric values")
    _save(fig, folder / "outlier_metrics.png", "Metrics with the most outlier flags")


def _peaks(tables, folder):
    table = tables["signal_peak_timing"].sort_values("quarters_from_icu_peak")
    fig, ax = plt.subplots(figsize=(10, 5.2))
    fig.subplots_adjust(left=.25, right=.95, top=.85, bottom=.23)
    labels = table["signal"] + " (" + table["period"] + ")"
    colors = table["frequency"].map({"Quarterly": BRAND_PALETTE["secondary"], "Annual Q4": BRAND_PALETTE["primary"]})
    bars = ax.barh(labels, table["quarters_from_icu_peak"], color=colors)
    ax.bar_label(bars, padding=6)
    ax.margins(x=.15)
    ax.invert_yaxis()
    ax.set_xlabel("Quarters from the observed ICU occupancy peak")
    _save(fig, folder / "peak_timing.png", "Timing of the ICU, emergency, elective and workforce extremes")


def render_statistical_figures(tables, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(STYLE):
        for render in (_acute, _elective, _uk_eu, _workforce, _disease, _surges, _wait_gap, _outliers, _peaks):
            render(tables, folder)

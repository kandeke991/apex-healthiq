from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

from .aggregation_labels import FIGURE_WEIGHTS
from .analysis import BURNOUT, ED, ICU, VACANCY, WAIT
from .config import BRAND_PALETTE, CHART_CAPTION, FOOTER


INK = BRAND_PALETTE["text"]
MUTED = "#52617a"
ORANGE = BRAND_PALETTE["primary"]
BLUE = BRAND_PALETTE["secondary"]
PALETTE = [BLUE, ORANGE, "#14796b", "#7251ad", "#916219", "#ab3b62"]
STYLE = {
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.labelcolor": INK,
    "axes.titlecolor": INK,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.axisbelow": True,
    "axes.grid": True,
    "grid.color": "#dbe2ef",
    "grid.alpha": .65,
    "legend.frameon": False,
}


def _save(fig, target, title, projection=False):
    fig.suptitle(title, x=.07, ha="left", fontweight="bold", fontsize=16, color=INK)
    fig.text(.07, .076, CHART_CAPTION if not projection else
             "Scenario projection · Hypothetical inputs documented in src/scenario.py",
             color=MUTED, fontsize=8)
    fig.text(.07, .036, FOOTER, color=MUTED, fontsize=7)
    if target.name in FIGURE_WEIGHTS:
        fig.text(.07, .113, FIGURE_WEIGHTS[target.name], color=MUTED, fontsize=8)
    fig.savefig(target, dpi=140, facecolor="white", metadata={"Software": "APEX HealthIQ"})
    plt.close(fig)


def _lines(ax, table, group, x, y, label):
    for color, (name, rows) in zip(PALETTE, table.groupby(group, sort=True)):
        ax.plot(rows[x], rows[y], linewidth=2, color=color, label=name, marker="o", markersize=3)
    ax.set_ylabel(label)
    ax.grid(axis="x", visible=False)


def _acute(tables, folder):
    series = tables["quarterly_signals"]
    fig, ax = plt.subplots(figsize=(10, 4.6))
    fig.subplots_adjust(left=.08, right=.97, top=.85, bottom=.26)
    for metric, color, label in [(ICU, ORANGE, "ICU occupancy"), (ED, BLUE, "ED within four hours")]:
        ax.plot(range(len(series)), series[metric], linewidth=2.6, color=color, label=label)
    positions = series.index[series["pandemic_phase"] == "Acute Pandemic"]
    ax.axvspan(positions.min() - .5, positions.max() + .5, color="#fce9d9", zorder=0, label="Acute phase")
    ticks = list(range(0, len(series), 4)) + [len(series) - 1]
    ax.set_xticks(ticks, series.iloc[ticks]["year_quarter"])
    ax.set_ylabel("Percent")
    ax.legend(loc="lower left", ncols=3, fontsize=9)
    _save(fig, folder / "capacity.png", "ICU occupancy and emergency department performance")


def _elective(tables, folder):
    fig, ax = plt.subplots(figsize=(10, 4.7))
    fig.subplots_adjust(left=.08, right=.97, top=.83, bottom=.29)
    _lines(ax, tables["elective_recovery_quarters"], "country_name", "year_quarter", WAIT, "Weeks")
    ax.tick_params(axis="x", labelrotation=40)
    ax.legend(loc="upper right", ncols=2)
    _save(fig, folder / "elective_recovery.png", "Elective waits in the five comparison countries")


def _uk_eu(tables, folder):
    series = tables["uk_eu_annual"]
    panels = [
        ("uk_wait_weeks", "eu_wait_weeks", "Elective waits", "Weeks"),
        ("uk_spend_usd", "eu_spend_usd", "Health spending", "Annualized USD per person"),
        ("uk_vacancy_pct", "eu_vacancy_pct", "Staff vacancies", "Percent"),
    ]
    fig, axes = plt.subplots(1, len(panels), figsize=(13, 4.9))
    fig.subplots_adjust(left=.07, right=.98, top=.78, bottom=.23, wspace=.43)
    for ax, (uk, eu, title, ylabel) in zip(axes, panels, strict=True):
        ax.plot(series["year"], series[uk], color=ORANGE, marker="o", label="United Kingdom")
        ax.plot(series["year"], series[eu], color=BLUE, marker="o", label="EU members")
        if uk == "uk_wait_weeks":
            ax.axhline(series.loc[series["year"].eq(2019), uk].iloc[0], color=MUTED, linestyle="--",
                       linewidth=1, label="UK 2019 level")
        ax.set(title=title, ylabel=ylabel, xticks=[2018, 2020, 2022, 2024])
    axes[0].legend(fontsize=8)
    _save(fig, folder / "uk_eu.png", "United Kingdom and EU comparisons")


def _workforce(tables, folder):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.9), gridspec_kw={"width_ratios": [2, 1]})
    fig.subplots_adjust(left=.08, right=.98, top=.80, bottom=.24, wspace=.35)
    scatter, line = axes
    for color, (label, peer) in zip(PALETTE, tables["vacancy_burnout_points"].groupby("income_group")):
        scatter.scatter(peer[VACANCY], peer[BURNOUT], color=color, label=label, s=14, alpha=.37, linewidths=0)
    scatter.set(xlabel="Vacant funded clinical posts (%)", ylabel="Burnout index (0–100)")
    scatter.legend(loc="lower right", fontsize=8)
    burnout = tables["workforce_annual"]
    line.plot(burnout["year"], burnout[BURNOUT], color=BLUE, marker="o")
    peak = burnout.loc[burnout[BURNOUT].idxmax()]
    line.scatter([peak["year"]], [peak[BURNOUT]], color=ORANGE, s=65, zorder=3)
    line.set(title="Annual Q4 survey mean", ylabel="Burnout index", xticks=[2018, 2020, 2022, 2024])
    _save(fig, folder / "workforce.png", "Vacancies and burnout across region-year surveys")


def _disease(tables, folder):
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.6))
    fig.subplots_adjust(left=.08, right=.98, top=.79, bottom=.34, wspace=.46)
    regional = tables["disease_by_who_region"]
    _lines(axes[0], regional, "who_region", "year", "cardiovascular_prevalence_pct", "Recorded prevalence (%)")
    _lines(axes[1], regional, "who_region", "year", "diabetes_prevalence_pct", "Recorded prevalence (%)")
    _lines(axes[2], tables["cancer_by_income"], "income_group", "year", "cancer_incidence_per_100k",
           "Annualized diagnoses per 100,000")
    axes[0].set_title("Cardiovascular disease")
    axes[1].set_title("Diabetes")
    axes[2].set_title("Cancer incidence")
    for ax in axes:
        ax.set_xticks([2018, 2020, 2022, 2024])
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, fontsize=8, ncols=3, loc="lower left", bbox_to_anchor=(.067, .13))
    axes[2].legend(fontsize=8)
    _save(fig, folder / "disease.png", "Long-running recorded disease trends")


def _scenario(tables, folder):
    series = tables["resource_scenario"]
    panels = [
        ("receiver_stockout_days", "Supply availability", "Stockout days"),
        ("expired_packs", "Stock wastage", "Expired packs"),
        ("purchased_packs", "Procurement", "Packs purchased"),
        ("discarded_pack_mass_kg", "Discarded material", "Gross mass (kg)"),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(13, 4.9))
    fig.subplots_adjust(left=.07, right=.98, top=.77, bottom=.25, wspace=.5)
    for ax, (metric, label, unit) in zip(axes, panels, strict=True):
        bars = ax.bar(["Order only", "Transfer\n+ order"], series[metric], color=[MUTED, ORANGE], width=.64)
        ax.bar_label(bars, padding=4, fmt="%g", color=INK)
        ax.set(title=label, ylabel=unit)
        ax.set_ylim(0, max(series[metric].max() * 1.2, 1))
    _save(fig, folder / "resource_scenario.png", "Two-hospital procurement and waste simulation", projection=True)


def render_figures(tables, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with plt.rc_context(STYLE):
        for render in (_acute, _elective, _uk_eu, _workforce, _disease, _scenario):
            render(tables, folder)

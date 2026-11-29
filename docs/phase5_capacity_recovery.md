# Phase 5 capacity recovery

Open **Capacity Recovery Engine** from the Streamlit sidebar. The default account uses the latest aligned annual performance and workforce data, the population-weighted country benchmarks, and the primary regional CSI from Phase 4. Each estimate is a hypothetical 365-day projection on the challenge dataset.

Phase 6 changed the default to 25% of the peer gap and added 50%, 75% and 100% presets. The full-attainment result recorded below is now the exploratory upper bound. See the [current methodology and default results](phase6_sustainability.md).

## Default cohort and matrix

For each region and measure, take the median of the country estimates in the same income group and year, excluding the region's own country. Each peer country has one vote after population-weighting its regions. This median defines the scenario target, and Phase 1's published resource-pressure comparisons retain their equal-country mean. The default scenario uses the 75th percentile of positive stay gaps with linear interpolation and includes ties. The target is the peer median, capped at the current stay. The occupancy assumption is 80% for general hospital beds.

The matrix compares CSI with the share of occupied bed-days the default target could release. High strain starts at the 75th percentile of all eligible CSI scores. High opportunity starts at the 75th percentile of positive improvement percentages. These cutoffs are calculated once across the full eligible panel for the latest year. The country filter changes the displayed regions. The review table ranks regions by absolute released bed-days.

| Matrix class | Strain | Capacity opportunity |
| --- | --- | --- |
| Priority Review | High | High |
| Investigate | High | Lower |
| Optimize | Lower | High |
| Monitor | Lower | Lower |

Recommended review areas use deterministic comparisons with peer medians for vacancy, burnout, stay length, elective waits, four-hour ED performance, and bed density. A separate flag marks higher stays and higher readmissions. This flag prioritizes quality review alongside discharge coordination, case mix, and practical barriers to safe discharge. Recommendations identify investigation questions. They estimate no causal effects.

## Original full-attainment calculation

The 2024 panel includes 212 eligible regions. Of 102 positive length-of-stay gaps, 28 met the 2.103-day cutoff, including ties at the threshold. The selected regions represent seven countries and 20 also have above-peer readmissions. At 80% assumed occupancy, the formulas yield 1,206,908,623 released bed-days, or 51.56% of the selected cohort's baseline occupied bed-days. That is 3,306,599 equivalent occupied beds, or 4,133,249 bed equivalents at 80% occupancy. Closing half the gap yields 603,454,312 annual bed-days. Full reinvestment yields a separate estimate of 224,117,603 additional admissions. About 69% of the projected release comes from fictional regions in China. The large totals reflect the cohort's population scale, full benchmark attainment and, in the reinvestment case, the assumed use of all released bed-days.

The matrix cutoff is 69.87 CSI points and 23.07% potential improvement. Four regions fall in Priority Review: China Region 04, France Regions 07 and 08, and Kenya Region 01. China Region 04 and France Region 07 also have above-peer readmissions.

## Capacity accounting

Let B be beds per 1,000 multiplied by population in thousands, o the assumed general occupancy fraction, L the annual average stay, T the target stay, and A the number of added beds.

| Quantity | Formula |
| --- | --- |
| Baseline occupied bed-days | B × o × 365 |
| Theoretical annual admissions | B × o × 365 ÷ L |
| Potential release at fixed volume | Baseline admissions × max(0, L − T) |
| Equivalent occupied beds | Released bed-days ÷ 365 |
| Equivalent bed capacity | Released bed-days ÷ (365 × o), when o is positive |
| Additional admissions with reinvestment | Released bed-days ÷ T |
| Expansion admissions at current stay | (B + A) × o × 365 ÷ L |
| Bed-day improvement | 100 × released bed-days ÷ baseline occupied bed-days |
| Throughput improvement | 100 × additional admissions ÷ baseline admissions |

The existing-performance and peer-improvement comparisons use the same estimated admissions. Peer improvement uses fewer bed-days for that same volume. The full-reinvestment case reuses the released bed-days and leaves zero unallocated release. Expansion is modeled as a separate approach at the original stay length. The displayed approaches are alternatives. Additional staffing, start-up delays, case mix changes, cost savings, readmission changes, and operating expenses have no modeled effect. Optional total intervention costs are user-entered context only and require a common time basis. Percentage measures with zero baseline denominators are unavailable.

## Reproduction and evidence

Run `streamlit run app.py` from the project folder. Open the engine to reproduce the default scenario and download its cohort. In **Evidence Inspector**, open **Scenario projections** and select the default record to download its complete calculation. Configured calculations can be saved to the session ledger and exported as CSV or JSON. The content-based scenario ID binds the inputs, assumptions, formulas and outputs. The published Claim Ledger stays independent of session projections.

Run `python -m pytest -q tests/test_phase5.py` to check representative calculations, the default cohort and UI behavior. Run `python -m pytest -q` for the complete suite.

## Interpretation

General hospital occupancy, admissions and patient demand are absent from the data. The occupancy input refers to all hospital beds and is independent of observed ICU occupancy. Estimated beds inherit the synthetic populations and bed densities. The peer median represents a comparison point. Some regions may have substantively different populations, case mix, demand, availability of step-down services and discharge needs. Preserve medically necessary stays. The calculated opportunities are for strategic planning.

Capacity intervention questions support BR-25. The official item also covers broader scenario recommendations, including later supply and sustainability work, so it remains pending in the unified brief checklist. Phase 5 adds no procurement, supply or environmental scenario outputs.

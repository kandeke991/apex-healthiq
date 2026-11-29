# Phase 7 verification and release readiness

The application is prepared for a local competition demonstration. The public release gate is organizer confirmation covering redistribution of raw challenge files and derived data. The supplied documentation identifies synthetic source data and an analytical competition purpose. It contains no redistribution grant. The public organizer pages available during the review also did not establish a dataset license. [Hackathon page](https://www.10alytics.io/hackathon) · [Organizer terms](https://www.10alytics.io/terms)

## Analytical audit

| Area | Independent check | Result |
| --- | --- | --- |
| Historical evidence | Phase 1 independent recomputation and reconciled exports | Rebuilt the 37 Phase 1 claims and five executive findings. |
| CSI | Recomputed UK weighted score, fixed normalization and regional rank correlation | Contributions reconcile with the annual composite. The highest 2024 country score is 81.7/100. |
| HRI | Rebuilt ICU baseline and 2024 recovery for the UK, tested zero baseline gaps and reconciled elective classes | The 2024 elective comparison contains zero full recoveries against 2019. |
| REI | Independently checked residual MAE, RMSE, bias and out-of-time estimates with altered holdout outcomes | Weak low-income 2024 fit uses descriptive peer comparisons in the interface. |
| Forecasts | Recomputed MAE and interval coverage from the stored 2024 rows and checked dated workforce feature availability | Wait, ED and ICU MAE gains over persistence remain about 0.3%, 0% and 3.9%. |
| Capacity and priority matrix | Independently rebuilt cohort totals from population, beds, stay lengths and occupancy, then checked quartiles and the four matrix classes | The 25% default projects 301.7 million bed-days across 28 fictional regions. |
| Environmental projections | Checked unit multiplications and allocations at zero, partial and full reinvestment | Full reinvestment leaves zero unallocated bed-days and zero modeled reductions. |
| Procurement | Checked day-level receipts, expiry, transfer safeguards and network conservation | The illustrative transfer changes receiver stockout days from 2 to 0. |

The staged rebuild matched 21 canonical Phase 1 and Phase 4 evidence artifacts byte-for-byte. The default-scenario JSON and executive briefing reproduced byte-for-byte in the same staging folder. All 123 pre-existing data and evidence artifacts matched their initial hashes.

## Application changes and checks

- Added an executive recommendation to start with a small discharge and elective-access pilot, five verified discoveries, supporting claims and a Markdown export.
- Added a dedicated Claim ID filter, deep links, filtered Markdown reports, and model validation tables. The scenario ledger retains separate evidence classifications and JSON downloads.
- Grouped methodology into 11 expandable sections. Repository-only paths appear as reference text, and direct claim links open their evidence.
- Improved sidebar wrapping, focus indication and text contrast. The initial muted-on-slate text contrast measured 4.34:1 and the replacement measures 4.94:1. The main orange link color on white measures 6.30:1. Reduced-motion mode disables the added transitions and animations.
- Verified the briefing and evidence workflows with automated Streamlit tests and browser checks. The exact test command was `python -m pytest -q`. See the run summary below.

## Run summary

```text
129 passed, 6 subtests passed in 214.68s (0:03:34)
```

Chrome rendered all 13 destinations at 1,440, 768 and 390 pixels. Interactive checks covered the welcome CTA, executive reset and briefing export, country comparison and export, the elective-recovery empty state, workforce scope, weak-fit REI behavior, forecast accuracy labels, the 25% capacity default and 75% preset, full environmental reinvestment, and the procurement comparison. The Evidence Inspector checks followed an actual claim link, changed the Claim ID filter, and downloaded both a filtered report and a scenario record.

Direct page loads logged initial 404 responses for Streamlit health and host configuration requests under the page path. The root endpoints returned 200 and all pages rendered successfully.

The welcome page reached a rendered state in roughly 17 seconds on the first browser run and approximately 5 seconds on a later run. A relocated copy in a folder with spaces rendered Welcome, Global Intelligence with its local map, the Capacity Recovery Engine and Sustainability and Procurement. Its first render took about 53 seconds during concurrent checks. These are observations from the Windows test environment. The release has no production load benchmark or separate macOS/Linux runtime test.

## Security and performance review

The UI validates scenario inputs and only accepts numeric entries for deliveries and environmental factors. Query strings select known claim IDs, and filters only search server-side evidence. Custom HTML that contains dynamic text escapes its values. No file upload or patient-record collection is part of the app. Detailed app exceptions are hidden in the client. A path-only source and configuration scan found no matching credentials or private key files.

The 11 direct dependency pins match the development environment, and `python -m pip check` reported no broken requirements. A version-specific PyPI advisory lookup completed for all 59 installed Python packages with zero returned active advisories. This is a package advisory check and a scoped application review. [Python Packaging Advisory Database](https://github.com/pypa/advisory-database)

The app reads recorded evidence and model tables with revision-aware caches. The same default capacity cohort calculation is cached across the executive, evidence, and decision workspaces. All trained models are generated outside the UI. The world geometry is bundled locally. App source paths are based on the project root, and no machine-bound paths were found in the 67 application Python files reviewed.

## Competition handoff

The [briefing](../outputs/phase7/executive_briefing.md), [default scenario records](../outputs/phase7/default_scenarios.json), and [official brief audit](phase7_brief_compliance.md) are ready to support the final report and judging materials. Phase 8 covers final report layout, the presentation and demo package, the organizer submission, and distribution clearance. The results describe synthetic data and conditional scenarios. Real deployment in healthcare operations would require observed facility data and locally validated assumptions.

## Targeted follow-up

The shared card style adds a 7-pixel lift, 1.02 scale and 280 ms transition to KPI, result and feature cards, plus selected recommendations. The card slot stays fixed and gives the surface clearance from preceding text. The lift runs on a fine pointer with hover support and a standard motion preference. Open recommendation panels stay fixed.

The Capacity Recovery Engine offers custom whole percentages from 0% to 100%, gives a clear zero-release state and highlights a country when it accounts for over half of the projected release. The 25% published scenario still projects about 301.7 million theoretical annual bed-days across 28 fictional regions. The low-income REI view still uses descriptive peer comparisons, and forecast captions state the direction of the held-out error difference from persistence.

The [development rules](../AGENTS.md) were restored directly from the supplied rules attachment. The separate project blueprint remains unavailable.

The follow-up suite reported `130 passed, 6 subtests passed in 1201.51s (0:20:01)`, and `python -m pip check` reported no broken requirements. The staged Phase 1, Phase 4 and scenario rebuild matched 23 published files byte-for-byte. Chrome checked all 13 destinations at 320, 390, 768, 1024 and 1440 pixels after layout settled. The final CSS checks covered lifts and smooth returns across card types, a nested-card probe, the Welcome feature link, open recommendation controls, touch-only input and reduced motion. Global Intelligence briefly reported the prior width during a live resize and reflowed to fit the narrow viewport.

## Screenshots

- [Welcome](../screenshots/phase7-welcome.png) · [Executive Dashboard](../screenshots/phase7-executive-dashboard.png) · [Global Intelligence](../screenshots/phase7-global-intelligence.png)
- [Capacity and Recovery](../screenshots/phase7-capacity-and-recovery.png) · [Workforce Intelligence](../screenshots/phase7-workforce-intelligence.png) · [Resource Efficiency](../screenshots/phase7-resource-efficiency.png) · [Disease Intelligence](../screenshots/phase7-disease-intelligence.png)
- [Predictive Intelligence](../screenshots/phase7-predictive-intelligence.png) · [Capacity Recovery Engine](../screenshots/phase7-capacity-recovery-engine.png) · [Sustainability and Procurement](../screenshots/phase7-sustainability-and-procurement.png) · [Environmental impact](../screenshots/phase7-environmental-impact.png) · [Procurement planner](../screenshots/phase7-procurement-planner.png)
- [Evidence Inspector](../screenshots/phase7-evidence-inspector.png) · [Methodology](../screenshots/phase7-methodology.png) · [Model Confidence and Robustness](../screenshots/phase7-model-confidence.png)
- Welcome feature cards [before the hover refinement](../screenshots/card-hover-before.png) and [while hovered after the refinement](../screenshots/card-hover-after.png)

# Phase 6 sustainability and procurement

Open **Sustainability and Procurement** in Streamlit. Resource pressure uses the verified region-year outputs, including the count of quarters above the analytical ICU threshold, average stays, and 30-day readmissions. The historical reference is the mean of other same-income country estimates. Capacity projections use the median of those peer countries and keep the Phase 5 cohort and general occupancy assumption.

## Capacity correction

The engine defaults to 25% of the positive gap to the peer median. The cohort and selected-region controls offer 0%, 25%, 50%, 75%, and 100% presets and accept custom whole percentages across that range. The regional control also accepts a custom stay. Full benchmark attainment is an exploratory upper bound. The country contribution chart, CSV, and evidence records reconcile to the cohort calculation. The interface highlights any country accounting for over half of the projected release.

At 25% closure and 80% assumed occupancy, 28 regions release about 301.7 million theoretical annual bed-days, or 12.9% of their estimated occupied bed-days. The separate full-reinvestment case projects about 31.0 million additional admissions. China contributes 69.1% of the theoretical release through its fictional regions. Such scale reflects the regional population denominators and gap assumptions.

Where REI has nonpositive out-of-time R² or MAE at least as high as the training peer mean, the workspace displays descriptive peer data and fit diagnostics. In 2024 this applies to the low-income view. The published Phase 4 model artifacts remain available. Forecast results are reproduced from the same artifacts. Held-out MAE improvements are about 0.3% for waits, 0% for ED, and 3.9% for ICU occupancy.

## Environmental projections

Let R be annual bed-days released by the Capacity Recovery Engine and r the share reinvested. Unallocated bed-days are R × (1 − r). For electricity, water and clinical waste, multiply this result by the intensity per occupied bed-day and the corresponding marginal fraction. Electricity emissions equal saved kWh times the electricity factor in kg CO₂e/kWh.

| Input | Illustrative default | Unit |
| --- | ---: | --- |
| Electricity intensity | 20 | kWh per occupied bed-day |
| Water intensity | 200 | L per occupied bed-day |
| Clinical waste intensity | 1 | kg per occupied bed-day |
| Electricity emissions factor | 0.40 | kg CO₂e per kWh |
| Marginal electricity, water, and clinical waste fractions | 20%, 30%, 50% | Share of each intensity that changes |

These inputs are illustrative project assumptions. For facility use, source electricity and water from metering and utility records, clinical waste from weighed streams, and the electricity factor from a documented local or supplier grid factor for the appropriate year. Estimate marginal fractions separately from fixed consumption. The emissions result covers electricity only. Reinvestment of all released bed-days yields zero projected reductions under this accounting. The model excludes transport, fuels, downstream water and waste processes, and supply-chain emissions.

Under the illustrative defaults at fixed volume, the model produces 1.207 billion kWh, 18.104 billion L, 150.864 million kg of clinical waste, and 482.763 million kg CO₂e in conditional reductions. These are mathematical scenario outputs. There are no facility measurements of actual reductions.

## Procurement planner

The example models two hypothetical facilities and one generic packaged consumable. The receiver opens with 20 units, expects 10 units/day, has a four-day lead time, targets 10 units of safety stock, and expects a 10-unit receipt on day 6. Day 0 is the first day. Dated receipts arrive before demand. Stock expires before demand on the expiry day. The first-expiry-first-out allocator reuses the verified legacy inventory-consumption helper.

Opening units ÷ daily demand gives nominal coverage, with zero demand reported as unavailable. The reorder point is lead time × daily demand + safety stock. The planner simulates inventory and chooses the smallest whole order at lead time that meets all demand from arrival onward and leaves the target stock at the horizon. Earlier missed demand is counted separately. When the lead time extends outside the horizon, the app shows an unavailable order quantity for this horizon.

A transfer moves units at dispatch and arrives after transit. The transfer must come from an eligible dated lot with compatible handling, transport and storage. It must fit transport capacity and receiving-store headroom, be used before expiry, and preserve donor service and end-of-horizon reserve. A new order and a transfer are distinct transactions. Opening stock + received units reconciles to fulfilled, expired and ending stock across both facilities. Potential excess compares an entered proposed purchase with the recommended quantity at the same lead time. New cost = new units × unit cost + eligible transfer handling cost. Existing orders are excluded from incremental cost.

| Illustrative result | Purchase only | Transfer plus purchase |
| --- | ---: | ---: |
| Receiver stockout days | 2 | 0 |
| New units purchased | 60 | 30 |
| Expired units across both facilities | 60 | 10 |
| Conditional new cost | USD 195.00 | USD 117.50 |

The transfer in the demonstration is 50 units. Real use requires checking actual stock, product handling, expiry, demand variability and procurement constraints.

## Evidence and SDG 12

Evidence Inspector shows the default Phase 6 calculation records and user scenarios saved during the session. Each JSON record contains a content-derived ID, assumptions, sources, formulas, results and units. CSV downloads cover the plotted data. The measured and modeled Claim Ledger is independent of these projections.

The SDG page connects operational pressure and marginal savings to 12.2, lot screening and safe handling to 12.4, modeled stock expiry and clinical waste to 12.5, and traceable reporting to 12.6. These are feature-to-target mappings. [United Nations Goal 12 targets](https://sdgs.un.org/goals/goal12)

Run `python -m pytest -q` from the project folder and launch `streamlit run app.py`. The project checklist records BR-21, BR-22 and BR-23 as implemented through labelled scenario visualizations. BR-25 remains partial pending the final board-facing recommendations and submission package. Phase 1 reports preserve their phase-specific status.

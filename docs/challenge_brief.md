# Challenge: Healthcare Capacity, Supplies and Waste (Track 1: Health)

## 🎯 Your Role

You are a healthcare operations analyst advising a regional health authority. The board wants an evidence-led review of how its hospitals and clinics can serve more patients while keeping essential supplies available and cutting avoidable waste. Your report will be read by people who make procurement, capacity and sustainability decisions, so every finding needs a clear number behind it and a clear statement of how you measured it.

## The Scenario

How did health systems in 32 countries absorb the pandemic shock, and who recovered? The dataset follows fictional health system regions across 32 countries from 2018-01-01 to 2024-12-31, reported by calendar quarter, with an annual staff survey alongside. Countries carry real reference attributes (WHO region, World Bank income group, OECD and EU membership, population); every performance, workforce and spending figure is simulated for this scenario.

Every quarter is labelled with a scenario phase in date[pandemic_phase]:

- Pre-Pandemic: 2018 Q1 to 2020 Q1
- Acute Pandemic: 2020 Q2 to 2021 Q3
- Recovery: 2021 Q4 to 2022 Q4
- Post-Pandemic: 2023 Q1 to 2024 Q4

## Dataset Overview

- Dimensions: 3 dimension tables
- country: 32 rows, one per country, with iso3, country_name, who_region, income_group, is_oecd_member, is_eu_member, healthcare_model and population_millions. healthcare_model is a simplified, editorial label.
- date: 28 rows, one per calendar quarter, with quarter_start_date, quarter_end_date, year, quarter, year_quarter, uk_fiscal_year, pandemic_phase and is_acute_pandemic
- health_system: 212 rows, one per fictional health system region, with system_code, system_name, area_type, population_thousands and hospitals_count
- Facts: 2 tables
- health_performance: 5,936 rows, one per region per quarter (212 regions x 28 quarters)
- workforce: 1,484 rows, one per region per survey year (212 regions x 7 survey years, fieldwork in Q4)
- Currency: USD
- Scope: [start date] to [end date]

## How the Tables Relate

Both fact tables are at the centre of a star schema. Each fact row links to health_system on system_id, to country on country_id and to date on date_id. In workforce, date_id always points to Q4 of the survey_year.

health_system also carries country_id. Keep that relationship **inactive** in Power BI (or leave it out), because filtering a fact table through two paths to country makes the model ambiguous. The country on every fact row always matches the country of its region, so nothing is lost.

## Key Metrics

- health_performance (quarterly):
- beds_per_1000: Hospital beds per 1,000 population
- icu_occupancy_pct: Average share of intensive care beds occupied in the quarter
- ed_4hr_pct: Share of emergency department patients admitted, transferred or discharged within 4 hours
- elective_wait_weeks: Median wait for planned (elective) hospital treatment, in weeks
- excess_mortality_per_100k: Deaths in the quarter above the 2015 to 2019 expected level, per 100,000 people; can be negative
- mortality_per_1000: All-cause death rate, annualised, per 1,000 people. A crude all-age rate, not age-standardised, so countries with older populations show higher values
- readmission_30d_pct: Share of discharged patients readmitted as an emergency within 30 days
- avg_length_of_stay_days: Average inpatient length of stay in days
- cardiovascular_prevalence_pct: Share of the population with recorded cardiovascular disease. A crude all-age rate, not age-standardised, so countries with older populations show higher values
- diabetes_prevalence_pct: Share of adults aged 20 to 79 with diabetes, age-adjusted (comparative prevalence), so unlike the other prevalence and incidence columns it is not driven by population age
- cancer_incidence_per_100k: Recorded new cancer diagnoses, annualised, per 100,000 people. A crude all-age rate, not age-standardised, so countries with older populations show higher values
- respiratory_illness_pct: Share of the population with a recorded consultation for a respiratory illness in the quarter, including COVID-19
- health_spend_per_capita_usd: Current health spending per person, annualised, in US dollars

Note on excess_mortality_per_100k: for 2022 to 2024, each country's yearly level is centred on published estimates (sources in README.md); the 2024 values are estimates, because only part of 2024 had been observed when they were published. It is a crude rate per 100,000 people, not age-standardised.

- workforce (annual survey):
- doctors_per_1000: Practising doctors per 1,000 population
- nurses_per_1000: Practising nurses and midwives per 1,000 population
- vacancy_rate_pct: Funded clinical posts vacant at survey date, percent
- burnout_index: Staff burnout index from the annual survey, 0 (none) to 100 (severe)
- international_recruit_pct: Share of practising doctors trained abroad

## 🔍 Analysis Areas

Each area below tells you where to look and which cut to start from. It does not tell you what you will find or how big it is: finding the pattern and measuring it is the challenge.

### The pandemic shock in acute care

Compare ICU occupancy before and during the acute pandemic phase, and see how the change differs by country. Track emergency department 4-hour performance quarter by quarter and find when it fell furthest. Follow recorded respiratory illness through the pandemic phases, including whether and when it returned to its earlier level.

### The elective backlog and who recovered

Compare elective waiting times in 2019 and 2021, overall and country by country, and count how many countries moved by a similar amount. In this scenario, follow elective waits in Sweden, Norway, Denmark, Finland and Germany after 2021, quarter by quarter. In this scenario, compare United Kingdom elective waits with their 2019 level and with the EU member countries, year by year.

### Health spending

In this scenario, compare health spending per person in the United Kingdom with the EU member countries. Look at the average across the whole period as well as year by year.

### The workforce under strain

Follow the staff burnout index year by year, and identify its peak. Plot vacancy rates against burnout for every region and survey year, and describe the relationship. In this scenario, compare staff vacancy rates in the United Kingdom with the EU member countries. In this scenario, compare how burnout changed after 2022 in the United Kingdom and in the other high-income countries.

### Long-running disease trends

Look at the trend in recorded cardiovascular disease in each WHO region. Look at the trend in recorded diabetes in each WHO region. In this scenario, compare the trend in recorded cancer incidence in high-income and low-income countries, and think about what "recorded" means when you explain it.

Not every metric moves with the pandemic, and not every pair of metrics is related. If you test for a pattern and do not find one, saying so clearly, with the cut you used, is a valid finding.

## ❓ Guiding Questions

- Use these questions to structure your analysis. They are starting points: feel free to explore further.

## 📋 Deliverables

Create a professional analytical report that includes:

- Executive summary: three to five key findings, each with the number you measured, and a headline recommendation for the board
- Detailed analysis: visualisations covering capacity, supply availability, wastage and procurement, and environmental impact, each labelled with the synthetic data footer
- Method notes: the measures, filters and periods behind each headline number, including any derived formulas
- Actionable insights: recommendations framed for this scenario, with caveats where the data cannot show a cause

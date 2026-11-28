# Where starting salaries come from (`data/manual/salary_base.csv`)

The app needs a starting salary per firm and service line. It uses the midpoint of `salary_low` and
`salary_high`, scaled by the metro's BLS wage ratio. We keep Audit, Tax and Advisory as separate rows.
(Audit and Tax differ by only $0-3k per firm in the survey, so one pooled `Audit & Tax` row would also
work: the app accepts it once the `base_salary` change on the `salary-audit-tax` branch is merged, and an
exact `Audit` or `Tax` row always wins over it.)

## What we tried (Nov 2026)
| Source | Result |
| --- | --- |
| WageScape job postings (already in the repo) | 57% of postings have a salary, but the role labels are mostly managers and cannot separate entry-level audit or tax. Not usable. |
| DOL H-1B filings (FY2026 Q4, `ingest/18_h1b_wages.py`) | 3,287 Big 4 filings, only 123 entry-level; audit & tax 12 filings in total. Big 4 firms mostly sponsor senior roles. Only Deloitte and EY advisory were big enough. Not usable for audit or tax. |
| **Crowd-sourced Big 4 salary survey** (`ingest/19_salary_survey.py`) | 22,237 self-reported responses, 3,295 US Big 4 entry-level answers. Every firm x line has at least 25 answers. **Used.** |

## How the survey numbers are built
US, USD, Deloitte / PwC / EY / KPMG, level "Staff / Accountant / Analyst / Associate", at most 1 year of
experience, salary $40,000-$160,000. Audit and Tax are separate; Consulting, Financial Advisory and Risk
are Advisory. We use entry year 2025 or later; where a firm x line has fewer than 25 answers there we
widen to 2024 or later (the window used is saved in `salary_survey_entry.parquet`). `salary_low` and
`salary_high` are the 25th and 75th percentiles, so the app's midpoint is close to the median.

## Caveats (say these in the write-up)
- **Self-reported and unverified.** Anyone can type anything; people who answer are not a random sample.
- **The team confirmed the survey is fine to use** (Nov 2026), but who runs it is not recorded here. Add
  the owner's name from the sheet's own description before it goes in a deliverable; the sheet link is
  in the `source_url` column of `salary_base.csv`.
- **Skews to large metros** (about 57% of the 2024+ Audit and Tax answers are from the two highest
  cost-of-living tiers), so the national base may run a little high before the app's metro scaling. The
  median was about $69,000 in the lowest tier and about $84,000 in the highest.
- **Pay is rising fast:** the survey's pooled Audit-and-Tax median was about $63,500 for 2021 entrants and
  about $83,000 for 2026 entrants, so re-run the step when the sheet gets new answers.
- **Some firm x line medians rest on 25-40 answers** (Deloitte tax 33, PwC tax 38, and EY, KPMG and PwC
  advisory): treat them as rough. The audit-vs-tax gap is within noise for three of four firms (KPMG tax
  may run about $3k higher), so do not read much into small differences between the two.
- The sheet also has gender and ethnicity columns. We do not use them. The raw rows are not committed to
  this public repo; only the aggregates are.
- Separate Audit and Tax rows work with the app as it is on `main`; no other change is needed.

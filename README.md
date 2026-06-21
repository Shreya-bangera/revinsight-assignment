# RevInsight Store Staffing Advisor

## What this script does

`revinsight_advisor.py` reads a monthly sales-by-salesperson CSV file,
detects the store's seasonal sales cycle, projects the next 6 months of
revenue, and recommends whether to replace a recently resigned staff
member — with full step-by-step gross margin calculations.

It can be used monthly (upload the latest CSV each month) and works for
any store owner, not just this specific store.

---

## Requirements

- Python 3.9+
- pandas
- numpy

Install dependencies:
```
pip install pandas numpy
```

---

## How to run

```
python revinsight_advisor.py <path_to_csv>
```

Example:
```
python revinsight_advisor.py data/RevI-Test.csv
```

---

## Expected CSV format

| Column   | Description                                      |
|----------|--------------------------------------------------|
| Month    | Integer month number (1, 2, 3, ...)              |
| Sales    | Total store sales that month                     |
| sale sp1 | Salesperson 1's sales (0 if not employed)        |
| sale sp2 | Salesperson 2's sales (0 if not employed)        |
| ...      | Any number of salesperson columns                |

- Salesperson columns must start with `sale sp` (case-insensitive match
  on the `sale sp` prefix).
- A value of 0 means the person was not employed that month.
- Months must be sequential starting from 1.

---

## Financial parameters (editable in script)

| Parameter        | Default | Meaning                              |
|------------------|---------|--------------------------------------|
| SALARY_PER_HEAD  | 3       | Fixed monthly salary per salesperson |
| COMMISSION_RATE  | 0.05    | Commission as % of individual sales  |
| GROSS_MARGIN_PCT | 0.50    | Gross margin % on sales revenue      |

Edit lines 22-24 in `revinsight_advisor.py` to change these.

---

## Output explained

1. **Data summary** — months loaded, staff count, who resigned.
2. **Cycle detection** — automatically detects the seasonal period.
3. **6-month projection** — forecasted sales per month.
4. **Scenario analysis** — three scenarios with per-month GM breakdown:
   - A: Keep current headcount
   - B: Hire a replacement (+1 staff)
   - C: Drop weakest performer (-1 staff)
5. **Optimal headcount sweep** — GM at each staffing level.
6. **Recommendation** — plain-language decision with break-even logic.

---

## How to use monthly

1. After each month, append the new row to your CSV (or export a fresh
   CSV from your POS system with the same column format).
2. Run: `python revinsight_advisor.py your_latest_data.csv`
3. Read the RECOMMENDATION section at the bottom of the output.

---

## Files in this submission

| File                      | Description                          |
|---------------------------|--------------------------------------|
| revinsight_advisor.py     | Main Python script                   |
| RECOMMENDATION.txt        | Part 1: Full written recommendation  |
| README.md                 | This file                            |
| data/RevI-Test.csv        | Original data file                   |

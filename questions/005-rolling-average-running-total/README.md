# Q-005: Calculate a 7-day rolling average and a running total with window functions.

<!-- NAV:START -->
> **Prep pages:** [Data Analyst (DA)](../../prep/data-analyst.md) · [Data Scientist (DS)](../../prep/data-scientist.md) · [Data Engineer (DE)](../../prep/data-engineer.md)  
> **More SQL:** [← Q-003](../003-inner-vs-left-join/) · (latest) → · [all questions](../../README.md#prep-by-interview-type)
<!-- NAV:END -->

**Roles:** Analyst · Scientist · Engineer · **Topic:** SQL (window functions, frames) · **How often it's asked:** Tier 1. Window-function questions take #4, #5 and #9 in Dataford's frequency-ranked top-50 SQL list, the related "Employee Earnings" question in Exponent's data-engineering list has 76 candidate answers, and LearnSQL's article on SQL metrics from real interviews is also cited; sources are in [`questions.json`](../../questions.json).

---

## The 30-second answer

> "Both are aggregates with an OVER clause ordered by date. For the running total I use `SUM(amount) OVER (ORDER BY day ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)`, with a `PARTITION BY` if it should reset each month or per customer. For the rolling average I use `AVG(amount) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)`. The judgement call is that `ROWS` counts rows, not days. So before I trust it, I check there's exactly one row per day. If days with zero activity are simply missing, I build a date spine and fill them with zeros first. I also decide what to show for the first six days, when there isn't a full week yet."

## The deeper answer (what makes it a strong answer)

- **Ask about the grain first.** "One row per day or per transaction? Are zero days stored or missing?" A 7-row window is only a 7-day window if there's one row per calendar day, zeros included.
- **Write the frame explicitly.** With `ORDER BY` and no frame, the default is `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` (the SQL standard default, and documented by SQL Server). Under `RANGE`, rows with the same date are *peers* and share one running total. Spelling out `ROWS` makes the intent clear.
- **Handle the warm-up period.** For the first six days, `AVG` quietly averages fewer than seven values. Count the rows in the same window and return NULL until there are seven.
- **Know the dialect for date-based frames.** `RANGE BETWEEN INTERVAL '6' DAY PRECEDING AND CURRENT ROW` works in PostgreSQL 11+, MySQL 8, Oracle and DuckDB. SQL Server only allows `UNBOUNDED` and `CURRENT ROW` with `RANGE`, and BigQuery needs a numeric sort key (such as `UNIX_DATE(day)`). A date spine plus `ROWS` works everywhere.

## Example 1: bank (the classic version, with a warm-up period and a monthly reset)

**Scenario:** A (fictional) bank, Larkspur Bank, has a fraud team that asks: *"Fraud alerts jump every weekend. Show a 7-day average so we can see the real trend, plus a month-to-date total for the monthly report."*

**Data:** `alerts(alert_date, alerts)`, 14 made-up rows, one per day from Mon 26 Oct to Sun 8 Nov 2026, crossing a month boundary. **Code:** [`example.py`](example.py)

```sql
SELECT alert_date, alerts,
       CASE WHEN COUNT(*) OVER w7 = 7
            THEN ROUND(AVG(alerts) OVER w7, 2) END                     AS avg_7d,
       SUM(alerts) OVER (ORDER BY alert_date
                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total,
       SUM(alerts) OVER (PARTITION BY date_trunc('month', alert_date)
                         ORDER BY alert_date
                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS month_to_date
FROM alerts
WINDOW w7 AS (ORDER BY alert_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW);
```

**What it shows:**
- Daily alerts swing from **38 to 71**, but the full 7-day averages only move from **49.29 to 51.86**. The weekend spikes are smoothed out and a gentle rise is visible.
- Without the guard, 26 Oct shows an "average" of **41.0** built from **1 day**. With the `COUNT(*) = 7` guard it's NULL, and the first real average is **49.29** on 1 Nov.
- Month-to-date is **282** on 31 Oct and resets to **63** on 1 Nov, while the overall running total carries on to **345**. By 8 Nov the running total is **708** and month-to-date is **426**.

**Takeaway:** a running total is `SUM` over everything up to the current row, a rolling average is `AVG` over a fixed frame, and `PARTITION BY` decides when either one starts again.

## Example 2: council (the twist: missing days)

**Scenario:** A (fictional) council, Ashby Vale Council, asks: *"What's our 7-day average of missed-bin reports?"* The `daily_reports` table was built with `GROUP BY reported_on` on the reports log, so days with **zero** reports have no row at all.

**Data:** `daily_reports(report_date, reports)`, 10 made-up rows covering 14 calendar days (2 to 15 Nov 2026). Four zero days (7, 8, 11 and 14 Nov) are missing.

```sql
-- C) the fix: a date spine, zeros for missing days, then the same ROWS frame
WITH spine AS (SELECT CAST(d AS DATE) AS report_date
               FROM generate_series(DATE '2026-11-02', DATE '2026-11-15', INTERVAL 1 DAY) t(d)),
filled AS (
    SELECT s.report_date, COALESCE(r.reports, 0) AS reports
    FROM spine s LEFT JOIN daily_reports r USING (report_date)
)
SELECT report_date, AVG(reports) OVER (ORDER BY report_date
                                       ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS avg_7d
FROM filled;
```

![Line chart: on 15 Nov the last-7-rows average is 10.86 and the RANGE average is 10.20, but the correct date-spine average is 7.29](chart_1.png)

The 7-day average for Sun 15 Nov (the true answer is 51 reports ÷ 7 days):

| Method | Window it actually uses | 7-day average |
|---|---|---:|
| A) `ROWS BETWEEN 6 PRECEDING` on the table | 7 rows back to 5 Nov, 11 calendar days | 10.86 |
| B) `RANGE BETWEEN INTERVAL 6 DAYS PRECEDING`, `AVG` | the right 7 days, but divided by 5 rows | 10.20 |
| **C) Date spine + `ROWS`** | **the right 7 days, divided by 7** | **7.29** |

**What it shows:**
- Only **10 of 14** calendar days have a row. The "last 7 rows" window on 15 Nov reaches back **11 calendar days**, and overstates the average by **49%**.
- A `RANGE` frame fixes *which* days are included, but `AVG` divides by the **5** rows it finds, not 7, so it still overstates by **40%**. `SUM(...) / 7.0` over the same frame gives the correct **7.29**, if you remember the zeros are missing.
- The running total is **105** on 15 Nov either way: missing zero days don't change a sum, they only break averages and counts.

**Takeaway:** the window functions are the easy part; the frame has to match what the business means by "7 days". Make the data one row per calendar day first (date spine, zeros filled), then `ROWS` gives the right answer in every dialect.

## Common wrong answers

1. **`AVG(x) OVER (ORDER BY day)` with no frame.** That's a running (cumulative) average from day one, not a 7-day average, because the default frame starts at `UNBOUNDED PRECEDING`.
2. **`ROWS BETWEEN 7 PRECEDING AND CURRENT ROW`.** That's 8 rows. Seven days including today is `6 PRECEDING`.
3. **Running the window over transaction-level rows.** "Last 7 rows" is then the last 7 transactions. Aggregate to one row per day first, then apply the window.
4. **Ignoring the first six days.** A 1-day "7-day average" misleads the reader.

## Follow-ups they'll ask

- **"Make the running total reset each month, or per customer."** Add `PARTITION BY date_trunc('month', day)` or `PARTITION BY customer_id`. The `ORDER BY` inside the window stays the same.
- **"Two rows share a date and the running total is the same on both. Why?"** The default `RANGE` frame treats rows with equal `ORDER BY` values as peers and includes them all. Use `ROWS` with a tie-breaker (for example `ORDER BY day, transaction_id`) or aggregate to one row per day first.
- **"How would you do this in pandas?"** `df.set_index('day').asfreq('D', fill_value=0)` builds the date spine, then `.rolling(7).mean()` and `.cumsum()`. `rolling('7D')` is time-based, which fixes the window but, like `RANGE`, divides by the rows present.
- **"How does it perform on a billion rows?"** The engine sorts by the partition and order keys. In Spark, a window with no `PARTITION BY` moves all data onto one partition, so partition by region or customer where the question allows.

## Explain it to a non-technical person

> "A running total is like the odometer in a car: it just keeps adding up. A 7-day average is like asking 'how far did I drive per day this past week?', so it slides forward one day at a time. The catch is that if some days are missing from the logbook, I have to write them in as zero before I divide by seven."

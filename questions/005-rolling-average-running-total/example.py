"""
Q-005: Calculate a 7-day rolling average and a running total with window functions.
Run: python example.py   (needs duckdb, pandas, matplotlib)

Example 1 (bank): made-up daily fraud alerts for a fictional bank, one row per day.
The classic version: AVG over the last 7 rows, a running total, a month-to-date total
that resets on the 1st, and what to do with the first six days (a partial window).

Example 2 (council): made-up daily missed-bin reports for a fictional council. The table
was built by GROUP BY on a reports log, so days with zero reports have no row at all.
"Last 7 rows" is no longer "last 7 days", and a RANGE frame over dates fixes the window
but still divides by the wrong number. A date spine with zeros is the fix.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import viz_style as vs  # noqa: E402

pd.set_option("display.width", 140)
con = duckdb.connect()


def ints(df, cols):
    """DuckDB returns SUM() of integers as a wide type; show whole numbers as ints."""
    for c in cols:
        df[c] = df[c].astype(int)
    return df


# ---------------------------------------------------------------------------
# Example 1 (bank): Larkspur Bank, daily card-fraud alerts, Mon 26 Oct - Sun 8 Nov 2026.
# Weekends run higher, which is why the fraud team wants a 7-day average.
# ---------------------------------------------------------------------------
alert_counts = [41, 38, 40, 44, 52, 67, 63,   # Mon 26 Oct .. Sun 1 Nov
                43, 39, 42, 47, 55, 71, 66]   # Mon 2 Nov .. Sun 8 Nov
alerts = pd.DataFrame({
    "alert_date": pd.date_range("2026-10-26", periods=14, freq="D").date,
    "alerts": alert_counts,
})
con.register("alerts", alerts)

bank = con.sql("""
    SELECT alert_date,
           alerts,
           COUNT(*)    OVER w7                       AS days_in_window,
           ROUND(AVG(alerts) OVER w7, 2)             AS avg_7d_naive,
           CASE WHEN COUNT(*) OVER w7 = 7
                THEN ROUND(AVG(alerts) OVER w7, 2) END AS avg_7d,
           SUM(alerts) OVER (ORDER BY alert_date
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total,
           SUM(alerts) OVER (PARTITION BY date_trunc('month', alert_date)
                             ORDER BY alert_date
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS month_to_date
    FROM alerts
    WINDOW w7 AS (ORDER BY alert_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
    ORDER BY alert_date
""").df()
bank = ints(bank, ["running_total", "month_to_date"])

print("== Example 1 (bank): 7-day rolling average, running total, month-to-date ==")
print(bank.to_string(index=False))


def row(df, col, d):
    return df.loc[pd.to_datetime(df[col]) == pd.Timestamp(d)].iloc[0]


r_26 = row(bank, "alert_date", "2026-10-26")
r_1 = row(bank, "alert_date", "2026-11-01")
r_31 = row(bank, "alert_date", "2026-10-31")
r_8 = row(bank, "alert_date", "2026-11-08")
print(f"\n26 Oct: naive 'average' = {r_26.avg_7d_naive} from {r_26.days_in_window} day(s); "
      f"guarded avg_7d = {'NULL' if pd.isna(r_26.avg_7d) else r_26.avg_7d}")
print(f"First full 7-day average: 1 Nov = {r_1.avg_7d}")
print(f"Daily alerts swing from {min(alert_counts)} to {max(alert_counts)}; "
      f"the full 7-day averages run {bank.avg_7d.min()} to {bank.avg_7d.max()}")
print(f"31 Oct month-to-date = {r_31.month_to_date}; 1 Nov month-to-date = {r_1.month_to_date} "
      f"(resets), running total on 1 Nov = {r_1.running_total}")
print(f"8 Nov: running total = {r_8.running_total}, month-to-date = {r_8.month_to_date}, "
      f"avg_7d = {r_8.avg_7d}")

# ---------------------------------------------------------------------------
# Example 2 (council): Ashby Vale Council, missed-bin reports, Mon 2 - Sun 15 Nov 2026.
# daily_reports came from SELECT reported_on, COUNT(*) ... GROUP BY reported_on,
# so the four days with zero reports (7, 8, 11 and 14 Nov) simply aren't there.
# ---------------------------------------------------------------------------
daily = pd.DataFrame(
    [("2026-11-02", 12), ("2026-11-03", 9), ("2026-11-04", 8), ("2026-11-05", 11),
     ("2026-11-06", 14), ("2026-11-09", 15), ("2026-11-10", 10), ("2026-11-12", 7),
     ("2026-11-13", 13), ("2026-11-15", 6)],
    columns=["report_date", "reports"],
)
daily["report_date"] = pd.to_datetime(daily.report_date).dt.date
con.register("daily_reports", daily)

# A) and B) straight on the gappy table
gappy = con.sql("""
    SELECT report_date, reports,
           MIN(report_date) OVER rows7                       AS rows_window_starts,
           COUNT(*)         OVER rows7                       AS rows_in_window,
           ROUND(AVG(reports) OVER rows7, 2)                 AS a_rows_avg,
           COUNT(*)         OVER range7                      AS days_with_rows,
           ROUND(AVG(reports) OVER range7, 2)                AS b_range_avg,
           ROUND(SUM(reports) OVER range7 / 7.0, 2)          AS b2_range_sum_div7,
           SUM(reports) OVER (ORDER BY report_date
                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total
    FROM daily_reports
    WINDOW rows7  AS (ORDER BY report_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW),
           range7 AS (ORDER BY report_date
                      RANGE BETWEEN INTERVAL 6 DAYS PRECEDING AND CURRENT ROW)
    ORDER BY report_date
""").df()
gappy = ints(gappy, ["running_total"])

# C) the fix: a date spine, LEFT JOIN, zeros for missing days, then the same ROWS frame
spine = con.sql("""
    WITH spine AS (
        SELECT CAST(d AS DATE) AS report_date
        FROM generate_series(DATE '2026-11-02', DATE '2026-11-15', INTERVAL 1 DAY) AS t(d)
    ),
    filled AS (
        SELECT s.report_date, COALESCE(r.reports, 0) AS reports
        FROM spine s
        LEFT JOIN daily_reports r USING (report_date)
    )
    SELECT report_date, reports,
           CASE WHEN COUNT(*) OVER w7 = 7
                THEN ROUND(AVG(reports) OVER w7, 2) END AS c_spine_avg,
           SUM(reports) OVER (ORDER BY report_date
                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_total
    FROM filled
    WINDOW w7 AS (ORDER BY report_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
    ORDER BY report_date
""").df()
spine = ints(spine, ["running_total"])

print("\n== Example 2 (council): straight on the table with missing days ==")
print(gappy.to_string(index=False))
print("\n== Example 2 (council): date spine with zeros filled in ==")
print(spine.to_string(index=False))

g15 = row(gappy, "report_date", "2026-11-15")
s15 = row(spine, "report_date", "2026-11-15")
span = (pd.Timestamp("2026-11-15") - pd.Timestamp(g15.rows_window_starts)).days + 1
print(f"\nRows in the table: {len(daily)} of {len(spine)} calendar days "
      f"({len(spine) - len(daily)} zero days have no row)")
print(f"15 Nov, A) ROWS 6 PRECEDING:   avg = {g15.a_rows_avg} "
      f"(7 rows going back to {pd.Timestamp(g15.rows_window_starts).date()}, spanning {span} calendar days)")
print(f"15 Nov, B) RANGE 6 DAYS, AVG: avg = {g15.b_range_avg} "
      f"(right 7 days, but divides by {g15.days_with_rows} rows)")
print(f"15 Nov, B2) RANGE 6 DAYS, SUM / 7: {g15.b2_range_sum_div7}")
print(f"Reports in the 7 calendar days 9-15 Nov: {int(spine.reports.tail(7).sum())}")
print(f"15 Nov, C) date spine + ROWS:  avg = {s15.c_spine_avg}  <- correct")
print(f"Overstatement vs correct: A by {g15.a_rows_avg / s15.c_spine_avg - 1:.0%}, "
      f"B by {g15.b_range_avg / s15.c_spine_avg - 1:.0%}")
print(f"Running total on 15 Nov: gappy table = {g15.running_total}, "
      f"date spine = {s15.running_total} (gaps don't change a running total)")

# ---------------------------------------------------------------------------
# Visual: Example 2, daily reports on the full calendar, with the three 7-day averages
# ---------------------------------------------------------------------------
cal = spine.copy()
cal["report_date"] = pd.to_datetime(cal.report_date)
g = gappy.copy()
g["report_date"] = pd.to_datetime(g.report_date)
g_full = g[g.rows_in_window == 7]                      # A only where it has 7 rows
g_b = g[g.report_date >= pd.Timestamp("2026-11-08")]   # B once a full 7 days exist
c_full = cal.dropna(subset=["c_spine_avg"])

fig, ax = vs.figure(width=10, height=5.4)
missing = cal.reports == 0
ax.bar(cal.report_date[~missing], cal.reports[~missing], width=0.7, color=vs.MUTED,
       zorder=2, label="Daily reports")
for d in cal.report_date[missing]:
    ax.text(d, 0.4, "no\nrow", ha="center", va="bottom", fontsize=7, color=vs.INK_3)
ax.plot(g_full.report_date, g_full.a_rows_avg, color=vs.SERIES[1], lw=2, ls="--",
        marker="o", ms=4, zorder=3)
ax.plot(g_b.report_date, g_b.b_range_avg, color=vs.SERIES[3], lw=2, ls=":",
        marker="o", ms=4, zorder=3)
ax.plot(c_full.report_date, c_full.c_spine_avg, color=vs.SERIES[0], lw=2.5,
        marker="o", ms=4, zorder=4)
last = pd.Timestamp("2026-11-15")
vs.end_label(ax, last, g15.a_rows_avg, f"Last 7 rows: {g15.a_rows_avg:.2f}", color=vs.SERIES[1], dx=10)
vs.end_label(ax, last, g15.b_range_avg, f"RANGE 6 days, AVG: {g15.b_range_avg:.2f}", color="#b37a00", dx=10)
vs.end_label(ax, last, s15.c_spine_avg, f"Date spine (correct): {s15.c_spine_avg:.2f}", color=vs.SERIES[0], dx=10)
ax.set_xlim(pd.Timestamp("2026-11-01 12:00"), pd.Timestamp("2026-11-15 12:00"))
ax.set_ylim(0, 17)
ax.set_xticks(cal.report_date)
ax.set_xticklabels([d.strftime("%a\n%d") for d in cal.report_date])
ax.set_ylabel("Missed-bin reports")
vs.headline(fig, "Missing days make both shortcut averages too high",
            "Daily missed-bin reports and three '7-day averages', 2-15 Nov 2026. Days with zero "
            "reports have no row in the table.")
vs.footer(fig, "Made-up data for a fictional council | Data Interview Questions #005")
vs.save(fig, HERE / "chart_1.png")
print("Saved chart_1.png")

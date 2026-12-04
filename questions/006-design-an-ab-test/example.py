"""
Q-006: How would you design an A/B test? Walk through hypothesis, metric, sample size and duration.
Run: python example.py   (needs numpy, pandas, scipy, statsmodels, matplotlib)

Example 1 (retailer): a fictional online homeware retailer wants to test a new one-page
checkout. We turn the request into a hypothesis and one primary metric, size the test from
the baseline conversion and the smallest lift worth detecting, then turn the sample size into
a duration in FULL weeks, because weekend shoppers convert differently from weekday ones.
A quick simulation checks the design really has ~80% power and a ~5% false-positive rate.

Example 2 (transport operator): a fictional bus operator wants to test real-time arrival
screens. Screens go on whole routes, so the ROUTE is the unit that gets randomised, not the
passenger. Analysing 6,400 survey responses as if they were independent gives a confident
"win"; analysing the 16 routes gives "can't tell yet". The design effect explains why, and
the sample size needed changes completely.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize, proportions_ztest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools"))
import viz_style as vs  # noqa: E402

pd.set_option("display.width", 120)

ALPHA, POWER = 0.05, 0.80
Z_A = stats.norm.ppf(1 - ALPHA / 2)   # two-sided
Z_B = stats.norm.ppf(POWER)


def n_per_arm(p1, p2):
    """Visitors per arm for a two-sided two-proportion z-test (pooled variance under H0)."""
    p_bar = (p1 + p2) / 2
    num = Z_A * np.sqrt(2 * p_bar * (1 - p_bar)) + Z_B * np.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return int(np.ceil(num ** 2 / (p2 - p1) ** 2))


# ---------------------------------------------------------------------------
# Example 1 (retailer): the last two weeks of checkout traffic, used to plan the test.
# visitors = unique visitors who reached the basket page; orders = those who completed an order.
# Edge case: weekends bring more visitors but they convert less well.
# ---------------------------------------------------------------------------
traffic = pd.DataFrame(
    [
        ("2026-11-16", "Mon", 7150, 247), ("2026-11-17", "Tue", 6880, 236),
        ("2026-11-18", "Wed", 6920, 240), ("2026-11-19", "Thu", 7040, 239),
        ("2026-11-20", "Fri", 7600, 246), ("2026-11-21", "Sat", 10400, 282),
        ("2026-11-22", "Sun", 10850, 291), ("2026-11-23", "Mon", 7230, 251),
        ("2026-11-24", "Tue", 6950, 233), ("2026-11-25", "Wed", 6990, 242),
        ("2026-11-26", "Thu", 7110, 244), ("2026-11-27", "Fri", 7720, 250),
        ("2026-11-28", "Sat", 10600, 285), ("2026-11-29", "Sun", 11050, 300),
    ],
    columns=["date", "weekday", "visitors", "orders"],
)
traffic["conversion_pct"] = (100 * traffic.orders / traffic.visitors).round(2)
print("== Example 1 (retailer): last two weeks of basket-page traffic ==")
print(traffic.to_string(index=False))

baseline = traffic.orders.sum() / traffic.visitors.sum()
is_weekend = traffic.weekday.isin(["Sat", "Sun"])
wkday_conv = traffic[~is_weekend].orders.sum() / traffic[~is_weekend].visitors.sum()
wkend_conv = traffic[is_weekend].orders.sum() / traffic[is_weekend].visitors.sum()
print(f"\nBaseline conversion (all 14 days): {baseline:.2%}")
print(f"Weekday conversion: {wkday_conv:.2%} | weekend conversion: {wkend_conv:.2%}")
print(f"Weekend share of visitors: {traffic[is_weekend].visitors.sum() / traffic.visitors.sum():.1%}")

# Design: smallest lift worth detecting (minimum detectable effect, MDE) = 10% relative
mde_rel = 0.10
target = baseline * (1 + mde_rel)
n_formula = n_per_arm(baseline, target)
h = proportion_effectsize(target, baseline)            # Cohen's h (arcsine scale)
n_statsmodels = int(np.ceil(NormalIndPower().solve_power(h, alpha=ALPHA, power=POWER, ratio=1)))
delta = target - baseline
n_rule = int(np.ceil(16 * baseline * (1 - baseline) / delta ** 2))
print(f"\nMDE: +{mde_rel:.0%} relative, i.e. {baseline:.2%} -> {target:.2%} "
      f"(+{100 * delta:.2f} percentage points)")
print(f"Visitors per arm, two-proportion formula (alpha 0.05 two-sided, power 80%): {n_formula:,}")
print(f"Visitors per arm, statsmodels NormalIndPower (Cohen's h = {h:.4f}):          {n_statsmodels:,}")
print(f"Visitors per arm, rule of thumb 16 * p(1-p) / delta^2:                       {n_rule:,}")

# Duration: project a typical week (mean of the two weeks, by weekday), 50/50 split, start on a Monday
typical_week = traffic.groupby("weekday", sort=False).visitors.mean()
weekly_visitors = typical_week.sum()


def duration(n_arm):
    needed = 2 * n_arm
    days = 0
    cum = 0.0
    while cum < needed:
        cum += typical_week.iloc[days % 7]
        days += 1
    return days, int(np.ceil(days / 7))


days_needed, weeks = duration(n_formula)
print(f"\nTypical week: {weekly_visitors:,.0f} visitors. Total needed: {2 * n_formula:,}")
print(f"Traffic reaches the sample size after {days_needed} days -> run {weeks} full weeks "
      f"({7 * weeks} days)")

# Why full weeks: stopping on day 5 (a Friday) would test weekday shoppers only
first5 = traffic.iloc[:5]
print(f"Stop after Mon-Fri and your sample converts at {first5.orders.sum() / first5.visitors.sum():.2%}, "
      f"not the full-week {baseline:.2%}: weekend shoppers would be missing.")

# The MDE trade-off, for the chart
rows = []
for rel in [0.05, 0.10, 0.15, 0.20]:
    n = n_per_arm(baseline, baseline * (1 + rel))
    d, w = duration(n)
    rows.append((f"+{rel:.0%}", f"{baseline:.2%} -> {baseline * (1 + rel):.2%}", n, d, w))
mde_table = pd.DataFrame(rows, columns=["Lift to detect", "Conversion", "Visitors per arm",
                                        "Days of traffic", "Run (full weeks)"])
print("\n== The MDE trade-off ==")
print(mde_table.to_string(index=False))
vs.table_png(
    mde_table, HERE / "chart_1.png",
    title="Halve the lift you want to detect and the test needs about four times the visitors",
    subtitle=f"Baseline conversion {baseline:.2%}; alpha 0.05 two-sided, 80% power, 50/50 split;\n"
             f"about {weekly_visitors:,.0f} basket-page visitors a week. Duration rounded up to full weeks.",
    footer_text="Made-up data for a fictional online homeware retailer | Data Interview Questions #006",
    highlight_rows=[1], col_width=1.9,
    col_formats={"Visitors per arm": "{:,}"},
)
print("Saved chart_1.png")

# Check the design by simulation: with a true +10% lift, how often do we detect it?
rng = np.random.default_rng(6)
sims = 4000
a = rng.binomial(n_formula, baseline, sims)
b_lift = rng.binomial(n_formula, target, sims)
b_null = rng.binomial(n_formula, baseline, sims)


def z_pvals(x1, x2, n):
    p_pool = (x1 + x2) / (2 * n)
    se = np.sqrt(p_pool * (1 - p_pool) * 2 / n)
    z = (x2 - x1) / n / se
    return 2 * stats.norm.sf(np.abs(z))


print(f"\nSimulated {sims:,} tests at {n_formula:,} per arm:")
print(f"  true +10% lift -> detected (p < 0.05) in {(z_pvals(a, b_lift, n_formula) < ALPHA).mean():.1%} (power)")
print(f"  no real lift   -> 'significant' in     {(z_pvals(a, b_null, n_formula) < ALPHA).mean():.1%} (false positives)")

# ---------------------------------------------------------------------------
# Example 2 (transport operator): real-time arrival screens, randomised BY ROUTE.
# 8 of 16 routes were picked at random to get screens. After 6 weeks, passengers on every
# route answered "Are you satisfied with your wait at the stop?" (satisfied = yes).
# ---------------------------------------------------------------------------
routes = pd.DataFrame(
    [
        ("R01", "no screens", 410, 226), ("R02", "no screens", 380, 258),
        ("R03", "no screens", 420, 256), ("R04", "no screens", 395, 277),
        ("R05", "no screens", 405, 231), ("R06", "no screens", 390, 250),
        ("R07", "no screens", 415, 245), ("R08", "no screens", 400, 248),
        ("R09", "screens", 400, 284), ("R10", "screens", 410, 238),
        ("R11", "screens", 385, 266), ("R12", "screens", 420, 265),
        ("R13", "screens", 395, 292), ("R14", "screens", 405, 243),
        ("R15", "screens", 390, 257), ("R16", "screens", 410, 267),
    ],
    columns=["route", "group", "responses", "satisfied"],
)
routes["satisfied_pct"] = (100 * routes.satisfied / routes.responses).round(1)
print("\n== Example 2 (transport operator): satisfaction survey by route ==")
print(routes.to_string(index=False))

g = routes.groupby("group")[["responses", "satisfied"]].sum()
p_ctrl = g.loc["no screens", "satisfied"] / g.loc["no screens", "responses"]
p_trt = g.loc["screens", "satisfied"] / g.loc["screens", "responses"]
print(f"\nPassengers surveyed: {routes.responses.sum():,} on {len(routes)} routes")
print(f"Satisfied: no screens {p_ctrl:.1%} | screens {p_trt:.1%} | "
      f"difference {100 * (p_trt - p_ctrl):+.1f} percentage points")

# Wrong: treat every passenger as an independent unit
naive = proportions_ztest(g.loc[["screens", "no screens"], "satisfied"].to_numpy(),
                          g.loc[["screens", "no screens"], "responses"].to_numpy())
print(f"Passenger-level z-test (wrong unit): p = {naive[1]:.4f}")

# Right: the route is the unit that was randomised, so compare 8 route rates with 8 route rates
r_trt = routes[routes.group == "screens"].satisfied / routes[routes.group == "screens"].responses
r_ctrl = routes[routes.group == "no screens"].satisfied / routes[routes.group == "no screens"].responses
route_t = stats.ttest_ind(r_trt, r_ctrl, equal_var=False)
print(f"Route-level Welch t-test (right unit, 8 vs 8 routes): difference in mean route rate "
      f"{100 * (r_trt.mean() - r_ctrl.mean()):+.1f} points, p = {route_t.pvalue:.4f}")

# Why: passengers on the same route are alike (same buses, same frequency, same stops).
# ANOVA estimate of the intra-cluster correlation (ICC) within each arm, pooled
k = len(routes)
m = routes.responses.to_numpy()
y = routes.satisfied.to_numpy()
grp = routes.group.to_numpy()
ss_between = ss_within = 0.0
for arm in ["screens", "no screens"]:
    sel = grp == arm
    p_arm = y[sel].sum() / m[sel].sum()
    p_route = y[sel] / m[sel]
    ss_between += (m[sel] * (p_route - p_arm) ** 2).sum()
    ss_within += (m[sel] * p_route * (1 - p_route)).sum()   # binary outcome: sum of squares within
N = m.sum()
ms_between = ss_between / (k - 2)
ms_within = ss_within / (N - k)
m0 = (N - (m ** 2).sum() / N) / (k - 1)
icc = (ms_between - ms_within) / (ms_between + (m0 - 1) * ms_within)
m_bar = m.mean()
deff = 1 + (m_bar - 1) * icc
print(f"\nEstimated ICC: {icc:.3f} | average responses per route: {m_bar:.0f}")
print(f"Design effect = 1 + (m - 1) x ICC = {deff:.1f}")
print(f"Effective sample size: {N:,} responses behave like about {N / deff:,.0f} independent ones")

# A/A check: 16 routes with route-to-route differences like these, and NO effect of screens
rng = np.random.default_rng(16)
sims, naive_hits, route_hits = 2000, 0, 0
route_sd = np.sqrt(icc * p_ctrl * (1 - p_ctrl))
for _ in range(sims):
    true_rates = np.clip(rng.normal(p_ctrl, route_sd, k), 0.01, 0.99)
    sat = rng.binomial(400, true_rates)
    trt = rng.permutation(k) < 8
    naive_hits += proportions_ztest([sat[trt].sum(), sat[~trt].sum()], [400 * 8, 400 * 8])[1] < ALPHA
    route_hits += stats.ttest_ind(sat[trt] / 400, sat[~trt] / 400, equal_var=False).pvalue < ALPHA
print(f"\nA/A simulation, {sims:,} trials with no real effect (16 routes x 400 responses):")
print(f"  passenger-level z-test says 'significant': {naive_hits / sims:.1%}")
print(f"  route-level t-test says 'significant':     {route_hits / sims:.1%}")

# Planning it properly: how many routes to detect +3 points (62% -> 65%)?
p0, p1 = 0.62, 0.65
n_ind = n_per_arm(p0, p1)
routes_needed = int(np.ceil(n_ind * (1 + (400 - 1) * icc) / 400))
print(f"\nTo detect {p0:.0%} -> {p1:.0%}: {n_ind:,} passengers per arm if passengers were randomised;")
print(f"with routes of 400 responses and ICC {icc:.3f}: about {routes_needed} routes per arm "
      f"(the operator has 16 routes in total)")

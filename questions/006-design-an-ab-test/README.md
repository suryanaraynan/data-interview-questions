# Q-006: How would you design an A/B test? Walk through hypothesis, metric, sample size and duration.

<!-- NAV:START -->
> **Prep pages:** [Data Analyst (DA)](../../prep/data-analyst.md) · [Data Scientist (DS)](../../prep/data-scientist.md) · [Statistics & Experimentation (Stats)](../../prep/statistics.md)  
> **More Experimentation & A/B testing:** ← (first) · (latest) → · [all questions](../../README.md#prep-by-interview-type)
<!-- NAV:END -->

**Roles:** Analyst · Scientist · **Topic:** Experimentation (A/B test design, power) · **How often it's asked:** Tier 1. It appears in both Exponent's data-science interview list (#5) and Interview Query's data-science question list (#79); sources are in [`questions.json`](../../questions.json).

---

## The 30-second answer

> "I'd start from the decision: what will we do differently if the test wins? That gives me a hypothesis, like 'the new checkout raises order conversion', and one primary metric, plus a couple of guardrail metrics we mustn't harm. Then I'd agree the smallest lift that's worth shipping. That lift, the baseline rate, a 5% significance level and 80% power give the sample size per group. I divide that by the eligible traffic to get the duration, and round up to whole weeks so every weekday is covered. I fix all of this before launch and don't stop early just because it looks good. The decision that shows judgement is the unit of randomisation: if it isn't the individual user, the sample size and the analysis both change."

## The deeper answer (what makes it a strong answer)

- **Ask what decision the test supports, and who gets randomised.** Users, sessions, stores or routes: the answer decides the sample size and the analysis.
- **One primary metric, chosen in advance, plus guardrails.** The primary metric decides the result. Guardrails (refunds, page load time, complaints) stop you shipping a "win" that breaks something else. Picking the best of ten metrics afterwards is how false positives get shipped.
- **The minimum detectable effect (MDE) is a business choice, not a statistics one.** It's the smallest lift worth the cost of building and running the change. Sample size grows with 1 / MDE², so halving the MDE roughly quadruples the sample.
- **Duration is sample size divided by traffic, rounded up to full weeks.** Weekday and weekend users behave differently, and early days carry novelty effects. Set the end date before launch.
- **Know how to need less data.** Variance reduction with pre-experiment data (CUPED, from Deng, Xu, Kohavi and Walker at Microsoft, 2013) can cut the sample you need.

## Example 1: retailer (the classic version: from baseline to a run length)

**Scenario:** A (fictional) online homeware retailer's product team asks: *"We've built a one-page checkout. How long do we need to test it?"* Weekend shoppers visit more but convert less, which matters for the duration.

**Data:** `traffic(date, weekday, visitors, orders)`, 14 made-up rows: the last two weeks of basket-page visitors and orders. **Code:** [`example.py`](example.py)

```python
baseline = traffic.orders.sum() / traffic.visitors.sum()      # 3.13%
target = baseline * 1.10                                       # MDE: +10% relative
n_formula = n_per_arm(baseline, target)                        # two-proportion z-test, alpha 0.05, power 0.8
h = proportion_effectsize(target, baseline)
n_statsmodels = NormalIndPower().solve_power(h, alpha=0.05, power=0.8, ratio=1)
days, weeks = duration(n_formula)                              # project a typical week, round up to full weeks
```

![Table: a +5% lift needs 198,887 visitors per arm and 7 weeks; +10% needs 50,893 and 2 weeks](chart_1.png)

**What it shows:**
- **Hypothesis:** the one-page checkout raises the share of basket-page visitors who place an order. **Primary metric:** visitor-level conversion, baseline **3.13%**. The test is two-sided, so it can also catch the new page doing harm.
- With an MDE of **+10%** (3.13% to 3.45%, **+0.31** percentage points), the formula gives **50,893** visitors per arm. statsmodels gives **50,865**, and the 16·p(1−p)/δ² rule of thumb gives **49,484**. Three methods, the same answer to within 3%.
- About **57,245** visitors a week reach the basket, so the sample is reached after **13 days**. The plan is **2 full weeks (14 days)**.
- Why full weeks: weekdays convert at **3.39%**, weekends at **2.70%**, and weekends bring **37.5%** of visitors. Stopping after Monday to Friday would test weekday shoppers only (**3.39%**), not the full-week **3.13%**.
- Asking for **+5%** instead needs **198,887** per arm (**7 weeks**). **+15%** needs 6 days, but still runs a full week.
- A simulation of **4,000** tests at this size detects a true +10% lift **79.7%** of the time (the planned 80% power) and calls a no-change test "significant" **5.2%** of the time (the planned 5%).

**Takeaway:** baseline plus MDE gives the sample size; traffic gives the days; the weekly cycle turns days into whole weeks.

## Example 2: transport operator (the twist: you can't randomise passengers)

**Scenario:** A (fictional) bus operator trials real-time arrival screens. Screens go on whole routes, so 8 of its 16 routes are picked at random to get them. After six weeks it surveys passengers: *"Are you satisfied with your wait at the stop?"* The twist: the unit randomised is the **route**, not the passenger.

**Data:** `routes(route, group, responses, satisfied)`, 16 made-up rows, 6,430 survey responses.

```python
naive = proportions_ztest(satisfied_by_group, responses_by_group)   # treats 6,430 passengers as independent
route_t = stats.ttest_ind(route_rate[screens], route_rate[no_screens], equal_var=False)  # 8 vs 8 routes
deff = 1 + (m_bar - 1) * icc                                        # design effect
```

| analysis | unit | p-value | what it would tell the operator |
|---|---|---:|---|
| Passenger-level z-test | 6,430 passengers | **0.0017** | "Screens clearly work" |
| **Route-level Welch t-test** | **16 routes** | **0.1798** | **"Can't tell yet"** |

**What it shows:**
- Satisfaction is **61.9%** without screens and **65.7%** with them, a **+3.8** point gap. It looks like a win.
- But routes differ a lot on their own (**55.1%** to **73.9%**): passengers on one route share the same buses and stops. The estimated intra-cluster correlation (ICC) is **0.010**. With about **402** responses per route, the design effect is 1 + (m − 1) × ICC = **4.9**, so **6,430** responses carry about as much information as **1,324** independent ones.
- In **2,000** simulated A/A trials with no real effect, the passenger-level test says "significant" **38.1%** of the time; the route-level test, **5.3%**.
- To detect 62% to 65% would need **4,042** passengers per arm if passengers could be randomised. Randomising routes, it needs about **49 routes per arm**. The operator has 16 routes in total, so the honest design is a bigger target effect, a longer staggered rollout, or a different design.

**Takeaway:** sample size and analysis follow the **unit of randomisation**. Size the test, and analyse it, at the level where the coin was flipped. When that isn't the individual, inflate the sample by the design effect before you promise anyone a result.

## Common wrong answers

1. **Jumping straight to a sample size formula.** Without a decision, a primary metric and an MDE, there's nothing to plug in.
2. **"Run it until it's significant."** Checking every day and stopping at the first p < 0.05 inflates false positives well above 5%. Fix the duration, or use a sequential method designed for repeated looks.
3. **Several primary metrics, then reporting whichever won.** That's a multiple-testing problem in disguise (see [Q-002](../002-what-is-a-p-value/)).
4. **Randomising one unit and analysing another.** Example 2: routes randomised, passengers analysed, and a false-positive rate of 38.1% instead of 5%.
5. **Stopping mid-week once the sample size is reached.** Some days of the week end up over-represented.

## Follow-ups they'll ask

- **"The result is significant after three days. Can we stop?"** No, not under a fixed-horizon design: early stopping on a good result is peeking. If the business needs to check early, plan a sequential test or group-sequential boundaries up front.
- **"How would you check the randomisation worked?"** Compare the group sizes with a chi-square test against the planned 50/50 split (a sample ratio mismatch check), and compare pre-experiment metrics between groups.
- **"What if the metric is revenue per visitor?"** It's skewed and has a high variance, so the sample needed is larger. Cap extreme values or use a variance-reduction method like CUPED, and be clear whether you're testing the mean or the share of buyers.
- **"What if users in one group affect the other?"** That's interference, as in marketplaces or social features. Randomise at a higher level (city, time slot) and size the test with the design effect, as in Example 2.

## Explain it to a non-technical person

> "It's like testing a new recipe in a restaurant: before we start, we agree what 'better' means, say more people finishing their plate, and how big an improvement would make the change worth it. That tells us how many diners we need, so we run it for whole weeks to include the busy weekend crowd. And if we can only change the recipe for a whole restaurant at a time, we need many restaurants, not just many diners."

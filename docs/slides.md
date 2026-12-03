---
marp: true
paginate: true
size: 16:9
transition: fade
style: |
  section { font-family: Inter, "Helvetica Neue", Arial, sans-serif; font-size: 23px; color: #e6e8ef; background: #0b1020; padding: 40px 48px; }
  section::after { color: #9aa3b5; font-size: 14px; }
  h1 { color: #e6e8ef; font-size: 46px; }
  h2 { color: #e6e8ef; font-size: 30px; margin: 0 0 4px; }
  strong { color: #4cc9f0; }
  a { color: #4cc9f0; }
  .fig { color: #4cc9f0; font-size: 15px; font-weight: 600; margin: 0 0 14px; }
  .big { font-size: 60px; font-weight: 700; color: #e6e8ef; line-height: 1.05; margin-top: 6px; }
  .big + p { color: #9aa3b5; margin-top: 2px; }
  .card { background: #151b2e; border: 1px solid #262e47; border-radius: 8px; padding: 18px 22px; }
  .cap { position: absolute; left: 16px; top: 64px; bottom: 14px; width: 337px; box-sizing: border-box; background: #151b2e; border: 1px solid #262e47; border-radius: 8px; padding: 18px 18px; font-size: 19px; }
  .cap h2 { font-size: 24px; line-height: 1.25; margin-bottom: 10px; }
  .cap li { margin: 10px 0; }
  .tag { display: inline-block; font-size: 14px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; padding: 3px 10px; border-radius: 4px; margin: 0 0 8px; color: #0b1020; }
  .t-base { background: #9aa3b5; } .t-less { background: #ff6b6b; } .t-more { background: #2ec4a6; } .t-cost { background: #b388ff; }
  .what { background: #0b1020; border-left: 3px solid #4cc9f0; padding: 8px 12px; margin: 0 0 6px; font-size: 17px; color: #c9d1e0; }
  .what b { color: #4cc9f0; }
  .lim .card { padding: 22px 24px; }
  .ct { font-size: 30px; font-weight: 700; line-height: 1.2; color: #4cc9f0; margin: 0 0 14px; }
  .lim li { font-size: 22px; margin: 12px 0; }
  .lim strong { color: #e6e8ef; }
  section.cover { justify-content: flex-start; padding-top: 110px; }
  section.cover h1 { font-size: 48px; }
  section.cover h1, section.cover .author { position: relative; top: -110px; }
  .author { font-size: 26px; color: #9aa3b5; margin-top: 8px; }
  .rq { position: absolute; left: 48px; right: 40px; bottom: 40px; padding: 14px 20px; }
  .rq .qt { font-size: 20px; margin: 4px 0 0; }
  section.policy ul { margin-top: 28px; }
  section.policy li { margin: 0 0 26px; line-height: 1.45; }
  section.policy li > strong:first-child { display: block; margin-bottom: 6px; }
  .key { font-size: 30px; font-weight: 700; line-height: 1.3; margin-top: 18px; }
  .cap ul { margin: 6px 0 0; padding-left: 20px; }
  .cols { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; align-items: start; }
  .cols3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 20px; }
  ul { padding-left: 22px; } li { margin: 4px 0; }
  img { display: block; margin: 0 auto; }
  section.title { justify-content: center; }
  section.title h1 { font-size: 50px; }
  .q { color: #9aa3b5; font-size: 13px; letter-spacing: .08em; text-transform: uppercase; font-weight: 600; }
  .qt { font-size: 28px; line-height: 1.35; }
---

<!-- _class: title cover -->
<!-- _paginate: false -->

![bg right:40%](slides_img/story_open.png)

# How to Keep Philadelphia Running Well After Dark?

<p class="author">Daisy Yuan</p>

<div class="card rq">
<p class="q">Research question</p>
<p class="qt">How easily can Philadelphia's night-shift commuters reach overnight transit, how much of the walk is in the dark, and who loses most when night service is cut or changed?</p>
</div>

<!--
Good morning. Our question is simple: how easily can Philadelphia's night-shift workers reach overnight transit, how much of that walk is in the dark, and who loses most when night service is cut or changed?
-->

---

![bg right:42%](slides_img/story_open.png)

## Philadelphia's night bus network

<p class="fig">Map: Philadelphia's night bus network</p>

<div class="big">About 54,000</div>

workers commute between midnight and 5 a.m.

- Night economy: **94,000** direct jobs, 33,600 in night-shift industries
- 2025 SEPTA plan: **−45%** service, both **B1 and L1 OWL** eliminated (purple)
- Cuts reversed by a two-year **$394M** transfer, which ends **July 2027**
- Erosion continues: Route 73 lost its Owl (Aug 2026); PATCO overnight suspended into 2027

<!--
About 54,000 Philadelphians commute between midnight and 5 a.m. They work in hospitals, warehouses, hotels and restaurants. The city calls them the people who keep it humming 24 hours a day.

And their transit is fragile. In 2025, SEPTA's budget plan would have cut 45 percent of service and eliminated both overnight OWL buses, the purple lines on this map. That was averted for now, but the money runs out in July 2027.
-->

---

![bg right:42%](slides_img/story_profile.png)

## 1. Who rides at night

<p class="fig">Chart: Night-shift vs daytime commuters</p>

<div class="big">$84,300</div>

median household income, vs **$95,000** for daytime commuters

- More often Black: **46%** vs 36%
- About **2×** as likely in transportation & warehousing (12% vs 6%) and hotels & restaurants (12% vs 7%)
- Car-free: 18% vs 17%, and for them the night bus is often the only way to work

<!--
Night-shift commuters are not daytime commuters on a later clock. Their median household income is about 84,000 dollars, against 95,000 for day commuters. They are more often Black, and twice as likely to work in transportation and warehousing.
-->

---

![bg right:42%](slides_img/story_bivar.png)

## 2. Where night workers live

<p class="fig">Map: Night-shift density and car-free share by tract</p>

<div class="big">20%</div>

of night-shift commuters live in the **56 tracts** in the top third on both night-shift density and car-free share (darkest blue)

- Inner city: a band north along **Broad St** and west along **Market St**
- Far Northeast and northwest (mostly car owners): almost all gray

<!--
Where do they live? 20 percent of night-shift commuters live in these darkest blue tracts: 56 tracts in the top third for both night-shift density and the share of commuters without a car. They sit in the inner city, along Broad Street to the north and Market Street to the west. The far Northeast and the northwest, where most people drive, are almost all gray.
-->

---

![bg right:42%](slides_img/story_owl.png)

## 3. Night service reaches most commuters

<p class="fig">Map: Within 800 m of a night stop: OWL only (left) vs all night routes (right)</p>

<div class="big">20.4% → 93.5%</div>

of night-shift commuters within an 800 m walk: OWL lines only → all night routes

- **4,784** night stops: ordinary routes keep running all night
- Daytime reference: 99.5%
- OWL's **111** stops form a narrow cross along Broad and Market
<p class="key">The question is not whether a stop is nearby. It is <span style="color:#4cc9f0">how often the bus comes.</span></p>

<!--
First, coverage. If only the two OWL lines ran, just 20 percent of night-shift commuters would live within an 800-metre walk of a stop. That is this narrow purple cross. But many ordinary routes keep running all night. Count all 4,784 night stops, and coverage jumps to 93.5 percent, almost the same as in the daytime.

So the problem is not whether a stop is nearby. It is how often the bus comes.
-->

---

![bg right:42%](slides_img/story_wait.png)

## 4. Waiting is the cost

<p class="fig">Map: Mean walk + wait to a night route, by home tract</p>

<div class="big">87%</div>

of the time to get onto a night route is spent **waiting**

- Median commuter: **23.6 min** from home (walk + half the time between buses)
- Darker = slower
- Slowest: the **northwest** (rare buses, far stops) and the Northeast beyond Roosevelt Blvd

<!--
For every commuter we measured the walk to the best nearby night route plus the average wait, half the time between buses. 87 percent of that time is spent waiting. The median commuter needs 23.6 minutes from home, and most of it is standing at the stop. The northwest and the far Northeast are the slowest.
-->

---

![bg right:42%](slides_img/story_walk.png)

## 5. The last block or two

<p class="fig">Map: Night walking and street lighting, Navy Yard</p>

<div class="big">187 m</div>

median walk from home to the night stop, mostly on well-lit streets

- Only **3.5%** walk 50 m+ on poorly lit streets from home; **8.6%** at the work end
- Navy Yard: the Broad Street night bus ends; workers walk the last stretch with almost no city lamps
- Pink = **39** busy, poorly lit priority blocks

<!--
The walk itself is short: the median is under 200 metres, mostly on well-lit streets. Lighting matters at the last mile to work, on large sites like the Navy Yard, where the Broad Street night bus ends and workers walk on roads with almost no city lamps.
-->

---

![bg right:42%](slides_img/story_transfer.png)

## 6. Transfers and dead ends

<p class="fig">Map: Night trips to work reachable directly or with one transfer</p>

<div class="big">16.5%</div>

of night trips within the city can ride straight through to work

- **52.7%** need one transfer: another long wait
- **26.7%** cannot get there with one transfer
- Green = well connected: Center City, Market St, Broad St south
- Red = poorly connected: northwest, far Northeast, southwest corner

<!--
And reaching a bus is not reaching work. Only 16.5 percent of night trips can ride straight through. Half need a transfer, and about a quarter cannot get there with one transfer at all.
-->

---

![bg contain](slides_img/explore_1_baseline.png)

<div class="cap">

<p class="tag t-base">Baseline</p>

## ① Baseline: 23.6 min

<p class="what"><b>What it is:</b> night service as scheduled on a weekday in November 2026</p>

- Map: walk + wait by tract; lighter = faster
- Right panel: by car-free quartile, **Q1** fewest car-free → **Q4** most

</div>

<!--
Now the scenarios. Each one changes the night timetable and re-runs the same model for every commuter. We start from the baseline: night service as scheduled on a weekday in November 2026. The map shows today's walk plus wait by tract; lighter is faster. The panel on the right splits commuters into four groups of tracts by car-free share: Q1 has the fewest car-free commuters, Q4 the most.
-->

---

![bg contain](slides_img/explore_2_headway_x2.png)

<div class="cap">

<p class="tag t-less">Less service</p>

## ② Headways doubled: +22.9 min

<p class="what"><b>What changes:</b> every night headway doubled, so half the night trips</p>

- Night trips **−50%**; almost the whole city turns red
- Frequency is what drives night access

</div>

<!--
The first scenario is less service: every night bus comes half as often, so there are half as many night trips. Every commuter loses about 23 minutes, and almost the whole city turns red. Frequency is what drives night access.
-->

---

![bg contain](slides_img/explore_3_no_b1_owl.png)

<div class="cap">

<p class="tag t-less">Less service · remove a line</p>

## ③ No B1 OWL: +0.5 min on average

<p class="what"><b>What changes:</b> B1 OWL removed, the night bus that replaces the Broad Street Line</p>

- Affected: **4.7%** in the most car-free tracts (Q4) vs **0.0%** in the least (Q1)
- Odds ratio Q4 vs Q1 ≈ **245**
- Small for the city, large for those who depend on it

</div>

<!--
The second also cuts service, but removes just one line: B1 OWL, the night bus that replaces the Broad Street Line. On average it costs only half a minute, because few people ride it at home. But look at who those people are: 4.7 percent of commuters in the most car-free tracts are affected, against almost none in the least car-free. The odds ratio is about 245. The cut is small for the city, and large for the people who depend on it.
-->

---

![bg contain](slides_img/explore_4_improve_tiers.png)

<div class="cap">

<p class="tag t-more">More service</p>

## ④ 30/60-min tiers: −6.0 min

<p class="what"><b>What changes:</b> headways over 30 min cut to 30, over 60 min cut to 60; routes at 30 min or better unchanged</p>

- **+28%** night trips: best return of the improvements tested
- Helps car-owning tracts more: car-free tracts already sit on the most frequent routes

</div>

<!--
Now more service. Every route that runs less often than every 30 minutes is brought up to 30, and the slowest, over an hour, up to 60; routes already at 30 minutes or better stay the same. That adds 28 percent more night trips and saves 6 minutes per commuter, the best return of the improvements we tested. But note the chart: it helps car-owning tracts more, because car-free neighbourhoods already sit on the most frequent routes.
-->

---

![bg contain](slides_img/explore_5_realloc10.png)

<div class="cap">

<p class="tag t-cost">Cost-saving · same budget</p>

## ⑤ Cuts reallocated: −5.3 min, same budget

<p class="what"><b>What changes:</b> drop the 15 night routes that cost the least access per trip saved (10% of night trips), and spend those trips on the slowest well-used route directions</p>

- Dashed red = routes dropped; green = route directions upgraded to 30/60 min
- Net trips **−0.4%**; close to the tiers at no extra cost
- Which routes run matters more than how many trips

</div>

<!--
Finally, a cost-saving option with the same budget. We drop the 15 night routes that cost the least access per trip saved, the dashed red lines, which is 10 percent of night trips. Then we spend those trips on the slowest well-used route directions, in green. Net trips: almost unchanged. Access: 5.3 minutes faster per commuter, close to the tiers, at no extra cost. Which routes run matters more than how many trips.
-->

---

## Who bears it

<p class="fig">Tracts split into four groups by car-free share · grey = Q1 fewest car-free · colour = Q4 most car-free</p>

<div class="cols">
<div>

![w:560](slides_img/who_cuts.png)

- OWL cuts fall on **car-free** tracts

</div>
<div>

![w:560](slides_img/who_improve.png)

- Every improvement helps **car-owning** tracts more

</div>
</div>

- Exception: doubled headways hurt car-owning tracts slightly more (+24.4 vs +20.9 min); reverses if waits are capped at 30 min

<!--
Across all scenarios, the pattern is consistent. Cutting an OWL line falls on car-free tracts. Every improvement helps car-owning tracts more. Doubling headways is the exception: it hurts the outer, car-owning areas slightly more, because their buses were already infrequent. That one depends on how we count waiting: if long waits are capped at 30 minutes, it reverses.
-->

---

## Sensitivity

<div class="cols" style="grid-template-columns: 1fr 1.9fr;">
<div>

<div class="big">6 / 6</div>

main scenarios keep their **direction** under every assumption tested, and their **order** never changes

- Tested: 5 or 10 candidate stops; wait = full headway; wait capped at 30 min
- Big dot = baseline assumption; grey = alternatives

</div>
<div>

![w:720](slides_img/sensitivity.png)

</div>
</div>

<!--
Are these results fragile? We re-ran everything with more candidate stops and different waiting assumptions. The minutes change, but all six main scenarios keep their direction and their order.
-->

---

<!-- _class: policy -->

## Key findings & policy suggestions

<div class="cols" style="grid-template-columns: 1fr 1.25fr;">
<div>

- **To protect car-free night commuters: keep the OWL lines.** Cutting B1 OWL affects **4.7%** of commuters in the most car-free tracts vs 0.0% in the least
- **To cut cost: least-loss cuts.** −20% night trips adds only **+0.07 min**; a 10% cut costs nothing
- **To raise efficiency: 30/60-min tiers.** +28% trips, **−6.0 min**; 30% save 10+ min
- **Target lighting at the last mile to work.** 39 priority blocks on large sites: Navy Yard, airport, Franklin Mills

</div>
<div>

![w:620](slides_img/cost_vs_access.png)

<p class="fig">Below the dashed line = more access per trip than scaling every route evenly</p>

</div>
</div>

<!--
So, four suggestions. First, keep the OWL lines: cutting one falls on car-free neighbourhoods, whose riders have no equally frequent bus to fall back on. To cut cost, use least-loss cuts: removing 20 percent of night trips adds less than a tenth of a minute on average, and a 10 percent cut costs nothing at all. To raise efficiency, use 30 and 60 minute tiers. And target lighting at the last mile to work, on large job sites, not across the whole city.
-->

---

## Limitations

<div class="cols3 lim">
<div class="card">

<p class="ct">Waits are averages</p>

- Riders and trips spread evenly over the night
- Peak-hour cuts: non-linear losses ignored
- Direction and order still hold

</div>
<div class="card">

<p class="ct">Access stops at the first night route</p>

- Not the whole trip to work
- Transfers: route maps only

</div>
<div class="card">

<p class="ct">Equity by place, not by person</p>

- Tracts, not riders
- Riders from outside Philadelphia not counted
- Read direction, not size

</div>
</div>

<!--
Three limitations matter most.

First, waits are averages. We assume riders and buses are spread evenly over the night, so the wait is half the time between buses. In reality, departures cluster just before 5 a.m., and timetables have uneven gaps. Cutting a route at that peak hurts far more than the average suggests, and the model does not capture that non-linear effect. The minutes depend on these assumptions, but the direction and order of every scenario hold.

Second, we measure access to the first night route, not the whole trip to work; the transfer check uses route maps only.

Third, equity is measured by place, not by person. And we only count Philadelphia residents: riders who travel between Philadelphia and the suburbs or New Jersey are not in the model, so cutting routes that link the city to the region costs more than we show.
-->

---

<!-- _class: title -->
<!-- _paginate: false -->

# Keep the OWL lines.<br>Cut smart.<br>Reinvest in frequency.

Thank you. Questions?

[daisy91222.github.io/Night-Shift-Philly](https://Daisy91222.github.io/Night-Shift-Philly/)

<!--
To keep Philadelphia running well after dark: keep the OWL lines, because the people who lose them have nowhere else to go; if you must cut, cut the routes that cost the least; and reinvest in frequency. Thank you. The website and all the code are online, and I'm happy to take questions.
-->

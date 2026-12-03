# How to Keep Philadelphia Running Well After Dark?

How well Philadelphia's night-shift commuters can reach overnight transit, how much of that walk is poorly lit, and how cuts,
improvements or a reallocation of night service would change it. MUSA 5500 final project.

**Website:** https://Daisy91222.github.io/Night-Shift-Philly/ (story, interactive scenario maps, results and methods)

## Why it matters

About 54,000 Philadelphians, 9% of those who travel to work, commute between midnight and 5 a.m. or come home after midnight.
Compared with daytime commuters, they earn less (median household income about \$84,000 against \$95,000), are more often Black
(46% against 36%), and work in hospitals, warehouses, hotels and restaurants that keep the city running around the clock.

Their transit is fragile. SEPTA's 2025 plan to close a \$213 million deficit would have cut 45% of service and eliminated both
overnight OWL buses, B1 OWL on Broad Street and L1 OWL on Market Street
([SEPTA](https://www.septa.org/news/septa-budget-service-cut-fare-increase-workforce-reductions-to-fill-deficit/);
[SEPTA](https://www.rtands.com/wp-content/uploads/2025/08/SEPTA-FundingCrisis_MethodologyReport_NoPct.pdf)). Those cuts
were reversed, but the funding is temporary. This project asks what night service is worth to the people who use it, and which
changes would hurt or help them most.

## What we found

![Change in night trips against change in mean access time for every scenario](docs/trips_vs_access.png)

*Every scenario modelled: change in night trips (x) against change in the time to get onto a night bus (y). Points below the
dashed line do better than scaling all service up or down evenly.*

- **The cost of night transit is the wait, not the walk.** 93.5% of night-shift commuters live within an 800 m walk of a night
  stop, almost as many as for daytime stops. But most night routes come every hour or less often, so getting onto a bus takes a
  median of 23.6 minutes from home, and 87% of that is waiting.
- **The walk is short and mostly lit.** The median walk to a night stop is under 200 m, and only 8.5% of the city's street length
  is poorly lit. Dark walks are concentrated at the city's edges and on large work sites such as the Navy Yard.
- **Reaching a bus is not reaching work.** Only 16.5% of night trips can ride straight through to work; about a quarter cannot get
  there with one transfer.
- **Cutting an OWL line is small for the city and large for its riders.** Removing B1 OWL adds half a minute on average, but 26
  minutes for the commuters who use it, and it falls on the most car-free neighbourhoods.
- **Which routes run matters more than how many trips.** About 10% of night trips can be cut with no loss of access. Spending those
  trips on the slowest well-used routes saves 5.3 minutes per commuter at no extra cost, close to the 6 minutes that raising every
  route to at least half-hourly or hourly service would save with 28% more trips.
- **Frequency improvements help car-owning, outer neighbourhoods most**, because car-free neighbourhoods already sit on the most
  frequent routes.
- **The conclusions are robust.** With more candidate stops or other ways of counting the wait, the minutes change but every
  scenario keeps its direction and its rank.

## What it means

1. **Keep the OWL lines.** The people who lose them are the ones with no car to fall back on.
2. **If service must be cut, cut where it costs least.** Ranking routes by access lost per trip saved removes 10% of night trips
   with almost no effect on riders.
3. **Reinvest in frequency on the slowest routes**, and target new lighting at the last mile to large job sites rather than
   across the whole city.

## Data and method

ACS and PUMS (2020–2024), LODES jobs and commuting flows, SEPTA GTFS, the OpenStreetMap walk network, city streetlight poles and
311 outage reports. Night-shift commuters are placed on the walk network at home and at work. Each takes the night stop and route
with the shortest walk plus wait, and each scenario changes the night timetable and re-runs the same model. Details are on the
website's [Methods](https://Daisy91222.github.io/Night-Shift-Philly/site/methods.html) page and in the notebooks.

## Reproduce

```bash
conda env create -f environment.yml
conda activate night-shift
cp .env.example .env          # add a Census API key
python -m src.fetch           # download the raw data
```

Then run the notebooks in `notebooks/` in order, from `00_network` to `06c_sensitivity`. Each step reads only the files the
previous steps saved in `data/processed/`.

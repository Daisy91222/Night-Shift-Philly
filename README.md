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

- **The cost of night transit is waiting at the stop instead of walking to the stop.** 93.5% of night-shift commuters live within an 800 m walk of a night
  stop, and the walk is short and mostly lit; dark walks are mostly at the city's edges and on large job sites. But most night
  routes come every hour or less often, so getting onto a bus takes a median of 23.6 minutes from home, 87% of it waiting.
- **Cutting service hurts the people who depend on transit most, while adding service mainly helps those who depend on it less.** Doubling every headway adds 23 minutes per
  commuter. Removing B1 OWL adds only half a minute on average but 26 minutes for its riders, who live in the most car-free
  neighbourhoods. Raising every route to at least half-hourly or hourly service saves 6 minutes for 28% more trips, and a 15-minute
  cap saves 15.6 minutes but nearly triples night trips. All three improvements help car-owning outer neighbourhoods most.
- **Which routes run matters more than how many trips.** About 10% of night trips can be cut with no loss of access, and spending
  them on the slowest well-used routes saves 5.3 minutes per commuter at no extra cost, nearly as much as the half-hourly upgrade.

## What it means

1. **Keep the OWL lines.** The people who lose them are the ones with no car to fall back on.
2. **If service must be cut, cut where it costs least.** Ranking routes by access lost per trip saved removes 10% of night trips
   with almost no effect on riders.
3. **Reinvest in frequency on the slowest routes**, and target new lighting at the last mile to large job sites rather than
   across the whole city.

## Data and method

ACS and PUMS (2020–2024), LODES jobs and commuting flows, SEPTA GTFS, the OpenStreetMap walk network, city streetlight poles and
311 outage reports. Night-shift commuters are placed on the walk network at home and at work. Each takes the night stop and route
with the shortest walk plus wait, and each scenario changes the night timetable and re-runs the same model. The findings hold with
more candidate stops and other ways of counting the wait; only the minutes change. Details are on the website's
[Methods](https://Daisy91222.github.io/Night-Shift-Philly/site/methods.html) page and in the notebooks.

## Reproduce

```bash
conda env create -f environment.yml
conda activate night-shift
cp .env.example .env          # add a Census API key
python -m src.fetch           # download the raw data
```

Then run the notebooks in `notebooks/` in order, from `00_network` to `06c_sensitivity`. Each step reads only the files the
previous steps saved in `data/processed/`.

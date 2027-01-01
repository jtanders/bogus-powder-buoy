# Rope Drop Report

*Know before the rope drops.*

A web page that gives the odds of a powder day (6 inches or more in any 24 hours) at Bogus Basin, Brundage Mountain and Sun Valley over the next 16 days, with a scorecard that grades its own calls. It was called The Bogus Buoy until the owner renamed it in December 2026, and the web address still has the old name so old links keep working. Live at https://jtanders.github.io/bogus-powder-buoy/ (Bogus) and https://jtanders.github.io/bogus-powder-buoy/brundage.html (Brundage) and https://jtanders.github.io/bogus-powder-buoy/sunvalley.html (Sun Valley). Not run by or connected with the resorts or The Powder Buoy.

Open `index.html`, `brundage.html` or `sunvalley.html` in any browser. Each page is one self-contained file, so it can also be emailed.

## How it stays current
`.github/workflows/update.yml` runs `update.py` about three times a day on GitHub. It fetches the data, rebuilds and publishes a page per hill, and adds that day's forecast to `log/<hill>-24h.json` for the scorecard. To run it by hand: `python3 update.py` (Python 3.9+, nothing to install). GitHub skips scheduled runs now and then, so it tries every hour and `due.py` lets one through when the page is 5.5 hours old or from an earlier day. If the page is still behind, it drops the days that are over and says it is waiting on an update.

## How the odds are made
Five weather models (GFS, NOAA's AI model AIGEFS, ECMWF, ECMWF's AI model AIFS, GEM), each run many times. Their average water is scaled to the snow station using past winters, then a rule turns it into the chance of 3, 6 or 12 inches in 24 hours. The rule comes from NOAA's GEFS forecasts over six winters (2020-21 to 2025-26) and was graded on winters it hadn't seen (`backtest/odds.py`).

**Temperature (added December 22, 2026).** For 3 and 6 inches on days 0 to 9, and the "days 4 to 10" line under the chart, the rule also uses the temperature near 10,000 feet (700 mb) while the snow falls (`backtest/temp_rule.py`). Four ideas were tested on every day of the six winters, with the pass mark set beforehand (`backtest/better.py`, `results-better.txt`). Extra error cut for 6 inches, days 0 to 9:

| Idea | Three hills | Bogus | Brundage | Sun Valley | Used? |
|---|---|---|---|---|---|
| Temperature | +4.2% (1.2 to 6.4) | +8.2% | +3.8% | +0.8% (within noise) | Yes |
| Wind direction aloft | +0.4% (-0.6 to 1.4) | +2.1% | -1.1% | +0.5% | No |
| Three times as many storms | 0.0% (0.0 to 0.1) | +0.1% | +0.1% | 0.0% | Not on its own |
| Agreement between runs | 0.0% (-0.2 to 0.1) | -0.1% | +0.1% | -0.1% | No |

Sun Valley's numbers are for Dollarhide Summit, which replaced Hyndman on December 22, 2026. Temperature was first chosen with Hyndman (+4.9% for the three hills) and still passes with Dollarhide.

12-inch odds and days 10 to 15 still use water alone. If the temperature feed is missing, everything falls back to water alone.

Before temperature was added, the water-only rule did this:

How much it beats "normal for winter" for 6 inches (0 = no better, 100% = perfect):

| Days ahead | Bogus | Brundage | Sun Valley |
|---|---|---|---|
| 1-3 | 26% | 31% | 44% |
| 4-6 | 12% | 21% | 25% |
| 7-9 | 7% | 6% | 13% |
| 10-12 | 2% (within noise) | 4% | 4% |
| 13-14 | none | none | none (within noise) |

- Odds for days 0 to 9 stop at what the 150 boldest test calls at that range delivered (74 to 76% through day 3, 64% days 4 to 6, 46% days 7 to 9 for 6 inches), and days 10 to 15 at 40%, from the 50 boldest. The three hills are pooled, so changing a station moves these limits for all of them. That fix was chosen after seeing the same winters, so it's cautious, not separately tested.
- The rule was built on GEFS alone. `backtest/blend.py` fed it a GFS, ECMWF and GEM blend instead, 1 to 7 days ahead since January 2024 (`results-blend.txt`). The blend tied GEFS's 31-run average (+0.4%, 95% -1.9 to +2.6) and beat GFS's single run by 7% (4.3 to 9.6). Adding AIFS made no clear difference. So blending does no harm, but a gain isn't proven. In the middle it ran a little bold (said 47%, happened 38%); GEFS alone didn't (47%, 46%). These were each model's single main run, which is noisier than the ensembles the page uses, so nothing was changed. `log/` keeps both the tested odds and the plain share of model runs so they can be compared.
- 12-inch odds rest on very few storms. Treat them as rough.
- AIFS was added because it improved the blend at every range tested out to 8 days, October 1 to December 20, 2026 (`backtest/results-models.txt`). Its own record is short: one fall, plus one full winter for scaling.
- NOAA's AI model (AIGEFS) was added December 22, 2026. The pass mark, set beforehand, was a clear gain over days 1 to 8. It cut the error in daily water by 2.8 points (95% range 0.4 to 5.0), October 2 to December 20 (`backtest/newmodels.py`, `results-newmodels.txt`). Limits: one fall, and the test used its single run (AIGFS) because the 31-run version has no archive as issued. Its scaling matches it to the other models over 89 days (`backtest/ai_scale.py`), so it is rougher than theirs.
- Germany's ICON failed the same test (+0.8 points, -1.4 to 2.5, October 2 to December 6). It helped on days 0 to 2 and not after, and it stops at 7.5 days. A short-range-only version was not tested as its own idea, so it stays out for now.
- Scaling by past winters beat the old 90-day method for GFS, ECMWF and GEM.
- NOAA's National Blend scored badly in the same check, but its archived files may not have been read correctly, so it was left out and not judged.

## The "days 4 to 10" line
One line under the chart gives the chance of at least one powder day in days 4 to 10, next to normal. It replaced three big numbers (next 3 days, days 4 to 10, days 11 to 16) on December 26, 2026. Those had their own rule, separate from the bars, so the 3-day number could come out lower than a single day inside it. The line is hidden if that ever happens to it.

## Snow first, then the odds
Tap a day and it lists the water each model sees, straight from the model, so a hill's Simple and Beta pages show the same numbers. The inches are ours.

The top of the page talks about ski conditions and shows new snow: the models' average inches for each calendar day, with a faded part that 1 day in 10 should top. Totals sit over days 1 to 3 and days 4 to 10, the same split as the tables and odds below. Nothing is added up past day 10, because that hasn't been tested. The odds have their own chart below.

The headline follows the best odds of 6 inches in 24 hours. The bracket (60% or more, 40%, 15%, or under) decides how sure it sounds, and `headlines` in `snow_lines.json` has the words. The date picks where to start and each hill takes the next one, so no two hills match. The words don't claim anything the odds don't: the brackets are the tested part.

A range on the totals was tested (`backtest/inches_total.py`) and left off: to hold about 3 times in 4 it has to run about 8 inches wide on the next 5 days.

Red is the best storm in both charts. The two can peak on different days, because the odds count any 24 hours ending that day. So when more snow is due the day before the best odds, the page calls the two days one storm and gives the inches for both.

Crediting the 24 hours to the day most of the snow falls was tested instead (`backtest/credit.py`). The two charts then picked the same day 72% of the time instead of 54%, but the odds got slightly worse (error cut 24% instead of 25%, and as much as 3.4 points worse in the 95% range), so the odds were left alone. Calling two days one storm covers 82%.

Tested on six winters with NOAA's ensemble, one of the page's five models (`backtest/inches.py`, `inches_range.py`): the average inches came out close to what fell, and beat guessing the usual snow for the date by 46% on days 1 to 3, 27% on days 4 to 6 and 9% on days 7 to 9. The plain spread of the model runs was too narrow (topped 1 day in 4 or 5), so the faded part comes from what fell in past winters instead: topped 10 to 11% of the time at every range. Days past 9 borrow the days 7 to 9 numbers and aren't tested.

## Today's conditions line

From noon on, Boise time, the title, this line, "Coming up" and the red bars look at tomorrow and after. The page goes by the clock when it's opened, so it switches even between updates. Tomorrow's new snow is our forecast from 6 am to 6 am, since the resort hasn't reported yet. The bars, odds and tables don't change.

The line under "Today" is for fun. It comes from `snow_lines.json`, and it never touches the odds, the grading or `log/`.

No line or warning says whether lifts are running or terrain is open. That is the resort's call.

`update.py` works out today's conditions, goes through the list from the lowest priority number, and uses the first one where every trigger matches. A trigger with missing data doesn't match, and if nothing matches it uses the default. The hill and the date pick the line, so it stays put all day unless the conditions themselves change. A safety note shows as its own plain sentence. The page shows it under "Today" with the sky, high and peak gust, beside "Coming up", which is the forecast in words.

- New snow and base depth come from the resort's report. New snow only counts if the report is dated today.
- The next 48 hours of snow is our forecast for today plus tomorrow.
- Temperature (the day's high), peak gust, sky and rain or snow come from the Weather Service's grid for 8 am to 5 pm, in Fahrenheit and mph. Sky is clear up to 25% cloud and overcast from 88%. Rain or snow has to be likely for at least 2 hours, and a tie goes to snow. The grid drops hours as they pass, so each update carries forward the ones already seen that day.
- Refreeze uses the snow station's hourly temperatures: above 32 in the last 48 hours, then below 28.

If the file is missing or broken, the page builds without the line. To change the wording, edit the JSON and run `python3 test_lines.py`.

## Change since yesterday
Arrows compare the odds now with the first forecast saved the day before, and skip changes under 3 points. They only show when both were made the same way (same rule, station, scaling and models answering), so a change in method never looks like a change in the weather.

## Model check panel
Compares our model runs with the Weather Service (tomorrow through three days out) and HRRR (tomorrow only), and says how closely the models agree for days 4 to 10: "Little or no snow" when all are under 1 inch, "Pretty sure" when they are within 1 inch (or 40% of the highest), "Snow likely, amount unclear" when all say 1 inch or more, otherwise "Toss-up". Those cutoffs are judgment calls, not tested. These don't change the odds. Missing sources drop out of the table.

## Grading
`verify.py` grades the frozen forecasts in `log/` against the station and writes `log/scores.md`. Full records start December 21, 2026; earlier forecasts can't be recovered. To measure how much lower the settling station reads than the resort, add `stakes/<hill>.csv` with lines like `2026-12-26,7`.

## Can you trust the odds?
The scorecard's table and reliability chart compare what the 6-inch odds said with how often it happened, 1 to 7 days ahead (`backtest/trust.py`). Past winters are graded with a rule fit on the other five. They used NOAA's model alone, and the limits on the boldest odds came from the same winters, so the top row is a little flattering. This winter's results join automatically after 30 graded days and 5 powder days (`trust` in `verify.py`).

## NOAA's long-range outlook
The roll-up under "Days 4 to 10" shows Idaho's line from the Climate Prediction Center's 6-10 and 8-14 day outlooks, and the strongest heavy-snow risk in its hazards outlook that names the Rockies, Intermountain West or Idaho, quoted as written. Both come from the Weather Service's text feed (`noaa` in `update.py`). It isn't part of the odds and hasn't been tested here. The first one each day is saved in `log/noaa-outlook.json` for grading later. Outlooks over 3 days old, or past their dates, are dropped.

## Resort snow reports
Each update reads the snow totals printed on the three resorts' public report pages (`report` in `hills.json`, `resort_parse` in `update.py`) and saves them in `log/<hill>-resort.json`. The page shows the latest one, and the scorecard table puts up to 10 days of them beside our odds and the USDA station. The odds are still graded on the station, which is what they were built on. If a page changes its wording, or a number looks impossible, the page says the resort report is missing instead of guessing. If the numbers change but the resort's time stamp doesn't (Bogus, December 26, 2026), the report is saved and shown under the time we saw it, with theirs kept as `said`. Reports over a day old are dropped.

## Older winters and storm direction
`backtest/fetch_reforecast.py` pulls NOAA's older forecasts (5 runs a day) for winters 2004-05 to 2019-20, and `older.py` grades them (`results-older.txt`), 6 inches, days 0 to 8:
- Today's rule, which never saw those winters, beat guessing the average in all 16 (21% less error). Its average odds were close in the strong El Nino winters of 2009-10, 2015-16 and 2023-24. Bold calls ran high in the older winters (said 46%, happened 34%), possibly because of the fewer runs.
- Fitting on the older winters too gained 0.3%, within noise, so it wasn't adopted.
- Wind direction (southwest from northern California, west from Oregon and Washington) helped in 19 of 22 winters but by only 0.5%, and a rule using it plus all the winters wasn't clearly better than the live one (+0.4%, 95% -0.5 to +1.4). Not used.
- South wind up the Big Wood River didn't improve Sun Valley's odds, on six winters (`southwind.py`) or on 22.

## How snow is counted
`snow24.py` takes the most new snow in any 24 hours from hourly USDA station readings, credited to the day the 24 hours end. One-hour spikes and readings too fluffy to be snow (over 20 inches per inch of water) are thrown out. Depth sensors drop out most in heavy snow, so gaps up to 24 hours are bridged using USDA's checked daily depths. At Brundage, skipping them hid the snowiest days.

| | Station | Winters | Powder days a winter |
|---|---|---|---|
| Bogus Basin | 978, 6,370 ft | 27 (from 1999) | 10.7 |
| Brundage Mountain | 370 Brundage Reservoir, 6,280 ft, about 3 miles from the resort | 22 (from 2004) | 13.4 |
| Sun Valley | 450 Dollarhide Summit, 8,390 ft, about 14 miles west of Baldy | 22 (from 2004) | 12.2 |

No USDA station sits on Baldy. Dollarhide Summit replaced Hyndman (7,590 ft, 6.9 powder days a winter) on December 22, 2026, at the owner's request. The weather models are still read at Baldy, with temperature set for Dollarhide's height and water scaled to Dollarhide's gauge. Forecasts saved for Hyndman are in `log/old/` and aren't graded.

**Galena Summit (added December 28, 2026).** Sun Valley's page also shows Galena Summit (490, 8,790 ft, about 21 miles northwest of Baldy), next to Dollarhide. The odds and grades stay on Dollarhide.
- Day to day the two track closely (0.85, 23 winters). When Dollarhide had a powder day, Galena had one within a day of it 73% of the time, and 84% the other way around. Galena averages 11.0 separate powder days a winter against Dollarhide's 12.8, counted November through April.
- Dollarhide's odds, unchanged, held up at Galena over six winters (`backtest/second_station.py`, `results-second-station.txt`). For 6 inches they cut the error 46% on days 1 to 3 and 32% on days 4 to 6. A rule fit to Galena itself did about the same (48% and 32%), so it doesn't need its own.
- If Galena doesn't answer, its column drops out and the odds aren't affected.

## Sun Valley (Beta)
A second Sun Valley page, added at the owner's request to try a different way of measuring. The first Sun Valley page is unchanged. The code is in `mixes.py`, the test in `backtest/betas.py` (results in `results-sunvalley-beta.txt`), and the checks in `test_mixes.py`.
- **Stations.** Dollarhide (450), Lost-Wood Divide (601), Hyndman (537), Galena Summit (490) and Chocolate Gulch (895). The share each one gets depends on the wind near 10,000 feet (700 mb) while it's snowing: southwest (160 to 235°), Pacific northwest (236 to 330°), north (331 to 60°), or everyday shares when it's none of those, there's no wind reading, or the day is past day 10. Chocolate Gulch is raised 30 to 35% because it sits in the lee of the Smoky Mountains. If a station doesn't answer, its share goes to the others. The shares are the owner's.
- **New snow** is 70% the station's water times 9 to 15 inches of snow per inch (by temperature at Lost-Wood and Dollarhide) and 30% its change in depth. Both have to rise, so rain and gauge wobble don't count. This is fresh snow, so it reads higher than the settled depth the other pages use. Powder days average 12.4 a winter over 18 winters.
- **Baldy by hand.** Baldy's snow has been measured by hand about once a month since 1979 (snow course 14F09, 8,850 ft). Over 61 gaps in 21 winters this mix ran 2% high on water, against 36% for Dollarhide alone, and typically missed by 1.1 inches of water when Baldy gained 3.5. It's too rare to grade a powder day, so it was only used to check the amounts.
- **Forecast.** Same five models and same kind of rule as the other pages, fit to this mix. Over six winters it cut the error for 6 inches 57% on days 1 to 3, 35% on days 4 to 6 and 13% on days 7 to 9, against always guessing the average. That isn't a head-to-head with the other page, because the two measure snow differently.
- **Does direction help?** Not that we can show yet. Against the same stations with one steady set of shares, it changed the error by 0.1% (95% range 0.0 to 0.1%). Every mix catches about the same water. It's on the page because the owner asked for it.
- **Base** is Chocolate Gulch's own rate, 634 m lower than where the forecast is read and warmer to match.
- Odds stop at 95%. The resort's snow report is shared with the first Sun Valley page, so it's only fetched once. `log/sunvalley-beta-wind.json` keeps each past day's wind.

## Bogus Basin (Beta) and Brundage (Beta)
Added December 30, 2026, at the owner's request, on the same code as Sun Valley (Beta): one settings block per hill in `mixes.py`. The regular pages and their forecasts are unchanged. Stations, shares, boosts and directions are the owner's.
- **Bogus.** Bogus Basin (978, 6,370 ft), Mores Creek (637), Jackson Peak (550), and Trinity (830) in southeast storms only, which hardly ever happen. Directions: southwest 160 to 235°, west 236 to 330°, southeast 110 to 159°. The Bogus station is raised 20 to 25%. Temperature is Jackson Peak and Bogus together. Of the 22 other SNOTEL sites within 75 miles, Mores Creek follows Bogus best day to day (0.79), then Jackson Peak (0.74) and Trinity (0.72).
- **Brundage.** Brundage Reservoir (370, 6,280 ft), Secesh Summit (740), Puhi Flat (782, called Squaw Flat until USDA renamed it) and Bear Basin (319). Directions: southwest 190 to 275°, northwest 276 to 350°. The reservoir is raised 15 to 20%. Temperature is Secesh and the reservoir together.
- **Checked by hand.** Brundage had a snow course at 7,310 ft (16D06) until 1991. Over 14 gaps in the five winters that overlap, the mix made 78 to 80% of the water measured there and the reservoir alone 68%, so it may still read low. USDA's collection dates for that course are scrambled, so the month labels were used. Bogus's only course is beside its station (2% apart over 87 gaps), so nothing checks the upper mountain there.
- **Forecast.** Over six winters the error for 6 inches was cut 49, 29 and 14% at Bogus and 50, 35 and 16% at Brundage (days 1 to 3, 4 to 6, 7 to 9). Storm direction added nothing at Bogus and 0.3% at Brundage. Before the trim below it was 61, 38 and 19% and 52, 36 and 18%. A trimmed 6 inches happens less often, which makes it harder to beat the average. More stations change how much snow we expect up top. They don't make us better at picking which days it comes.
- **Inches against the resorts.** Added December 31, 2026. The owner thought both ran high. Matched over December's two storms (24 to 27 and 29 to 30), the resorts' season totals went up 22 in at Bogus and 24 at Brundage, while the mixes made 29.7 and 28.4 (Sun Valley: 24 and 24.3, left alone). So `scale` in `mixes.py` trims the inches by 25% at Bogus and 15% at Brundage, in the measured snow, the forecast, the odds and the season normals alike. Two storms is thin evidence, and the same two storms set the trim, so they can't also prove it. Season totals weren't used, because the resorts don't say when they start counting. The reservoir's hand-measured water isn't affected.
- **Warm storms at Bogus.** The colder air assumed up top made warm days too deep: 28 to 31°F at the station came out 18% high, 31 to 34°F 71% high. The forecast now uses the station's height, and its inches per inch of water are fitted to the forecast's own temperature. On winters the fit never saw, the typical miss for days 0 to 3 went from 0.95 to 0.90 in before the trim. At Brundage the same change made amounts bigger, so it wasn't used there.
- **Heights.** The models are asked for the same spot and height as the regular page, so nothing is downloaded twice, then cooled 0.65°C per 100 m to 2,378 m at Brundage. Bogus isn't cooled. The base is the main station's own rate, held to no more than the top.
- `python3 backtest/fetch_betas.py`, then `python3 backtest/betas.py bogus-beta` or `brundage-beta`, then `season.py`.

## Season so far
The note under the inches chart says how much new snow has fallen since November 1 and how that compares with normal for the date. It adds up each day's new snow (24 hours ending at midnight, by the same rule as above) and compares it with the average for the same dates in `normals.json`, made by `backtest/season.py` from 27 winters at Bogus, 22 at Brundage and Dollarhide and 18 for the Betas. Days without a reading are left out of both sides. If more than a tenth are missing, or it's past April 15, the line goes away. It doesn't touch the odds or the logs, and it won't match a resort's season total. The link to OnTheSnow is only a link: none of its numbers are used.

## Buoys: tested, then dropped
The page showed a Hawaii buoy and five coast buoys until December 26, 2026. They never fed the odds. The owner had them removed because they added little. The test record is below, and the scripts are still in `backtest/`.

### Hawaii buoy, 10 to 16 days out
Share of 40 pops (buoy 51101 jumping to 15 ft) followed by 6 inches in 24 hours, against luck. 25 NOAA buoys were tested.

| | 12 to 14 days later (Powder Buoy timing) | 10 to 16 days later |
|---|---|---|
| Bogus Basin | 20% (luck 21%) | 43% (luck 37%) |
| Brundage Mountain | 43% (luck 26%, p = 0.014) | 57% (luck 46%, p = 0.09) |
| Sun Valley | 28% (luck 23%, p = 0.30) | 53% (luck 41%, p = 0.09) |

- Bogus and Sun Valley: no clear edge over luck.
- Brundage: promising. The published timing beat luck and nearby buoys 51001 and 51000 lean the same way, but the edge was smaller in the newer winters and 40 pops is a small sample.
- In the wide search (over 3,000 buoy, height and timing rules per hill), nothing a week or more out beat luck once the number of tries is counted.

### Oregon and Washington buoys, 1 to 3 days out
Five buoys (46005, 46002, 46089, 46050, 46029), using each day's peak waves and lowest pressure. Fit on winters through 2014-15, graded on the 11 after. Ranking score: 0.5 is a coin flip.

| | Ranking score (95% range) | Stormiest tenth of days | Quietest quarter | Normal |
|---|---|---|---|---|
| Bogus Basin | 0.64 (0.59 to 0.68) | 26% | 8% | 17% |
| Brundage Mountain | 0.64 (0.57 to 0.70) | 34% | 10% | 23% |
| Sun Valley | 0.67 (0.62 to 0.71) | 37% | 10% | 20% |

- Pressure does nearly all the work.
- The rule cut the error for 6 inches at Bogus by about 2% against guessing the average (`results-nearterm.txt`). The weather models cut it 26% to 44% on days 1 to 3 across the three hills. The two tests used different winters.
- Adding wind, pressure trend and station temperature cut the error a further 1 to 2 points, which at Sun Valley was within noise (`backtest/gated.py`).

Full output is in `backtest/results*.txt`; Brundage files end in `-370` and Sun Valley in `-450`.

## Known limits
- The live page has no track record yet. The scorecard starts December 21, 2026, and the odds changed method on December 22.
- Snow is the station's gain in depth, which settles, so it usually reads lower than the resort's report.
- A storm that runs past midnight can count on both days in the scorecard table. The season total counts it once.
- Open-Meteo's free service is for non-commercial use. Check its terms before this goes commercial.

## Adding another hill
1. Find the nearest SNOTEL station at a similar elevation, and check how far back its hourly depth goes.
2. Add the station number where `backtest.py` and `calibrate.py` list 978, 370 and 450.
3. Run the tests: `cd backtest && pip install numpy pandas && export STATION=<number> && python3 fetch.py && ./get.sh`, then `normals.py` and `calibrate.py`. For the odds, add the hill's coordinates to `fetch_gefs.py`, `fetch_gefs_daily.py` and `fetch_runs.py`, refetch, then run `odds.py` and `temp_rule.py` for each station, each followed by its `join`.
4. Add an entry to `hills.json` with that hill's own results. It builds to `<slug>.html` and joins the buttons at the top.

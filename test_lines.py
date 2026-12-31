"""Checks today's-conditions lines with made-up weather. No internet needed. Run: python3 test_lines.py"""
import datetime as dt, json, pathlib, tempfile
from zoneinfo import ZoneInfo
import update as U

T = dt.date(2027, 1, 15); L = json.loads((U.ROOT / "snow_lines.json").read_text()); n = 0
def ok(got, want, what):
    global n; n += 1; assert got == want, f"{what}: got {got!r}, wanted {want!r}"
NO = dict.fromkeys(L["units"]); pick = lambda **v: U.snow_line(L, {**NO, **v}, 0, T)["id"]
mild = dict(new_snow_24h_in=0, forecast_snow_48h_in=0, base_depth_in=50, temp_f=25, overnight_low_f=15, wind_gust_mph=10, sky="partly_cloudy", precip_type="none", refreeze=False)

# Every condition: a day that should get it, then that day nudged just past each limit
CASES = [("wind", dict(wind_gust_mph=30), dict(wind_gust_mph=29.9)), ("rain", dict(precip_type="rain"), dict(precip_type="snow")), ("bitter_cold", dict(temp_f=4.9), dict(temp_f=5)),
    ("flat_light", dict(sky="overcast", new_snow_24h_in=5.9), dict(new_snow_24h_in=6)), ("flat_light", dict(sky="fog"), dict(sky="partly_cloudy")), ("flat_light", dict(sky="fog"), dict(precip_type="snow")), ("thin_cover", dict(base_depth_in=19), dict(base_depth_in=20)),
    ("snorkel_day", dict(new_snow_24h_in=12, temp_f=19), dict(temp_f=20)), ("snorkel_day", dict(new_snow_24h_in=12, temp_f=19), dict(new_snow_24h_in=11.9)), ("heavy_wet", dict(new_snow_24h_in=6, temp_f=30), dict(temp_f=29.9)), ("heavy_wet", dict(new_snow_24h_in=6, temp_f=30), dict(new_snow_24h_in=5.9)),
    ("bluebird_powder", dict(new_snow_24h_in=6, sky="clear"), dict(sky="partly_cloudy")), ("bluebird_powder", dict(new_snow_24h_in=6, sky="clear"), dict(new_snow_24h_in=5.9)), ("powder_day", dict(new_snow_24h_in=6), dict(new_snow_24h_in=5.9)), ("storm_incoming", dict(forecast_snow_48h_in=6), dict(forecast_snow_48h_in=5.9)),
    ("spring_corn", dict(overnight_low_f=31, temp_f=40), dict(temp_f=39.9)), ("spring_corn", dict(overnight_low_f=31, temp_f=40), dict(overnight_low_f=32)), ("spring_corn", dict(overnight_low_f=31, temp_f=40), dict(sky="overcast")),
    ("firm_and_fast", dict(refreeze=True), dict(refreeze=False)), ("firm_and_fast", dict(refreeze=True), dict(new_snow_24h_in=1)), ("packed_powder", dict(new_snow_24h_in=1), dict(new_snow_24h_in=.9)), ("packed_powder", dict(new_snow_24h_in=5.9), dict(new_snow_24h_in=6)),
    ("bluebird_groomers", dict(sky="clear"), dict(sky="partly_cloudy")), ("bluebird_groomers", dict(sky="clear"), dict(new_snow_24h_in=1))]
for want, day, off in CASES:
    v = {**mild, **day}; ok(pick(**v), want, f"{want} {day}"); assert pick(**{**v, **off}) != want, f"{want} should stop at {off}"; n += 1
    for k in next(c for c in L["conditions"] if c["id"] == want)["triggers"]: assert pick(**{**v, k: None}) != want, f"{want} matched without {k}"; n += 1
ok({c[0] for c in CASES}, {c["id"] for c in L["conditions"]}, "every condition tested"); ok(pick(**mild), "just_go", "default"); ok(pick(), "just_go", "nothing known")
ok(pick(**{**mild, "wind_gust_mph": 40, "precip_type": "rain", "temp_f": 0}), "wind", "lowest number wins")
ok(U.snow_line({**L, "conditions": L["conditions"][::-1]}, {**mild, "wind_gust_mph": 40, "new_snow_24h_in": 20}, 0, T)["id"], "wind", "file order doesn't matter")

# Same line all day, different days and hills move around, every line gets used
line = lambda hill, d: U.snow_line(L, {**NO, **mild}, hill, d)["text"]; days = [T + dt.timedelta(i) for i in range(120)]
ok(line(0, T), line(0, T), "same all day"); ok({line(0, d) for d in days}, set(L["default"]["lines"]), "all lines used"); assert any(line(0, d) != line(1, d) for d in days)

for d in days:
    q = [U.headlines(i, d) for i in range(4)]
    for b in U.HEADS: assert len({x[b] for x in q}) == 4, f"two hills share a {b} title on {d}"; n += 1
    assert len({line(i, d) for i in range(3)}) == 3; n += 1
for b in U.HEADS: ok({U.headlines(0, T + dt.timedelta(i))[b] for i in range(200)}, set(L["headlines"][b]), f"all {b} titles used"); ok({"{day}" in x for x in L["headlines"][b]}, {b in ("go", "maybe", "chance", "far")}, f"{b} titles name the day only when there is one")

# The Weather Service grid: units, hours, words
def v(uom, *q): return {"uom": uom and "wmoUnit:" + uom, "values": [{"validTime": t, "value": x} for t, x in q]}
W = lambda *q: [{"coverage": c, "weather": w} for c, w in q] or [{"coverage": None, "weather": None}]
D1 = "2027-01-15T07:00:00+00:00/P1D"            # midnight to midnight in Boise
g = {"temperature": v("degC", ("2027-01-15T07:00:00+00:00/PT11H", -10), ("2027-01-15T18:00:00+00:00/PT13H", 0)), "windGust": v("km_h-1", ("2027-01-15T07:00:00+00:00/PT8H", 200), ("2027-01-15T15:00:00+00:00/PT9H", 48.28032), ("2027-01-16T00:00:00+00:00/PT5H", 200)),
     "skyCover": v("percent", (D1, 20)), "weather": v(None, (D1, W())), "minTemperature": v("degC", ("2027-01-15T02:00:00+00:00/PT14H", -5), ("2027-01-16T02:00:00+00:00/PT14H", -20))}
today = lambda g, kept=None, **k: U.conditions(T, k.get("resort"), k.get("fc"), U.grid_day(g, "America/Boise", T, kept), k.get("temps"))
c = today(g); ok((c["temp_f"], c["wind_gust_mph"], c["overnight_low_f"], c["sky"], c["precip_type"]), (32.0, 30.0, 23.0, "clear", "none"), "grid")          # gusts at night don't count
sky = lambda x: today({**g, "skyCover": v("percent", (D1, x))})["sky"]; ok([sky(x) for x in (25, 26, 87, 88)], ["clear", "partly_cloudy", "partly_cloudy", "overcast"], "sky")
wx = lambda *q: today({**g, "weather": v(None, (D1, W(*q)))}); ok(wx(("likely", "rain_showers"))["precip_type"], "rain", "rain"); ok(wx(("definite", "snow"))["precip_type"], "snow", "snow"); ok(wx(("likely", "rain"), ("likely", "snow"))["precip_type"], "snow", "tie goes to snow")
ok(wx(("chance", "rain"))["precip_type"], "none", "only a chance"); ok(wx(("areas", "fog"))["sky"], "fog", "fog"); ok(wx(("patchy", "fog"))["sky"], "clear", "patchy fog")
ok(today({**g, "windGust": v("m_s-1", (D1, 20))})["wind_gust_mph"], None, "units we don't know"); ok(set(today({}).values()), {None}, "empty grid")
late = {k: {**x, "values": [q for q in x["values"] if q["validTime"] >= "2027-01-16"]} for k, x in g.items()}
ok(today(late)["temp_f"], None, "evening, nothing saved"); ok({k: x for k, x in today(late, U.grid_day(g, "America/Boise", T)).items() if k != "wind_gust_mph"}, {k: x for k, x in c.items() if k != "wind_gust_mph"}, "evening, morning remembered")

# Resort, forecast, refreeze
R = lambda at: {"at": at, "h24": 7.0, "depth": 40.0}; F = lambda a: {"days": [{"d": a, "mean": 2.4}, {"d": "2027-01-16", "mean": 3.6}]}
c = today(g, resort=R("2027-01-15T05:10"), fc=F("2027-01-15")); ok((c["new_snow_24h_in"], c["base_depth_in"], c["forecast_snow_48h_in"]), (7.0, 40.0, 6.0), "resort and forecast")
c = today(g, resort=R("2027-01-14T09:30"), fc=F("2027-01-14")); ok((c["new_snow_24h_in"], c["base_depth_in"], c["forecast_snow_48h_in"]), (None, 40.0, None), "yesterday's report")
ok([U.refroze(x) for x in ([33] * 24 + [27] * 24, [27] * 24 + [33] * 24, [33] * 24 + [28] * 24, [32] * 24 + [20] * 24, [33, None, 27], [33] * 20 + [None] * 28)], [True, False, False, False, True, None], "refreeze")

# Missing or broken file: no line, no crash
real, get = U.ROOT, U.get
def fake(url, raw=False): raise RuntimeError("offline")
U.get = fake; now = dt.datetime(2027, 1, 15, 9, tzinfo=ZoneInfo("America/Boise")); H = {"slug": "bogus", "lat": 0, "lon": 0, "tz": "America/Boise", "snotel": "x"}; D = {"resort": None, "fc": None}
with tempfile.TemporaryDirectory() as d:
    U.ROOT = pathlib.Path(d); f = U.ROOT / "snow_lines.json"; go = lambda: U.today_line(H, 0, now, D, U.ROOT / "none.html"); ok(go(), None, "missing file")
    for s in ("", "{oops", "[]", "[1]", '{"conditions": []}', json.dumps({**L, "conditions": [{"id": "x"}]}), json.dumps({**L, "default": {}})): f.write_text(s); ok(go(), None, "broken file " + s[:30])
    f.write_text(json.dumps(L)); ok(go()["id"], "just_go", "good file, every source down")
    D["resort"] = R("2027-01-15T05:10"); ok(go()["id"], "powder_day", "good file, weather down")
    bad = json.loads(json.dumps(L)); bad["conditions"][0]["triggers"] = {"new_snow_24h_in": {"over": 3}}; f.write_text(json.dumps(bad)); ok(go(), None, "a rule word we don't know")
    # Tomorrow's line: what the page says from noon on
    f.write_text(json.dumps(L)); D["fc"] = {"morn": 8.0, "days": [{"d": f"2027-01-{x}", "mean": m} for x, m in ((15, 9), (16, 1), (17, 1))]}; D["resort"] = R("2027-01-15T05:10"); go(); q = D["next"]
    ok((q["d"], q["id"], q["vals"]["new_snow_24h_in"], q["vals"]["forecast_snow_48h_in"]), ("2027-01-16", "powder_day", 8.0, 2.0), "tomorrow uses the forecast, not this morning's report")
    D["fc"]["morn"] = None; go(); ok(D["next"]["vals"]["new_snow_24h_in"], None, "no forecast for the morning")
    f.write_text(json.dumps({**L, "conditions": [], "default": {**L["default"], "lines": ["Liquid powder today."]}})); ok(go()["text"], "Liquid powder today.", "today says today"); ok(D["next"]["text"], "Liquid powder tomorrow.", "tomorrow says tomorrow")
    U.get = lambda u, raw=False: {"properties": {"forecastGridData": "x"}} if "points" in u else {"properties": g}; f.write_text(json.dumps(L))
    g = {"temperature": v("degC", ("2027-01-16T07:00:00+00:00/P1D", -20)), "minTemperature": v("degC", ("2027-01-16T02:00:00+00:00/PT14H", -25))}; go(); ok((D["next"]["id"], D["next"]["vals"]["temp_f"], D["next"]["vals"]["overnight_low_f"]), ("bitter_cold", -4.0, -13.0), "tomorrow's own weather, tonight's low")
U.ROOT, U.get = real, get
# Whether lifts run or terrain opens is the resort's call, so no line or warning says anything about it (the owner's rule)
import re as _re
ok(_re.findall(r"(?i)lift status|(?:close|shut|stop)\w* (?:the )?(?:lift|chair|terrain)|closed|(?:lift|chair)s?\b[^.\"]*(?:spin|run|turn|clos|hold|open)", (U.ROOT / "snow_lines.json").read_text()), [], "nothing about lifts running or closing")
print(n, "checks passed")

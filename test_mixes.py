"""Checks the Beta pages' station mixes with made-up storms. No internet needed. Run: python3 test_mixes.py"""
import datetime as dt, json, math
import mixes, update as U
B = mixes.HILLS["sunvalley-beta"]
n = 0
def ok(got, want, what):
    global n; n += 1
    same = math.isclose(got, want, abs_tol=.051) if isinstance(want, float) and got is not None else got == want
    assert same, f"{what}: got {got!r}, wanted {want!r}"
# Direction, right at each edge
for d, f in ((160, "SW"), (235, "SW"), (236, "NW"), (330, "NW"), (331, "N"), (0, "N"), (360, "N"), (60, "N"), (61, "any"), (159, "any"), (None, "any"), (float("nan"), "any"), (235.6, "NW")): ok(B.flow(d), f, f"wind {d}")
for f in B.MIX:
    ok(sum(B.weights(f).values()), 1.0, f + " shares add to 1")
    for s in B.MIX[f]: w = B.weights(f, [x for x in B.STATIONS if x != s]); ok(sum(w.values()), 1.0, f"{f} without {s}"); ok(s in w, False, "missing station has no share")
ok(B.weights("SW")["450"], .35, "southwest leans on Dollarhide"); ok("895" in B.weights("SW"), False, "no Chocolate Gulch in a southwest storm")
# Mix: 10 inches everywhere is 10, plus the lift for Chocolate Gulch where it counts
ten = dict.fromkeys(B.STATIONS, 10)
for f, x in (("SW", 10.0), ("NW", 11.05), ("N", 10.7), ("any", 10.45)): ok(B.blend(f, ten), x, "ten everywhere, " + f)
ok(B.blend("SW", {"450": 8, "601": 4, "537": None, "490": None}), 6.0, "two stations out"); ok(B.blend("SW", {"450": 8}), None, "one station isn't enough"); ok(B.blend("NW", {}), None, "nothing in")
# Wind: snowy hours decide; north winds either side of 0 average to north, not south
s, d = B.wind([(10, 200, 1), (10, 300, 0), (10, 300, 0)]); ok(B.flow(d), "SW", "wind while it snowed"); ok(B.flow(B.wind([(10, 350, 1), (10, 10, 1)])[1]), "N", "around north"); ok(B.wind([(None, None, 1)]), None, "no wind")
# Snow ratio and rain
ok([B.ratio(t) for t in (14.9, 15, 23, 24, 30, 30.5, None)], [15, 13, 13, 11, 11, 9, 11], "ratio")
ok(B.fresh(6, .6, 20), 7.26, "70% water, 30% depth"); ok(B.fresh(0, .8, 36), 0.0, "rain"); ok(B.fresh(-2, .5, 36), 0.0, "rain on snow"); ok(B.fresh(1, 0, 10), 0.0, "depth wobble"); ok(B.fresh(0, .1, 10), 0.0, "gauge wobble"); ok(B.fresh(12, .1, 10), None, "bad depth sensor"); ok(B.fresh(None, .5, 10), None, "no depth")
# A whole storm, hour by hour
t0 = dt.datetime(2027, 1, 10); L = lambda f: [{"date": (t0 + i * B.H).strftime("%Y-%m-%d %H:%M"), "value": f(i)} for i in range(96)]; rise = lambda a, b: (lambda i: a + b * min(1, max(0, (i - 30) / 12)))
raw = lambda d, w, t=20: [{"stationElement": {"elementCode": k}, "values": L(f)} for k, f in (("SNWD", rise(40, d)), ("WTEQ", rise(10, w)), ("TOBS", lambda i: t))]
S = {s: B.smooth(raw(10, 1)) for s in B.STATIONS}; F = lambda f: {(t0 + dt.timedelta(k)).date(): f for k in range(-1, 5)}; g = B.gains(S, F("SW")); ok(max(g.values()), 12.1, "10 in of depth and 1 in of water at 20 F"); ok(max(B.gains(S, F("NW")).values()), 13.4, "same storm from the northwest")
ok(g[max(g)], 0, "quiet again at the end"); ok(max(B.gains({k: v for k, v in S.items() if k != "601"}, F("SW")).values()), 12.1, "Lost-Wood down"); ok(max(B.gains(S, {}).values()), round(12.1 * 1.045, 1), "no wind on record"); ok(B.gains({}, {}), {}, "no stations")
wet = {s: B.smooth(raw(0, 1, 36)) for s in B.STATIONS}; ok(max(B.gains(wet, F("SW")).values()), 0, "a day of rain")
bad = raw(10, 1); bad[0]["values"][50]["value"] = -99.9; bad[1]["values"][51]["value"] = None; ok(max(B.gains({**S, "450": B.smooth(bad)}, F("SW")).values()), 12.1, "a bad reading and a missing one")
e = max(g); q = B.now_at(S["450"], e); ok((q["depth"], q["temp"]), (50, 20), "latest reading"); ok(B.now_at(None, e), {"depth": None, "d24": None, "w24": None, "temp": None}, "dead station")
# The forecast's directions: past day 10, or with no wind, the everyday mix
today = dt.date(2027, 1, 10); H = {"lat": 0, "lon": 0, "elev_m": 1, "tz": "America/Boise", "slug": "sunvalley-beta"}; T = [(dt.datetime(2027, 1, 10) + i * B.H).strftime("%Y-%m-%dT%H:%M") for i in range(384)]; real = U.get
def fake(url, raw=False):
    if "wind" in url:
        if down: raise RuntimeError("offline")
        return {"hourly": {"time": T, "wind_speed_700hPa": [40] * 384, "wind_speed_700hPa_member01": [40] * 384, "wind_direction_700hPa": [200] * 24 + [290] * 360, "wind_direction_700hPa_member01": [210] * 24 + [None] * 360}}
    return {"hourly": {"time": T, "precipitation": [1] * 384, "precipitation_member01": [1] * 384, "temperature_2m": [0] * 384}}
U.get = fake; down = False; o = list(U.flows(H, today).values()); ok([o[i]["flow"] for i in (0, 1, 9, 10, 15)], ["SW", "NW", "NW", "any", "any"], "days ahead"); ok(o[0]["wind"], [25, 205], "mph and degrees"); ok(o[12]["wind"], None, "too far out")
down = True; ok({x["flow"] for x in U.flows(H, today).values()}, {"any"}, "wind source down"); U.get = real
HILLS = json.loads((U.ROOT / "hills.json").read_text()); ok({h["slug"] for h in HILLS if h.get("mix")}, set(mixes.HILLS), "every Beta has a mix")
for h in HILLS:
    if h.get("mix"): ok(set(h["mix"]["factor"]), set(mixes.HILLS[h["slug"]].MIX), "a factor for every direction"); ok(h["resort_as"] in {x["slug"] for x in HILLS if not x.get("mix")}, True, "sits beside a regular page")
# The other Betas: the owner's directions at each edge, shares and boosts, and what happens when a station is out
def edges(m, want):
    for d, f in want: ok(m.flow(d), f, f"wind {d}")
G, R = mixes.HILLS["bogus-beta"], mixes.HILLS["brundage-beta"]
edges(G, ((110, "SE"), (159, "SE"), (160, "SW"), (235, "SW"), (236, "W"), (330, "W"), (331, "any"), (0, "any"), (109, "any"), (None, "any")))
edges(R, ((190, "SW"), (275, "SW"), (276, "NW"), (350, "NW"), (351, "any"), (0, "any"), (189, "any"), (None, "any")))
for m, want in ((G, {"SW": 11.25, "W": 10.7, "SE": 11.0, "any": 10.9}), (R, {"SW": 11.1, "NW": 10.675, "any": 10.75})):
    ok(set(m.MIX), {f for *_, f in m.WAYS} | {"any"}, "a mix for every direction"); ok(set(m.words["names"]), set(m.STATIONS), "a name for every station"); ok(set(m.words["short"]), set(m.MIX), "a label for every direction")
    for f, x in want.items():
        ok(sum(m.MIX[f].values()), 1.0, "shares add to 1"); ok(m.blend(f, dict.fromkeys(m.STATIONS, 10)), x, "ten everywhere, " + f)
        for s in m.MIX[f]: w = m.weights(f, [q for q in m.STATIONS if q != s]); ok(sum(w.values()), 1.0, f"{f} without {s}"); ok(s in w, False, "missing station has no share")
    S2 = {s: mixes.smooth(raw(10, 1)) for s in m.STATIONS}; f = m.WAYS[0][2]; ok(max(m.gains(S2, F(f)).values()), round(12.1 * want[f] / 10 * m.scale, 1), "a whole storm"); ok(max(m.base_gain(S2, t) or 0 for t in S2[m.base]["WTEQ"]), 12.1 * m.scale, "base is its own station")
    ok(max(m.gains({m.base: S2[m.base]}, F(f)).values(), default=None), None, "one station isn't enough")
ok(G.blend("SW", {"978": None, "550": 10, "637": 5}), 8.0, "Bogus Basin station out"); ok(R.blend("SW", {"370": 10, "740": None, "782": 10}), (.55 * 12 + .15 * 10) / .7, "Secesh out")
for h in HILLS:
    a, b = U.lapse(h); m = mixes.HILLS.get(h["slug"]); ok((a, b), (0, 0) if not m else ((m.up_m - h["elev_m"]) * .0065, (h["elev_m"] - m.low_m) * .0065), "colder up top, warmer at the base")
ok(U.lapse(next(h for h in HILLS if h["slug"] == "sunvalley-beta"))[0], 0, "Sun Valley's models are already read up high")
# Season so far: 1 inch a day against each hill's normal
day = lambda k, v=1: {dt.datetime(2026, 11, 1) + dt.timedelta(k + 1): v}; many = lambda ks: {t: v for k in ks for t, v in day(k).items()}
N = json.loads((U.ROOT / "normals.json").read_text()); ok(set(N), {x["slug"] for x in json.loads((U.ROOT / "hills.json").read_text())}, "normals for every hill")
for s, q in N.items():
    ok(len(q["day"]), 166, "Nov 1 to Apr 15"); z = U.so_far({"slug": s}, many(range(30)), 2026); ok((z["in"], z["to"], z["normal"]), (30, "2026-11-30", round(sum(q["day"][:30]))), s + " season so far")
B2 = {"slug": "bogus"}; ok(U.so_far(B2, many(range(9)), 2026), None, "too early"); ok(U.so_far(B2, {}, 2026), None, "nothing in"); ok(U.so_far(B2, many(range(0, 60, 2)), 2026), None, "too many gaps"); ok(U.so_far({"slug": "nowhere"}, many(range(30)), 2026), None, "a hill without normals")
g = many([k for k in range(30) if k != 20]); ok(U.so_far(B2, g, 2026)["normal"], round(sum(N["bogus"]["day"][:30]) - N["bogus"]["day"][20]), "a missing day leaves both sides"); ok(U.so_far(B2, many(range(173)), 2026), None, "season over"); ok(U.so_far(B2, {**many(range(30)), dt.datetime(2026, 11, 1): 9, dt.datetime(2026, 11, 5, 7): 9}, 2026)["in"], 30, "only midnights after Nov 1")
# Is an update due? A page that isn't there yet must not stop the run
import due, pathlib
N0 = dt.datetime(2027, 1, 10, 20, tzinfo=dt.timezone.utc); ago = lambda h: N0 - dt.timedelta(hours=h)
ok(due.built(pathlib.Path("no-such-page.html")).year, 2000, "missing page"); ok(due.due(N0, [ago(1), due.built(pathlib.Path("no-such-page.html"))]), True, "one page missing"); ok(due.due(N0, [ago(1), ago(5)]), False, "all fresh"); ok(due.due(N0, [ago(1), ago(6)]), True, "one page old")
# A site that never answers: three full tries, one short one, then skipped. Other sites aren't affected
tries = []; keep = U.urllib.request.urlopen
def dead(q, timeout): tries.append(timeout); raise U.urllib.error.URLError("timed out")
U.urllib.request.urlopen = dead
for i in range(5):
    try: U.get(f"https://dead.example/{i}")
    except RuntimeError: pass
ok(tries, [25, 25, 25, 8], "tries at a dead site"); tries.clear()
try: U.get("https://other.example/")
except RuntimeError: pass
ok(tries, [25, 25, 25], "another site still gets its tries"); U.urllib.request.urlopen = keep; U.DOWN.clear()
# The models' own water reads the same on a hill's two pages, and isn't touched by our scaling or cooling
today = U.dt.date(2027, 1, 5); hrs = [(U.dt.datetime(2027, 1, 5) + U.dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(384)]; keep = U.get, U.upper_temp
U.get = lambda u, raw=False: {"hourly": {"time": hrs, "precipitation": [1.27] * 384, "temperature_2m": [-5.0] * 384, "precipitation_member01": [0.0] * 384, "temperature_2m_member01": [-5.0] * 384}}
U.upper_temp = lambda h: {}
for slug in ("bogus", "brundage", "sunvalley"):
    a, b = (U.forecast(next(h for h in HILLS if h["slug"] == s), today)["days"] for s in (slug, slug + "-beta"))
    ok([x["water"] for x in a], [x["water"] for x in b], slug + ": same water on both pages"); ok(set(a[0]["water"].values()), {0.6}, slug + ": plain water, 24 hours x 0.05 in, averaged with a dry run")
U.get, U.upper_temp = keep
ok({s: m.scale for s, m in mixes.HILLS.items()}, {"sunvalley-beta": 1, "bogus-beta": .75, "brundage-beta": .85}, "inches trimmed to the resorts' reports, Sun Valley left alone")
ok([round(U.lapse(h)[0], 1) for h in HILLS if h.get("mix")], [0.0, 0.0, 3.0], "only Brundage is cooled for the top")
print(n, "checks passed")

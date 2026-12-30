"""Checks the Sun Valley (Beta) station mix with made-up storms. No internet needed. Run: python3 test_baldy.py"""
import datetime as dt, json, math
import baldy as B, update as U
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
today = dt.date(2027, 1, 10); H = {"lat": 0, "lon": 0, "elev_m": 1, "tz": "America/Boise", "slug": "x"}; T = [(dt.datetime(2027, 1, 10) + i * B.H).strftime("%Y-%m-%dT%H:%M") for i in range(384)]; real = U.get
def fake(url, raw=False):
    if "wind" in url:
        if down: raise RuntimeError("offline")
        return {"hourly": {"time": T, "wind_speed_700hPa": [40] * 384, "wind_speed_700hPa_member01": [40] * 384, "wind_direction_700hPa": [200] * 24 + [290] * 360, "wind_direction_700hPa_member01": [210] * 24 + [None] * 360}}
    return {"hourly": {"time": T, "precipitation": [1] * 384, "precipitation_member01": [1] * 384, "temperature_2m": [0] * 384}}
U.get = fake; down = False; o = list(U.flows(H, today).values()); ok([o[i]["flow"] for i in (0, 1, 9, 10, 15)], ["SW", "NW", "NW", "any", "any"], "days ahead"); ok(o[0]["wind"], [25, 205], "mph and degrees"); ok(o[12]["wind"], None, "too far out")
down = True; ok({x["flow"] for x in U.flows(H, today).values()}, {"any"}, "wind source down"); U.get = real
h = json.loads((U.ROOT / "hills.json").read_text())[-1]; ok(h["slug"], "sunvalley-beta", "last hill"); ok(set(h["mix"]["factor"]), set(B.MIX), "a factor for every direction")
# Season so far: 1 inch a day against each hill's normal
day = lambda k, v=1: {dt.datetime(2026, 11, 1) + dt.timedelta(k + 1): v}; many = lambda ks: {t: v for k in ks for t, v in day(k).items()}
N = json.loads((U.ROOT / "normals.json").read_text()); ok(set(N), {x["slug"] for x in json.loads((U.ROOT / "hills.json").read_text())}, "normals for every hill")
for s, q in N.items():
    ok(len(q["day"]), 166, "Nov 1 to Apr 15"); z = U.so_far({"slug": s}, many(range(30)), 2026); ok((z["in"], z["to"], z["normal"]), (30, "2026-11-30", round(sum(q["day"][:30]))), s + " season so far")
B2 = {"slug": "bogus"}; ok(U.so_far(B2, many(range(9)), 2026), None, "too early"); ok(U.so_far(B2, {}, 2026), None, "nothing in"); ok(U.so_far(B2, many(range(0, 60, 2)), 2026), None, "too many gaps"); ok(U.so_far({"slug": "nowhere"}, many(range(30)), 2026), None, "a hill without normals")
g = many([k for k in range(30) if k != 20]); ok(U.so_far(B2, g, 2026)["normal"], round(sum(N["bogus"]["day"][:30]) - N["bogus"]["day"][20]), "a missing day leaves both sides"); ok(U.so_far(B2, many(range(173)), 2026), None, "season over"); ok(U.so_far(B2, {**many(range(30)), dt.datetime(2026, 11, 1): 9, dt.datetime(2026, 11, 5, 7): 9}, 2026)["in"], 30, "only midnights after Nov 1")
print(n, "checks passed")

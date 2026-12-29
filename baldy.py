"""Sun Valley (Beta): five SNOTEL stations around Baldy, weighted by where the storm comes from. Standard library only. Used by update.py and backtest/baldy_beta.py.
The weights, the lift for Chocolate Gulch and the snow ratios are the owner's. No station sits on Baldy, but its snow has been measured by hand about once a month since 1979:
over 61 gaps between those surveys this mix came out 2% high on water (Dollarhide alone 36% high), so nothing is scaled on top of it."""
import datetime as dt, math, statistics as st
import snow24
H = dt.timedelta(hours=1)
STATIONS = {"450": ("Dollarhide Summit", 8390), "601": ("Lost-Wood Divide", 7870), "537": ("Hyndman Creek", 7590), "490": ("Galena Summit", 8790), "895": ("Chocolate Gulch", 6310)}
MIX = {"SW": {"450": .35, "601": .35, "537": .20, "490": .10}, "NW": {"601": .40, "895": .30, "450": .20, "490": .10},
       "N": {"490": .45, "601": .35, "895": .20}, "any": {"450": .30, "601": .35, "490": .20, "895": .15}}
LIFT = {"NW": 1.35, "N": 1.35, "any": 1.30}          # Chocolate Gulch sits low, in the lee of the Smoky Mountains
NAMES = {"SW": "Southwest", "NW": "Pacific northwest", "N": "North", "any": "No clear direction"}
RATIO = ((15, 15), (24, 13), (30.0001, 11), (999, 9))      # under 15 F, 15 to 23, 24 to 30, over 30: inches of fresh snow per inch of water

def flow(deg):
    """Which mix a 700 mb wind direction (degrees it blows from) calls for."""
    if deg is None or not math.isfinite(deg): return "any"
    d = round(deg) % 360
    return "SW" if 160 <= d <= 235 else "NW" if 236 <= d <= 330 else "N" if d >= 331 or d <= 60 else "any"

def wind(rows):
    """[(speed, direction, water)] -> (speed, direction) while it was snowing: hours with more water count for more. None without any wind."""
    q = [(s, math.radians(d), (w or 0) + .002) for s, d, w in rows if s is not None and d is not None]
    if not q: return None
    n = sum(w for *_, w in q); u, v = (sum(-s * f(d) * w for s, d, w in q) / n for f in (math.sin, math.cos))
    return math.hypot(u, v), math.degrees(math.atan2(-u, -v)) % 360

def weights(f, have=STATIONS):
    """Each station's share. A missing station's share is spread over the rest."""
    w = {s: x for s, x in MIX[f].items() if s in have}; n = sum(w.values())
    return {s: x / n for s, x in w.items()} if n else {}

def lift(f, s): return LIFT.get(f, 1) if s == "895" else 1

def blend(f, v):
    """The weighted mix of {station: amount or None}. None if fewer than two stations of the mix answered."""
    v = {s: x for s, x in v.items() if x is not None}; w = weights(f, v)
    return sum(x * v[s] * lift(f, s) for s, x in w.items()) if len(w) >= 2 else None

def ratio(t): return next(r for hi, r in RATIO if t < hi) if t is not None else 11

def fresh(depth, water, t):
    """New snow from a station's 24-hour change in depth and water: 70% water x ratio, 30% depth. Both have to rise, so rain, or a 0.1 in wobble in the gauge, isn't snow."""
    if depth is None or water is None: return None
    if depth >= 3 and depth > 20 * water: return None        # a glitching depth sensor, as in snow24.py
    return .7 * water * ratio(t) + .3 * depth if water >= .0995 and depth >= .5 else 0.0

def day_of(t): return (t - 12 * H).date()                    # the day most of the 24 hours ending at t fall in

def smooth(raw, daily=()):
    """One station's API lists -> cleaned hourly depth, water and temperature."""
    s = {e["stationElement"]["elementCode"]: e["values"] for e in raw}; q = {e["stationElement"]["elementCode"]: e["values"] for e in daily}
    out = {k: snow24.clean(s.get(k) or [], hi, q.get(k) or []) for k, hi in (("SNWD", 250), ("WTEQ", 100))}
    out["TOBS"] = {dt.datetime.fromisoformat(v["date"]): v["value"] for v in s.get("TOBS") or [] if v.get("value") is not None and -45 < v["value"] < 90}
    return out

def change(s, k, t):
    a, b = s[k].get(t - 24 * H), s[k].get(t)
    return None if a is None or b is None else max(0.0, b - a)

def mean_temp(S, t):
    """Lost-Wood and Dollarhide together over the 24 hours ending at t. Cold air sinks into the valley, so the low stations are left out."""
    v = [S[s]["TOBS"][t - n * H] for s in ("601", "450") if s in S for n in range(24) if t - n * H in S[s]["TOBS"]]
    return st.mean(v) if len(v) >= 12 else None

BASE_M = 1923      # Chocolate Gulch, for the base

def base_gain(S, t):
    """Chocolate Gulch by itself: new snow at the base over the 24 hours ending at t."""
    s = S["895"]; v = [s["TOBS"][t - n * H] for n in range(24) if t - n * H in s["TOBS"]]
    return fresh(change(s, "SNWD", t), change(s, "WTEQ", t), st.mean(v) if len(v) >= 12 else None)

def gains(S, flows):
    """{hour: estimated fresh snow on upper Baldy over the 24 hours ending then}. S: {station: smooth(...)}. flows: {date: mix name}."""
    out = {}
    for t in sorted(set().union(*(s["WTEQ"] for s in S.values())) if S else []):
        T = mean_temp(S, t); x = blend(flows.get(day_of(t), "any"), {s: fresh(change(q, "SNWD", t), change(q, "WTEQ", t), T) for s, q in S.items()})
        if x is not None: out[t] = round(x, 1)
    return out

def now_at(s, end):
    """A station's latest: depth, 24-hour change in depth and water, temperature. None for whatever is missing or more than 6 hours old."""
    if not s: return dict.fromkeys(("depth", "d24", "w24", "temp"))
    def last(k): return next((t for n in range(7) if (t := end - n * H) in s[k]), None)
    d, w, c = last("SNWD"), last("WTEQ"), last("TOBS"); diff = lambda k, t, n: None if t is None or t - 24 * H not in s[k] else round(s[k][t] - s[k][t - 24 * H], n) + 0.0
    return {"depth": round(s["SNWD"][d]) if d else None, "d24": diff("SNWD", d, 0), "w24": diff("WTEQ", w, 1), "temp": round(s["TOBS"][c]) if c else None}

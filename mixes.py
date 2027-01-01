"""The Beta pages: several SNOTEL stations around a hill, weighted by where the storm comes from. Standard library only. Used by update.py and backtest/betas.py.
Every hill is one Mix in HILLS and runs the same code. The weights, the lifts and the snow ratios are the owner's. "words" is what the page calls things.
How each mix compares with snow measured by hand is in README.md.
"scale" brings a mix's inches down to what the resort reports, matched storm by storm (README.md, "Inches against the resorts"). Water isn't touched."""
import datetime as dt, math, statistics as st
import snow24
H = dt.timedelta(hours=1)
RATIO = ((15, 15), (24, 13), (30.0001, 11), (999, 9))      # under 15 F, 15 to 23, 24 to 30, over 30: inches of fresh snow per inch of water

def wind(rows):
    """[(speed, direction, water)] -> (speed, direction) while it was snowing: hours with more water count for more. None without any wind."""
    q = [(s, math.radians(d), (w or 0) + .002) for s, d, w in rows if s is not None and d is not None]
    if not q: return None
    n = sum(w for *_, w in q); u, v = (sum(-s * f(d) * w for s, d, w in q) / n for f in (math.sin, math.cos))
    return math.hypot(u, v), math.degrees(math.atan2(-u, -v)) % 360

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

def now_at(s, end):
    """A station's latest: depth, 24-hour change in depth and water, temperature. None for whatever is missing or more than 6 hours old."""
    if not s: return dict.fromkeys(("depth", "d24", "w24", "temp"))
    def last(k): return next((t for n in range(7) if (t := end - n * H) in s[k]), None)
    d, w, c = last("SNWD"), last("WTEQ"), last("TOBS"); diff = lambda k, t, n: None if t is None or t - 24 * H not in s[k] else round(s[k][t] - s[k][t - 24 * H], n) + 0.0
    return {"depth": round(s["SNWD"][d]) if d else None, "d24": diff("SNWD", d, 0), "w24": diff("WTEQ", w, 1), "temp": round(s["TOBS"][c]) if c else None}

class Mix:
    def __init__(self, stations, ways, mix, lift, proxy, base, low_m, up_m, words, scale=1):
        """stations {id: (name, feet)}; ways [(from, to, flow)] in whole degrees, "any" is everything else; mix {flow: {id: share}}; lift {flow: {id: times}};
        proxy: stations whose temperature sets the snow ratio; base: the station that is the base; low_m, up_m: the heights the forecast reads the air temperature at for the base and the top."""
        self.scale = scale
        self.STATIONS, self.WAYS, self.MIX, self.LIFT, self.proxy, self.base, self.low_m, self.up_m, self.words = stations, ways, mix, lift, proxy, base, low_m, up_m, words
    wind, ratio, fresh, smooth, now_at, H = staticmethod(wind), staticmethod(ratio), staticmethod(fresh), staticmethod(smooth), staticmethod(now_at), H

    def flow(self, deg):
        """Which mix a 700 mb wind direction (degrees it blows from) calls for."""
        if deg is None or not math.isfinite(deg): return "any"
        d = round(deg) % 360
        return next((f for a, b, f in self.WAYS if (a <= d <= b if a <= b else d >= a or d <= b)), "any")

    def weights(self, f, have=None):
        """Each station's share. A missing station's share is spread over the rest."""
        w = {s: x for s, x in self.MIX[f].items() if have is None or s in have}; n = sum(w.values())
        return {s: x / n for s, x in w.items()} if n else {}

    def lift(self, f, s): return self.LIFT.get(f, {}).get(s, 1)

    def blend(self, f, v):
        """The weighted mix of {station: amount or None}. None if fewer than two stations of the mix answered."""
        v = {s: x for s, x in v.items() if x is not None}; w = self.weights(f, v)
        return sum(x * v[s] * self.lift(f, s) for s, x in w.items()) if len(w) >= 2 else None

    def mean_temp(self, S, t):
        """The proxy stations together over the 24 hours ending at t."""
        v = [S[s]["TOBS"][t - n * H] for s in self.proxy if s in S for n in range(24) if t - n * H in S[s]["TOBS"]]
        return st.mean(v) if len(v) >= 12 else None

    def base_gain(self, S, t):
        """The base station by itself: new snow over the 24 hours ending at t."""
        s = S[self.base]; v = [s["TOBS"][t - n * H] for n in range(24) if t - n * H in s["TOBS"]]
        x = fresh(change(s, "SNWD", t), change(s, "WTEQ", t), st.mean(v) if len(v) >= 12 else None); return None if x is None else x * self.scale

    def gains(self, S, flows):
        """{hour: estimated fresh snow on the upper mountain over the 24 hours ending then}. S: {station: smooth(...)}. flows: {date: mix name}."""
        out = {}
        for t in sorted(set().union(*(s["WTEQ"] for s in S.values())) if S else []):
            T = self.mean_temp(S, t); x = self.blend(flows.get(day_of(t), "any"), {s: fresh(change(q, "SNWD", t), change(q, "WTEQ", t), T) for s, q in S.items()})
            if x is not None: out[t] = round(x * self.scale, 1)
        return out

HILLS = {
    "sunvalley-beta": Mix(          # Cold air sinks into the valley, so the low stations are left out of proxy. Chocolate Gulch sits low, in the lee of the Smoky Mountains
        {"450": ("Dollarhide Summit", 8390), "601": ("Lost-Wood Divide", 7870), "537": ("Hyndman Creek", 7590), "490": ("Galena Summit", 8790), "895": ("Chocolate Gulch", 6310)},
        [(160, 235, "SW"), (236, 330, "NW"), (331, 60, "N")],
        {"SW": {"450": .35, "601": .35, "537": .20, "490": .10}, "NW": {"601": .40, "895": .30, "450": .20, "490": .10}, "N": {"490": .45, "601": .35, "895": .20}, "any": {"450": .30, "601": .35, "490": .20, "895": .15}},
        {"NW": {"895": 1.35}, "N": {"895": 1.35}, "any": {"895": 1.30}}, ("601", "450"), "895", 1923, 2557,
        {"names": {"450": "Dollarhide", "601": "Lost-Wood", "537": "Hyndman", "490": "Galena Summit", "895": "Chocolate Gulch"}, "count": "five", "upper": "Upper Baldy", "turn": "The Simple page starts from the same water. This page’s inches differ because they’re fresh snow, before it settles.", "around": "around Baldy",
         "check": "No USDA station sits on Baldy, but its snow gets measured by hand about once a month. Over 21 winters, this mix of stations averaged within 2% of the water measured there, though a single month could be off by an inch or so of water. Dollarhide alone read about a third too high.",
         "from": {"SW": "southwest", "NW": "west or northwest, off the Pacific", "N": "north"}, "short": {"SW": "Southwest", "NW": "Pacific NW", "N": "North", "any": "Unclear"},
         "bump": {"NW": "Chocolate Gulch gets bumped up because the Smoky Mountains block some of its snow", "N": "Chocolate Gulch gets bumped up because the Smoky Mountains block some of its snow"},
         "any": "The wind doesn’t point to one clear direction for the next storm, so the stations get their everyday shares.", "heights": "Upper is about 8,000 to 9,150 feet, and the base is about 5,750 to 7,800."}),
    "bogus-beta": Mix(
        {"978": ("Bogus Basin", 6370), "637": ("Mores Creek Summit", 6090), "550": ("Jackson Peak", 7060), "830": ("Trinity Mountain", 7790)},
        [(160, 235, "SW"), (236, 330, "W"), (110, 159, "SE")],
        {"SW": {"978": .50, "550": .30, "637": .20}, "W": {"550": .45, "978": .35, "637": .20}, "SE": {"978": .40, "830": .35, "550": .25}, "any": {"978": .45, "550": .35, "637": .20}},
        {"SW": {"978": 1.25}, "W": {"978": 1.20}, "SE": {"978": 1.25}, "any": {"978": 1.20}}, ("550", "978"), "978", 1942, 1942,      # the top's colder air made warm storms come out too deep, so both use the station's height
        {"names": {"978": "Bogus Basin", "637": "Mores Creek", "550": "Jackson Peak", "830": "Trinity"}, "count": "four", "upper": "Upper Bogus", "turn": "The Simple page starts from the same water. This page’s inches differ because they count four stations and fresh snow before it settles, then get trimmed to line up with what the resort reports.", "around": "around Bogus",
         "check": "The Bogus Basin station is a good match for the base. We haven’t found snow measurements near the top to check against, so the upper mountain number is an estimate we can’t confirm yet. In late December’s two storms it came out higher than the resort’s reports, so we trim its inches by 25%. That’s only two storms, so we’ll keep checking. The other three stations are 25 to 38 miles away.",
         "from": {"SW": "south or southwest", "W": "west or northwest", "SE": "southeast"}, "short": {"SW": "Southwest", "W": "West", "SE": "Southeast", "any": "Other"},
         "bump": dict.fromkeys(("SW", "W", "SE"), "the Bogus Basin station gets bumped up because it sits 1,200 feet below the top"),
         "any": "The next storm isn’t coming from one of the usual directions, so the stations get their everyday shares.", "heights": "Upper is near the top of Shafer Butte, about 7,580 feet, and the base is the Bogus Basin station at 6,370."}, scale=.75),
    "brundage-beta": Mix(           # USDA renamed 782 from Squaw Flat to Puhi Flat
        {"370": ("Brundage Reservoir", 6280), "740": ("Secesh Summit", 6530), "782": ("Puhi Flat", 6240), "319": ("Bear Basin", 5350)},
        [(190, 275, "SW"), (276, 350, "NW")],
        {"SW": {"370": .55, "740": .30, "782": .15}, "NW": {"740": .45, "370": .45, "319": .10}, "any": {"370": .50, "740": .35, "782": .15}},
        {"SW": {"370": 1.20}, "NW": {"370": 1.15}, "any": {"370": 1.15}}, ("740", "370"), "370", 1914, 2378,
        {"names": {"370": "Brundage Reservoir", "740": "Secesh Summit", "782": "Puhi Flat", "319": "Bear Basin"}, "count": "four", "upper": "Upper Brundage", "turn": "The Simple page starts from the same water. This page’s inches differ because they count four stations, fresh snow before it settles, and colder air up top, then get trimmed to line up with what the resort reports.", "around": "around Brundage",
         "check": "Snow used to be measured by hand near the top of Brundage, at 7,310 feet. In the five winters we can compare, 1987 to 1991, this mix came up with about 79% of the water measured there, and the reservoir station alone came up with 68%. So it gets closer on water. In late December’s two storms its inches came out higher than the resort’s reports, so we trim them by 15%. That’s only two storms, so we’ll keep checking.",
         "from": {"SW": "southwest or west", "NW": "northwest or north"}, "short": {"SW": "Southwest", "NW": "Northwest", "any": "Other"},
         "bump": dict.fromkeys(("SW", "NW"), "the reservoir gets bumped up because it sits 1,500 feet below the top"),
         "any": "The next storm isn’t coming from one of the usual directions, so the stations get their everyday shares.", "heights": "Upper is near the top, about 7,800 feet, and the base is the reservoir station at 6,280."}, scale=.85),
}

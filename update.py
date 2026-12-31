"""Fetch forecast and snow station data for each hill in hills.json and write one self-contained page per hill.
Standard library only. Run: python3 update.py"""
import datetime as dt, functools, hashlib, html, json, math, pathlib, re, statistics as st, sys, urllib.request, time
from zoneinfo import ZoneInfo
import mixes, snow24, verify

ROOT = pathlib.Path(__file__).parent
MODELS = {"gfs05": "GFS (US)", "ncep_aigefs025": "AIGEFS (US AI)", "ecmwf_ifs025": "ECMWF (Europe)", "ecmwf_aifs025": "AIFS (Europe's AI)", "gem_global": "GEM (Canada)"}
LEVELS = (3, 6, 12)
SPANS = ((0, 3), (3, 10), (10, 16))

DOWN = {}                       # sites that timed out three times this run get one short try after that, then they're skipped so the rest of the page isn't held up
@functools.lru_cache(None)      # hills share NOAA's outlook
def get(url, raw=False):
    err = None; site = url.split("/")[2]
    if DOWN.get(site, 0) >= 2: raise RuntimeError(f"{url.split('?')[0]}: skipped, the site isn't answering")
    for n in range(1 if site in DOWN else 3):
        t0 = time.time()
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "powder-page/1.0"}), timeout=8 if site in DOWN else 25).read()
            return b.decode() if raw else json.loads(b)
        except Exception as e: err = e
        finally:
            if time.time() - t0 > 8: print(f"slow: {time.time() - t0:.0f} s, try {n + 1}, {url[:90]} {url.split('models=')[-1][:20] if 'models=' in url else ''}", file=sys.stderr, flush=True)
    if "timed out" in str(err): DOWN[site] = DOWN.get(site, 0) + 1
    raise RuntimeError(f"{url.split('?')[0]}: {err}")

def so_far(h, g, y):
    """New snow since Nov 1 against normal for the date, from normals.json (backtest/season.py). Each day is the 24 hours ending at midnight.
    Normal counts only the days that have a reading. None before 10 days are in, after Apr 15, or if over a tenth of the days are missing."""
    try: n = json.loads((ROOT / "normals.json").read_text())[h["slug"]]
    except (OSError, ValueError, KeyError): return None
    H = dt.timedelta(hours=24); a = dt.datetime(y, 11, 1); got = {(t - a).days - 1: v for t, v in g.items() if t.hour == 0 and t > a}; got = {k: v for k, v in got.items() if 0 <= k < 166}
    if not got: return None
    end = max(got); normal = sum(n["day"][k] for k in got)
    if end < 9 or len(got) < .9 * (end + 1) or (max(g) - a).days > 170: return None
    return {"in": round(sum(got.values())), "normal": round(normal), "pct": round(100 * sum(got.values()) / normal), "to": (a + end * H).date().isoformat(), "winters": n["winters"]}

def station(h, today):
    y = today.year if today.month >= 10 else today.year - 1
    u = ("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets=" + h["snotel"] +
         f"&elements=WTEQ,SNWD,PREC&duration=DAILY&beginDate={y}-10-01&endDate={today}")
    raw = get(u)[0]["data"]; s = {e["stationElement"]["elementCode"]: {v["date"][:10]: v.get("value") for v in e["values"]} for e in raw}
    out, prev = [], None
    for d in sorted(s["SNWD"]):
        r = {"d": d, "depth": s["SNWD"][d], "swe": s["WTEQ"].get(d), "prec": s["PREC"].get(d)}
        if prev and None not in (r["depth"], prev["depth"], r["swe"], prev["swe"], r["prec"], prev["prec"]):
            r["wet"] = round(max(0, r["prec"] - prev["prec"]), 2)
        out.append(r); prev = r
    b = f"{y}-10-30" if today.isoformat() > f"{y}-10-30" else f"{y}-10-01"
    data = get("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets=" + h["snotel"] +
               f"&elements=WTEQ,SNWD,PREC&duration=HOURLY&beginDate={b}%2000:00&endDate={today}%2023:00")[0]["data"]
    g = snow24.gains(data, raw); best = snow24.by_day(g); end = max(g)                     # most in any 24 hours, snow24.py
    rows = {r["d"]: r for r in out}
    for d, v in best.items():
        if end >= dt.datetime(d.year, d.month, d.day, 23): rows.setdefault(d.isoformat(), {"d": d.isoformat(), "depth": None})["new"] = v
    nov = dt.datetime(y, 11, 1); H = dt.timedelta(hours=24)
    spells = [{"a": (t - H).isoformat(), "b": t.isoformat(), "in": v} for t, v in snow24.storms({t: v for t, v in g.items() if t >= nov}, 2)]
    return [rows[k] for k in sorted(rows)], spells, so_far(h, g, y)

def frozen(c): return min(1, max(0, (2.5 - c) / 2))      # all snow at 0.5 C and colder, all rain at 2.5 C and warmer

def snowfall(h, mm, c):
    f = c * 9 / 5 + 32
    return mm / 25.4 * frozen(c) * next(r for t, r in h["fluff"] if f <= t)

def logistic(w, x): return 1 / (1 + math.exp(-(w[0] + sum(a * b for a, b in zip(w[1:], x)))))

def upper_temp(h):
    """{hour: temperature near 10,000 ft (700 mb), C}, averaged over the GFS runs, the same model the rule was tested on. {} if it doesn't answer."""
    try:
        r = get(f"https://ensemble-api.open-meteo.com/v1/ensemble?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
                f"&hourly=temperature_700hPa&models=gfs05&forecast_days=16&timezone={h['tz']}")["hourly"]
    except RuntimeError as e: print("upper temperature:", e, file=sys.stderr); return {}
    out = {}
    for i, t in enumerate(r["time"]):
        v = [r[k][i] for k in r if k.startswith("temperature") and r[k][i] is not None]
        if v: out[t] = st.mean(v)
    return out

def lapse(h):
    """C colder at the top, and warmer at the base, than the height the models are asked for. The Betas share the regular page's requests, so nothing is downloaded twice."""
    m = mixes.HILLS.get(h.get("slug")) if h.get("mix") else None
    return ((m.up_m - h["elev_m"]) * .0065, (h["elev_m"] - m.low_m) * .0065) if m else (0, 0)

def flows(h, today):
    """The Betas: each forecast day's wind near 10,000 ft (700 mb) while it snows, and the station weights that go with it. Past day 10 it's too far out, so the no-direction mix."""
    q = f"https://ensemble-api.open-meteo.com/v1/ensemble?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"; end = f"&models=gfs05&forecast_days=16&timezone={h['tz']}"
    M = mixes.HILLS[h["slug"]]; P = get(q + "&hourly=precipitation,temperature_2m" + end)["hourly"]; rows = {}      # the same request forecast() makes, so it's only sent once
    try: W = get(q + "&hourly=wind_speed_700hPa,wind_direction_700hPa" + end)["hourly"]
    except RuntimeError as e: print("wind aloft:", e, file=sys.stderr); W = {}
    keys = [k for k in P if k.startswith("precipitation")]; at = {t: i for i, t in enumerate(W.get("time", []))}
    for i, t in enumerate(P["time"]):
        for k in keys:
            j = at.get(t); s, d = (None if j is None or a not in W else W[a][j] for a in (k.replace("precipitation", n) for n in ("wind_speed_700hPa", "wind_direction_700hPa")))
            rows.setdefault(t[:10], []).append((s, d, P[k][i]))
    out = {}
    for n in range(16):
        d = (today + dt.timedelta(n)).isoformat(); v = rows.get(d, []); w = mixes.wind(v) if n <= 9 else None; f = M.flow(w[1] if w else None)
        out[d] = {"flow": f, "wind": [round(w[0] / 1.609344), round(w[1]) % 360] if w else None, "w": {s: round(x, 3) for s, x in M.weights(f).items()}}
    return out

def past_flows(h, today, y):
    """{date: mix} for this winter's days, from the wind on record. Saved in log/, so a day's snow doesn't change later and each run only asks for the last few days."""
    f = ROOT / "log" / f"{h['slug']}-wind.json"; log = verify.load(f); days = [(dt.date(y, 10, 30) + dt.timedelta(n)) for n in range((today - dt.date(y, 10, 30)).days + 1)]; ask = [d for d in days if d.isoformat() not in log or (today - d).days <= 2]
    if ask:
        try:
            r = get(f"https://historical-forecast-api.open-meteo.com/v1/forecast?latitude={h['lat']}&longitude={h['lon']}&start_date={ask[0]}&end_date={today}&hourly=precipitation,wind_speed_700hPa,wind_direction_700hPa&models=gfs_seamless&timezone=Etc%2FGMT%2B8")["hourly"]; q = {}
            for t, p, s, d in zip(r["time"], r["precipitation"], r["wind_speed_700hPa"], r["wind_direction_700hPa"]): q.setdefault(t[:10], []).append((s, d, p))
            for d, v in q.items():
                w = mixes.wind(v)
                if w: log[d] = [round(w[0] / 1.609344), round(w[1]) % 360]
            verify.dump(f, log)
        except RuntimeError as e: print("past wind:", e, file=sys.stderr)
    return {dt.date.fromisoformat(d): mixes.HILLS[h["slug"]].flow(v[1]) for d, v in log.items()}

def several(h, today):
    """A Beta's stations: this winter's estimated snow on the upper mountain, the biggest spells, and how each station is doing now."""
    M = mixes.HILLS[h["slug"]]; y = today.year if today.month >= 10 else today.year - 1; begin = max(dt.date(y, 10, 1), min(today, dt.date(y, 10, 30)))
    u = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets=" + ",".join(f"{s}:ID:SNTL" for s in M.STATIONS)
    hr = {q["stationTriplet"].split(":")[0]: q["data"] for q in get(f"{u}&elements=WTEQ,SNWD,TOBS&duration=HOURLY&beginDate={begin}%2000:00&endDate={today}%2023:00")}
    day = {q["stationTriplet"].split(":")[0]: q["data"] for q in get(f"{u}&elements=WTEQ,SNWD&duration=DAILY&beginDate={begin}&endDate={today}")}
    S = {s: mixes.smooth(hr[s], day.get(s) or []) for s in M.STATIONS if hr.get(s)}; F = past_flows(h, today, y); g = M.gains(S, F)
    if not g: raise ValueError("no station readings")
    end = max(g); best = snow24.by_day(g); snow = [{"d": d.isoformat(), "depth": None, "new": v} for d, v in sorted(best.items()) if end >= dt.datetime(d.year, d.month, d.day, 23)]
    H = dt.timedelta(hours=24); spells = [{"a": (t - H).isoformat(), "b": t.isoformat(), "in": v} for t, v in snow24.storms({t: v for t, v in g.items() if t >= dt.datetime(y, 11, 1)}, 2)]
    now = [dict(mixes.now_at(S.get(s), end), id=s, name=n, ft=ft) for s, (n, ft) in M.STATIONS.items()]; T0 = M.mean_temp(S, end)
    b = M.base_gain(S, end) if M.base in S else None
    return snow, spells, so_far(h, g, y), {"at": end.isoformat(), "stations": now, "upper": g[end], "base": None if b is None else round(b, 1), "ratio": round(mixes.ratio(T0) * M.scale) if T0 is not None else None}

def forecast(h, today, beta=None):
    """Odds come from rules tested in backtest/: average water across the models, scaled to the station, plus temperature aloft -> chance of 3, 6, 12 in.
    Days 0-9 for 3 and 6 in use water and temperature (temp_rule.py). The rest, or everything if the temperature is missing, uses water alone (odds.py).
    "raw" is the plain share of model runs that get there, kept for grading only.
    beta (the Beta pages only): from flows(). Its storm direction adjusts each day's water, and "base" is added for the bottom of the mountain."""
    days = [(today + dt.timedelta(n)).isoformat() for n in range(16)]; per, water, liquid, sent = {}, {}, {}, {}; wet = h["wet"]; W = h["odds"]; mix = h.get("mix") or {}; up, down = lapse(h); turnf = {d: mix["factor"][x["flow"]] for d, x in (beta or {}).items()}; low = {}
    for m in MODELS:
        try:
            H = get(f"https://ensemble-api.open-meteo.com/v1/ensemble?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
                    f"&hourly=precipitation,temperature_2m&models={m}&forecast_days=16&timezone={h['tz']}")["hourly"]
        except RuntimeError as e: print("forecast:", e, file=sys.stderr); continue
        mem = []; idx = {}; wsum, wall, wn = [0.0] * len(H["time"]), [0.0] * len(H["time"]), [0] * len(H["time"])
        scale = [wet[m] * turnf.get(hr[:10], 1) for hr in H["time"]]
        for i, hr in enumerate(H["time"]): idx.setdefault(hr[:10], []).append(i)
        for k in H:
            if not k.startswith("precipitation"): continue
            t = H.get(k.replace("precipitation", "temperature_2m")); tot, n, cum, own = {}, {}, [0.0], {}
            for i, (hr, p) in enumerate(zip(H["time"], H[k])):
                miss = p is None or not t or t[i] is None; s = 0 if miss else snowfall(h, p * scale[i], t[i] - up); cum.append(cum[-1] + s)
                if not miss:
                    d = hr[:10]; tot[d] = tot.get(d, 0) + s; own[d] = own.get(d, 0) + p / 25.4; n[d] = n.get(d, 0) + 1; wsum[i] += p * scale[i] / 25.4 * frozen(t[i] - up); wall[i] += p * scale[i] / 25.4; wn[i] += 1
            if mix:
                b = {}
                for i, (hr, p) in enumerate(zip(H["time"], H[k])):
                    if p is not None and t and t[i] is not None: b[hr[:10]] = b.get(hr[:10], 0) + snowfall(h, p * wet[m] * mix["base"], t[i] + down)
                for d, v in b.items(): low.setdefault(d, {}).setdefault(m, []).append(v)
            for d in own: sent.setdefault(d, {}).setdefault(m, []).append(own[d])
            good = [d in idx and n.get(d, 0) >= 20 for d in days]
            def peak(d):                               # most in any 24 hours ending that day
                return max(cum[e] - cum[max(0, e - 24)] for e in range(idx[d][0] + 1, idx[d][-1] + 2))
            mem.append({"day": [tot[d] if g else None for d, g in zip(days, good)], "max": [peak(d) if g else None for d, g in zip(days, good)], "morn": cum[30] - cum[6] if all(good[:2]) else None})
        if mem:
            per[m] = mem
            for i, hr in enumerate(H["time"]):
                if wn[i]: water.setdefault(hr, []).append(wsum[i] / wn[i]); liquid.setdefault(hr, []).append(wall[i] / wn[i])
    if not per: return None
    first = dt.datetime.fromisoformat(days[0]); cum = [0.0]
    hrs = [(first + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(384)]; T7 = upper_temp(h); air = [T7.get(x) for x in hrs]
    for x in hrs: v = water.get(x); cum.append(cum[-1] + (st.mean(v) if v else 0))
    liq = [st.mean(liquid[x]) if x in liquid else 0 for x in hrs]; W7 = W["temp"]
    def aloft(a, b):                                   # sqrt of the water in hours a..b-1 and the temperature while it falls, as the rule wants them
        if any(x is None for x in air[a:b]): return None
        q = [x + .002 / 6 for x in liq[a:b]]; t = (sum(x * y for x, y in zip(q, air[a:b])) / sum(q) + 8) / 5
        return math.sqrt(sum(liq[a:b])), min(W7["range"][1], max(W7["range"][0], t))
    out = []
    for i, d in enumerate(days):
        v, w = ({m: [x[f][i] for x in mem if x[f][i] is not None] for m, mem in per.items()} for f in ("day", "max")); v = {m: x for m, x in v.items() if x}
        if not v: continue
        x = math.sqrt(max(cum[e] - cum[max(0, e - 24)] for e in (24 * i + 6, 24 * i + 12, 24 * i + 18, 24 * i + 24))); k = min(i, 14) / 10
        mean = st.mean(st.mean(q) for q in v.values()); a, b, c = h["top"][0 if i == 0 else min(3, (i + 2) // 3)]
        p = {str(L): round(min(W["cap"][str(L)][min(i, 14)], logistic(W["day"][str(L)], (x, k, x * k))), 3) for L in LEVELS}; before = dict(p)
        z = i <= 9 and aloft(*max(((max(0, e - 24), e) for e in (24 * i + 6, 24 * i + 12, 24 * i + 18, 24 * i + 24)), key=lambda w: sum(liq[w[0]:w[1]])))
        if z:
            q, t = z
            for L in ("3", "6"): p[L] = round(min(W7["cap"][L][i], logistic(W7["day"][L], (q, k, q * k, t, t * t, q * t, q * t * t))), 3)
            p["12"] = min(p["12"], p["6"])
        out.append({"d": d, "p": p, "before": before,
                    "raw": {str(L): round(st.mean(sum(a >= L for a in q) / len(q) for q in w.values() if q), 3) for L in LEVELS},
                    "mean": round(mean, 1) + 0.0, "hi": round(max(mean, a + b * math.sqrt(mean) + c * mean), 1) + 0.0,      # 1 past day in 10 went above hi, backtest/inches_range.py
                    **({"base": round(min(mean, st.mean(st.mean(q) for q in low[d].values())), 1) + 0.0} if d in low else {}),
                    "models": {MODELS[m]: round(st.mean(q), 1) + 0.0 for m, q in v.items()},
                    "water": {MODELS[m]: round(st.mean(sent[d][m]), 2) + 0.0 for m in v}})      # inches of water straight from each model, before any of our adjustments, so a hill's two pages match
    spans = [{"from": a, "to": b, "p": round(logistic(W["span"][j], (math.sqrt(cum[24 * b] - cum[24 * a]),)), 3), "normal": h["normal_spans"][j]} for j, (a, b) in enumerate(SPANS)]
    for j, w in enumerate(W7["span"]):
        z = aloft(24 * SPANS[j][0], 24 * SPANS[j][1])
        if z: q, t = z; spans[j]["p"] = round(logistic(w, (q, t, t * t, q * t, q * t * t)), 3)
    def total(a, b):                                   # snow over days a..b-1: 1 run in 10 below, middle, 1 in 10 above
        q = sorted(sum(x["day"][a:b]) for mem in per.values() for x in mem if None not in x["day"][a:b])
        return [round(q[int(f * len(q))], 1) + 0.0 for f in (.1, .5, .9)] if q else None
    return {"days": out, "spans": spans, "members": sum(len(x) for x in per.values()), "used": [MODELS[m] for m in per], "morn": (lambda q: round(st.mean(q), 1) + 0.0 if q else None)([st.mean(x) for x in ([a["morn"] for a in mem if a["morn"] is not None] for mem in per.values()) if x]),      # 6 am today to 6 am tomorrow, what the resort should report in the morning
            "next3": total(1, 4), "tomorrow": total(1, 2)}

def hrrr(h, today):
    """HRRR, NOAA's 2-mile model, for tomorrow only: it runs about two days out. None when it doesn't reach the end of tomorrow yet."""
    r = get(f"https://api.open-meteo.com/v1/forecast?latitude={h['lat']}&longitude={h['lon']}&elevation={h['elev_m']}"
            f"&hourly=precipitation,temperature_2m&models=ncep_hrrr_conus&forecast_days=3&timezone={h['tz']}")["hourly"]
    d = (today + dt.timedelta(1)).isoformat(); q = [(p, t) for hr, p, t in zip(r["time"], r["precipitation"], r["temperature_2m"]) if hr[:10] == d and None not in (p, t)]
    return round(sum(snowfall(h, p, t - lapse(h)[0]) for p, t in q), 1) if len(q) >= 23 else None

def noaa_dates(s):
    """'DEC 28, 2026 - JAN 01, 2027' or 'DEC 27 - 31 2026' -> two dates."""
    m = re.match(r"([A-Z]{3})[A-Z]* (\d+)(?:, (\d{4}))? - (?:([A-Z]{3})[A-Z]* )?(\d+),? (\d{4})", s.strip()); y = int(m[6]); d = lambda mon, day, yr: dt.datetime.strptime(f"{mon} {day} {yr}", "%b %d %Y").date()
    b = d(m[4] or m[1], m[5], y); a = d(m[1], m[2], m[3] or y); return (a if a <= b else a.replace(year=y - 1)), b

def noaa_parse(texts, today):
    """texts: newest first, (kind, issued date, text). Idaho's line in the 6-10 and 8-14 day outlooks, and the strongest heavy-snow risk naming Idaho's part of the West. Old ones are dropped."""
    out = {"rows": [], "risk": None}
    for kind, day, t in texts:
        if (today - day).days > 3: continue
        if kind == "FXUS06" and not out["rows"]:
            when, idaho = re.findall(r"DAY OUTLOOK FOR ([A-Z].*)", t), re.findall(r"IDAHO\s+([ANB])\s+([ANB])\b", t)
            sure = re.findall(r"CONFIDENCE\s+FOR\s+THE\s+\S+\s+DAY\s+PERIOD:[^,]*,\s*([1-5])\s+(?:out|on\s+a\s+scale)", t)      # the forecaster's own 1 to 5, for the whole country
            if len(when) == len(idaho) == 2:
                for w, (temp, wet), c in zip(when, idaho, sure if len(sure) == 2 else (None, None)):
                    a, b = noaa_dates(w)
                    if b >= today: out["rows"].append({"from": a.isoformat(), "to": b.isoformat(), "temp": temp, "wet": wet, "sure": int(c) if c else None})
        if kind == "FXUS21" and out["risk"] is None:
            m = re.search(r"HAZARDS\s*\n(.*?)DETAILED", t, re.S)
            if not m: continue
            L = [re.sub(r"\s+", " ", x).strip() for x in re.split(r"\n\s*\n", m[1])]; out["risk"] = ""
            west = lambda x: re.search(r"Idaho|Intermountain|Interior West|Rockies", re.sub(r"(?:Southern|Central|Southern and Central|Central and Southern) Rockies", "", x) if "Northern" not in x else x)
            for lev in ("High", "Moderate", "Slight"):
                q = [x for x in L if x.startswith(lev + " risk") and re.search(r"\bsnow\b", x) and west(x)]
                if q: out["risk"] = {"level": lev, "text": re.sub(r"(?:, (?:Sun|Mon|Tue|Wed|Thu|Fri|Sat)(?:-(?:Sun|Mon|Tue|Wed|Thu|Fri|Sat))?)+(?=, )", "", q[0])}; break
    return {**out, "risk": out["risk"] or None} if out["rows"] or out["risk"] else None

@functools.lru_cache(None)      # one outlook for all the hills
def noaa(today):
    """NOAA's Climate Prediction Center outlooks for Idaho, from the Weather Service's text feed. Shown beside the odds, never mixed in."""
    L = sorted((x for x in get("https://api.weather.gov/products/types/PMD")["@graph"] if x["wmoCollectiveId"] in ("FXUS06", "FXUS21")), key=lambda x: x["issuanceTime"], reverse=True); o = {"rows": [], "risk": None}; T = []
    for kind in ("FXUS06", "FXUS21"):
        for x in [x for x in L if x["wmoCollectiveId"] == kind][:4]:       # other bulletins share the code, so look past a few
            T.append((kind, dt.date.fromisoformat(x["issuanceTime"][:10]), get("https://api.weather.gov/products/" + x["id"])["productText"]))
            if re.search(r"IDAHO\s+[ANB]" if kind == "FXUS06" else r"HAZARDS\s*\n", T[-1][2]): break
    o = noaa_parse(T, today)
    if o: verify.keep_noaa(today, o)
    return o

N, Q = r"(\d+(?:\.\d+)?)", r"\s*[\"\u201d\u2033]"
RESORT = {      # what each resort's page says, in the order it prints it
    "bogus": (rf"Season Total (?P<season>{N}){Q}.*?Total Depth (?P<depth>{N}){Q}.*?24H (?P<h24>{N}){Q}.*?Last 7 Days (?P<d7>{N}){Q}.*?Last update: (?P<at>[A-Z][a-z]+ \d+)[a-z]*, (?P<clock>\d+:\d\d [AP]M)", "%B %d"),
    "brundage": (rf"Last Updated (?P<at>\d+/\d+)/\d+ (?P<clock>\d+:\d\d ?[AP]M).*?Base \([\d,]+'\) 24 Hours: (?P<h24>{N}){Q}.*?1 Week: (?P<d7>{N}){Q} Lakeview \([\d,]+'\) 24 Hours: (?P<up24>{N}){Q}.*?Snow Depths Base: (?P<depth>{N}){Q}.*?Season Snowfall \(Base\): (?P<season>{N}){Q}", "%m/%d"),
    "sunvalley": ((rf"Snowfall {N}{Q} Overnight (?P<h24>{N}){Q} 24 hours (?P<d7>{N}){Q} 7 days (?P<depth>{N}){Q} Base (?P<season>{N}){Q} Season Last Updated: (?P<at>[A-Z][a-z]+ \d+), (?P<clock>\d+:\d\d [AP]M)",      # since December 27, 2026: number first, Bald Mountain before Dollar
        rf"Last Updated: (?P<at>[A-Z][a-z]+ \d+), (?P<clock>\d+:\d\d [AP]M) MT Bald Mountain Dollar Mountain Snow Report Overnight {N}{Q} Base (?P<depth>{N}){Q} 24 hours (?P<h24>{N}){Q} Season (?P<season>{N}){Q} 7 days (?P<d7>{N}){Q}"), "%b %d")}

def resort_parse(slug, page, today):
    """The resort's own snow report. Raises if the page's wording changed. verify.seen() dates it."""
    x = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", page); x = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))); pat, fmt = RESORT[slug]; m = next(filter(None, (re.search(p, x) for p in ((pat,) if isinstance(pat, str) else pat))), None)
    if not m: i = max(0, x.lower().find("last updat")); raise ValueError(f"snow report wording changed. It now reads: {x[max(0, i - 150):i + 450]}")
    at = dt.datetime.strptime(f"{m['at']} {today.year} {m['clock'].replace(' ', '')}", fmt + " %Y %I:%M%p")
    if at.date() > today + dt.timedelta(1): at = at.replace(year=today.year - 1)       # a December report read in January
    o = {k: float(v) for k, v in m.groupdict().items() if k not in ("at", "clock")}
    if o["h24"] > 60 or o["h24"] > o["d7"] + 1 or o["depth"] > 300: raise ValueError(f"snow report looks wrong: {o}")
    return {"at": at.isoformat(timespec="minutes"), **o}

def spread(fc, nw, hi, today):
    """Does the Weather Service land inside the range of our model runs? Compares tomorrow and the two days after."""
    k = [(today + dt.timedelta(n)).isoformat() for n in (1, 2, 3)]; r = fc["next3"]; n = round(sum(nw["snow"][d] for d in k), 1) if nw and all(d in nw["snow"] for d in k) else None
    flag = None
    if n is not None and r: flag = "nws-high" if n > r[2] + 1 else "nws-low" if n < r[0] - 1 else "spread-wide" if r[2] - r[0] >= 8 else "aligned"
    return {"range3": r, "nws3": n, "tomorrow": {"range": fc["tomorrow"], "nws": nw["snow"].get(k[0]) if nw else None, "hrrr": hi}, "flag": flag}

def nws(h):
    p = get(f"https://api.weather.gov/points/{h['lat']},{h['lon']}")["properties"]
    g = get(p["forecastGridData"])["properties"]; z = ZoneInfo(h["tz"]); snow, lvl = {}, {}
    for v in g["snowfallAmount"]["values"]:
        t = dt.datetime.fromisoformat(v["validTime"].split("/")[0]).astimezone(z).date().isoformat()
        snow[t] = snow.get(t, 0) + (v["value"] or 0) / 25.4
    for v in g["snowLevel"]["values"]:
        if v["value"] is None: continue
        t = dt.datetime.fromisoformat(v["validTime"].split("/")[0]).astimezone(z).date().isoformat()
        lvl.setdefault(t, []).append(v["value"] * 3.28084)
    per = get(p["forecast"])["properties"]["periods"][:4]
    return {"snow": {k: round(v, 1) for k, v in snow.items()}, "level": {k: round(max(v), -2) for k, v in lvl.items()},
            "text": [{"name": x["name"], "text": x["detailedForecast"]} for x in per]}

DAY = range(8, 17)              # the skiing day: hours starting 8 am to 4 pm
MAYBE = {"slight_chance", "chance", "isolated", "few", "patchy"}       # not likely enough to call it a rain or snow day
WET = {"rain": {"rain", "rain_showers", "drizzle", "freezing_rain", "freezing_drizzle"}, "snow": {"snow", "snow_showers"}, "fog": {"fog", "freezing_fog", "ice_fog"}}

def spans_of(g, key, unit):
    """[(start, end, value)] of one field in the Weather Service's grid. Nothing if the units aren't the ones we convert from."""
    f = g.get(key) or {}; out = []
    if unit and f.get("uom") != "wmoUnit:" + unit: return out
    for v in f.get("values") or []:
        a, n = v["validTime"].split("/"); a = dt.datetime.fromisoformat(a); m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", n)
        if m and v["value"] is not None: out.append((a, a + dt.timedelta(days=int(m[1] or 0), hours=int(m[2] or 0), minutes=int(m[3] or 0)), v["value"]))
    return out

def grid_day(g, tz, today, kept=None):
    """Today's 8 am to 5 pm from the grid: {"hours": {hour: [temp F, gust mph, sky %, kinds of weather]}, "low": last night's low F}.
    The grid drops hours once they pass, so those come from kept, what the last update saved."""
    z = ZoneInfo(tz); kept = kept or {}; hours = {}
    F, G, S, W = (spans_of(g, *x) for x in (("temperature", "degC"), ("windGust", "km_h-1"), ("skyCover", "percent"), ("weather", None)))
    for n in DAY:
        t = dt.datetime(today.year, today.month, today.day, n, tzinfo=z); f, w, s, x = (next((v for a, b, v in q if a <= t < b), None) for q in (F, G, S, W)); old = (kept.get("hours") or {}).get(str(n)) or [None] * 4
        kinds = None if x is None else sorted({k for e in x if e.get("weather") and e.get("coverage") not in MAYBE for k, names in WET.items() if e["weather"] in names})
        now = [None if f is None else round(f * 9 / 5 + 32, 1), None if w is None else round(w / 1.609344, 1), s, kinds]; hours[str(n)] = [b if a is None else a for a, b in zip(now, old)]
    low = [v for a, b, v in spans_of(g, "minTemperature", "degC") if b.astimezone(z).date() == today and b.astimezone(z).hour <= 12]
    return {"hours": hours, "low": round(low[0] * 9 / 5 + 32, 1) if low else kept.get("low")}

def refroze(temps):
    """Station temperatures (F) in order: above 32 and later below 28. None if fewer than 36 of the last 48 hours reported."""
    warm = again = False
    for x in temps:
        if x is None: continue
        warm = warm or x > 32; again = again or (warm and x < 28)
    return True if again else False if sum(x is not None for x in temps) >= 36 else None

def station_temps(h, now):
    a = (now - dt.timedelta(hours=48)).strftime("%Y-%m-%d %H:%M"); e = now.strftime("%Y-%m-%d")
    r = get(f"https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets={h['snotel']}&elements=TOBS&duration=HOURLY&beginDate={a[:10]}%2000:00&endDate={e}%2023:00")
    return [v.get("value") for v in sorted(r[0]["data"][0]["values"], key=lambda v: v["date"]) if v["date"] >= a]

def conditions(today, resort, fc, day, temps, ahead=False):
    """The values snow_lines.json checks. None means we don't know, and a trigger never matches that.
    ahead: today is really tomorrow, so its new snow is our forecast for the 24 hours before the lifts open."""
    H = list(((day or {}).get("hours") or {}).values()); col = lambda i: [x[i] for x in H if x[i] is not None]; F, G, S, W = (col(i) if len(col(i)) >= 5 else [] for i in range(4))
    much = lambda k: sum(k in x for x in W); fog = W and much("fog") * 2 > len(W); wet = {k: much(k) for k in ("rain", "snow")} if W else None; ds = [x for x in (fc or {}).get("days") or [] if x["d"] >= today.isoformat()]
    fresh = resort and resort["at"][:10] == today.isoformat()           # yesterday's report isn't about the last 24 hours any more
    cloud = st.mean(S) if S else None
    return {"new_snow_24h_in": (fc or {}).get("morn") if ahead else resort["h24"] if fresh else None, "base_depth_in": resort["depth"] if resort else None,
            "forecast_snow_48h_in": round(ds[0]["mean"] + ds[1]["mean"], 1) if len(ds) > 1 and ds[0]["d"] == today.isoformat() and ds[1]["d"] == (today + dt.timedelta(1)).isoformat() else None,
            "temp_f": max(F) if F else None, "overnight_low_f": (day or {}).get("low"), "wind_gust_mph": max(G) if G else None,
            "sky": "fog" if fog else None if cloud is None else "clear" if cloud <= 25 else "partly_cloudy" if cloud < 88 else "overcast",       # the Weather Service's own cutoffs for mostly sunny and cloudy
            "precip_type": None if wet is None else "none" if max(wet.values()) < 2 else "rain" if wet["rain"] > wet["snow"] else "snow",      # at least 2 hours of it
            "refreeze": refroze(temps) if temps else None}

TESTS = {"min": lambda v, x: v >= x, "below": lambda v, x: v < x, "equals": lambda v, x: v == x, "in": lambda v, x: v in x}

def turn(options, n, today):
    """The date picks a starting place and each hill takes the next one, so hills in the same spot say different things and nothing changes between updates."""
    return options[(int(hashlib.sha256(str(today).encode()).hexdigest(), 16) + n) % len(options)]

HEADS = ("go", "maybe", "chance", "far", "little", "dry")
def headlines(n, today):
    """One title for each odds bracket. The page picks the bracket."""
    q = json.loads((ROOT / "snow_lines.json").read_text())["headlines"]; o = {k: turn(q[k], n, today) for k in HEADS}
    if not all(isinstance(x, str) and x for x in o.values()): raise ValueError("a headline isn't text")
    return o

def snow_line(lines, vals, n, today):
    """First condition, lowest priority number first, whose triggers all match. The hill and date choose the line, so it holds all day unless the conditions change."""
    hit = lambda c: all(vals[k] is not None and all(TESTS[op](vals[k], x) for op, x in rule.items()) for k, rule in c["triggers"].items())
    c = next((c for c in sorted(lines["conditions"], key=lambda c: c["priority"]) if hit(c)), lines["default"])
    return {"id": c["id"], "label": c["label"], "text": turn(c["lines"], n, today), "note": c.get("safety_note")}

def last_day(path, today):
    """Today's weather hours saved by an earlier update."""
    try: o = json.JSONDecoder().raw_decode(path.read_text().split("const D=", 1)[1])[0]["line"]
    except (OSError, IndexError, ValueError, KeyError): return None
    return o["day"] if o and o["d"] == today.isoformat() else None

def today_line(h, n, now, D, path):
    """Today's conditions in one line, from snow_lines.json. For fun: it never touches the odds or the logs. None if the file is missing or broken."""
    def soft(name, fn):
        try: return fn()
        except Exception as e: print(f"{h['slug']} {name}: {e!r}", file=sys.stderr)
    today = now.date(); lines = soft("snow_lines.json, line skipped", lambda: json.loads((ROOT / "snow_lines.json").read_text()))
    if not lines: return None
    kept = soft("saved hours", lambda: last_day(path, today)); g = soft("today's weather", lambda: get(get(f"https://api.weather.gov/points/{h['lat']},{h['lon']}")["properties"]["forecastGridData"])["properties"]) or {}      # nws() just asked, so this is from memory
    day = soft("today's weather", lambda: grid_day(g, h["tz"], today, kept)) or kept; temps = soft("station temperatures", lambda: station_temps(h, now))
    def pick(): vals = conditions(today, D["resort"], D["fc"], day, temps); return {"d": today.isoformat(), **snow_line(lines, vals, n, today), "vals": vals, "day": day}
    def ahead():                                       # the same thing for tomorrow. The page switches to it at noon
        t = today + dt.timedelta(1); q = soft("tomorrow's weather", lambda: grid_day(g, h["tz"], t)); low = (q or {}).get("low")
        vals = conditions(t, D["resort"], D["fc"], q, temps and temps + ([] if low is None else [low]), True); x = snow_line(lines, vals, n, t)
        return {"d": t.isoformat(), **x, "text": re.sub(r"\btoday\b", "tomorrow", x["text"]), "vals": vals}
    D["next"] = soft("snow_lines.json, tomorrow skipped", ahead)
    return soft("snow_lines.json, line skipped", pick)

def score(h, today, fc, snow):
    """Keep the first forecast of each day, then grade the 3-days-ahead call against the station."""
    f = ROOT / "log" / f"{h['slug']}-24h.json"; log = json.loads(f.read_text()) if f.exists() else {}
    if fc: log.setdefault(today.isoformat(), {x["d"]: [x["p"]["6"], x["mean"]] for x in fc["days"]})
    f.write_text(json.dumps(log, separators=(",", ":"), sort_keys=True).replace('},"', '},\n"') + "\n")
    rows = []
    for r in snow:
        if r.get("new") is None: continue
        c = log.get((dt.date.fromisoformat(r["d"]) - dt.timedelta(3)).isoformat(), {}).get(r["d"])
        if c: rows.append({"d": r["d"], "p": c[0], "mean": c[1], "new": r["new"]})
    return {"since": min(log) if log else None, "rows": rows}

def last_station(path, today):
    """The station readings already on the page, if under a week old, for when USDA doesn't answer."""
    try: o = json.JSONDecoder().raw_decode(path.read_text().split("const D=", 1)[1])[0]
    except (OSError, IndexError, ValueError): return [], None
    ok = o.get("snow") and (today - dt.date.fromisoformat(o["snow"][-1]["d"])).days < 7
    return (o["snow"], o["season"]) if ok else ([], None)

def main():
    tpl = (ROOT / "template.html").read_text(); ok = False; hills = json.loads((ROOT / "hills.json").read_text())
    page_of = lambda i, h: "index.html" if i == 0 else h["slug"] + ".html"
    for i, h in enumerate(hills):
        today = dt.datetime.now(ZoneInfo(h["tz"])).date(); D = {"hill": h, "today": today.isoformat(), "missing": []}
        def part(name, fn, empty=None):
            try: return fn()
            except Exception as e:
                print(f"{h['slug']} {name}: {e!r}", file=sys.stderr); D["missing"].append(name); return empty
        if h.get("mix"):
            q = part("snow stations", lambda: several(h, today)); snow, spells, total = q[:3] if q else ([], [], None); D["beta"] = {"now": q[3] if q else None, "days": part("storm direction", lambda: flows(h, today)) or {}, "ui": {**mixes.HILLS[h["slug"]].words, "ids": list(mixes.HILLS[h["slug"]].STATIONS)}}
        else: snow, spells, total = part("snow station", lambda: station(h, today), ([], [], None))
        old = None
        if not snow: snow, old = last_station(ROOT / page_of(i, h), today)
        if h.get("second"):                                   # a second station, shown beside the first. The odds and grades stay on the first
            q = part(h["second"]["name"] + " snow station", lambda: station(h["second"], today))
            D["second"] = {"snow": q[0][-45:], "powder": sum(s["in"] >= h["powder_in"] for s in q[1])} if q else None
        D["fc"] = part("forecast models", lambda: forecast(h, today, (D.get("beta") or {}).get("days")))
        if not D["fc"]: print(h["slug"], "no forecast, page left as it was", file=sys.stderr); continue
        resort = h.get("resort_as", h["slug"]); D["nws"] = part("National Weather Service", lambda: nws(h))
        D["noaa"] = part("NOAA outlook", lambda: noaa(today))
        D["resort"] = part("resort snow report", lambda: verify.seen(resort, resort_parse(resort, get(h["report"], raw=True), today), dt.datetime.now(ZoneInfo(h["tz"]))))
        hi = part("HRRR", lambda: hrrr(h, today)); D["spread"] = spread(D["fc"], D["nws"], hi, today)
        D["was"] = verify.yesterday(h, today, D["fc"])
        D["score"] = score(h, today, D["fc"], snow); verify.keep(h, today, D, snow); D["grade"] = part("grades", lambda: verify.grade(h["slug"])); D["trust"] = part("grades", lambda: verify.trust(h["slug"])); D["snow"] = snow[-45:]
        D["versus"] = part("resort log", lambda: verify.versus(h["slug"], resort), [])
        D["season"] = {"powder": sum(s["in"] >= h["powder_in"] for s in spells), "spells": spells[:6], "total": total} if not old else old
        D["line"] = today_line(h, i, dt.datetime.now(ZoneInfo(h["tz"])), D, ROOT / page_of(i, h))
        try: D["heads"], D["heads2"] = headlines(i, today), headlines(i, today + dt.timedelta(1))      # this morning's, and the ones from noon on
        except Exception as e: print(f"{h['slug']} headlines: {e!r}", file=sys.stderr); D["heads"] = D["heads2"] = None       # the page has its own set
        D["built"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
        url = {x["slug"]: "./" if j == 0 else page_of(j, x) for j, x in enumerate(hills)}; me = h.get("resort_as", h["slug"]); pair = {x["resort_as"]: x["slug"] for x in hills if x.get("mix")}
        D["hills"] = [{"name": x["short"], "url": url[pair.get(x["slug"], x["slug"]) if h.get("mix") else x["slug"]], "here": x["slug"] == me} for x in hills if not x.get("mix")]      # a hill's button keeps you on the same kind of page
        D["kinds"] = [{"name": "Simple", "url": url[me], "here": not h.get("mix")}, {"name": "Multi-station (beta)", "url": url[pair[me]], "here": bool(h.get("mix"))}] if me in pair else []
        blob = json.dumps(D, separators=(",", ":")).replace("<", "\\u003c")
        page = tpl.replace("__RESORT__", h["name"].removesuffix(" (Beta)")).replace("__HILL__", h["name"]).replace("__SHORT__", h["short"]).replace("__SNOWIEST__", h["snowiest"]).replace("__REPORT__", h["report"]).replace("__ONTHESNOW__", h["onthesnow"]).replace("__WINTERS__", str(h["winters"])).replace("__FEET__", f"{h['snotel_ft']:,}").replace("__STATION__", h["station"].split(" station")[0]).replace("/*DATA*/null", blob)
        (ROOT / page_of(i, h)).write_text(page); ok = True; print(h["slug"], "ok", "missing:", D["missing"] or "none")
    sys.exit(0 if ok else 1)

if __name__ == "__main__": main()

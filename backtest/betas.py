"""The Beta pages: does weighting the stations by storm direction make a better forecast? Set before looking. GEFS every day, winters 2020-21 to 2025-26.
  Measured  Mix.gains() in mixes.py: the owner's mix of stations, most in any 24 hours ending each day, and midnight to midnight for the inches.
  Forecast  model water x what each station usually gets from that water, mixed with the weights for that day's forecast 700 mb wind. Days 10 and on use the no-direction mix.
  Asked     1 per-direction mix against one steady factor   2 the same with each station's catch measured separately by direction   3 against always guessing the winter average
  The direction mix is on the page whatever this says, because the owner asked for it. The result is printed either way.
python3 betas.py bogus-beta (or brundage-beta, sunvalley-beta) -> writes the hill's numbers into ../hills.json. Station readings for the first two come from fetch_betas.py"""
import json, re, sys
import numpy as np, pandas as pd
import backtest as B, mixes, snow24
from odds import LEV, SPANS, YR, boot, cv, feat, logit
from better import feats
from inches_range import quant, X as curve
from verify import TRUST
D = B.D; SLUG = next((a for a in sys.argv[1:] if a in mixes.HILLS), "sunvalley-beta"); baldy = mixes.HILLS[SLUG]; ID = list(baldy.STATIONS)
# the regular page it sits beside, the forecast point, the model's ground height there (inches.py), and the name
PAIR, PT, TER, NAME = {"sunvalley-beta": ("sunvalley", "450", 1928.12, "Sun Valley (Beta)"), "bogus-beta": ("bogus", "978", 1459.96, "Bogus Basin (Beta)"), "brundage-beta": ("brundage", "370", 1840.76, "Brundage Mountain (Beta)")}[SLUG]; LAPSE = (baldy.up_m - baldy.low_m) * .0065; EL = baldy.up_m
ALL = list(range(2008, 2026)); LOW = np.arange(64) * 6; HH = np.arange(65) * 6
load = lambda f: json.loads((D / f).read_text())
def arr(s, n, j, m=64): return np.array([(s.get(str(h)) or {}).get(n, [np.nan] * (j + 1))[j] for h in range(6, 6 * m + 1, 6)], float)
def share(a, b): return np.clip(np.minimum(LOW + 6, b) - np.maximum(LOW, a), 0, 6) / 6
def flow(P, U, V, a, b):
    """The mix for the hours a to b of a run, from the wind while water falls."""
    w = share(a, b); k = (w > 0) & np.isfinite(U) & np.isfinite(V) & np.isfinite(P)
    if not k.any(): return "any"
    q = w[k] * (P[k] / 25.4 + .012); u, v = (U[k] * q).sum(), (V[k] * q).sum(); return baldy.flow(np.degrees(np.arctan2(-u, -v)) % 360)
def runs(y):
    J = load(f"{'gefsd' if y >= 2020 else 'refor'}_{y}.json"); j = J["points"].index(PT)
    for r, s in J["runs"].items(): yield pd.Timestamp(r), s, j
def seen_flows(y):
    out = {}
    for r, s, j in runs(y):
        P, U, V = (arr(s, n, j) for n in "puv")
        for k in range(1 if y >= 2020 else 4): out[(r + pd.Timedelta(days=k)).date()] = flow(P, U, V, 24 * k + 8, 24 * k + 32)
    return out
def temps(y): return load(f"tobs_{y}.json" if PT == "450" else f"hr_{PT}_{y}.json")
def truth():
    """Hourly 24-hour gains, {(date, station): water that day}, flows."""
    g, W, F, base = {}, {}, {}, {}
    daily = {i: load(f"{'snotel' if PT == '450' else 'daily'}_{i}.json")[0]["data"] for i in ID}
    for y in ALL:
        T = {q["stationTriplet"][:3]: q["data"] for q in temps(y)}; S = {}
        for i in ID:
            q = load(f"hourly_{i}_{y}.json") if PT == "450" else []; q = q[0]["data"] if q else [] if PT == "450" else [e for e in T.get(i) or [] if e["stationElement"]["elementCode"] != "TOBS"]
            if q: S[i] = baldy.smooth(q + [e for e in T.get(i) or [] if e["stationElement"]["elementCode"] == "TOBS"], daily[i])
        F.update(seen_flows(y)); g.update(baldy.gains(S, F))
        for t in S[baldy.base]["WTEQ"] if baldy.base in S else ():
            if t.hour == 0 and (v := baldy.base_gain(S, t)) is not None: base[pd.Timestamp((t - snow24.H).date())] = v
        for i, s in S.items():
            for t in s["WTEQ"]:
                a = t - 24 * snow24.H
                if t.hour == 0 and a in s["WTEQ"]: W[(t - snow24.H).date(), i] = s["WTEQ"][t] - s["WTEQ"][a]      # ups and downs both, so gauge wobble cancels out
    return pd.Series(g).sort_index(), pd.Series(W).unstack(), F, base
def main():
    g, W, F, base = truth(); g.to_pickle(D / f"{SLUG}_g.pkl"); W.index = pd.to_datetime(W.index); hr = g.reindex(pd.date_range(g.index[0], g.index[-1], freq="h"))
    out = {"winters": len(ALL), "normal_spans": []}
    c = [len(snow24.storms({t.to_pydatetime(): v for t, v in g[f"{y}-11-01":f"{y + 1}-04-15"].items()}, 6)) for y in ALL]; print("powder days a winter", c, "mean", round(np.mean(c), 1))
    for k in (3, 7, 6):
        n = 24 * (k - 1) + 1; r = hr.rolling(n, min_periods=int(n * .75)).max(); v = np.concatenate([r.reindex(pd.date_range(f"{y}-11-01", periods=B.NDAY - k) + pd.Timedelta(days=k)).values for y in ALL]); out["normal_spans"].append(round(float(np.nanmean(v[np.isfinite(v)] >= 6)), 3))
    R = [(y, r, arr(s, "p", j) / 25.4, *(arr(s, n, j) for n in "tuv")) for y in YR for r, s, j in runs(y)]; R = [q for q in R if not np.isnan(q[2]).any()]
    # what each station's water column gains for each inch the model makes, days 0-2, storms and dry days alike
    rows = [(y, (f := flow(P, U, V, 24 * k + 8, 24 * k + 32)), (P * share(24 * k + 8, 24 * k + 32)).sum(), *W.loc[d]) for y, r, P, T, U, V in R for k in range(3) if (d := r + pd.Timedelta(days=k)) in W.index]
    C = pd.DataFrame(rows, columns=["y", "f", "x", *W.columns]).dropna(); dry = (C.x < .05) & (C[ID].mean(axis=1) < .15); C.loc[dry, ID] = 0      # melt between storms isn't a storm's doing
    catch = {i: C[i].sum() / C.x.sum() for i in ID}
    by = {f: {i: C[C.f == f][i].sum() / max(C[C.f == f].x.sum(), 1e-9) for i in ID} for f in baldy.MIX}; share_ = (C.groupby("f").x.sum() / C.x.sum()).round(2).to_dict()
    print("station water per inch of model water", {k: round(float(v), 2) for k, v in catch.items()}, "\n  by direction", {f: {k: round(float(v), 2) for k, v in q.items()} for f, q in by.items()}, "share of water", share_)
    one = {f: baldy.blend(f, catch) for f in baldy.MIX}; two = {f: baldy.blend(f, by[f] if share_.get(f, 0) > .1 else catch) for f in baldy.MIX}; flat = sum(one[f] * share_.get(f, 0) for f in one); print("factor by direction", {k: round(float(v), 2) for k, v in one.items()}, "| measured by direction", {k: round(float(v), 2) for k, v in two.items()}, "| steady", round(flat, 2))      # north and the rest are too rare to measure
    def table(fac):
        day, span = [], []
        for y, r, P, T, U, V in R:
            Q = P * 0
            for k in range(16): Q += P * share(24 * k + 8 if k else 0, 24 * k + 32) * fac[flow(P, U, V, 24 * k + 8, 24 * k + 32) if k <= 9 else "any"]
            cum = np.r_[0, np.cumsum(Q)]; at = lambda h: np.interp(h, HH, cum)
            for k in range(15):
                t = hr[r + pd.Timedelta(days=k):r + pd.Timedelta(days=k + 1)]
                if not t.notna().mean() > .75: continue
                x, e = max((at(z) - at(max(0, z - 24)), z) for z in (24 * k + 8 + 6 * n for n in range(1, 5))); q = share(e - 24, e) * (np.maximum(Q, 0) + .002); i = q > 0
                day.append((y, k, max(x, 0), ((T[i] * q[i]).sum() / q[i].sum() - 265.15) / 5 if i.any() else np.nan, t.max()))
            for n, (a, b) in enumerate(SPANS):
                t = hr[r + pd.Timedelta(days=a + 1):r + pd.Timedelta(days=b)]
                if t.notna().mean() > .75: q = share(24 * a + 8, 24 * b + 8) * (Q + .002); i = q > 0; span.append((y, n, at(min(384, 24 * b + 8)) - at(24 * a + 8), ((T[i] * q[i]).sum() / q[i].sum() - 265.15) / 5, t.max()))
        return pd.DataFrame(day, columns=["y", "k", "x", "t", "m"]), pd.DataFrame(span, columns=["y", "n", "x", "t", "m"])
    A = {n: table(f) for n, f in (("direction", one), ("steady", dict.fromkeys(baldy.MIX, flat)), ("measured by direction", two))}
    for L in (3, 6):
        E = {}
        for n, (T, _) in A.items():
            N = T[(T.k <= 9) & T.t.notna()]; y = (N.m >= L).astype(float).values; p, c = cv(feats(N, "temperature"), y, N.y.values); E[n] = (p - y) ** 2; b = (c - y) ** 2
        print(f"{L} in, days 0-9, normal day {y.mean():.1%}")
        for n in A:
            print(f"  {n}: error cut {boot(b - E[n], b, N.y)}" + ("" if n == "steady" else f"   over steady {boot(E['steady'] - E[n], b, N.y)}"), "days 1-3", f"{1 - E[n][N.k.between(1, 3)].sum() / b[N.k.between(1, 3)].sum():.0%}", "4-6", f"{1 - E[n][N.k.between(4, 6)].sum() / b[N.k.between(4, 6)].sum():.0%}", "7-9", f"{1 - E[n][N.k.between(7, 9)].sum() / b[N.k.between(7, 9)].sum():.0%}")
    T, S = A["direction"]; O = {"day": {}, "span": [], "cap": {}, "temp": {"day": {}, "span": [], "cap": {}}}; G = ((0, 0), (1, 3), (4, 6), (7, 9), (10, 12), (13, 14)); top = .95; rnd = lambda w: [round(float(v), 4) for v in w]
    for L in LEV:
        y = (T.m >= L).astype(float).values; X = feat(T.x.values, T.k.values); p, _ = cv(X, y, T.y.values); O["day"][str(L)] = rnd(logit(X, y)); q = T.assign(p=p, h=y)
        O["cap"][str(L)] = [round(min(top, float((z.p.max() if a < 4 else min(z.p.max(), z.nlargest(50, "p").h.mean())))), 2) for a, b in G for z in [q[q.k.between(a, b)]] for _ in range(a, b + 1)]
    N = T[(T.k <= 9) & T.t.notna()].copy(); O["temp"]["range"] = [round(float(v), 2) for v in N.t[N.x > .1].quantile([.01, .99])]
    for L in (3, 6):
        y = (N.m >= L).astype(float).values; X = feats(N, "temperature"); N[f"h{L}"], N[f"p{L}"] = y, cv(X, y, N.y.values)[0]; O["temp"]["day"][str(L)] = rnd(logit(X, y)); O["temp"]["cap"][str(L)] = [round(min(top, float(N[N.k.between(a, b)].nlargest(50, f"p{L}")[f"h{L}"].mean())), 2) for a, b in G[:4] for _ in range(a, b + 1)]
    for n in range(3):
        t = S[S.n == n]; y = (t.m >= 6).astype(float).values; q = np.sqrt(t.x.clip(lower=0).values); O["span"].append(rnd(logit(q[:, None], y)))
        if n < 2: t2 = t.t.fillna(0).values; O["temp"]["span"].append(rnd(logit(np.column_stack([q, t2, t2 ** 2, q * t2, q * t2 ** 2]), y)))
    Z = N[N.k.between(1, 7)]; p = np.minimum(Z.p6, Z.k.map(lambda k: O["temp"]["cap"]["6"][int(k)])); b = np.digitize(p, TRUST); out["trust"] = [[int((b == i).sum()), round(float(p[b == i].mean()), 4), round(float(Z.h6[b == i].mean()), 4)] if (b == i).any() else [0, None, None] for i in range(5)]
    print("said, happened (6 in, days 1-7)", out["trust"], "\ncaps", O["temp"]["cap"])
    # inches: how much fresh snow the mix makes from its own water, by temperature, then the page's inches against midnight-to-midnight snow
    TB = {}
    for y in ALL:
        for q in temps(y):
            if q["stationTriplet"][:3] in baldy.proxy:
                for v in (v for e in q["data"] if e["stationElement"]["elementCode"] == "TOBS" for v in e["values"]):
                    if v.get("value") is not None: TB.setdefault(v["date"][:10], []).append(v["value"])
    TB = pd.Series({pd.Timestamp(k): np.mean(v) for k, v in TB.items() if len(v) >= 24}); mid = g[g.index.hour == 0]; mid.index = mid.index - pd.Timedelta(days=1)
    bw = pd.Series({d: baldy.blend(F.get(d.date(), "any"), {i: (None if np.isnan(v) else max(0, v)) for i, v in W.loc[d].items()}) for d in W.index}, dtype=float); Q = pd.DataFrame({"s": mid, "w": bw, "t": TB}).dropna(); Q = Q[Q.w >= .15]
    fl = Q.groupby(pd.cut(Q["t"], [-30, 15, 20, 25, 28, 31, 60]))[["s", "w"]].sum(); fl = (fl.s / fl.w).round(1).tolist(); out["fluff"] = [[a, b] for a, b in zip((15, 20, 25, 28, 31, 99), fl)]; print("inches per inch of water", out["fluff"])
    if baldy.up_m == baldy.low_m:                      # Bogus: inches per inch of water fitted to the forecast's own temperature at the station, days 0-3
        from scipy.optimize import nnls
        A_, Y_, K_ = [], [], []; edge = [a for a, _ in out["fluff"]]
        for y in YR:
            K = load(f"geft_{y}.json"); jj = K["points"].index(PT)
            for yy, r, P, T_, U, V in (q for q in R if q[0] == y):
                o = (K["runs"].get(r.date().isoformat()) or {}).get("geavg") or {}; c = np.array([np.nan if o.get(str(h)) is None else o[str(h)][jj] for h in range(6, 385, 6)], float) - 273.15 - (EL - TER) * .0065; b_ = np.searchsorted(edge, c * 1.8 + 32).clip(0, 5)
                for k in range(4):
                    m = mid.get(r + pd.Timedelta(days=k), np.nan); w = share(24 * k + 8, 24 * k + 32); q = P * w * np.clip((2.5 - c) / 2, 0, 1) * one[flow(P, U, V, 24 * k + 8, 24 * k + 32)]
                    if np.isfinite(m) and np.isfinite(q[w > 0]).all(): A_.append([q[(b_ == n) & (w > 0)].sum() for n in range(6)]); Y_.append(m); K_.append(y)
        A_, Y_, K_ = map(np.array, (A_, Y_, K_)); p = np.zeros(len(Y_))
        for y in YR: p[K_ == y] = A_[K_ == y] @ nnls(A_[K_ != y], Y_[K_ != y])[0]
        out["fluff"] = [[a, round(float(b), 1)] for a, b in zip(edge, nnls(A_, Y_)[0])]; print("refit to forecast temperature", out["fluff"], "| typical miss on winters it never saw, days 0-3", round(float(abs(p - Y_).mean()), 2), "average said", round(float(p.mean()), 2), "measured", round(float(Y_.mean()), 2))
    I = []
    for y in YR:
        K = load(f"geft_{y}.json"); jj = K["points"].index(PT)
        for yy, r, P, T_, U, V in (q for q in R if q[0] == y):
            o = (K["runs"].get(r.date().isoformat()) or {}).get("geavg") or {}; c = np.array([np.nan if o.get(str(h)) is None else o[str(h)][jj] for h in range(6, 385, 6)], float) - 273.15 - (EL - TER) * .0065
            f = c * 1.8 + 32; s = P * np.clip((2.5 - c) / 2, 0, 1) * np.select([f <= a for a, _ in out["fluff"]], [b for _, b in out["fluff"]])
            c2 = c + LAPSE; f2 = c2 * 1.8 + 32; s2 = P * np.clip((2.5 - c2) / 2, 0, 1) * np.select([f2 <= a for a, _ in out["fluff"]], [b for _, b in out["fluff"]]) * catch[baldy.base]
            for k in range(10):
                d = r + pd.Timedelta(days=k); w = share(24 * k + 8, 24 * k + 32); m = mid.get(d, np.nan); v = (s * w)[w > 0].sum() * one[flow(P, U, V, 24 * k + 8, 24 * k + 32)]
                if np.isfinite(v) and np.isfinite(m): I.append((y, k, v, m, (s2 * w)[w > 0].sum(), base.get(d, np.nan)))
    I = pd.DataFrame(I, columns=["y", "k", "f", "m", "bf", "bm"]); I["g"] = np.where(I.k == 0, 0, (I.k + 2) // 3); print("inches a day, said and measured\n", I.groupby("g")[["f", "m", "bf", "bm"]].mean().round(2).assign(r=lambda x: (x.m / x.f).round(2)).to_string())
    print(" by winter", I[I.k <= 3].groupby("y")[["f", "m"]].mean().round(2).values.tolist()); out["top"] = []
    for n in range(4):
        q = I[I.g == n]; hi = np.concatenate([(lambda z: z.m.values > np.clip(curve(z.f.values) @ quant(q[q.y != y].f, q[q.y != y].m, .9), 0, None) + .05)(q[(q.y == y) & (q.f >= 1)]) for y in YR]); out["top"].append(rnd(quant(q.f, q.m, .9))); print(f"  group {n}: above the 1-in-10 line {hi.mean():.0%} (want 10%)")
    z = I.dropna(subset=["bf", "bm"]); fix = z.bm.sum() / z.bf.sum(); print(f"base scaled x{fix:.2f} to match {baldy.STATIONS[baldy.base][0]}"); out["odds"] = O; out["catch"] = {k: round(float(v), 3) for k, v in catch.items()}; out["base"] = round(float(catch[baldy.base] * fix), 3); out["mixes"] = {k: round(v, 3) for k, v in one.items()}; out["flat"] = round(flat, 3); (D / f"{SLUG}.json").write_text(json.dumps(out, indent=1)); save(out)
def save(o):
    """The hill's entry. Everything the page asks the models for is the regular page's, so it needs no extra model downloads."""
    f = B.pathlib.Path(__file__).parent.parent / "hills.json"; H = json.loads(f.read_text()); sv = next(h for h in H if h["slug"] == PAIR); at = next((n for n, h in enumerate(H) if h["slug"] == SLUG), len(H)); H = [h for h in H if h["slug"] != SLUG]; big = o["flat"] / sv["wet"]["gfs05"]
    e = {"slug": SLUG, **{k: sv[k] for k in ("snowiest", "report", "onthesnow")}, "name": NAME, **{k: sv[k] for k in ("place", "lat", "lon", "elev_m", "tz", "snotel")}, "snotel_ft": sv["snotel_ft"], "resort_as": PAIR,
         "mix": {"factor": {k: round(v / o["flat"], 3) for k, v in o["mixes"].items()}, "base": round(o["base"] / o["flat"], 3)}, "top": o["top"], "powder_in": 6, "fluff": o["fluff"], "normal_spans": o["normal_spans"], "short": sv["short"] + " (Beta)", "winters": o["winters"],
         "station": f"{baldy.words['count']} snow stations {baldy.words['around']}", "wet": {k: round(v * big, 2) for k, v in sv["wet"].items()}, "odds": {k: o["odds"][k] for k in ("day", "span", "cap", "temp")}, "trust": o["trust"]}
    t = re.sub(r"\[\s+([-\d., \n]+?)\s+\]", lambda m: "[" + re.sub(r"\s+", " ", m[1]) + "]", json.dumps(H[:at] + [e] + H[at:], indent=2, ensure_ascii=False)); assert json.loads(t) == H[:at] + [e] + H[at:]; f.write_text(t + "\n")
if __name__ == "__main__": main()

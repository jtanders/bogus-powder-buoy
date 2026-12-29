"""Are the page's inches right? Set before looking. GEFS every day, winters 2020-21 to 2025-26, three hills, days 0 to 9.
  Forecast   made the way the page makes it: water x gauge factor x rain/snow cutoff x inches of snow per inch of water at that temperature, summed over the calendar day.
             Input is GEFS's average (fetch_gefs_daily.py) and its average temperature near the ground (fetch_gefs_inches.py), moved to the hill's elevation at 6.5 C per km.
             The page averages five models' ensembles, so this checks the method and one of the five, not the exact page.
  Measured   depth gained at the station in the 24 hours ending that midnight, by the page's own rule (snow24.py, needs 0.2 in of water).
             "Any gain" drops the water rule (daily depth readings), to see how much the answer leans on it.
  Two ways   python3 inches.py = midnight to midnight, as the page does it now. python3 inches.py any24 = most in any 24 hours ending that day, like the odds
             (added after the owner noticed the two charts peak on different days, before any result was seen). "Any gain" stays midnight to midnight.
  Asked      1 total said vs measured, by range and hill   2 when it says N in, what falls   3 error against always guessing that date's usual snow
             4 is the likely range right: 1 day in 10 above it, 1 in 10 below (every 8th run, all 31 runs)   5 does a correction help
  Corrections, each fit on the other winters: scale = one number per hill; pull = one straight line per hill and day range (measured ~ a + b x said).
  Pass       pull or scale replaces the page's inches only if squared error falls, 95% range above zero (whole winters resampled), and no hill gets worse."""
import json, sys
import numpy as np, pandas as pd
import backtest as B
from odds import HILL, YR, ROOT
rng = np.random.default_rng(29); GRP = ("today", "days 1-3", "days 4-6", "days 7-9"); grp = lambda k: np.where(k == 0, 0, (k + 2) // 3)
TER = {"978": 1459.96, "370": 1840.76, "450": 1928.12}          # the model's own ground height, m
HH = {h["snotel"][:3]: h for h in json.loads((ROOT / "hills.json").read_text()) if not h.get("mix")}
def inches(h, mm, K, st):
    """Snow per 6-hour step, as update.py does it."""
    c = K - 273.15 - (h["elev_m"] - TER[st]) * .0065; f = c * 1.8 + 32; r = np.select([f <= t for t, _ in h["fluff"]], [v for _, v in h["fluff"]])
    return mm / 25.4 * h["wet"]["gfs05"] * np.clip((2.5 - c) / 2, 0, 1) * r
ANY = "any24" in sys.argv
def days(P):
    """Snow for each day ahead, Pacific Standard days."""
    c = lambda z: np.interp(np.maximum(z, 0), np.arange(P.shape[-1] + 1) * 6, np.r_[0, np.cumsum(P)]); e = np.arange(10)[:, None] * 24 + 8 + np.array([[6, 12, 18, 24]])
    return (c(e) - c(e - 24)).max(1) if ANY else c(e[:, 3]) - c(e[:, 3] - 24)
def table(st):
    B.STATION = st; B.HOURLY = "hourly_" if st == "978" else f"hourly_{st}_"; B.SEASONS = list(range(1999 if st == "978" else 2004, 2026))
    g = B.hourly(); h = HH[st]; rows = []; mem = []
    d = json.loads((B.D / f"snotel_{st}.json").read_text())[0]["data"]; dep = next(pd.Series({v["date"]: v.get("value") for v in e["values"]}, dtype=float) for e in d if e["stationElement"]["elementCode"] == "SNWD")
    dep.index = pd.to_datetime(dep.index); dep = dep.asfreq("D").diff().clip(lower=0)
    best = {pd.Timestamp(q): v for q, v in B.snow24.by_day(g).items()}
    def seen(r, k): t = r + pd.Timedelta(days=k); return best.get(t, np.nan) if ANY else g.get((t + pd.Timedelta(days=1)).to_pydatetime(), np.nan)
    norm = {}
    for q, v in (best.items() if ANY else ((pd.Timestamp(t) - pd.Timedelta(days=1), v) for t, v in g.items() if t.hour == 0)):
        norm.setdefault(q.timetuple().tm_yday, []).append((q.year - (q.month < 8), v))
    def usual(t, y):
        v = [x for o in range(-10, 11) for w, x in norm.get((t.dayofyear + o - 1) % 366 + 1, []) if w != y]; return np.mean(v) if v else np.nan
    U = {}
    for y in YR:
        W, T = (json.loads((B.D / f"{f}_{y}.json").read_text()) for f in ("gefsd", "geft")); j = W["points"].index(st)
        try: M = json.loads((B.D / f"gefm_{y}.json").read_text())["runs"]
        except FileNotFoundError: M = {}
        for run, s in W["runs"].items():
            r = pd.Timestamp(run); q = T["runs"].get(run, {}).get("geavg", {})
            get = lambda o: np.array([np.nan if o.get(str(x)) is None else o[str(x)][j] for x in range(6, 253, 6)], float)
            K = get(q); P = get({a: v.get("p") for a, v in s.items()})
            if np.isnan(K).any() or np.isnan(P).any(): continue
            f = days(inches(h, P, K, st)); runs = None
            if run in M:
                X = [days(np.r_[inches(h, get(o)[:41], K[:41], st), 0]) for o in M[run].values()]; X = np.sort([x for x in X if not np.isnan(x[:9]).any()], 0); runs = X if len(X) >= 28 else None
            for k in range(10):
                t = r + pd.Timedelta(days=k); m = seen(r, k)
                if np.isnan(m): continue
                if t not in U: U[t] = usual(t, y)
                rows.append((HILL[st], y, k, f[k], m, dep.get(t, np.nan), U[t]))
                if runs is not None and k < 9: n = len(runs); mem.append((HILL[st], y, k, runs[:, k].mean(), runs[int(.1 * n), k], runs[int(.9 * n), k], m))
    return pd.DataFrame(rows, columns="hill y k f m any u".split()), pd.DataFrame(mem, columns="hill y k f lo hi m".split())
def boot(e, b, y):
    e, b, y = map(np.asarray, (e, b, y)); E = np.array([[e[y == q].sum(), b[y == q].sum()] for q in YR]); i = rng.integers(0, 6, (2000, 6)); s = 1 - E[i, 0].sum(1) / E[i, 1].sum(1)
    return f"{1 - e.sum() / b.sum():+.0%} ({np.percentile(s, 2.5):+.0%} to {np.percentile(s, 97.5):+.0%})"
def main():
    R = [table(s) for s in HILL]; T = pd.concat([a for a, _ in R], ignore_index=True); M = pd.concat([b for _, b in R], ignore_index=True); T["g"] = grp(T.k.values); M["g"] = grp(M.k.values); print(len(T), "forecast days,", len(M), "with all 31 runs")
    for h in T.hill.unique():
        i = T.hill == h
        for y in YR:
            a = i & (T.y != y); z = i & (T.y == y); T.loc[z, "scale"] = T.f[z] * T.m[a & (T.k <= 3)].sum() / T.f[a & (T.k <= 3)].sum()
            for g in range(4): q = T[a & (T.g == g)]; c = np.polyfit(q.f, q.m, 1); T.loc[z & (T.g == g), "pull"] = np.clip(np.polyval(c, T.f[z & (T.g == g)]), 0, None)
    print("\n1. Average inches a day: said, measured, any gain")
    print(T.groupby(["hill", "g"])[["f", "m", "any"]].mean().round(2).assign(ratio=lambda x: (x.m / x.f).round(2), any_ratio=lambda x: (x["any"] / x.f).round(2)).rename(index=dict(enumerate(GRP))).to_string())
    bins = [-1, .1, 1, 2, 3, 4, 6, 99]; L = ["0", "under 1", "1-2", "2-3", "3-4", "4-6", "6+"]
    for c in ("f", "scale", "pull"):
        print(f"\n2. When it says..., three hills together [{dict(f='page method', scale='scaled', pull='pulled')[c]}]")
        for g in range(4):
            q = T[T.g == g]; print(f"  {GRP[g]:9}", " | ".join(f"{n}: said {a.f_:.1f} fell {a.m_:.1f} any {a.a_:.1f} (n {int(a.n)})" for n, a in q.groupby(pd.cut(q[c], bins, labels=L), observed=True).apply(lambda x: pd.Series(dict(f_=x[c].mean(), m_=x.m.mean(), a_=x["any"].mean(), n=len(x)))).iterrows() if a.n >= 15))
    print("\n3 and 5. Squared error cut against the usual snow for the date (95% range); typical miss in inches, on days it said or got 1 in or more")
    for h in ["all", *T.hill.unique()]:
        for g in range(4):
            q = T[(T.g == g) & ((T.hill == h) | (h == "all"))].dropna(subset=["u"]); b = (q.u - q.m) ** 2; w = q[(q.f >= 1) | (q.m >= 1)]
            print(f"  {h:10} {GRP[g]:9}", *(f"{c} {boot((q[c] - q.m) ** 2, b, q.y)}" for c in ("f", "scale", "pull")), "| miss", *(f"{c} {(w[c] - w.m).abs().mean():.1f}" for c in ("f", "scale", "pull", "u")))
    print("  against the page method:"); 
    for h in ["all", *T.hill.unique()]:
        for g in range(4): q = T[(T.g == g) & ((T.hill == h) | (h == "all"))]; b = (q.f - q.m) ** 2; print(f"  {h:10} {GRP[g]:9}", *(f"{c} {boot((q[c] - q.m) ** 2, b, q.y)}" for c in ("scale", "pull")))
    print("\n4. Likely range, days the runs average 1 in or more: fell above it, below it (10% each if right)")
    for h in ["all", *T.hill.unique()]:
        for g in range(4): q = M[(M.g == g) & (M.f >= 1) & ((M.hill == h) | (h == "all"))]; print(f"  {h:10} {GRP[g]:9} n {len(q):4}  above {(q.m > q.hi + .5).mean():.0%}  below {(q.m < q.lo - .5).mean():.0%}   average range {q.lo.mean():.1f} to {q.hi.mean():.1f}, fell {q.m.mean():.1f}")
    if ANY:
        print("\n6. Same, with the pull line applied to the range (fit on the other winters' 31-run averages)"); M["pf"] = M["pl"] = M["ph"] = np.nan
        for (h, y, g), i in M.groupby(["hill", "y", "g"]).groups.items():
            q = M[(M.hill == h) & (M.y != y) & (M.g == g)]; c = np.polyfit(q.f, q.m, 1)
            for a, b in (("pf", "f"), ("pl", "lo"), ("ph", "hi")): M.loc[i, a] = np.clip(np.polyval(c, M.loc[i, b]), 0, None)
        for h in ["all", *T.hill.unique()]:
            for g in range(4): q = M[(M.g == g) & (M.pf >= 1) & ((M.hill == h) | (h == "all"))]; print(f"  {h:10} {GRP[g]:9} n {len(q):4}  above {(q.m > q.ph + .5).mean():.0%}  below {(q.m < q.pl - .5).mean():.0%}   average said {q.pf.mean():.1f}, range {q.pl.mean():.1f} to {q.ph.mean():.1f}, fell {q.m.mean():.1f}")
    T.to_pickle(B.D / ("inches" + "_any24" * ANY + ".pkl")); M.to_pickle(B.D / ("inches_m" + "_any24" * ANY + ".pkl"))
if __name__ == "__main__": main()

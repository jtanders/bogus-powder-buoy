"""Which day should a storm's 24 hours count for? Set before looking. The owner found Thursday red when most of the snow was due Wednesday.
  ends     the day the 24 hours end (the page's rule until now)          middle   the day holding the middle of the 24 hours, so the day most of it usually falls
  midnight only snow from midnight to midnight, for comparison: storms get cut in two
Same powder day (6 in or more in any 24 hours, except midnight), same rules refit on each: 6 and 3 in by water and temperature days 0-9 (temp_rule.py), 12 in by water (odds.py).
GEFS every day, winters 2020-21 to 2025-26, three hills, each winter graded with a rule fit on the other five.
  1 Real storms, every winter on file: does the credited day hold more snow, midnight to midnight, than the days beside it?
  2 Error cut against always giving the hill's average   3 Said vs happened   4 Does the best-odds day match the most-inches day (inches as the page makes them), when the best odds are 15% or more?
  Pass     for 6 in on days 0-9, middle's error cut is no more than 2 points below ends' at the low end of the 95% range (whole winters resampled), said vs happened within 5 points
           in every group of 100 or more up to 70%, and the best days match clearly more often.
One hill per run: STATION=978 python3 credit.py ; then python3 credit.py join"""
import datetime as dt, json, sys
import numpy as np, pandas as pd
import backtest as B, snow24
from better import feats
from odds import HILL, YR, cv, logit
from inches import HH, inches, grp, GRP
WAY = {"ends": (6, 12, 18, 24), "middle": (18, 24, 30, 36), "midnight": (24,)}; ID = pd.Timedelta(days=1); rng = np.random.default_rng(31)
def main():
    st = B.STATION; g = B.hourly(); hr = pd.Series(g).sort_index(); hr = hr.reindex(pd.date_range(hr.index[0], hr.index[-1], freq="h")); h = HH[st]; fac = json.loads((B.D / f"odds_{st}.json").read_text())["wet"]["gfs05"]
    mid = hr[hr.index.hour == 0]; mid.index = mid.index - ID; cnt = {w: [0, 0] for w in ("ends", "middle")}
    for t, v in snow24.storms(g, 6):
        t = pd.Timestamp(t)
        for w, s in (("ends", 1), ("middle", 12)):
            d = (t - pd.Timedelta(hours=s)).normalize(); z = [mid.get(d + o * ID, np.nan) for o in (-1, 0, 1)]
            if not np.isnan(z).any(): cnt[w][1] += 1; cnt[w][0] += int(z[1] >= max(z))
    seen = {w: hr.shift(-s, freq="h") for w, s in (("ends", 1), ("middle", 12))}; day = {}
    for w, s in seen.items(): q = s.groupby(s.index.normalize()).agg(["max", "count"]); day[w] = q["max"].where(q["count"] > 18)
    day["midnight"] = mid; hh = np.arange(65) * 6; lo = hh[:-1]; rows = []
    for y in YR:
        J, K = (json.loads((B.D / f"{f}_{y}.json").read_text()) for f in ("gefsd", "geft")); j = J["points"].index(st)
        for run, s in J["runs"].items():
            r = pd.Timestamp(run); P, T = (np.array([(s.get(str(x)) or {}).get(n, [np.nan] * 3)[j] for x in range(6, 385, 6)], float) for n in "pt")
            near = np.array([(K["runs"][run]["geavg"].get(str(x)) or [np.nan] * 3)[j] for x in range(6, 273, 6)], float)
            if np.isnan(P).any() or np.isnan(near).any(): continue
            C = np.r_[0, np.cumsum(inches(h, P[:45], near, st))]; W = P / 25.4 * fac; cum = np.r_[0, np.cumsum(W)]
            for k in range(10):
                row = [y, run, k, np.interp(24 * k + 32, hh[:46], C) - np.interp(24 * k + 8, hh[:46], C)]
                for w, E in WAY.items():
                    x, e = max((np.interp(24 * k + 8 + n, hh, cum) - np.interp(max(0, 24 * k + n - 16), hh, cum), 24 * k + 8 + n) for n in E)
                    c = np.clip(np.minimum(lo + 6, e) - np.maximum(lo, e - 24), 0, 6) / 6; i = c > 0; q = c[i] * (W[i] + .002); row += [max(x, 0), ((T[i] * q).sum() / q.sum() - 265.15) / 5, day[w].get(r + k * ID, np.nan)]
                rows.append(row)
    T = pd.DataFrame(rows, columns=["y", "run", "k", "f"] + [f"{a}_{w}" for w in WAY for a in "xtm"]); T["hill"] = HILL[st]; rule = {}
    for w in WAY:
        i = T[[f"x_{w}", f"t_{w}", f"m_{w}"]].notna().all(axis=1).values; q = T[i]; F = feats(pd.DataFrame({"x": q["x_" + w], "k": q.k, "t": q["t_" + w]}), "temperature")
        for L in (3, 6, 12):
            X = F if L < 12 else F[:, :3]; Y = (q["m_" + w] >= L).astype(float).values; p, c = cv(X, Y, q.y.values); T.loc[i, f"p{L}_{w}"] = p; T.loc[i, f"c{L}_{w}"] = c; rule.setdefault(w, {})[L] = [round(float(v), 4) for v in logit(X, Y)]
    T.to_pickle(B.D / f"credit_{st}.pkl"); (B.D / f"credit_{st}.json").write_text(json.dumps({"storms": cnt, "rule": rule}))
def join():
    Q = pd.concat([pd.read_pickle(B.D / f"credit_{s}.pkl") for s in HILL], ignore_index=True); Q["g"] = grp(Q.k.values); I = {s: json.loads((B.D / f"credit_{s}.json").read_text()) for s in HILL}; H = ["all", *HILL.values()]; pick = lambda h: (Q.hill == h) | (h == "all")
    print("1. Separate real storms of 6 in or more, all winters: the credited day has the most snow of the three days around it")
    for s in HILL: print(f"  {HILL[s]:10}", *(f"{w} {a} of {n} ({a / n:.0%})" for w, (a, n) in I[s]["storms"].items()))
    print("  all       ", *(f"{w} {sum(I[s]['storms'][w][0] for s in I) / sum(I[s]['storms'][w][1] for s in I):.0%}" for w in ("ends", "middle")))
    ok = Q[[f"p6_{w}" for w in WAY]].notna().all(axis=1)
    def cut(q, L, w, y=None): Y = (q["m_" + w] >= L); return np.array([[((q[f"{a}{L}_{w}"] - Y) ** 2)[q.y == z].sum() for z in YR] for a in "pc"])
    draw = rng.integers(0, 6, (3000, 6)); ci = lambda s: f"({np.percentile(s, 2.5):+.1%} to {np.percentile(s, 97.5):+.1%})"
    print("\n2. Error cut, and middle minus ends (95% range)")
    for L in (3, 6, 12):
        print(f"  {L} in: normal day", *(f"{w} {(Q[ok]['m_' + w] >= L).mean():.1%}" for w in WAY))
        for h in H:
            for n, z in [("days 0-9", [0, 1, 2, 3])] + ([(GRP[a], [a]) for a in range(4)] if h == "all" else []):
                q = Q[ok & pick(h) & Q.g.isin(z)]; E = {w: cut(q, L, w) for w in WAY}; S = {w: 1 - e[0].sum() / e[1].sum() for w, e in E.items()}; bs = {w: 1 - e[0][draw].sum(1) / e[1][draw].sum(1) for w, e in E.items()}
                print(f"    {h:10} {n:9}", *(f"{w} {v:+.1%}" for w, v in S.items()), f"| middle - ends {S['middle'] - S['ends']:+.1%} {ci(bs['middle'] - bs['ends'])}")
    print("\n3. 6 in, said vs happened (days 0-9)")
    for w in ("ends", "middle"):
        for h in H: q = Q[ok & pick(h)]; print(f"  {w:7}{h:10}", " | ".join(f"{a['p6_' + w].mean():.0%} -> {(a['m_' + w] >= 6).mean():.0%} (n {len(a)})" for _, a in q.groupby(pd.cut(q["p6_" + w], [-1, .1, .25, .4, .55, .7, 1]), observed=True)))
    print("\n4. Best-odds day against most-inches day, forecasts whose best odds are 15% or more")
    for h in H:
        for w in WAY:
            q = Q[pick(h) & Q[f"p6_{w}"].notna()]; u = q.groupby(["hill", "run"]); a = q.loc[u[f"p6_{w}"].idxmax()].set_index(["hill", "run"]); b = q.loc[u.f.idxmax()].set_index(["hill", "run"]); i = (a[f"p6_{w}"] >= .15) & (u.size() >= 9); d = (a.k - b.k)[i]
            miss = (b.f - a.f)[i][d != 0]; print(f"  {h:10}{w:9} n {i.sum():4}  same day {(d == 0).mean():.0%}, one day late {(d == 1).mean():.0%}, one day early {(d == -1).mean():.0%}, further apart {(d.abs() > 1).mean():.0%};  when different, the inches differ by {miss.median():.1f} in (middle case)")
    cap = {}
    for L in (3, 6, 12):
        for a in range(4): i = Q[Q.g == a].nlargest(150, f"p{L}_middle"); cap.setdefault(L, []).append(round(float((i.m_middle >= L).mean()), 2)); print(("\n5. Bold calls, middle\n" if L == 3 and a == 0 else "") + f"  {L} in {GRP[a]}: 150 boldest said {i[f'p{L}_middle'].mean():.0%}, happened {cap[L][-1]:.0%}")
    (B.D / "credit.json").write_text(json.dumps({"cap": cap, "rule": {HILL[s]: I[s]["rule"]["middle"] for s in I}, "range": {HILL[s]: [round(float(v), 2) for v in Q[(Q.hill == HILL[s]) & (Q.x_middle > .1)].t_middle.quantile([.01, .99])] for s in I}}))
if __name__ == "__main__": join() if sys.argv[1:] == ["join"] else main()

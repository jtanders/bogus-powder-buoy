"""How wide should the range be on "Next 5 days" and "Days 6 to 10"? Run credit.py first (it saves the inches, made as the page makes them, and the midnight-to-midnight snow measured).
Set before looking: total forecast f -> bottom and top curves a + b sqrt(f) + c f from what fell after similar totals, per hill. Fit on five winters, checked on the sixth, GEFS every day.
Three widths: holds half the time, 2 times in 3, 4 times in 5. Pass: within 5 points of its promise with the hills together, 8 at each hill, on totals of 2 in or more.
Writes the 2-in-3 rule, fit on all six winters -> data/inches_total.json"""
import json
import numpy as np, pandas as pd
import backtest as B
from inches_range import X, quant
from odds import HILL, YR
W = {"half": (.25, .75), "2 in 3": (1 / 6, 5 / 6), "4 in 5": (.1, .9)}; NAME = ("next 5 days", "days 6 to 10")
Q = pd.concat([pd.read_pickle(B.D / f"credit_{s}.pkl") for s in HILL], ignore_index=True)[["hill", "y", "run", "k", "f", "m_midnight"]]; Q["p"] = Q.k // 5
T = Q.groupby(["hill", "y", "run", "p"]).agg(f=("f", "sum"), m=("m_midnight", "sum"), n=("m_midnight", "count")).reset_index(); T = T[T.n == 5].reset_index(drop=True); T["f"] = T.f.clip(lower=0); rule = {}
for (h, p), q in T.groupby(["hill", "p"]):
    for w, (a, b) in W.items():
        for y in YR:
            u, z = q[q.y != y], q[q.y == y]; lo, hi = (np.clip(X(z.f) @ quant(u.f, u.m, t), 0, None) for t in (a, b)); T.loc[z.index, f"lo {w}"] = np.minimum(lo, z.f); T.loc[z.index, f"hi {w}"] = np.maximum(hi, z.f)
    rule.setdefault(h, []).append([[round(float(v), 4) + 0.0 for v in quant(q.f, q.m, t)] for t in W["2 in 3"]])
if __name__ == "__main__":
    for p in (0, 1):
        for h in ["all", *HILL.values()]:
            q = T[(T.p == p) & (T.f >= 2) & ((T.hill == h) | (h == "all"))]; r = q.m.round(); print(f"\n{NAME[p]}, {h}: {len(q)} forecasts, said {q.f.mean():.1f}, fell {q.m.mean():.1f}, typical miss {(q.f - q.m).abs().mean():.1f}")
            for w in W: lo, hi = q[f"lo {w}"].round(), q[f"hi {w}"].round(); print(f"   {w:7} held {((r >= lo) & (r <= hi)).mean():.0%} (below {(r < lo).mean():.0%}, above {(r > hi).mean():.0%})  average {lo.mean():.0f} to {hi.mean():.0f} in" + ("   by winter " + " ".join(f"{((g.m.round() >= g[f'lo {w}'].round()) & (g.m.round() <= g[f'hi {w}'].round())).mean():.0%}" for _, g in q.groupby("y")) if h == "all" else ""))
    print("\nExamples from the 2-in-3 rule, all six winters"); 
    for h in rule: print(f"  {h:10}", "; ".join(f"{NAME[p]} " + ", ".join(f"{f} -> {max(0, (X(np.array([f])) @ rule[h][p][0])[0]):.0f}-{max(f, (X(np.array([f])) @ rule[h][p][1])[0]):.0f}" for f in (4, 8, 12, 20)) for p in (0, 1)))
    (B.D / "inches_total.json").write_text(json.dumps(rule)); print("\n" + json.dumps(rule))

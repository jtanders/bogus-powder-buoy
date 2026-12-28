"""A likely range that holds up. inches.py found the plain spread of the model runs too narrow. Set before looking: for each hill and day range, two curves on the
forecast inches f, a + b sqrt(f) + c f, fit so 1 past day in 10 landed above the top one and 1 in 10 below the bottom one. Fit on the other winters, checked on the one left out.
Run inches.py and inches.py any24 first. Pass: 7% to 13% above the top on days said to get 1 in or more, at every range with the hills together, and 5% to 15% at each hill.
Used on the page: the top curve of the midnight-to-midnight version, fit on all six winters -> "top" in ../hills.json, one [a, b, c] per day range.
The any-24-hours version was not used: on the first live forecast it still disagreed with the odds about the best day at two of three hills, and it counts one storm on two days."""
import json
import numpy as np, pandas as pd
from scipy.optimize import linprog
from scipy.sparse import csr_matrix, eye, hstack
import backtest as B
from inches import GRP
from odds import YR
X = lambda f: np.c_[np.ones(len(f)), np.sqrt(f), f]
def quant(f, m, t):
    f, m = np.asarray(f), np.asarray(m); n = len(f)
    return linprog(np.r_[np.zeros(3), np.full(n, t), np.full(n, 1 - t)], A_eq=hstack([csr_matrix(X(f)), eye(n), -eye(n)]), b_eq=m, bounds=[(None, None)] * 3 + [(0, None)] * 2 * n, method="highs").x[:3]
def main():
    for n in ("inches", "inches_any24"):
        T = pd.read_pickle(B.D / f"{n}.pkl"); T["F"] = T.pull if "any" in n else T.f; T[["lo", "hi"]] = np.nan; print("\n" + ("Most in any 24 hours, pulled" if "any" in n else "Midnight to midnight, as the page does it")); rule = {}
        for (h, g), q in T.groupby(["hill", "g"]):
            for y in YR:
                a, z = q[q.y != y], q[q.y == y]
                for c, t in (("lo", .1), ("hi", .9)): T.loc[z.index, c] = np.clip(X(z.f) @ quant(a.f, a.m, t), 0, None)
            rule.setdefault(h, []).append({"pull": [round(v, 4) for v in np.polyfit(q.f, q.m, 1)[::-1]], **{c: [round(v, 4) for v in quant(q.f, q.m, t)] for c, t in (("lo", .1), ("hi", .9))}})
        for h in ["all", *T.hill.unique()]:
            for g in range(4):
                q = T[(T.g == g) & (T.F >= 1) & ((T.hill == h) | (h == "all"))]; w = [f"{(a.m > a.hi + .05).mean():.0%}" for _, a in q.groupby("y")]
                print(f"  {h:10} {GRP[g]:9} n {len(q):5}  above {(q.m > q.hi + .05).mean():.0%}  below {(q.m < q.lo - .05).mean():.0%}   said {q.F.mean():.1f}, range {q.lo.mean():.1f} to {q.hi.mean():.1f}, fell {q.m.mean():.1f}", "  winter by winter " + " ".join(w) if h == "all" else "")
        print(json.dumps(rule))
if __name__ == "__main__": main()

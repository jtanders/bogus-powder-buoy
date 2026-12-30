"""Normal new snow by date, for the page's "season so far" line. python3 season.py -> ../normals.json (needs the data from fetch.py, fetch_hourly.py and betas.py)
Each day's new snow is the depth gained in the 24 hours ending at midnight, by snow24.py's rule (mixes.py for the Betas). Averaged over past winters for each date,
Nov 1 to Apr 15, then smoothed over 15 days either side. The page adds up normal only for the days this winter has readings, so a gap can't look like a dry spell."""
import json
import numpy as np, pandas as pd
import backtest as B
def table(g):
    m = g[g.index.hour == 0]; m.index = m.index - pd.Timedelta(days=1); years = sorted({d.year - (d.month < 8) for d in m.index} - {2026})
    return pd.DataFrame({y: m.reindex(pd.date_range(f"{y}-11-01", periods=166)).values for y in years}).dropna(axis=1, thresh=100)
if __name__ == "__main__":
    out = {}
    for slug, st in (("bogus", "978"), ("brundage", "370"), ("sunvalley", "450"), ("sunvalley-beta", None), ("bogus-beta", None), ("brundage-beta", None)):
        if st:
            B.STATION = st; B.HOURLY = "hourly_" if st == "978" else f"hourly_{st}_"; B.SEASONS = list(range(1999 if st == "978" else 2004, 2026)); g = pd.Series(B.hourly()).sort_index()
        else: g = pd.read_pickle(B.D / f"{slug}_g.pkl")
        T = table(g); d = T.mean(axis=1).rolling(31, center=True, min_periods=1).mean(); out[slug] = {"winters": T.shape[1], "day": [round(float(v), 3) for v in d]}
        full = T.fillna(pd.concat([d] * T.shape[1], axis=1, keys=T.columns)); dec = full[:58].sum(); print(slug, T.shape[1], "winters", T.columns[0], T.columns[-1], "missing days", f"{T.isna().mean().mean():.1%}", "| normal by Dec 28", round(d[:58].sum(), 1), "by Apr 15", round(d.sum(), 1), "| past winters by Dec 28, low/middle/high", dec.quantile([.1, .5, .9]).round(0).tolist())
    (B.D.parent.parent / "normals.json").write_text("{\n" + ",\n".join(f'"{k}": {json.dumps(v)}' for k, v in out.items()) + "\n}\n")

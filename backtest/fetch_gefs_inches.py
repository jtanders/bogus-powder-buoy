"""What inches.py needs beyond fetch_gefs_daily.py, from NOAA's public archive on AWS. Needs: pip install eccodes
python3 fetch_gefs_inches.py temp <winter>      ensemble-average temperature near the ground, every midnight-UTC run, every 6 hours out to day 11 -> data/geft_<winter>.json (K)
python3 fetch_gefs_inches.py members <winter>   water from each of the 31 runs, every 8th day, days 0 to 9 -> data/gefm_<winter>.json (mm per 6 hours)"""
import concurrent.futures as cf, datetime as dt, json, sys
from fetch_gefs_daily import B, D, PTS, http, points
def one(k, want):
    r = http.request("GET", k + ".idx")
    if r.status != 200: return None
    L = r.data.decode().splitlines(); i = next((i for i, x in enumerate(L) if want in x), None)
    if i is None: return None
    e = "" if i + 1 == len(L) else int(L[i + 1].split(":")[1]) - 1
    return points(http.request("GET", k, headers={"Range": f"bytes={L[i].split(':')[1]}-{e}"}).data)
def job(a):
    d, m, h = a; k = f"{B}gefs.{d:%Y%m%d}/00/atmos/pgrb2ap5/{m}.t00z.pgrb2a.0p50.f{h:03d}"
    try: return a, one(k, ":TMP:2 m above" if m == "geavg" else f":APCP:surface:{h - 6}-{h} hour acc")
    except Exception: return a, None
if __name__ == "__main__":
    kind, y = sys.argv[1], int(sys.argv[2]); T = kind == "temp"; f = D / f"{'geft' if T else 'gefm'}_{y}.json"; out = json.loads(f.read_text())["runs"] if f.exists() else {}
    days = [dt.date(y, 11, 1) + dt.timedelta(n) for n in range(0, 163, 1 if T else 8)]; mem = ["geavg"] if T else ["gec00"] + [f"gep{n:02d}" for n in range(1, 31)]
    todo = [(d, m, h) for d in days for m in mem for h in range(6, 273 if T else 249, 6) if out.get(d.isoformat(), {}).get(m, {}).get(str(h)) is None]
    with cf.ThreadPoolExecutor(32) as ex:
        for (d, m, h), v in ex.map(job, todo): out.setdefault(d.isoformat(), {}).setdefault(m, {})[str(h)] = v
    f.write_text(json.dumps({"points": list(PTS), "runs": out})); print(kind, y, len(out), "runs, missing", sum(v is None for r in out.values() for q in r.values() for v in q.values()), "of", sum(len(q) for r in out.values() for q in r.values()), flush=True)

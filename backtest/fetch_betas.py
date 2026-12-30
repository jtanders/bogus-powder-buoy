"""Station readings for Bogus Basin (Beta) and Brundage (Beta), winters 2008-09 to 2025-26. python3 fetch_betas.py -> data/hr_*.json, data/daily_*.json"""
import json, time, urllib.parse as q, urllib.request as u
from concurrent.futures import ThreadPoolExecutor
import backtest as B
def grab(j):
    name, k = j; f = B.D / f"{name}.json"
    if f.exists(): return
    for n in range(4):
        try: f.write_text(json.dumps(json.load(u.urlopen(u.Request("https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?" + q.urlencode(k, safe=":,"), headers={"User-Agent": "powder-page/1.0"}), timeout=60)))); return
        except Exception as e: print(name, repr(e)); time.sleep(2 + 3 * n)
G = ((978, 637, 550, 830), (370, 740, 319, 782)); T = lambda s: ",".join(f"{x}:ID:SNTL" for x in s)
J = [(f"daily_{s}", dict(stationTriplets=T([s]), elements="WTEQ,SNWD,PREC,TAVG", duration="DAILY", beginDate="1978-10-01", endDate="2026-06-01")) for g in G for s in g]
J += [(f"hr_{g[0]}_{y}", dict(stationTriplets=T(g), elements="WTEQ,SNWD,TOBS", duration="HOURLY", beginDate=f"{y}-10-30", endDate=f"{y + 1}-04-17")) for y in range(2008, 2026) for g in G]
if __name__ == "__main__":
    with ThreadPoolExecutor(4) as p: list(p.map(grab, J))

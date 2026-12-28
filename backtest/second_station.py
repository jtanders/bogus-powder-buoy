"""Do Dollarhide's live 6 and 3 in odds, unchanged, hold up at Galena Summit (490)? Winters 2020-21 to 2025-26, days 0-9.
Fetch first: STATION=490 python3 fetch_hourly.py (and fetch.py for the daily file). Its "own rule" is fit on the other five winters. The live rule was fit on Dollarhide's same winters."""
import json, os
import numpy as np, pandas as pd
os.environ["STATION"] = "490"
import backtest as B
hr=B.hourly();B.STATION='450';H0=B.hourly
import better
from odds import cv,logit,use
def tab(h):
    B.hourly=lambda *a,**k:h
    T=better.table();return T[(T.k<=9)&T.t.notna()].reset_index(drop=True)
T=tab(hr);O=json.load(open('../odds.json'))['450']['temp'];cap=O['cap']
print(len(T),'Galena forecasts days 0-9, winters',sorted(T.y.unique()))
for L in(3,6):
    y=(T.m>=L).astype(float).values;X=better.feats(T,'temperature');w=np.array(O['day'][str(L)]);
    d=np.minimum(use(w,X),T.k.map(lambda k:cap[str(L)][int(k)]));own,c=cv(X,y,T.y.values);own=np.minimum(own,T.k.map(lambda k:cap[str(L)][int(k)]))
    print(L,'in: normal day',y.mean().round(3))
    for a,z in((0,0),(1,3),(4,6),(7,9)):
        i=((T.k>=a)&(T.k<=z)).values;e=lambda p:((p[i]-y[i])**2).sum();print(f'  days {a}-{z}: error cut, Dollarhide odds {1-e(d.values)/e(c):+.1%}, own rule {1-e(own.values)/e(c):+.1%}')
    if L==6:
        Z=pd.DataFrame({'d':d,'own':own,'y':y,'k':T.k});Z=Z[(Z.k>=1)&(Z.k<=7)]
        for n in('d','own'):print(n,Z.groupby(pd.cut(Z[n],[0,.1,.25,.4,.55,1]),observed=True).agg(n=('y','size'),said=(n,'mean'),happened=('y','mean')).round(2).to_string())

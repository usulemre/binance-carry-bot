#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 863 — ÖN KAPI: long adaylarında spot / vadeli hacim payı (ön kayıt KAR 863). Motor koşulmaz. KARAR VERMEZ.
  python3 indir_spot_hacim.py && python3 arastirma_m863_spot_payi.py"""
import glob, os, pickle
import numpy as np, pandas as pd
import arastirma_m389_ml_tahmin as A
R = os.path.dirname(os.path.abspath(__file__))


def main():
    C, Fd, uy, X = A.panel()
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); sk = z["sk"][z["C"].index.hour == 0].reindex_like(C)
    gun = C.index.floor("D")
    pq = {}
    for p in glob.glob(os.path.join(R, "data_taker_uzun", "*.csv")):
        s = os.path.basename(p)[:-4]
        if s in C.columns:
            d = pd.read_csv(p, parse_dates=["date"]); pq[s] = d.groupby(d.date.dt.floor("D")).quote_volume.sum()
    sq = {}
    for p in glob.glob(os.path.join(R, "data_spot_hacim", "*.csv")):
        s = os.path.basename(p)[:-4]
        if s in C.columns:
            d = pd.read_csv(p, parse_dates=["date"]); sq[s] = d.set_index("date").spot_qv
    PQ = pd.DataFrame(pq); SQ = pd.DataFrame(sq).reindex(index=PQ.index, columns=PQ.columns)
    pay = (SQ.rolling(7, min_periods=5).sum() / (SQ.rolling(7, min_periods=5).sum() + PQ.rolling(7, min_periods=5).sum()))
    pay = pay.shift(1).reindex(index=gun, columns=C.columns); pay.index = C.index                       # t−1'e kadar
    print(f"spot hacim: {len(sq)} sembol · vadeli: {len(pq)} · pay medyanı (evren, 2024) {pay.where(uy).loc['2024'].stack().median():.3f}")
    fwd = C.shift(-5) / C - 1 - Fd.rolling(5).sum().shift(-5)                  # long'un net 5 g (fiyat + alınan funding)
    fwd = fwd.clip(-0.9, 3)
    aday = uy & pay.notna() & sk.notna()
    satir = []
    for t in C.index[::5]:                                                     # örtüşmeyen 5 g
        a = aday.loc[t]
        if a.sum() < 20: continue
        s = sk.loc[t][a]; k = s[s <= s.quantile(0.10)].index                   # en düşük funding sinyali %10
        if len(k) < 4: continue
        p = pay.loc[t, k]; f = fwd.loc[t, k]
        if f.notna().sum() < 4: continue
        m = p.median(); dus, yuk = f[p <= m].mean(), f[p > m].mean()
        satir.append((t, dus, yuk, dus - yuk, len(k), m))
    D = pd.DataFrame(satir, columns=["t", "dusuk", "yuksek", "D", "n", "pay_med"]).set_index("t").dropna()
    def ozet(x, ad):
        t = x.D.mean() / x.D.std() * np.sqrt(len(x))
        print(f"{ad}: örnek {len(x)} · aday/gün {x.n.mean():.1f} · aday pay medyanı {x.pay_med.mean():.3f} · düşük pay {x.dusuk.mean() * 100:+.2f} % · "
              f"yüksek pay {x.yuksek.mean() * 100:+.2f} % · D {x.D.mean() * 100:+.2f} % (5 g) · t {t:.2f}")
        return t
    on = D[:"2026-09-30"]; on = on["2020-07":]
    t = ozet(on, "DÖNEM 2020-07 → 2026-09")
    yil = on.groupby(on.index.year).D.agg(["mean", "count"])
    print("yıllık D (5 g, %): " + " · ".join(f"{y} {r['mean'] * 100:+.2f} (n {int(r['count'])})" for y, r in yil.iterrows()))
    poz = int((yil.loc[2021:2026, "mean"] > 0).sum())
    ozet(D["2026-10":], "2026-10/11 (ayrı, kapıya katılmaz)") if len(D["2026-10":]) else None
    gec = on.D.mean() > 0 and t > 2 and poz >= 4
    print(f"KAPI: D > 0 {'✓' if on.D.mean() > 0 else '✗'} · t > 2 {'✓' if t > 2 else '✗'} · yıllar {poz} / 6 > 0 {'✓' if poz >= 4 else '✗'} → "
          + ("GEÇTİ (ayrı ön kayıtla motor kolu)" if gec else "GEÇMEDİ → RED"))


if __name__ == "__main__":
    main()

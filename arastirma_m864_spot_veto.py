#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 864 — spot payı long vetosu (motor). Ön kayıt KAR 864. KARAR VERMEZ.
  python3 arastirma_m864_spot_veto.py kos       # veto dosyası + V25 / V10 (iki hiza), /tmp/m864
  M783_OUT=/tmp/m783q python3 arastirma_m864_spot_veto.py analiz"""
import glob, os, pickle, sys, subprocess
import numpy as np, pandas as pd
import arastirma_m346_prim as M
from arastirma_m859_iki_kol import olc, sh, esit_kur, bilesik
R = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("M864_OUT", "/tmp/m864"); KAS = os.environ.get("M783_OUT", "/tmp/m783q"); T4D = "/tmp/m861"
KOLLAR = {"V25": "0.25", "V10": "0.10"}


def veto():
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); C4 = z["C"]; uy4 = z["uy"]
    pq, sq = {}, {}
    for p in glob.glob(os.path.join(R, "data_taker_uzun", "*.csv")):
        s = os.path.basename(p)[:-4]
        if s in C4.columns: d = pd.read_csv(p, parse_dates=["date"]); pq[s] = d.groupby(d.date.dt.floor("D")).quote_volume.sum()
    for p in glob.glob(os.path.join(R, "data_spot_hacim", "*.csv")):
        s = os.path.basename(p)[:-4]
        if s in C4.columns: d = pd.read_csv(p, parse_dates=["date"]); sq[s] = d.set_index("date").spot_qv
    PQ = pd.DataFrame(pq); SQ = pd.DataFrame(sq).reindex(index=PQ.index, columns=PQ.columns)
    pay = (SQ.rolling(7, min_periods=5).sum() / (SQ.rolling(7, min_periods=5).sum() + PQ.rolling(7, min_periods=5).sum())).shift(1)   # t−1'e kadar
    pay = pay.reindex(columns=C4.columns)
    uyd = uy4[uy4.index.hour == 0]; uyd.index = uyd.index.floor("D")
    pd_ = pay.reindex(uyd.index).where(uyd.reindex(columns=C4.columns).fillna(False).astype(bool))
    V = 0.5 * (1 - pd_).rank(axis=1, pct=True)
    V4 = V.reindex(C4.index.floor("D")); V4.index = C4.index
    print(f"veto dosyası: spot paylı evren coin / gün ort. {V.notna().sum(axis=1)['2022':].mean():.0f}")
    pickle.dump(V4, open(f"{OUT}/veto.pkl", "wb"))


def kos():
    from arastirma_m783_kasim_hafta import ENV
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(f"{OUT}/veto.pkl"): veto()
    for ad, q in KOLLAR.items():
        for h in (0, 1):
            e = f"{OUT}/M357_EK_{ad}_2000_{h}.pkl"
            if os.path.exists(e): print(ad, h, "var"); continue
            env = dict(os.environ, **ENV, MOM_Q=q, MOM_DOSYA=f"{OUT}/veto.pkl", FAZ_KAY=str(h), E_CIKTI=e + ".tmp", PYTHONPATH=R)
            env.pop("GUNLUK_KATKI", None)
            with open(e.replace(".pkl", ".txt"), "w") as f:
                r = subprocess.run([sys.executable, os.path.join(R, "g33.py"), "ls", "4"], env=env, cwd=R, stdout=f, stderr=subprocess.STDOUT)
            ok = r.returncode == 0 and os.path.exists(e + ".tmp")
            if ok: os.replace(e + ".tmp", e)
            print(ad, h, "rc", r.returncode, "TAMAM" if ok else "EKSİK — SAYILMAZ", flush=True)


def seri(d, ad):
    M.CIKTI = d; s = sum(M.gunluk(f"M357_EK_{ad}_2000_{h}") for h in (0, 1)) / 2; s.index = pd.to_datetime(s.index).floor("D"); return s


def analiz():
    P = seri(KAS, "KAS")["2020-07-19":"2026-11-30"]
    T4 = seri(T4D, "T4")
    D = slice("2020-07-19", "2026-09-30")
    ref, esit = esit_kur(T4.reindex(P[D].index).dropna())
    print(f"T4 referansı (≤ 2026-09): dd {ref['dd']:.1f} · en kötü gün {ref['ek']:.2f} · p1 {ref['p1']:.1f}")
    kollar = {"taban P3T2": P}
    for ad in KOLLAR: kollar[ad] = seri(OUT, ad).reindex(P.index)
    taban = None
    for ad, s in kollar.items():
        x = s[D]; o = olc(x); kk, er = esit(x); e = (1 + x * 1.15).cumprod(); dd = (e / e.cummax() - 1).min() * 100
        r = dict(er=er, sh1=sh(x[:"2024-12-31"]), sh2=sh(x["2025-01-01":]), dd=dd)
        yl = s.groupby(s.index.year).apply(bilesik)
        print(f"\n{ad} (≤ 2026-09): yıllık {o['yil']:.1f} · Sh {sh(x):.2f} · dd(×1,15) {dd:.1f} · Sh ≤2024 {r['sh1']:.2f} / 2025+ {r['sh2']:.2f} · eşit risk {er:.1f} (doz {kk:.2f})"
              f"\n   yıllar ×1,15: " + " ".join(f"{y}:{v:.0f}" for y, v in yl.items()) + f" · Eki-Kas 2026 {bilesik(s['2026-10':'2026-11']):+.1f}"
              + (f" · korelasyon {s.corr(P):.3f}" if ad != "taban P3T2" else ""))
        if taban is None: taban = r; continue
        c = r["er"] >= taban["er"] + 8 and r["sh1"] >= taban["sh1"] and r["sh2"] >= taban["sh2"] and r["dd"] >= taban["dd"] - 1
        print(f"   ölçüt: eşit risk {r['er'] - taban['er']:+.1f} (≥ +8) · Sh ≤2024 {r['sh1'] - taban['sh1']:+.2f} · 2025+ {r['sh2'] - taban['sh2']:+.2f} (≥ 0) · "
              f"dd {r['dd'] - taban['dd']:+.1f} (≥ −1) → " + ("İLERİ İZLEME ADAYI" if c else "RED"))


if __name__ == "__main__":
    {"kos": kos, "analiz": analiz}[sys.argv[1]]()

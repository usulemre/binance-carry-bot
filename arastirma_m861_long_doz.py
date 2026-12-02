#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 861 — long tarafının kendi gidişatına göre dozu (ön kayıt KAR 861). Önce KAPI, geçerse kollar A1 (k 0,5) / A2 (k 0). KARAR VERMEZ.
  M859_OUT=/tmp/m861 M783_OUT=/tmp/m783q python3 arastirma_m859_iki_kol.py kos   # güncel veriyle T4 referansı
  M783_OUT=/tmp/m783q python3 arastirma_m861_long_doz.py"""
import os
import numpy as np, pandas as pd
import arastirma_m346_prim as M
from arastirma_m859_iki_kol import olc, sh, esit_kur, bilesik
KAS = os.environ.get("M783_OUT", "/tmp/m783q"); T4D = os.environ.get("T4_OUT", "/tmp/m861")


def main():
    M.CIKTI = KAS; P = sum(M.gunluk(f"M357_EK_KAS_2000_{h}") for h in (0, 1)) / 2; P.index = pd.to_datetime(P.index).floor("D")
    P = P[:"2026-11-30"]
    G = pd.concat([pd.read_pickle(f"{KAS}/gk_{h}.pkl") for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
    L = G[G.ort_poz > 0].groupby("gun").apply(lambda x: (x.fiyat + x.funding).sum() / 2).reindex(P.index).fillna(0.0)
    P = P[L.index.min():] if False else P
    bas = G.gun.min(); P = P[bas:]; L = L[bas:]
    print(f"P {P.index.min().date()} → {P.index.max().date()} · long NET tüm dönem {L.sum() * 115:+.0f} puan (toplamsal)")
    # KAPI
    ay = L.groupby(L.index.to_period("M")).sum() * 115
    ac = ay.autocorr(1)
    L30 = L.rolling(30).sum(); ileri = L.rolling(30).sum().shift(-30)
    d = pd.DataFrame({"g": L30, "i": ileri}).dropna()
    neg, poz = d[d.g < 0].i.mean() * 115, d[d.g >= 0].i.mean() * 115
    k1, k2 = ac > 0.10, neg < poz
    print(f"KAPI: aylık long NET öz-ilinti(1) {ac:+.3f} ({'✓' if k1 else '✗'} > 0,10) · sonraki 30 g long NET ort.: önceki 30 g negatifken {neg:+.2f}, "
          f"pozitifken {poz:+.2f} ({'✓' if k2 else '✗'}) · negatif gün oranı {len(d[d.g < 0]) / len(d) * 100:.0f} %")
    if not (k1 and k2):
        print("KAPI GEÇMEDİ → kollar koşulmaz → RED"); return
    sinyal = (L.rolling(30).sum().shift(1) >= 0).astype(float)   # t−1'e kadar
    M.CIKTI = T4D; T4 = sum(M.gunluk(f"M357_EK_T4_2000_{h}") for h in (0, 1)) / 2; T4.index = pd.to_datetime(T4.index).floor("D")
    ref, esit = esit_kur(T4.reindex(P.index).dropna())
    print(f"T4 referansı: dd {ref['dd']:.1f} · en kötü gün {ref['ek']:.2f} · p1 {ref['p1']:.1f}")
    kollar = {"taban P3T2": P}
    for ad, kd in (("A1 k 0,5", 0.5), ("A2 k 0", 0.0)):
        k = sinyal + (1 - sinyal) * kd
        kollar[ad] = P - (1 - k) * L - k.diff().abs().fillna(0) * 0.0010 * 0.5
        print(f"{ad}: düşük doz gün oranı {(k < 1).mean() * 100:.0f} % · 2026-10/11 {(k['2026-10':] < 1).mean() * 100:.0f} %")
    taban = None
    for ad, s in kollar.items():
        o = olc(s); kk, er = esit(s); e = (1 + s * 1.15).cumprod(); dd = (e / e.cummax() - 1).min() * 100
        r = dict(er=er, sh1=sh(s[:"2024-12-31"]), sh2=sh(s["2025-01-01":]), dd=dd, donem=bilesik(s["2026-10":"2026-11"]))
        yl = s.groupby(s.index.year).apply(bilesik)
        print(f"\n{ad}: yıllık {o['yil']:.1f} · Sh {sh(s):.2f} · dd(×1,15) {dd:.1f} · Sh ≤2024 {r['sh1']:.2f} / 2025+ {r['sh2']:.2f} · eşit risk {er:.1f} (doz {kk:.2f})"
              f"\n   yıllar ×1,15: " + " ".join(f"{y}:{x:.0f}" for y, x in yl.items()) + f" · Eki-Kas 2026 {r['donem']:+.1f}")
        if taban is None: taban = r; continue
        c1 = r["er"] >= taban["er"] - 8 and r["sh1"] >= taban["sh1"] - 0.1 and r["sh2"] >= taban["sh2"] - 0.1 and r["dd"] >= taban["dd"]
        c2 = r["donem"] >= taban["donem"] + 5
        print(f"   ölçüt 1 {'✓' if c1 else '✗'} (eşit risk {r['er'] - taban['er']:+.1f} · Sh ≤2024 {r['sh1'] - taban['sh1']:+.2f} · 2025+ {r['sh2'] - taban['sh2']:+.2f} · "
              f"dd {r['dd'] - taban['dd']:+.1f}) · ölçüt 2 {'✓' if c2 else '✗'} ({r['donem'] - taban['donem']:+.1f}) → " + ("İLERİ İZLEME ADAYI" if c1 and c2 else "RED"))


if __name__ == "__main__":
    main()

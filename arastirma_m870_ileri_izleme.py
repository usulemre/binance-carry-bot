#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 870 — İLERİ KÂĞIT İZLEME (ön kayıt KAR 870): carry P3T2 (referans) · yalnız SHORT bacak · BTC/ETH TREND (686 tanımı).
Her aday, 2020-07-19 → 2026-09-30 günlük oynaklığı carry ile eşit olacak SABİT katsayıyla ölçeklenir (katsayılar ön kayıtta yazılı, değişmez).
İleri pencere 2026-12-08'den (UTC gün) başlar. KARAR VERMEZ.
  M783_OUT=/tmp/m783r python3 arastirma_m870_ileri_izleme.py"""
import os, pickle
import numpy as np, pandas as pd
import arastirma_m346_prim as M
KAS = os.environ.get("M783_OUT", "/tmp/m783r")
ILERI = "2026-12-08"; AYAR = slice("2020-07-19", "2026-09-30")
K_SHORT, K_TREND = 0.988, 1.800       # ön kayıt KAR 870 (2026-12-08) — DEĞİŞMEZ


def trend686():
    """686: BTC ve ETH; t günü pozisyon = işaret(son 60 g getirisi, t−1 kapanışı); 30 g oynaklıkla yıllık %20'ye ölçek; eşit ağırlık; 5 bp × |Δpoz|."""
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); C = z["C"][["BTCUSDT", "ETHUSDT"]]
    c = C.resample("D").last(); r = c.pct_change()
    yon = np.sign(c / c.shift(60) - 1)
    olc = 0.20 / (r.rolling(30).std() * np.sqrt(365))
    poz = (yon * olc).shift(1)                                   # t−1 kapanışına göre, t günü tutulur
    g = (poz * r - poz.diff().abs() * 0.0005).mean(axis=1)      # eşit ağırlık
    g.index = g.index.floor("D"); return g


def seriler():
    M.CIKTI = KAS; P = sum(M.gunluk(f"M357_EK_KAS_2000_{h}") for h in (0, 1)) / 2; P.index = pd.to_datetime(P.index).floor("D")
    G = pd.concat([pd.read_pickle(f"{KAS}/gk_{h}.pkl") for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
    P = P[G.gun.min():]
    S = G[G.ort_poz < 0].groupby("gun").apply(lambda x: (x.fiyat + x.funding).sum() / 2).reindex(P.index).fillna(0.0)
    T = trend686().reindex(P.index).fillna(0.0)
    return P * 1.15, S * 1.15, T


def main():
    P, S, T = seriler()
    ks = P[AYAR].std() / S[AYAR].std(); kt = P[AYAR].std() / T[AYAR].std()
    print(f"veri {P.index.min().date()} → {P.index.max().date()} · eşit oynaklık katsayıları (2020-07 → 2026-09): SHORT ×{ks:.3f} · TREND ×{kt:.3f}")
    if K_SHORT is not None:
        ks, kt = K_SHORT, K_TREND; print(f"SABİT katsayılar kullanılıyor: SHORT ×{ks} · TREND ×{kt}")
    iz = {"carry P3T2 ×1,15": P, "yalnız SHORT": S * ks, "BTC/ETH TREND": T * kt}
    print(f"korelasyon (2020-07 → 2026-09): carry-short {P[AYAR].corr(S[AYAR]):.2f} · carry-trend {P[AYAR].corr(T[AYAR]):.2f} · short-trend {S[AYAR].corr(T[AYAR]):.2f}")
    for ad, s in iz.items():
        x = s[AYAR]; sh = x.mean() / x.std() * np.sqrt(365.25)
        y = s.groupby(s.index.year).apply(lambda v: ((1 + v).prod() - 1) * 100)
        print(f"  [geçmiş, kanıt DEĞİL] {ad:18s} Sh {sh:.2f} · yıllar " + " ".join(f"{k}:{v:.0f}" for k, v in y.items()))
    f = {ad: s[ILERI:] for ad, s in iz.items()}
    n = len(f["carry P3T2 ×1,15"])
    print(f"\nİLERİ PENCERE ({ILERI} →): {n} gün")
    for ad, x in f.items():
        if not len(x): print(f"  {ad:18s} henüz veri yok"); continue
        e = (1 + x).cumprod(); dd = (e / e.cummax() - 1).min() * 100
        print(f"  {ad:18s} toplam {(e.iloc[-1] - 1) * 100:+.2f} % · en derin düşüş {dd:.2f} %")


if __name__ == "__main__":
    main()

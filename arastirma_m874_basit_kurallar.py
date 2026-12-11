#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 874 — ders kitabı basit kuralları, ayarsız (ön kayıt KAR 874). Kıyas ölçümü; KARAR VERMEZ.
  M783_OUT=/tmp/m783s python3 arastirma_m874_basit_kurallar.py"""
import os, pickle
import numpy as np, pandas as pd
import arastirma_m346_prim as M
KAS = os.environ.get("M783_OUT", "/tmp/m783s"); BAS, SON = "2020-07-19", "2026-12-09"


def rsi(c, n=14):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def kurallar(c):
    r = c.pct_change()
    poz = {"al-tut": pd.Series(1.0, index=c.index),
           "200 g ortalama": (c > c.rolling(200).mean()).astype(float),
           "50/200 kesişim": (c.rolling(50).mean() > c.rolling(200).mean()).astype(float)}
    x = rsi(c); p = []; durum = 0.0
    for v in x:
        if v < 30: durum = 1.0
        elif v > 70: durum = 0.0
        p.append(durum)
    poz["RSI 30/70"] = pd.Series(p, index=c.index)
    return {ad: (s.shift(1) * r - s.diff().abs().shift(1).fillna(0) * 0.0010).fillna(0) for ad, s in poz.items()}


def oz(g):
    e = (1 + g).cumprod(); dd = (e / e.cummax() - 1).min() * 100; yil = (e.iloc[-1] ** (365.25 / len(g)) - 1) * 100
    sh = g.mean() / g.std() * np.sqrt(365.25) if g.std() > 0 else 0
    son = ((1 + g["2026-10-01":]).prod() - 1) * 100
    yl = g.groupby(g.index.year).apply(lambda v: ((1 + v).prod() - 1) * 100)
    return yil, sh, dd, son, yl


def main():
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); C = z["C"][["BTCUSDT", "ETHUSDT"]].resample("D").last()
    C.index = C.index + pd.Timedelta(hours=4); C.index = C.index.floor("D")   # C[t] = t+4 sa fiyatı → gün kapanışına yakın
    M.CIKTI = KAS; P = sum(M.gunluk(f"M357_EK_KAS_2000_{h}") for h in (0, 1)) / 2; P.index = pd.to_datetime(P.index).floor("D")
    P = (P * 1.15)[BAS:SON]
    print(f"{'kural':26s} {'yıllık':>8s} {'Sharpe':>7s} {'maks düş.':>9s} {'Eki→9 Ara':>10s}   yıllar")
    y, s, d, so, yl = oz(P)
    print(f"{'CARRY BOT (P3T2 ×1,15)':26s} {y:7.1f}% {s:7.2f} {d:8.1f}% {so:+9.1f}%   " + " ".join(f"{k}:{v:+.0f}" for k, v in yl.items()))
    for sem in ("BTCUSDT", "ETHUSDT"):
        for ad, g in kurallar(C[sem]).items():
            g = g[BAS:SON]; y, s, d, so, yl = oz(g)
            print(f"{sem[:3] + ' ' + ad:26s} {y:7.1f}% {s:7.2f} {d:8.1f}% {so:+9.1f}%   " + " ".join(f"{k}:{v:+.0f}" for k, v in yl.items()))


if __name__ == "__main__":
    main()

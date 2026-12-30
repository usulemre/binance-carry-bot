#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 954 — geniş tarama (82 deneme, ön kayıt KAR_HARITASI 954). Seçim 2020-07 → 2024-12; sınav 2025-01 → son, yalnız seçilen 3 için.
  python3 arastirma_m954_genis_tarama.py   (önce 953 panel: /tmp/m953_panel.pkl)"""
import sys
import numpy as np, pandas as pd
from scipy.stats import norm
import arastirma_m953_yeni_mimari as M

IC = ("2020-07-01", "2024-12-31"); SN = ("2025-01-01", "2026-12-28"); MAL = 0.0005


def hazirla():
    d = pd.read_pickle(M.PANEL); C, V, F = d["C"], d["V"], d["F"]
    r, v30, U = M.evren(C, V)
    son = F.dropna(how="all").index.max()
    return C.loc[:son], V.loc[:son], F.loc[:son].fillna(0), r.loc[:son], v30.loc[:son], U.loc[:son]


def getiri(W, r, F):
    return (W * r.fillna(0)).sum(axis=1) - (W * F).sum(axis=1) - MAL * W.diff().abs().sum(axis=1).fillna(0)


def cs(skor, U, n, h):
    """skor: yüksek = LONG. t günü skoru t−1 bilgisi olmalı (çağıran kaydırır)."""
    s = skor.where(U)
    rk = s.rank(axis=1, ascending=False); cnt = s.notna().sum(axis=1)
    ok = cnt >= 2 * n
    L = (rk <= n) & ok.values[:, None]; S = (rk > cnt.values[:, None] - n) & ok.values[:, None]
    D = L.astype(float) * (0.5 / n) - S.astype(float) * (0.5 / n)
    return sum(D.shift(k).fillna(0) for k in range(h)) / h


def ts_trend(C, r, v30, U, N, bak):
    l = np.log(C)
    if bak == "karma": sig = sum(np.sign(l.shift(1) - l.shift(1 + k)) for k in (20, 60, 120)) / 3
    else: sig = np.sign(l.shift(1) - l.shift(1 + bak))
    vol = r.rolling(60, min_periods=50).std().shift(1) * np.sqrt(365)
    if N == 2: sec = pd.DataFrame(False, index=C.index, columns=C.columns); sec[["BTCUSDT", "ETHUSDT"]] = True
    else:
        rk = v30.where(U).rank(axis=1, ascending=False); sec = rk <= N
    W = (sig * (0.20 / vol) / N).where(sec).fillna(0)
    g = W.abs().sum(axis=1); W = W.mul(np.minimum(1, 2 / g.replace(0, np.nan)).fillna(1), axis=0)
    return W


def denemeler(C, V, F, r, v30, U):
    l = np.log(C); D = {}
    for L in (7, 14, 30, 60, 90):
        sk = (l.shift(1) - l.shift(1 + L))
        for h in (1, 7):
            for n in (10, 20): D[f"F1 mom L{L} h{h} n{n}"] = cs(sk, U, n, h)
    for L in (1, 3, 7):
        sk = -(l.shift(1) - l.shift(1 + L))
        for h in (1, 3):
            for n in (10, 20): D[f"F2 dönüş L{L} h{h} n{n}"] = cs(sk, U, n, h)
    for L in (1, 3, 7):
        sk = -F.rolling(L, min_periods=L).mean().shift(1)
        for h in (1, 3, 7):
            for n in (10, 20): D[f"F3 carry L{L} h{h} n{n}"] = cs(sk, U, n, h)
    for p in (30, 60):
        sk = -r.rolling(p, min_periods=int(p * .8)).std().shift(1)
        for n in (10, 20): D[f"F4 düşükσ p{p} n{n}"] = cs(sk, U, n, 7)
    sok = -(V.rolling(7).mean() / V.rolling(60, min_periods=45).mean()).shift(1)
    for h in (1, 7):
        for n in (10, 20): D[f"F5 hacimşok h{h} n{n}"] = cs(sok, U, n, h)
    for n in (10, 20): D[f"F6 büyüklük n{n}"] = cs(v30, U, n, 7)
    for N in (2, 10, 20):
        for b in (20, 60, 120, "karma"): D[f"F7 trend N{N} {b}"] = ts_trend(C, r, v30, U, N, b)
    med = F.where(U).median(axis=1).rolling(7).mean()
    btcvol = r.BTCUSDT.rolling(60, min_periods=50).std().shift(1) * np.sqrt(365)
    for p in (90, 180):
        z = ((med - med.rolling(p, min_periods=int(p * .8)).mean()) / med.rolling(p, min_periods=int(p * .8)).std()).shift(1)
        for yon, ad in ((-1, "karşı"), (1, "ile")):
            W = pd.DataFrame(0.0, index=C.index, columns=C.columns); W["BTCUSDT"] = (yon * np.sign(z) * 0.2 / btcvol).fillna(0).clip(-2, 2)
            D[f"F8 piyasafunding p{p} {ad}"] = W
    for L in (1, 3, 7):
        W = pd.DataFrame(0.0, index=C.index, columns=C.columns)
        for s in ("BTCUSDT", "ETHUSDT"):
            v = r[s].rolling(60, min_periods=50).std().shift(1) * np.sqrt(365)
            W[s] = (-np.sign(l[s].shift(1) - l[s].shift(1 + L)) * 0.1 / v).fillna(0)
        D[f"F9 BTC/ETH dönüş L{L}"] = W
    D["F10 ½carry+½mom"] = (D["F3 carry L3 h3 n10"] + D["F1 mom L30 h7 n10"]) / 2
    D["F11 ½carry+½düşükσ"] = (D["F3 carry L3 h3 n10"] + D["F4 düşükσ p60 n10"]) / 2
    D["F12 ½trend+½carry"] = (D["F7 trend N20 karma"] + D["F3 carry L3 h3 n10"]) / 2
    return D


def dsr(sr, T, sk, ku, sr_var, N):
    """Bailey & López de Prado (2014), günlük Sharpe birimiyle."""
    g = 0.5772156649
    sr0 = np.sqrt(sr_var) * ((1 - g) * norm.ppf(1 - 1 / N) + g * norm.ppf(1 - 1 / (N * np.e)))
    return norm.cdf((sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)), sr0


def main():
    C, V, F, r, v30, U = hazirla()
    D = denemeler(C, V, F, r, v30, U)
    assert len(D) == 82, len(D)
    S = pd.DataFrame({k: getiri(W, r, F) for k, W in D.items()})["2020-07-01":]
    I = S[IC[0]:IC[1]]
    sr = I.mean() / I.std(); T = len(I)
    tab = pd.DataFrame({"Sh_yıl": sr * np.sqrt(365), "yıllık_%": I.mean() * 365 * 100, "σ_yıl_%": I.std() * np.sqrt(365) * 100,
                        "sk": I.skew(), "ku": I.kurt() + 3})
    p, sr0 = zip(*[dsr(sr[k], T, tab.sk[k], tab.ku[k], sr.var(), len(D)) for k in tab.index])
    tab["DSR"] = p; print(f"ÖRNEK İÇİ {IC[0]} → {IC[1]} ({T} gün) · 82 deneme · DSR eşiği Sharpe (yıllık) {sr0[0] * np.sqrt(365):.2f}")
    tab = tab.sort_values("Sh_yıl", ascending=False)
    print(tab.round(2).to_string())
    fam = tab.groupby(tab.index.str[:3]).Sh_yıl.agg(["max", "median", "count"]).round(2); print("\naile özeti:\n", fam.to_string())
    sec = tab.index[:3]
    print("\n=== SEÇİLEN 3 (sınav şimdi açılıyor) ===")
    for k in sec:
        x = S[k]; olc = x[IC[0]:IC[1]].std() * np.sqrt(365); y = x * (0.20 / olc)
        e = S[k][SN[0]:SN[1]]; ey = y[SN[0]:SN[1]]
        sh = e.mean() / e.std() * np.sqrt(365); yil = ((1 + ey).prod() ** (365 / len(ey)) - 1) * 100
        q = y["2026-10-01":SN[1]]; q4 = ((1 + q).prod() - 1) * 100
        eq = (1 + ey).cumprod(); dd = (eq / eq.cummax() - 1).min() * 100
        yy = y.groupby(y.index.year).apply(lambda z: ((1 + z).prod() - 1) * 100)
        ok = tab.DSR[k] >= 0.95 and sh >= 0.7 and yil > 5 and q4 >= 0
        print(f"{k}: DSR {tab.DSR[k]:.2f} · SINAV Sh {sh:.2f} · yıllık (σ %20) {yil:+.1f}% · dd {dd:.1f}% · Eki-Ara 2026 {q4:+.1f}% → {'BULUNDU' if ok else 'GEÇMEDİ'}")
        print("    yıllar (σ %20 ölçekli):", " · ".join(f"{i} {v:+.0f}" for i, v in yy.items()))
    pd.to_pickle({"S": S, "tab": tab}, "/tmp/m954.pkl")


if __name__ == "__main__":
    main()

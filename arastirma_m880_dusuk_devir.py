#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 880 — 879'un düşük devirli hali: H4 (4 sa ufuk, 4 sa'de bir karar) ve H24 (24 sa ufuk, günde bir karar). Ön kayıt KAR 880. KARAR VERMEZ.
  python3 -I arastirma_m880_dusuk_devir.py <1 sa kline zip klasörü>"""
import os, sys
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arastirma_m879_saatlik_yon import SEM, oku, ozellik


def kol(K, btc, H):
    T = []
    for s, k in K.items():
        f, _ = ozellik(k, btc); f["y"] = k.c.shift(-H) / k.c - 1; f["sem"] = s
        f = f[(f.index.hour % H == 0) if H < 24 else (f.index.hour == 0)]          # yalnız karar saatleri
        T.append(f)
    T = pd.concat(T).dropna(); T["hedef"] = (T.y > 0).astype(int)
    oz = [c for c in T.columns if c not in ("y", "sem", "hedef")]
    T["p"] = np.nan
    for Y in range(2022, 2027):
        e = T.index < pd.Timestamp(f"{Y}-01-01") - pd.Timedelta(hours=H); s = T.index.year == Y
        m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=879)
        m.fit(T.loc[e, oz].values, T.loc[e, "hedef"].values); T.loc[s, "p"] = m.predict_proba(T.loc[s, oz].values)[:, 1]
    T = T.dropna(subset=["p"]); T["poz"] = np.where(T.p > 0.52, 1.0, np.where(T.p < 0.48, -1.0, 0.0))
    out = []
    for s, x in T.groupby("sem"):
        x = x.sort_index(); deg = x.poz.diff().abs().fillna(x.poz.abs())
        out.append(pd.DataFrame({"brut": x.poz * x.y, "net": x.poz * x.y - deg * 0.0005}, index=x.index))
    O = pd.concat(out); per = O.groupby(level=0)[["brut", "net"]].mean()
    gun = (1 + per).groupby(per.index.floor("D")).prod() - 1
    return T, gun


def ozet(g, ad):
    x = g[g.index <= "2026-09-30"]; sh = x.mean() / x.std() * np.sqrt(365.25) if x.std() > 0 else 0
    e = (1 + x).cumprod(); dd = (e / e.cummax() - 1).min() * 100
    yl = x.groupby(x.index.year).apply(lambda v: ((1 + v).prod() - 1) * 100)
    son = ((1 + g[g.index >= "2026-10-01"]).prod() - 1) * 100
    print(f"  {ad}: Sharpe {sh:.2f} · maks düşüş {dd:.0f}% · yıllar " + " ".join(f"{y}:{v:+.0f}%" for y, v in yl.items()) + f" · Eki-Kas 2026 {son:+.1f}%")
    return sh, yl


def main(d):
    K = {s: oku(d, s) for s in SEM}; btc = K["BTCUSDT"]
    for H in (4, 24):
        T, gun = kol(K, btc, H)
        on = T[T.index <= "2026-09-30 23:59"]; isabet = ((on.p > 0.5) == (on.y > 0)).mean()
        degis = sum(x.sort_index().poz.diff().abs().gt(0).sum() for _, x in on.groupby("sem")) / (on.index.normalize().nunique() * len(SEM))
        print(f"\nH{H}: örnek dışı isabet %{isabet * 100:.2f} · yıllık " + " ".join(f"{y}:%{((g.p > 0.5) == (g.y > 0)).mean() * 100:.1f}" for y, g in on.groupby(on.index.year))
              + f" · pozisyon oranı %{(on.poz != 0).mean() * 100:.0f} · değişim / gün / sembol {degis:.2f}")
        ozet(gun.brut, "MALİYET ÖNCESİ")
        sh, yl = ozet(gun.net, "MALİYET SONRASI")
        poz = int((yl > 0).sum()); gec = isabet >= 0.515 and poz >= 4 and sh > 1
        print(f"  ÖLÇÜT: isabet ≥ %51,5 {'✓' if isabet >= 0.515 else '✗'} · artı yıl {poz}/5 {'✓' if poz >= 4 else '✗'} · Sharpe > 1 {'✓' if sh > 1 else '✗'} → "
              + ("GEÇTİ (ileri izleme)" if gec else "RED"))
    print("\nKIYAS (aynı dönem, günlük, maliyet dahil):")
    for s in ("BTCUSDT", "ETHUSDT"):
        c = K[s].c.resample("D").last(); r = c.pct_change()
        ozet(r[(r.index >= "2022-01-01")].fillna(0), f"{s[:3]} al-tut")
        p = (c > c.rolling(200).mean()).astype(float); g = (p.shift(1) * r - p.diff().abs().shift(1).fillna(0) * 0.0010).fillna(0)
        ozet(g[g.index >= "2022-01-01"], f"{s[:3]} 200 g ortalama")


if __name__ == "__main__":
    main(sys.argv[1])

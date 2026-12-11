#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 882 — üçlü bariyer turnuvası: 12 etiket ayarı × {YÖN, META}, seçim 2022-2025, 2026 ayrılmış sınav. Ön kayıt KAR 882. KARAR VERMEZ.
  python3 -I arastirma_m882_bariyer_turnuva.py <1 sa kline zip klasörü>"""
import os, sys, itertools
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arastirma_m879_saatlik_yon import ozellik
from arastirma_m881_uclu_bariyer import oku

MAL = 0.001


def cusum_yon(c, e):
    r = np.log(c).diff().fillna(0).values; sp = sn = 0.0; out = []
    for i, x in enumerate(r):
        sp = max(0.0, sp + x); sn = min(0.0, sn + x)
        if sp > e: sp = 0.0; out.append((i, 1))
        elif sn < -e: sn = 0.0; out.append((i, -1))
    return out


def bariyer(h, l, c, i, bar, dik):
    c0 = c[i]; up, dn = c0 * (1 + bar), c0 * (1 - bar); son = min(i + dik, len(c) - 1)
    for j in range(i + 1, son + 1):
        hu, hd = h[j] >= up, l[j] <= dn
        if hu and hd: return None, j, None
        if hu: return 1, j, bar
        if hd: return 0, j, -bar
    g = c[son] / c0 - 1; return int(g > 0), son, g


def model(): return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1.0, random_state=881)


def calistir(K, F, oz, cu, bar, dik, aile):
    olay = []
    for s, k in K.items():
        h, l, c = k.h.values, k.l.values, k.c.values; f = F[s]
        for i, yon in cusum_yon(k.c, cu):
            if i < 200 or i >= len(k) - 1: continue
            lab, j, g = bariyer(h, l, c, i, bar, dik)
            olay.append((k.index[i], s, i, j, yon, lab, g, *f.iloc[i].values))
    E = pd.DataFrame(olay, columns=["t", "sym", "i", "j", "yon", "lab", "g"] + oz).set_index("t").sort_index().dropna(subset=oz)
    X = E[oz].copy(); X["yon"] = E.yon
    if aile == "META": E["hedef"] = np.where(E.lab.isna(), np.nan, np.where(E.yon == 1, E.lab, 1 - E.lab))
    else: E["hedef"] = E.lab
    E["p"] = np.nan
    for Y in range(2022, 2027):
        tr = (E.index < pd.Timestamp(f"{Y}-01-01") - pd.Timedelta(hours=dik)) & E.hedef.notna(); te = E.index.year == Y
        m = model(); m.fit(X[tr].values, E.hedef[tr].astype(int).values); E.loc[te, "p"] = m.predict_proba(X[te].values)[:, 1]
    islem = []
    for s, x in E[E.p.notna()].groupby("sym"):
        k = K[s]; bos = -1
        for t, r in x.iterrows():
            if r.i <= bos: continue
            if aile == "META": yon = int(r.yon) if r.p > 0.55 else 0
            else: yon = 1 if r.p > 0.60 else (-1 if r.p < 0.40 else 0)
            if not yon: continue
            g = -bar if pd.isna(r.lab) else yon * r.g
            islem.append((k.index[int(r.j)], s, g - 2 * MAL)); bos = int(r.j)
    T = pd.DataFrame(islem, columns=["cikis", "sym", "r"])
    if T.empty: return T, pd.Series(dtype=float)
    G = pd.DataFrame({s: x.groupby(x.cikis.dt.floor("D")).r.apply(lambda v: (1 + v).prod() - 1) for s, x in T.groupby("sym")})
    G = G.reindex(pd.date_range("2022-01-01", "2026-11-30", freq="D")).fillna(0.0)
    for s in K:
        if s not in G: G[s] = 0.0
    return T, G[list(K)].mean(axis=1)


def sh(x): return x.mean() / x.std() * np.sqrt(365.25) if x.std() > 0 else 0.0


def main(d):
    K = {s: oku(d, s) for s in ("BTCUSDT", "ETHUSDT")}; btc = K["BTCUSDT"]
    F = {s: ozellik(k, btc)[0] for s, k in K.items()}; oz = list(F["BTCUSDT"].columns)
    sonuc = []
    for aile, cu, bar, dik in itertools.product(("YÖN", "META"), (0.01, 0.02, 0.03), (0.025, 0.05), (24, 72)):
        T, P = calistir(K, F, oz, cu, bar, dik, aile)
        if P.empty: sonuc.append((aile, cu, bar, dik, 0, np.nan, np.nan, np.nan, np.nan)); continue
        sec, son = P[:"2025-12-31"], P["2026-01-01":]
        n_sec = int((T.cikis < "2026-01-01").sum())
        sonuc.append((aile, cu, bar, dik, n_sec, sh(sec), ((1 + sec).prod() - 1) * 100, sh(son), ((1 + son).prod() - 1) * 100))
        print(f"{aile:4s} CUSUM {cu:.0%} bariyer {bar:.1%} dikey {dik:2d}: işlem (≤2025) {n_sec:4d} · Sh 2022-25 {sh(sec):+.2f} ({((1 + sec).prod() - 1) * 100:+.0f}%)", flush=True)
    R = pd.DataFrame(sonuc, columns=["aile", "cu", "bar", "dik", "n", "sh_sec", "top_sec", "sh_2026", "top_2026"])
    print(f"\n24 aday, 2022-2025: Sharpe > 0 olan {int((R.sh_sec > 0).sum())} · medyan Sharpe {R.sh_sec.median():+.2f} · en iyi {R.sh_sec.max():+.2f}")
    b = R.sort_values(["sh_sec", "n"], ascending=[False, True]).iloc[0]
    print(f"SEÇİLEN (yalnız 2022-2025'e göre): {b.aile} CUSUM {b.cu:.0%} bariyer {b.bar:.1%} dikey {int(b.dik)} · Sh 2022-25 {b.sh_sec:+.2f} ({b.top_sec:+.0f}%)")
    gec = b.sh_2026 > 1 and b.top_2026 > 0
    print(f"SON SINAV 2026-01 → 2026-11 (ayrılmış): Sharpe {b.sh_2026:+.2f} · toplam {b.top_2026:+.1f}% → " + ("GEÇTİ (ileri izleme)" if gec else "RED — aile kapanır"))
    print("(bilgi, seçimde KULLANILMADI) 24 adayın 2026 Sharpe medyanı " + f"{R.sh_2026.median():+.2f}, > 0 olan {int((R.sh_2026 > 0).sum())}")


if __name__ == "__main__":
    main(sys.argv[1])

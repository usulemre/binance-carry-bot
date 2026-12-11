#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 881 — CUSUM %2 + üçlü bariyer (Grądzki vd. 2025 ana ayarları). Ön kayıt KAR 881. KARAR VERMEZ.
  python3 -I arastirma_m881_uclu_bariyer.py <1 sa kline zip klasörü>"""
import glob, os, sys, zipfile
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arastirma_m879_saatlik_yon import ozellik

CUSUM, BAR, DIKEY, UST, ALT, MAL = 0.02, 0.025, 24, 0.60, 0.40, 0.001


def oku(d, s):
    parca = []
    for f in sorted(glob.glob(os.path.join(d, f"{s}-1h-*.zip"))):
        z = zipfile.ZipFile(f); x = pd.read_csv(z.open(z.namelist()[0]), header=None)
        parca.append(x[pd.to_numeric(x[0], errors="coerce").notna()].astype(float))
    x = pd.concat(parca); t = x[0].where(x[0] < 1e14, x[0] // 1000)
    x.index = pd.to_datetime(t, unit="ms"); x = x[~x.index.duplicated()].sort_index()
    return pd.DataFrame({"c": x[4], "h": x[2], "l": x[3], "v": x[5], "tb": x[9]})


def cusum(c, e):
    r = np.log(c).diff().fillna(0).values; sp = sn = 0.0; out = []
    for i, x in enumerate(r):
        sp = max(0.0, sp + x); sn = min(0.0, sn + x)
        if sp > e: sp = 0.0; out.append(i)
        elif sn < -e: sn = 0.0; out.append(i)
    return out


def bariyer(k, i):
    """giriş i kapanışı; (etiket, çıkış indeksi, uzun yönde getiri). Aynı barda iki bariyer → stop (yöne göre ayrıca çözülür)."""
    c0 = k.c.iat[i]; up, dn = c0 * (1 + BAR), c0 * (1 - BAR); son = min(i + DIKEY, len(k) - 1)
    for j in range(i + 1, son + 1):
        hu, hd = k.h.iat[j] >= up, k.l.iat[j] <= dn
        if hu and hd: return None, j, None                     # belirsiz bar: işlemde stop, eğitimde atla
        if hu: return 1, j, BAR
        if hd: return 0, j, -BAR
    g = k.c.iat[son] / c0 - 1
    return int(g > 0), son, g


def main(d):
    K = {s: oku(d, s) for s in ("BTCUSDT", "ETHUSDT")}; btc = K["BTCUSDT"]
    olay = []
    for s, k in K.items():
        f, _ = ozellik(k, btc)
        for i in cusum(k.c, CUSUM):
            if i < 200 or i >= len(k) - 1: continue
            lab, j, g = bariyer(k, i)
            olay.append((k.index[i], s, i, j, lab, g, *f.iloc[i].values))
    oz = list(ozellik(K["BTCUSDT"].iloc[:300], btc)[0].columns)
    E = pd.DataFrame(olay, columns=["t", "sem", "i", "j", "lab", "g"] + oz).set_index("t").sort_index()
    E = E.dropna(subset=oz)
    print(f"olaylar: {len(E)} (BTC {int((E['sem'] == 'BTCUSDT').sum())} · ETH {int((E['sem'] == 'ETHUSDT').sum())}) · etiket dağılımı yukarı %{E.lab.mean() * 100:.1f} · belirsiz bar %{E.lab.isna().mean() * 100:.1f}")
    modeller = {"A HistGB": lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200, l2_regularization=1.0, random_state=881),
                "B MLP": lambda: make_pipeline(StandardScaler(), MLPClassifier(hidden_layer_sizes=(64, 32), early_stopping=True, max_iter=300, random_state=881))}
    for ad, yap in modeller.items():
        E["p"] = np.nan
        for Y in range(2022, 2027):
            tr = E[(E.index < pd.Timestamp(f"{Y}-01-01") - pd.Timedelta(hours=DIKEY)) & E.lab.notna()]; te = E.index.year == Y
            m = yap(); m.fit(tr[oz].values, tr.lab.astype(int).values); E.loc[te, "p"] = m.predict_proba(E.loc[te, oz].values)[:, 1]
        islem = []
        for s, x in E[E.p.notna()].groupby("sem"):
            k = K[s]; bos = -1
            for t, r in x.iterrows():
                if r.i <= bos: continue
                yon = 1 if r.p > UST else (-1 if r.p < ALT else 0)
                if not yon: continue
                if pd.isna(r.lab): g_y = -BAR                                   # belirsiz bar → stop
                else: g_y = yon * r.g
                islem.append((k.index[int(r.j)], s, g_y - 2 * MAL)); bos = int(r.j)
        T = pd.DataFrame(islem, columns=["cikis", "sem", "r"])
        gun = {}
        for s, x in T.groupby("sem"): gun[s] = x.groupby(x.cikis.dt.floor("D")).r.apply(lambda v: (1 + v).prod() - 1)
        G = pd.DataFrame(gun).fillna(0.0); G = G.reindex(pd.date_range(G.index.min(), "2026-11-30", freq="D")).fillna(0.0)
        P = G.mean(axis=1)
        def oz_(x, et):
            sh = x.mean() / x.std() * np.sqrt(365.25) if x.std() > 0 else 0; e = (1 + x).cumprod(); dd = (e / e.cummax() - 1).min() * 100
            return f"{et}: Sharpe {sh:.2f} · toplam {(e.iloc[-1] - 1) * 100:+.0f}% · maks düşüş {dd:.0f}%", sh, dd
        yl = P.groupby(P.index.year).apply(lambda v: ((1 + v).prod() - 1) * 100)
        s_all, sh, dd = oz_(P, "BTC+ETH 2022-01 → 2026-11")
        print(f"\n{ad}: işlem {len(T)} (BTC {int((T['sem'] == 'BTCUSDT').sum())} · ETH {int((T['sem'] == 'ETHUSDT').sum())}) · kazanan %{(T.r > 0).mean() * 100:.0f} · ort işlem {T.r.mean() * 100:+.2f}% (maliyet dahil)")
        print("  " + s_all + " · yıllar " + " ".join(f"{y}:{v:+.0f}%" for y, v in yl.items()))
        for s in G.columns: print("  " + oz_(G[s], f"{s[:3]} yalnız")[0])
        mk = P["2022-04-01":"2023-06-30"]; print("  " + oz_(mk, "makalenin dönemi 2022-04 → 2023-06 (BTC+ETH)")[0])
        poz = int((yl.loc[2022:2026] > 0).sum()); gec = poz >= 4 and sh > 1 and dd > -40
        print(f"  ÖLÇÜT: artı yıl {poz}/5 {'✓' if poz >= 4 else '✗'} · Sharpe > 1 {'✓' if sh > 1 else '✗'} · dd > −40 {'✓' if dd > -40 else '✗'} → " + ("GEÇTİ (ileri izleme)" if gec else "RED"))


if __name__ == "__main__":
    main(sys.argv[1])

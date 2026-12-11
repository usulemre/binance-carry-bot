#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 879 — saatlik yön tahmini (ön kayıt KAR 879). KARAR VERMEZ.
  python3 -I arastirma_m879_saatlik_yon.py <1 sa kline zip klasörü>"""
import glob, io, os, sys, zipfile
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

SEM = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT"]


def oku(d, s):
    parca = []
    for f in sorted(glob.glob(os.path.join(d, f"{s}-1h-*.zip"))):
        z = zipfile.ZipFile(f); x = pd.read_csv(z.open(z.namelist()[0]), header=None)
        x = x[pd.to_numeric(x[0], errors="coerce").notna()].astype(float); parca.append(x)
    x = pd.concat(parca); t = x[0].where(x[0] < 1e14, x[0] // 1000)
    x.index = pd.to_datetime(t, unit="ms"); x = x[~x.index.duplicated()].sort_index()
    return pd.DataFrame({"c": x[4], "v": x[5], "tb": x[9]})


def ozellik(k, btc):
    r = k.c.pct_change(); f = pd.DataFrame(index=k.index)
    for h in (1, 2, 4, 8, 24, 72): f[f"g{h}"] = k.c / k.c.shift(h) - 1
    f["oyn24"] = r.rolling(24).std()
    f["hz"] = (k.v.rolling(24).mean() - k.v.rolling(168).mean()) / k.v.rolling(168).std()
    f["tb1"] = k.tb / k.v; f["tb24"] = k.tb.rolling(24).sum() / k.v.rolling(24).sum()
    hr = k.index.hour; f["hs"] = np.sin(2 * np.pi * hr / 24); f["hc"] = np.cos(2 * np.pi * hr / 24); f["gun"] = k.index.dayofweek
    f["b1"] = btc.c.pct_change().reindex(k.index); f["b24"] = (btc.c / btc.c.shift(24) - 1).reindex(k.index)
    y = k.c.shift(-1) / k.c - 1
    return f, y


def main(d):
    K = {s: oku(d, s) for s in SEM}; btc = K["BTCUSDT"]
    T = []
    for s, k in K.items():
        f, y = ozellik(k, btc); f["y"] = y; f["sem"] = s; T.append(f)
    T = pd.concat(T).dropna(); T["hedef"] = (T.y > 0).astype(int)
    oz = [c for c in T.columns if c not in ("y", "sem", "hedef")]
    print(f"veri: {len(T):,} saat-sembol · {T.index.min()} → {T.index.max()}")
    T["p"] = np.nan
    for Y in range(2022, 2027):
        e = T.index < pd.Timestamp(f"{Y}-01-01"); s = T.index.year == Y
        m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=879)
        m.fit(T.loc[e, oz].values, T.loc[e, "hedef"].values); T.loc[s, "p"] = m.predict_proba(T.loc[s, oz].values)[:, 1]
    T = T.dropna(subset=["p"])
    T["poz"] = np.where(T.p > 0.52, 1.0, np.where(T.p < 0.48, -1.0, 0.0))
    out = []
    for s, x in T.groupby("sem"):
        x = x.sort_index(); deg = x.poz.diff().abs().fillna(x.poz.abs())
        out.append(pd.DataFrame({"brut": x.poz * x.y, "net": x.poz * x.y - deg * 0.0005, "sem": s}, index=x.index))
    O = pd.concat(out); saat = O.groupby(level=0)[["brut", "net"]].mean()            # sembol başı eşit ağırlık
    gun = (1 + saat).groupby(saat.index.floor("D")).prod() - 1
    def oz_(g, ad):
        x = g[:"2026-09-30"]; sh = x.mean() / x.std() * np.sqrt(365.25)
        yl = x.groupby(x.index.year).apply(lambda v: ((1 + v).prod() - 1) * 100)
        print(f"  {ad}: Sharpe {sh:.2f} · yıllar " + " ".join(f"{y}:{v:+.0f}%" for y, v in yl.items()) + f" · Eki-Kas 2026 {((1 + g['2026-10':]).prod() - 1) * 100:+.1f}%")
        return sh, yl
    on = T[T.index <= "2026-09-30 23:59"]; isabet = ((on.p > 0.5) == (on.y > 0)).mean()
    islem = on[on.poz != 0]; isabet_i = ((islem.poz > 0) == (islem.y > 0)).mean()
    degis = sum(x.sort_index().poz.diff().abs().gt(0).sum() for _, x in on.groupby("sem")) / (on.index.normalize().nunique() * len(SEM))
    print(f"örnek dışı isabet (tüm saatler) %{isabet * 100:.2f} · işlem yapılan saatler %{isabet_i * 100:.2f} (pozisyon oranı %{(on.poz != 0).mean() * 100:.0f}) · "
          f"pozisyon değişimi / gün / sembol {degis:.1f}")
    print("  yıllık isabet: " + " ".join(f"{y}:%{((g.p > 0.5) == (g.y > 0)).mean() * 100:.2f}" for y, g in on.groupby(on.index.year)))
    oz_(gun.brut, "MALİYET ÖNCESİ")
    sh, yl = oz_(gun.net, "MALİYET SONRASI (5 bp / taraf)")
    poz = int((yl > 0).sum()); gec = isabet >= 0.515 and poz >= 4 and sh > 1
    print(f"ÖLÇÜT: isabet ≥ %51,5 {'✓' if isabet >= 0.515 else '✗'} · artı yıl {poz}/5 {'✓' if poz >= 4 else '✗'} · Sharpe > 1 {'✓' if sh > 1 else '✗'} → " + ("GEÇTİ (ileri izleme)" if gec else "RED"))


if __name__ == "__main__":
    main(sys.argv[1])

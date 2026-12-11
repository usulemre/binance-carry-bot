#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 878 — teşhis: botun gerçekten tuttuğu pozisyonların ileri H gün net getirisi öğrenilebilir mi? (ön kayıt KAR 878). KARAR VERMEZ.
  M783_OUT=/tmp/m783s python3 arastirma_m878_ogrenilebilir_mi.py"""
import os
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from arastirma_m876_gunluk_ml import veri
KAS = os.environ.get("M783_OUT", "/tmp/m783s")


def main():
    C, C4, X, D, kols = veri()
    G = pd.concat([pd.read_pickle(f"{KAS}/gk_{h}.pkl") for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
    poz = G.groupby(["gun", "sembol"]).ort_poz.sum() / 2
    poz = poz[poz.abs() > 1e-6]
    import arastirma_m389_ml_tahmin as A
    _, Fd, _, _ = A.panel(); Fz = Fd.reindex_like(C).fillna(0)
    gidx = C.index.floor("D"); Cd = C.copy(); Cd.index = gidx; Fz.index = gidx
    Xs = {k: v.set_axis(gidx) for k, v in X.items()}
    for H in (5, 20):
        ileri_f = (Cd.shift(-H) / Cd - 1)                                 # fiyat getirisi (long yönünde)
        ileri_fon = Fz[::-1].rolling(H, min_periods=H).sum()[::-1].shift(-1)  # (t, t+H] funding (long öder)
        rows = []
        for (g, s), w in poz.items():
            if g not in ileri_f.index or s not in ileri_f.columns: continue
            yon = 1.0 if w > 0 else -1.0
            y = yon * (ileri_f.at[g, s] - ileri_fon.at[g, s])
            if not np.isfinite(y): continue
            rows.append((g, s, yon, abs(w), y, *[Xs[k].at[g, s] if s in Xs[k].columns else np.nan for k in kols]))
        T = pd.DataFrame(rows, columns=["gun", "sem", "yon", "agir", "y"] + kols)
        T["y"] = T.y.clip(-0.9, 2.0)
        T[kols] = T[kols].fillna(0.5) - 0.5
        oz = ["yon", "agir"] + kols
        tah = pd.Series(np.nan, index=T.index)
        for Y in range(2022, 2027):
            e = T.gun < pd.Timestamp(f"{Y}-01-01") - pd.Timedelta(days=H); s = T.gun.dt.year == Y
            m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=878)
            m.fit(T.loc[e, oz].values, T.loc[e, "y"].values); tah[s] = m.predict(T.loc[s, oz].values)
        T["p"] = tah
        for yon, ad in ((1.0, "LONG"), (-1.0, "SHORT")):
            S = T[(T.yon == yon) & T.p.notna()]
            gunler = sorted(S.gun.unique()); orn = set(gunler[::H])
            ic = []
            for g, x in S[S.gun.isin(orn)].groupby("gun"):
                if len(x) >= 5 and x.p.nunique() > 1: ic.append((g, spearmanr(x.p, x.y)[0]))
            I = pd.Series(dict(ic)); I.index = pd.to_datetime(I.index)
            on = I[:"2026-09-30"]; t = on.mean() / on.std() * np.sqrt(len(on)); yl = on.groupby(on.index.year).mean()
            poz_y = int((yl > 0).sum()); gec = on.mean() >= 0.05 and t > 3 and poz_y >= 4
            S2 = S[S.gun <= "2026-09-30"].copy(); S2["dil"] = S2.groupby("gun").p.rank(pct=True)
            alt, ust = S2[S2.dil <= 0.2].y.mean() * 100, S2[S2.dil > 0.8].y.mean() * 100
            print(f"H {H:2d} {ad:5s}: örnek gün {len(on)} · ort IC {on.mean():+.3f} · t {t:.2f} · yıllar " + " ".join(f"{y}:{v:+.3f}" for y, v in yl.items())
                  + f" · tahmin alt %20 gerçekleşen {alt:+.2f} % / üst %20 {ust:+.2f} % (H g) · Eki-Ara 2026 IC {I['2026-10':].mean():+.3f}"
                  + f"\n          → {'ÖĞRENİLEBİLİR' if gec else 'öğrenilemez'} (IC ≥ 0,05 {'✓' if on.mean() >= 0.05 else '✗'} · t > 3 {'✓' if t > 3 else '✗'} · yıl {poz_y}/5 {'✓' if poz_y >= 4 else '✗'})", flush=True)


if __name__ == "__main__":
    main()

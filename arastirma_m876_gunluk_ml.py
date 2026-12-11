#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 876 — 802 öğrenen ML vetosu, GÜNLÜK yeniden eğitim (ön kayıt KAR 876). KARAR VERMEZ.
  python3 arastirma_m876_gunluk_ml.py egit D1      # günlük eğitim → /tmp/m876/veto_D1.pkl
  python3 arastirma_m876_gunluk_ml.py egit D2      # günlük + yakın geçmiş ağırlığı (yarılanma 180 g)
  python3 arastirma_m876_gunluk_ml.py kos          # motor (MOM_Q 0,05), iki hiza
  M783_OUT=/tmp/m783s python3 arastirma_m876_gunluk_ml.py analiz"""
import os, pickle, subprocess, sys, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
import arastirma_m389_ml_tahmin as A
R = os.path.dirname(os.path.abspath(__file__)); OUT = os.environ.get("M876_OUT", "/tmp/m876")
KAS = os.environ.get("M783_OUT", "/tmp/m783s"); YIL = "/tmp/m860b"


def veri():
    """802.kapi ile birebir özellik / hedef."""
    C, Fd, uy, X = A.panel()
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); C4 = z["C"]; hlo = pickle.load(open("/tmp/hlo.pkl", "rb"))
    H4, L4, O4 = hlo["H"].reindex_like(C4), hlo["L"].reindex_like(C4), hlo["O"].reindex_like(C4)
    sec = C4.index.hour == 0; r4 = C4 / C4.shift(1) - 1
    ust = (H4 - np.maximum(O4, C4)) / (H4 - L4).replace(0, np.nan); alt = (np.minimum(O4, C4) - L4) / (H4 - L4).replace(0, np.nan)
    mum = {"carp7": r4.rolling(42, min_periods=30).skew(), "carp30": r4.rolling(180, min_periods=120).skew(),
           "bas30": r4.rolling(180, min_periods=120).kurt(), "ustf7": ust.rolling(42, min_periods=30).mean(),
           "altf7": alt.rolling(42, min_periods=30).mean(), "r3_4s": C4 / C4.shift(18) - 1}
    for k, v in mum.items(): X[k] = v[sec].reindex_like(C).where(uy).rank(axis=1, pct=True)
    fmax = H4[::-1].rolling(30, min_periods=24).max()[::-1].shift(-1)[sec]
    y = (fmax >= C * 1.45).astype(float).where(uy & fmax.notna())
    D = A.uzun(X, y); kols = list(X)
    D = D[D[kols].notna().sum(axis=1) >= len(kols) * 0.7]
    return C, C4, X, D, kols


def egit(kol):
    os.makedirs(OUT, exist_ok=True)
    C, C4, X, D, kols = veri()
    t = D.index.get_level_values(0); Xa = D[kols].fillna(0.5).values - 0.5; ya = D["y"].values; ok = ~np.isnan(ya)
    gunler = pd.DatetimeIndex(sorted(set(t[t >= "2022-01-01"])))
    haftalar = gunler[::7]                                         # 876 SAPMA: haftalık yeniden eğitim
    tah = np.full(len(D), np.nan); t0 = time.time(); bas = 0
    ara = f"{OUT}/ara_{kol}.pkl"                                   # yeniden başlamaya karşı ara kayıt
    if os.path.exists(ara): bas, tah = pickle.load(open(ara, "rb")); print(f"{kol} ara kayıttan devam: hafta {bas}", flush=True)
    for i, d in enumerate(haftalar):
        if i < bas: continue
        if i and i % 10 == 0: pickle.dump((i, tah), open(ara + ".tmp", "wb")); os.replace(ara + ".tmp", ara)
        e = (t < d - pd.Timedelta(days=6)) & ok; s = (t >= d) & (t < d + pd.Timedelta(days=7))
        w = None
        if kol == "D2": w = 0.5 ** (((d - t[e]).days.values) / 180.0)
        m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=802)
        m.fit(Xa[e], ya[e].astype(int), sample_weight=w)
        tah[s] = m.predict_proba(Xa[s])[:, 1]
        if i % 20 == 0: print(f"{kol} {d.date()} ({i}/{len(haftalar)}) {time.time() - t0:.0f} sn", flush=True)
    T = pd.Series(tah, index=D.index)
    pickle.dump(T, open(f"{OUT}/tah_{kol}.pkl", "wb"))
    P = T.unstack().reindex(index=C.index, columns=C.columns); V = 0.5 * P.rank(axis=1, pct=True)
    V4 = V.reindex(C4.index.floor("D")); V4.index = C4.index
    pickle.dump(V4, open(f"{OUT}/veto_{kol}.pkl", "wb")); print(kol, "TAMAM", flush=True)


def kos():
    from arastirma_m802_sicrama import ENV
    for kol in ("D1", "D2"):
        for h in (0, 1):
            e = f"{OUT}/M357_EK_{kol}_2000_{h}.pkl"
            if os.path.exists(e): print(kol, h, "var"); continue
            env = dict(os.environ, **ENV, MOM_Q="0.05", MOM_DOSYA=f"{OUT}/veto_{kol}.pkl", FAZ_KAY=str(h), E_CIKTI=e + ".tmp", PYTHONPATH=R)
            env.pop("GUNLUK_KATKI", None)
            with open(e.replace(".pkl", ".txt"), "w") as f:
                r = subprocess.run([sys.executable, os.path.join(R, "g33.py"), "ls", "4"], env=env, cwd=R, stdout=f, stderr=subprocess.STDOUT)
            ok = r.returncode == 0 and os.path.exists(e + ".tmp")
            if ok: os.replace(e + ".tmp", e)
            print(kol, h, "rc", r.returncode, "TAMAM" if ok else "EKSİK — SAYILMAZ", flush=True)


def analiz():
    import arastirma_m346_prim as M
    from arastirma_m859_iki_kol import olc, sh, esit_kur
    C, C4, X, D, kols = veri()
    F3 = X["fon3"].stack(future_stack=True)
    for kol in ("D1", "D2"):
        T = pickle.load(open(f"{OUT}/tah_{kol}.pkl", "rb")); d = D.assign(p=T).dropna(subset=["y", "p"])
        d = d[F3.reindex(d.index) <= 0.10]; yr = d.index.get_level_values(0).year
        print(f"{kol} long adayı AUC: " + " · ".join(f"{y} {roc_auc_score(g.y, g.p):.3f}" for y, g in d.groupby(yr) if g.y.nunique() > 1))
    def seri(dz, ad):
        M.CIKTI = dz; s = sum(M.gunluk(f"M357_EK_{ad}_2000_{h}") for h in (0, 1)) / 2; s.index = pd.to_datetime(s.index).floor("D"); return s
    P = seri(KAS, "KAS"); kollar = {"taban P3T2": P, "yıllık ML %10": seri(YIL, "S05").reindex(P.index), "D1 günlük": seri(OUT, "D1").reindex(P.index),
                                    "D2 günlük+ağırlık": seri(OUT, "D2").reindex(P.index)}
    W = slice("2022-01-01", "2026-09-30")
    M.CIKTI = "/tmp/m861"; T4 = sum(M.gunluk(f"M357_EK_T4_2000_{h}") for h in (0, 1)) / 2; T4.index = pd.to_datetime(T4.index).floor("D")
    ref, esit = esit_kur(T4.reindex(P[W].index).dropna())
    b = lambda x: ((1 + x * 1.15).prod() - 1) * 100; taban = None
    for ad, s in kollar.items():
        x = s[W]; kk, er = esit(x); e = (1 + x * 1.15).cumprod(); dd = (e / e.cummax() - 1).min() * 100
        r = dict(er=er, s1=sh(x[:"2024-12-31"]), s2=sh(x["2025-01-01":]), dd=dd)
        yl = s["2022":].groupby(s["2022":].index.year).apply(b)
        print(f"\n{ad}: 2022-01 → 2026-09 Sh {sh(x):.2f} (22-24 {r['s1']:.2f} / 25+ {r['s2']:.2f}) · dd {dd:.1f} · eşit risk {er:.1f} · yıllar "
              + " ".join(f"{y}:{v:.0f}" for y, v in yl.items()) + f" · Eki→9 Ara {b(s['2026-10-01':'2026-12-09']):+.1f} · ileri 16 Kas→9 Ara {b(s['2026-11-16':'2026-12-09']):+.2f}")
        if taban is None: taban = r; continue
        c = r["er"] >= taban["er"] + 8 and r["s1"] >= taban["s1"] and r["s2"] >= taban["s2"] and r["dd"] >= taban["dd"] - 1
        print(f"   ölçüt: eşit risk {r['er'] - taban['er']:+.1f} · Sh {r['s1'] - taban['s1']:+.2f} / {r['s2'] - taban['s2']:+.2f} · dd {r['dd'] - taban['dd']:+.1f} → "
              + ("İZLEME ADAYI" if c else "RED"))


if __name__ == "__main__":
    a = sys.argv[1]
    egit(sys.argv[2]) if a == "egit" else {"kos": kos, "analiz": analiz}[a]()

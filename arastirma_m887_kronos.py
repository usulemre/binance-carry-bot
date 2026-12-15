#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 887 — Kronos-small sıfır ayar, günlük 24 sa yön (ön kayıt KAR 887). KARAR VERMEZ.
  KRONOS_SRC=<shiyu-coder/Kronos klonu> python3 arastirma_m887_kronos.py tahmin <1 sa zip klasörü> [bas bit]
  python3 arastirma_m887_kronos.py analiz <1 sa zip klasörü>"""
import os, sys, glob, zipfile, pickle, time
import numpy as np, pandas as pd
OUT = "/tmp/m887"; SEM = ("BTCUSDT", "ETHUSDT"); GECMIS, ILERI, MAL = 400, 24, 0.001


def oku(d, s):
    p = []
    for f in sorted(glob.glob(os.path.join(d, f"{s}-1h-*.zip"))):
        z = zipfile.ZipFile(f); x = pd.read_csv(z.open(z.namelist()[0]), header=None)
        p.append(x[pd.to_numeric(x[0], errors="coerce").notna()].astype(float))
    x = pd.concat(p); t = x[0].where(x[0] < 1e14, x[0] // 1000)
    x.index = pd.to_datetime(t, unit="ms"); x = x[~x.index.duplicated()].sort_index()
    return pd.DataFrame({"open": x[1], "high": x[2], "low": x[3], "close": x[4], "volume": x[5], "amount": x[7]})


def tahmin(d, bas="2024-01-01", bit="2026-11-29"):
    sys.path.insert(0, os.environ["KRONOS_SRC"])
    import torch
    from model import Kronos, KronosTokenizer, KronosPredictor
    torch.set_num_threads(2); torch.manual_seed(887); np.random.seed(887)
    tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base"); mod = Kronos.from_pretrained("NeoQuasar/Kronos-small")
    P = KronosPredictor(mod, tok, device="cpu", max_context=512)
    os.makedirs(OUT, exist_ok=True); dosya = f"{OUT}/tah.pkl"
    sonuc = pickle.load(open(dosya, "rb")) if os.path.exists(dosya) else {}
    K = {s: oku(d, s) for s in SEM}; is_ = []
    for g in pd.date_range(bas, bit, freq="D"):
        for s in SEM:
            if (g, s) in sonuc: continue
            k = K[s]; i = k.index.searchsorted(g)
            if i < GECMIS or i >= len(k) or k.index[i] != g: continue
            is_.append((g, s, k.iloc[i - GECMIS:i]))
    print(f"yapılacak {len(is_)} tahmin, hazır {len(sonuc)}", flush=True); t0 = time.time()
    for b in range(0, len(is_), 16):
        parca = is_[b:b + 16]
        dfs = [x.reset_index(drop=True) for _, _, x in parca]
        xts = [pd.Series(x.index) for _, _, x in parca]
        yts = [pd.Series(pd.date_range(g, periods=ILERI, freq="h")) for g, _, _ in parca]
        pr = P.predict_batch(dfs, xts, yts, pred_len=ILERI, T=1.0, top_p=0.9, sample_count=5, verbose=False)
        for (g, s, x), p in zip(parca, pr):
            sonuc[(g, s)] = (float(x.close.iloc[-1]), float(p.close.iloc[-1]))
        pickle.dump(sonuc, open(dosya + ".tmp", "wb")); os.replace(dosya + ".tmp", dosya)
        print(f"  {b + len(parca)}/{len(is_)} · {time.time() - t0:.0f} s", flush=True)


def sh(x): return x.mean() / x.std() * np.sqrt(365.25) if x.std() > 0 else 0.0


def analiz(d):
    T = pickle.load(open(f"{OUT}/tah.pkl", "rb")); K = {s: oku(d, s) for s in SEM}
    R = []
    for (g, s), (c0, cp) in T.items():
        k = K[s]; j = g + pd.Timedelta(hours=ILERI)
        if j not in k.index: continue
        gercek = k.close.at[j] / c0 - 1; once = c0 / k.close.asof(g - pd.Timedelta(hours=ILERI)) - 1
        R.append((g, s, cp / c0 - 1, gercek, once))
    D = pd.DataFrame(R, columns=["g", "sem", "tah", "ger", "dun"]).sort_values("g")
    def getiri(yon_kol):
        parca = []
        for s, x in D.groupby("sem"):
            yon = np.sign(x[yon_kol]).replace(0, 1).values; deg = np.abs(np.diff(np.r_[0, yon])) / 2  # 0→±1: 0,5 → 1 taraf; dönüş: 1 → 2 taraf
            maliyet = np.where(np.r_[True, False][:1].repeat(len(yon)) & False, 0, deg * 2 * MAL); maliyet[0] = MAL
            parca.append(pd.Series(yon * x.ger.values - maliyet, index=x.g.values))
        return pd.concat(parca, axis=1).mean(axis=1)
    G = {"KRONOS": getiri("tah"), "dünkü yön": getiri("dun"),
         "al-tut": D.pivot(index="g", columns="sem", values="ger").mean(axis=1)}
    for ad, x in G.items():
        print(f"\n{ad}:")
        for per, a, b in (("2024 (bilgi, sızıntı olası)", "2024", "2024"), ("2025 (bilgi, sızıntı olası)", "2025", "2025"), ("2026 KARAR", "2026-01", "2026-11")):
            y = x[a:b]; print(f"  {per:28s} Sharpe {sh(y):+.2f} · toplam {((1 + y).prod() - 1) * 100:+.1f}%")
    for per, a, b in (("2024-25", "2024", "2025"), ("2026", "2026-01", "2026-11")):
        x = D.set_index("g")[a:b]
        if x.empty: continue
        ic = x.groupby("sem").apply(lambda v: v.tah.corr(v.ger, method="spearman")).astype(float)
        print(f"Kronos {per}: isabet %{(np.sign(x.tah) == np.sign(x.ger)).mean() * 100:.1f} · IC " + " ".join(f"{k[:3]} {v:+.3f}" for k, v in ic.items()))
    k26, m26 = G["KRONOS"]["2026-01":"2026-11"], G["dünkü yön"]["2026-01":"2026-11"]
    ok = sh(k26) > 1 and (1 + k26).prod() > 1 and sh(k26) > sh(m26)
    print(f"\nHÜKÜM 2026: Sharpe>1 {'✓' if sh(k26) > 1 else '✗'} · toplam>0 {'✓' if (1 + k26).prod() > 1 else '✗'} · naif momentumdan iyi {'✓' if sh(k26) > sh(m26) else '✗'} → " + ("İLERİ İZLEME" if ok else "RED"))


if __name__ == "__main__":
    {"tahmin": lambda: tahmin(*sys.argv[2:]), "analiz": lambda: analiz(sys.argv[2])}[sys.argv[1]]()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 889 — zararla kapanan pozisyon tutulsaydı? (ön kayıt KAR 889). KARAR VERMEZ. python3 arastirma_m889_tutsaydi.py"""
import pickle
import numpy as np, pandas as pd
G = pd.concat([pd.read_pickle(f"/tmp/m783s/gk_{h}.pkl") for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
P = G.groupby(["gun", "sembol"])[["fiyat", "ort_poz"]].sum() / 2
z = pickle.load(open("/tmp/zemin.pkl", "rb")); C = z["C"]; Cd = C[C.index.hour == 0].copy(); Cd.index = Cd.index.floor("D")
rows = []
for s, x in P.groupby(level="sembol"):
    x = x.droplevel("sembol").sort_index(); yon = np.sign(x.ort_poz.where(x.ort_poz.abs() > 1e-6, 0))
    gunler = x.index; i = 0
    while i < len(x):
        if yon.iloc[i] == 0: i += 1; continue
        j = i
        while j + 1 < len(x) and yon.iloc[j + 1] == yon.iloc[i] and (gunler[j + 1] - gunler[j]).days == 1: j += 1
        kz = x.fiyat.iloc[i:j + 1].sum(); cik = gunler[j] + pd.Timedelta(days=1)
        if s in Cd.columns and cik in Cd.index:
            p0 = Cd.at[cik, s]; r = {}
            for H in (7, 30):
                t = cik + pd.Timedelta(days=H)
                r[H] = yon.iloc[i] * (Cd.at[t, s] / p0 - 1) if t in Cd.index and np.isfinite(Cd.at[t, s]) and p0 > 0 else np.nan
            rows.append((cik, s, int(yon.iloc[i]), kz, r[7], r[30]))
        i = j + 1
D = pd.DataFrame(rows, columns=["cik", "sem", "yon", "kz", "i7", "i30"])
Z = D[D.kz < 0]
print(f"pozisyon dönemi {len(D)}, zararla kapanan {len(Z)}")
for ad, m in (("2022-01→2026-09", (Z.cik >= "2022-01-01") & (Z.cik <= "2026-09-30")), ("Eki-Ara 2026", Z.cik >= "2026-10-01")):
    for yn, yy in (("LONG", 1), ("SHORT", -1), ("HEPSİ", 0)):
        S = Z[m & ((Z.yon == yy) | (yy == 0))]
        out = []
        for H in ("i7", "i30"):
            v = S[H].dropna().clip(-1, 3); t = v.mean() / v.std() * np.sqrt(len(v)) if len(v) > 2 else np.nan
            out.append(f"{H[1:]:>2} g: n {len(v)} ort {v.mean()*100:+.1f}% medyan {v.median()*100:+.1f}% kazanan %{(v>0).mean()*100:.0f} t {t:+.1f}")
        print(f"{ad:16s} {yn:5s} | " + " | ".join(out))
v = Z[(Z.cik >= "2022-01-01") & (Z.cik <= "2026-09-30")].i30.dropna().clip(-1, 3); t = v.mean() / v.std() * np.sqrt(len(v))
print("HÜKÜM: " + ("TUTMAK KAZANDIRIRDI" if v.mean() > 0 and v.median() > 0 and t > 2 else "tutmak kazandırmazdı") + f" (30 g ort {v.mean()*100:+.1f}%, medyan {v.median()*100:+.1f}%, t {t:+.1f})")

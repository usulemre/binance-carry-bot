#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 873 — funding saati etkisi (ön kayıt KAR 873). Kapı ölçümü; KARAR VERMEZ.
  python3 arastirma_m873_funding_saati.py"""
import pickle
import numpy as np, pandas as pd


def main():
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); C, F, uy = z["C"], z["ODE"], z["uy"].fillna(False).astype(bool)
    idx = C.index; pos = {t: i for i, t in enumerate(idx)}
    satir = []
    for T in idx[(idx.hour % 8 == 0)]:
        i = pos[T]
        if i < 4: continue
        p8, p4, p0 = C.iloc[i - 2], C.iloc[i - 1], C.iloc[i]           # fiyat T−4 sa = C[T−8 etiket]... (C[t] = t+4 sa fiyatı)
        once = p4 / p8 - 1; sonra = p0 / p4 - 1                      # C[T−8]→C[T−4], C[T−4]→C[T]
        sig = F.iloc[i - 2]                                          # bir önceki ödeme (T−8 sa etiketli)
        u = uy.iloc[i - 1] & sig.notna() & (sig != 0) & once.notna() & sonra.notna()
        if u.sum() < 30: continue
        s = sig[u]; ust = s[s >= s.quantile(0.9)].index; alt = s[s <= s.quantile(0.1)].index
        satir.append((T, once[ust].mean() - once[alt].mean(), sonra[ust].mean() - sonra[alt].mean(), len(ust)))
    D = pd.DataFrame(satir, columns=["T", "once", "sonra", "n"]).set_index("T")
    on = D["2020-07":"2026-09-30"]
    for k, yon in (("once", -1), ("sonra", +1)):
        x = on[k]; t = x.mean() / x.std() * np.sqrt(len(x)); yl = x.groupby(x.index.year).mean() * 1e4
        ayni = int((np.sign(yl.loc[2021:2026]) == yon).sum())
        gec = abs(x.mean()) * 1e4 >= 30 and np.sign(x.mean()) == yon and abs(t) > 3 and ayni >= 5
        print(f"D_{k}: n {len(x)} · ort {x.mean() * 1e4:+.1f} bp · medyan {x.median() * 1e4:+.1f} bp · t {t:.2f} · yıllar(bp) "
              + " ".join(f"{y}:{v:+.1f}" for y, v in yl.items()) + f" · Eki-Ara 2026 {D[k]['2026-10':].mean() * 1e4:+.1f} bp"
              + f"\n   KAPI: |ort| ≥ 30 {'✓' if abs(x.mean()) * 1e4 >= 30 else '✗'} · yön {'✓' if np.sign(x.mean()) == yon else '✗'} · |t| > 3 {'✓' if abs(t) > 3 else '✗'} · "
              f"aynı işaret {ayni}/6 {'✓' if ayni >= 5 else '✗'} → " + ("GEÇTİ" if gec else "RED"))
    print(f"ödeme saatine göre (D_önce bp): " + " ".join(f"{h:02d}:{on.once[on.index.hour == h].mean() * 1e4:+.1f}" for h in (0, 8, 16)))


if __name__ == "__main__":
    main()

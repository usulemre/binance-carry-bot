#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 862 — 861 A1 (dondurulmuş) doğuran dönem hariç + T4 / T6KS kitaplarında tekrar. Ön kayıt KAR 862. KARAR VERMEZ.
  python3 arastirma_m862_a1_tekrar.py kos      # T4, T6KS GUNLUK_KATKI ile (iki hiza), /tmp/m862
  M783_OUT=/tmp/m783q python3 arastirma_m862_a1_tekrar.py analiz"""
import os, sys, subprocess
import numpy as np, pandas as pd
import arastirma_m346_prim as M
from arastirma_m859_iki_kol import sh, bilesik
R = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("M862_OUT", "/tmp/m862"); KAS = os.environ.get("M783_OUT", "/tmp/m783q")
DONEM = slice(None, "2026-09-30")


def kos():
    import izleme_ekim_oos as I
    os.makedirs(OUT, exist_ok=True)
    D8 = {"SEMBOL_HARIC": ",".join(M.D8)}
    for ad, env0 in (("T4", {**M.TABAN, **I._T4, **D8}), ("T6KS", {**M.TABAN, **I._T6, **I._KS, **D8})):
        for h in (0, 1):
            e = f"{OUT}/M357_EK_{ad}_2000_{h}.pkl"
            if os.path.exists(e): print(ad, h, "var"); continue
            env = dict(os.environ, **env0, FAZ_KAY=str(h), E_CIKTI=e + ".tmp", GUNLUK_KATKI=f"{OUT}/gk_{ad}_{h}.pkl", GK_BAS="2020-01-01", PYTHONPATH=R)
            with open(e.replace(".pkl", ".txt"), "w") as f:
                r = subprocess.run([sys.executable, os.path.join(R, "g33.py"), "ls", "4"], env=env, cwd=R, stdout=f, stderr=subprocess.STDOUT)
            ok = r.returncode == 0 and os.path.exists(e + ".tmp") and os.path.exists(f"{OUT}/gk_{ad}_{h}.pkl")
            if ok: os.replace(e + ".tmp", e)
            print(ad, h, "rc", r.returncode, "TAMAM" if ok else "EKSİK — SAYILMAZ", flush=True)


def kitap(dizin, ad, gk):
    M.CIKTI = dizin; P = sum(M.gunluk(f"M357_EK_{ad}_2000_{h}") for h in (0, 1)) / 2; P.index = pd.to_datetime(P.index).floor("D")
    G = pd.concat([pd.read_pickle(gk(h)) for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
    P = P[G.gun.min():"2026-11-30"]
    L = G[G.ort_poz > 0].groupby("gun").apply(lambda x: (x.fiyat + x.funding).sum() / 2).reindex(P.index).fillna(0.0)
    S = G[G.ort_poz < 0].groupby("gun").apply(lambda x: (x.fiyat + x.funding).sum() / 2).reindex(P.index).fillna(0.0)
    return P, L, S


def a1(P, L):
    s = (L.rolling(30).sum().shift(1) >= 0).astype(float); k = s + (1 - s) * 0.5
    return P - (1 - k) * L - k.diff().abs().fillna(0) * 0.0005, k


def dd(r): e = (1 + r * 1.15).cumprod(); return (e / e.cummax() - 1).min() * 100


def rastgele(P, L, oran):
    rng = np.random.default_rng(1); n = len(P); out = []
    for _ in range(200):
        m = np.repeat(rng.random(n // 30 + 1) < oran, 30)[:n]; k = pd.Series(np.where(m, 0.5, 1.0), P.index)
        r = P - (1 - k) * L - k.diff().abs().fillna(0) * 0.0005; out.append(dd(r))
    return np.array(out)


def analiz():
    kitaplar = {"P3T2": (KAS, "KAS", lambda h: f"{KAS}/gk_{h}.pkl")}
    for ad in ("T4", "T6KS"): kitaplar[ad] = (OUT, ad, lambda h, a=ad: f"{OUT}/gk_{a}_{h}.pkl")
    tekrar = 0
    for ad, (d, e, gk) in kitaplar.items():
        P, L, S = kitap(d, e, gk)
        hiz = P.corr(L + S); r, k = a1(P, L)
        Pd, rd, Ld, kd = P[DONEM], r[DONEM], L[DONEM], k[DONEM]
        rnd = rastgele(Pd, Ld, (kd < 1).mean())
        d0, d1 = dd(Pd), dd(rd); s0, s1 = sh(Pd), sh(rd)
        ok = d1 > d0 and s1 >= s0 - 0.1 and d1 > np.median(rnd)
        tekrar += ok
        print(f"\n{ad}: {P.index.min().date()} → {P.index.max().date()} · hiza corr(P, L+S) {hiz:.3f} · long NET tüm {L.sum() * 115:+.0f} / short {S.sum() * 115:+.0f} puan")
        print(f"  DÖNEM 2020-07 → 2026-09: taban Sh {s0:.2f} dd {d0:.1f} · A1 Sh {s1:.2f} dd {d1:.1f} · düşük doz %{(kd < 1).mean() * 100:.0f} · "
              f"rastgele dd medyan {np.median(rnd):.1f} (en iyi %5 {np.percentile(rnd, 95):.1f}; A1 yüzdelik {(rnd < d1).mean() * 100:.0f}) → {'TEKRAR ✓' if ok else 'TEKRAR ✗'}")
        yl = lambda x: " ".join(f"{y}:{v:.0f}" for y, v in x.groupby(x.index.year).apply(bilesik).items())
        print(f"  yıllar taban: {yl(P)}\n  yıllar A1   : {yl(r)}")
        print(f"  TAM DÖNEM: taban Sh {sh(P):.2f} dd {dd(P):.1f} Eki-Kas {bilesik(P['2026-10':]):+.1f} · A1 Sh {sh(r):.2f} dd {dd(r):.1f} Eki-Kas {bilesik(r['2026-10':]):+.1f}")
    print(f"\nKARAR: {tekrar} / 3 kitapta TEKRAR → " + ("A1 zamanlama sinyali olarak ileri izlemede GÜÇLENİR" if tekrar >= 2 else "A1 'yalnız risk ayarı'; zamanlama iddiası DÜŞER"))


if __name__ == "__main__":
    {"kos": kos, "analiz": analiz}[sys.argv[1]]()

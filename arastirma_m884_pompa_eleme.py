#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 884 — aşırı pompada long eleme (ön kayıt KAR 884). KARAR VERMEZ.
  python3 arastirma_m884_pompa_eleme.py kos        # parite + P60 + P100, iki hiza, /tmp/m884
  M783_OUT=/tmp/m783s python3 arastirma_m884_pompa_eleme.py analiz"""
import os, subprocess, sys
import numpy as np, pandas as pd
import arastirma_m346_prim as M
R = os.path.dirname(os.path.abspath(__file__)); OUT = "/tmp/m884"; KAS = os.environ.get("M783_OUT", "/tmp/m783s")
KOLLAR = {"PARITE": {}, "P60": {"UCELE": "0.60", "UCGERI": "6", "UCELE_TARAF": "long"},
          "P100": {"UCELE": "1.00", "UCGERI": "42", "UCELE_TARAF": "long"}}


def kos():
    from arastirma_m783_kasim_hafta import ENV
    os.makedirs(OUT, exist_ok=True)
    for ad, ek in KOLLAR.items():
        for h in (0, 1):
            e = f"{OUT}/M357_EK_{ad}_2000_{h}.pkl"
            if os.path.exists(e): print(ad, h, "var"); continue
            env = dict(os.environ, **{**ENV, **ek}, FAZ_KAY=str(h), E_CIKTI=e + ".tmp", PYTHONPATH=R); env.pop("GUNLUK_KATKI", None)
            with open(e.replace(".pkl", ".txt"), "w") as f:
                r = subprocess.run([sys.executable, os.path.join(R, "g33.py"), "ls", "4"], env=env, cwd=R, stdout=f, stderr=subprocess.STDOUT)
            ok = r.returncode == 0 and os.path.exists(e + ".tmp")
            if ok: os.replace(e + ".tmp", e)
            print(ad, h, "rc", r.returncode, "TAMAM" if ok else "EKSİK — SAYILMAZ", flush=True)


def analiz():
    from arastirma_m859_iki_kol import sh, esit_kur
    def seri(d, ad):
        M.CIKTI = d; s = sum(M.gunluk(f"M357_EK_{ad}_2000_{h}") for h in (0, 1)) / 2; s.index = pd.to_datetime(s.index).floor("D"); return s
    P = seri(KAS, "KAS"); Q = seri(OUT, "PARITE").reindex(P.index)
    fark = (P - Q).abs().max()
    print(f"PARİTE: ayarsız koşu − taban en büyük günlük fark {fark:.2e}" + ("  ✓" if fark < 1e-12 else "  ✗ — SONUÇ SAYILMAZ"))
    if fark >= 1e-12: return
    W = slice("2022-01-01", "2026-09-30")
    M.CIKTI = "/tmp/m861"; T4 = sum(M.gunluk(f"M357_EK_T4_2000_{h}") for h in (0, 1)) / 2; T4.index = pd.to_datetime(T4.index).floor("D")
    ref, esit = esit_kur(T4.reindex(P[W].index).dropna())
    b = lambda x: ((1 + x * 1.15).prod() - 1) * 100; taban = None
    for ad, s in {"taban P3T2": P, "P60 24sa≥%60 long yok": seri(OUT, "P60").reindex(P.index), "P100 7g≥%100 long yok": seri(OUT, "P100").reindex(P.index)}.items():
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
    {"kos": kos, "analiz": analiz}[sys.argv[1]]()

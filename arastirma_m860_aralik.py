#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 860 — Aralık başı değerlendirmesi (797 ön kaydı): demo Kasım vs backtest, üç ölçüt; izleme kolları T6KS ×1,15 ve 802 vetosu. KARAR VERMEZ.
Önce veri hattı + `M783_OUT=/tmp/m783q GK_BAS=2020-01-01 python3 arastirma_m783_kasim_hafta.py kos`.
  python3 arastirma_m860_aralik.py kos      # T6KS (iki hiza) + 802 kapı (yürüyen yeniden eğitim) + S10 / S20 (iki hiza), /tmp/m860
  DEMO_KASIM=-11.00 python3 arastirma_m860_aralik.py analiz"""
import os, sys, subprocess
import numpy as np, pandas as pd
import arastirma_m346_prim as M
R = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("M860_OUT", "/tmp/m860"); KAS = os.environ.get("M783_OUT", "/tmp/m783q")


def _motor(ad, env0, h):
    e = f"{OUT}/M357_EK_{ad}_2000_{h}.pkl"
    if os.path.exists(e): print(ad, h, "var"); return
    env = dict(os.environ, **env0, FAZ_KAY=str(h), E_CIKTI=e + ".tmp", PYTHONPATH=R); env.pop("GUNLUK_KATKI", None)
    with open(e.replace(".pkl", ".txt"), "w") as f:
        r = subprocess.run([sys.executable, os.path.join(R, "g33.py"), "ls", "4"], env=env, cwd=R, stdout=f, stderr=subprocess.STDOUT)
    ok = r.returncode == 0 and os.path.exists(e + ".tmp")
    if ok: os.replace(e + ".tmp", e)
    print(ad, h, "rc", r.returncode, "TAMAM" if ok else "EKSİK — SAYILMAZ", flush=True)


def kos():
    import izleme_ekim_oos as I
    os.makedirs(OUT, exist_ok=True)
    for h in (0, 1): _motor("T6KS", {**M.TABAN, **I._T6, **I._KS, "SEMBOL_HARIC": ",".join(M.D8)}, h)
    import arastirma_m802_sicrama as S
    S.OUT = OUT
    if not os.path.exists(f"{OUT}/veto.pkl"): S.kapi()
    if open(f"{OUT}/kapi.txt").read() != "GECTI": print("802 kapısı bu veriyle GEÇMEDİ — veto kolları koşulmaz"); return
    for ad, q in S.KOLLAR.items():
        for h in (0, 1): _motor(ad, {**S.ENV, "MOM_Q": q, "MOM_DOSYA": f"{OUT}/veto.pkl"}, h)


def b(x): return ((1 + x * 1.15).prod() - 1) * 100


def seri(dizin, ad):
    M.CIKTI = dizin; s = sum(M.gunluk(f"M357_EK_{ad}_2000_{h}") for h in (0, 1)) / 2; s.index = pd.to_datetime(s.index).floor("D"); return s


def analiz():
    P = seri(KAS, "KAS"); son = P.index.max()
    print(f"P3T2 backtest {P.index.min().date()} → {son.date()}")
    k = P["2026-11-07":"2026-11-30"]
    pay = np.array([min(1.0, (3 * g + 1.5) / 15) for g in range(len(k))])
    ramp = ((1 + k.values * 1.15 * pay).prod() - 1) * 100
    print(f"rampa payları 7-11 Kas: {[round(x, 2) for x in pay[:6]]}")
    print(f"Kasım 1-30 {b(P['2026-11']):+.2f} · 7-30 Kas tam kitap {b(k):+.2f} · RAMPA AYARLI {ramp:+.2f} · 16-30 Kas {b(P['2026-11-16':'2026-11-30']):+.2f} · Ekim {b(P['2026-10']):+.2f}")
    demo = float(os.environ.get("DEMO_KASIM", "nan"))
    fark = demo - ramp
    print(f"\n(1) demo Kasım (panel, 7-30 Kas UTC) {demo:+.2f} − backtest rampa ayarlı {ramp:+.2f} = {fark:+.2f} puan → "
          + ("TUTARLI (≤ 2)" if abs(fark) <= 2 else ("> 2 puan demo ALEYHİNE → coin coin otopsi" if fark < 0 else "> 2 puan demo LEHİNE")))
    s16 = b(P["2026-11-16":"2026-11-30"])
    print(f"(2) backtest 16-30 Kas {s16:+.2f} → " + ("olağan toparlanma (≥ 0)" if s16 >= 0 else ("KÖTÜ KUYRUK (< −2,4; %10'luk altı)" if s16 < -2.4 else "arada (−2,4 … 0)")))
    e = (1 + P * 1.15).cumprod(); zirve = e.idxmax(); dd = (e.iloc[-1] / e.max() - 1) * 100; dip = e[zirve:].idxmin()
    ay = P["2026-01":"2026-11"].groupby(P["2026-01":"2026-11"].index.to_period("M")).apply(b)
    arti_ay = bool((ay[ay.index >= pd.Period(zirve, "M")] > 0).any())
    print(f"   aylar 2026 ×1,15: " + " ".join(f"{p.strftime('%b')} {v:+.1f}" for p, v in ay.items()))
    print(f"(3) zirve {zirve.date()} · dip {dip.date()} ({(e[dip] / e.max() - 1) * 100:.2f}) · şimdi zirveden {dd:.2f} · zirveden sonra artı ay: {'var' if arti_ay else 'YOK'} → "
          + ("gerçek para önerisi koşulu SAĞLANIYOR" if (abs(fark) <= 2 and (arti_ay or dd > -10)) else "gerçek para ERTELENİR, demo Aralık boyunca sürer"))
    G = pd.concat([pd.read_pickle(f"{KAS}/gk_{h}.pkl") for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
    x = G[(G.gun >= "2025-11-01") & (G.gun <= "2026-11-30")].copy(); x["k"] = (x.fiyat + x.funding) / 2 * 115; x["ay"] = x.gun.dt.to_period("M")
    L = x[x.ort_poz > 0].groupby("ay").k.sum(); S_ = x[x.ort_poz < 0].groupby("ay").k.sum()
    print("   long NET / short NET aylık (819 izlemesi): " + " ".join(f"{p.strftime('%y-%m')} {L.get(p, 0):+.1f}/{S_.get(p, 0):+.1f}" for p in L.index))
    print("\nİZLEME KOLLARI (×1,15; Ekim · Kasım · 16-30 Kas · Eki-Kas)")
    kol = {"taban P3T2": P}
    if all(os.path.exists(f"{OUT}/M357_EK_T6KS_2000_{h}.pkl") for h in (0, 1)): kol["T6KS ×1,15"] = seri(OUT, "T6KS")
    for ad, q in (("S05", "%10"), ("S10", "%20")):
        if all(os.path.exists(f"{OUT}/M357_EK_{ad}_2000_{h}.pkl") for h in (0, 1)): kol[f"802 vetosu {q}"] = seri(OUT, ad)
    for ad, s in kol.items():
        print(f"  {ad:20s} Eki {b(s['2026-10']):+6.2f} · Kas {b(s['2026-11']):+6.2f} · 16-30 Kas {b(s['2026-11-16':'2026-11-30']):+6.2f} · Eki-Kas {b(s['2026-10':'2026-11']):+6.2f}"
              + (f" · korelasyon (2026) {s['2026'].corr(P['2026']):.3f}" if ad != "taban P3T2" else ""))


if __name__ == "__main__":
    {"kos": kos, "analiz": analiz}[sys.argv[1]]()

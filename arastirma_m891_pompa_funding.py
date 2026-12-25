#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 891 — pompa short + funding filtresi (ön kayıt KAR 891; 872 tabanı). KARAR VERMEZ.
  python3 arastirma_m891_pompa_funding.py"""
import pickle
import numpy as np, pandas as pd

ESIK, MALIYET = 0.30, 0.0020
KOLLAR = {"A+ (F+)": (0.10, 0.25, 18, 1), "A− (F−, karşılaştırma)": (0.10, 0.25, 18, -1),
          "B+ (F+)": (0.20, 0.40, 42, 1), "B− (F−, karşılaştırma)": (0.20, 0.40, 42, -1)}


def islemler(C, H, L, F, uy, tp, st, tut, fz):
    idx = C.index; n, m = C.shape
    c, h, l, f, u = C.values, H.values, L.values, np.nan_to_num(F.values), uy.values
    g6 = c / np.roll(c, 6, axis=0) - 1; g6[:6] = np.nan
    acik_bitis = np.full(m, -1); out = []
    for t in range(6, n - 2):
        sig = np.where(u[t] & (g6[t] >= ESIK) & np.isfinite(c[t + 1]))[0]
        for j in sig[np.argsort(-g6[t, sig])]:
            if acik_bitis[j] >= t: continue
            f24 = f[t - 5:t + 1, j].sum()
            if (fz > 0 and not f24 > 0) or (fz < 0 and f24 > 0): continue
            e = t + 1; giris = c[e, j]
            if not np.isfinite(giris) or giris <= 0: continue
            son = min(e + tut, n - 1); cikis, sebep, k = None, "süre", son
            for k in range(e + 1, son + 1):
                if not np.isfinite(c[k, j]): cikis, sebep = c[k - 1, j], "veri"; k -= 1; break
                if st is not None and h[k, j] >= giris * (1 + st): cikis, sebep = giris * (1 + st), "stop"; break
                if tp is not None and l[k, j] <= giris * (1 - tp): cikis, sebep = giris * (1 - tp), "tp"; break
            if cikis is None: cikis = c[k, j]
            fund = f[e + 1:k + 1, j].sum()                       # short, pozitif funding'i ALIR
            r = (giris - cikis) / giris + fund - MALIYET
            out.append((idx[t], idx[k], C.columns[j], g6[t, j], r, sebep))
            acik_bitis[j] = k
    return pd.DataFrame(out, columns=["sinyal", "cikis", "sem", "pompa", "r", "sebep"])


def portfoy(T):
    """işlem başı %5, aynı anda en çok 10 (en büyük pompa önce); K/Z çıkış gününe."""
    T = T.sort_values(["sinyal", "pompa"], ascending=[True, False]); acik, secili = [], []
    for _, x in T.iterrows():
        acik = [b for b in acik if b > x.sinyal]
        if len(acik) >= 10: continue
        acik.append(x.cikis); secili.append(x)
    S = pd.DataFrame(secili); g = (S.r * 0.05).groupby(S.cikis.dt.floor("D")).sum()
    g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="D")).fillna(0.0)
    e = (1 + g).cumprod(); return S, g, (e / e.cummax() - 1).min() * 100


def main():
    z = pickle.load(open("/tmp/zemin.pkl", "rb"))
    C, H, L, F, uy = z["C"], z["H"], z["L"], z["ODE"], z["uy"].fillna(False).astype(bool)
    print(f"veri {C.index.min()} → {C.index.max()} · ODE işareti: BTC ort {F['BTCUSDT'].mean() * 1e4:+.2f} bp/bar (pozitif = long öder, short alır)")
    for ad, (tp, st, tut, fz) in KOLLAR.items():
        T = islemler(C, H, L, F, uy, tp, st, tut, fz)
        on = T[(T.sinyal >= "2020-07-01") & (T.sinyal <= "2026-09-30")]; son = T[T.sinyal >= "2026-10-01"]
        gun = on.groupby(on.sinyal.dt.floor("D")).r.mean(); tg = gun.mean() / gun.std() * np.sqrt(len(gun))
        yil = on.groupby(on.sinyal.dt.year).r.agg(["mean", "count"])
        poz = int((yil.loc[2021:2026, "mean"] > 0).sum()); p1 = on.r.quantile(0.01) * 100
        S, g, dd = portfoy(on); sh = g.mean() / g.std() * np.sqrt(365.25); yl = g.groupby(g.index.year).apply(lambda v: ((1 + v).prod() - 1) * 100)
        print(f"\n{ad}\n  2020-07 → 2026-09: n {len(on)} · kazanma %{(on.r > 0).mean() * 100:.0f} · ort {on.r.mean() * 100:+.2f} % · medyan {on.r.median() * 100:+.2f} % · "
              f"t(gün) {tg:.2f} · en kötü %1 {p1:.1f} % · en kötü {on.r.min() * 100:.1f} % · çıkış {on.sebep.value_counts().to_dict()}")
        print("  yıllık ort: " + " · ".join(f"{y} {r['mean'] * 100:+.2f} (n {int(r['count'])})" for y, r in yil.iterrows()))
        print(f"  portföy (%5 / en çok 10): n {len(S)} · Sh {sh:.2f} · maks düşüş {dd:.1f} % · yıllar " + " ".join(f"{y}:{v:+.0f}" for y, v in yl.items()))
        if len(son): print(f"  Eki-Ara 2026 (ayrı): n {len(son)} · kazanma %{(son.r > 0).mean() * 100:.0f} · ort {son.r.mean() * 100:+.2f} % · medyan {son.r.median() * 100:+.2f} % · en kötü {son.r.min() * 100:.1f} %")
        if "−" in ad.split()[0]: continue
        c = on.r.mean() > 0 and tg > 2 and poz >= 4 and p1 >= -40 and dd > -30
        print(f"  ÖLÇÜT: ort > 0 {'✓' if on.r.mean() > 0 else '✗'} · t > 2 {'✓' if tg > 2 else '✗'} · yıllar {poz}/6 {'✓' if poz >= 4 else '✗'} · "
              f"%1 ≥ −40 {'✓' if p1 >= -40 else '✗'} · dd > −30 {'✓' if dd > -30 else '✗'} → " + ("GEÇTİ (ileri izleme)" if c else "RED"))


if __name__ == "__main__":
    main()

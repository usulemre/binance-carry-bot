#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 883 — teşhis: botun pompalanmış coinlerdeki LONG pozisyonları ileri H günde ne yaptı? (ön kayıt KAR 883). KARAR VERMEZ.
  M783_OUT=/tmp/m783s python3 arastirma_m883_pompa_long.py"""
import os
import numpy as np, pandas as pd
import arastirma_m389_ml_tahmin as A
KAS = os.environ.get("M783_OUT", "/tmp/m783s")
MAL = 0.002
GRUP = {"1g≥%15": (1, 0.15), "3g≥%25": (3, 0.25), "7g≥%40": (7, 0.40)}


def main():
    C, Fd, uy, X = A.panel()
    G = pd.concat([pd.read_pickle(f"{KAS}/gk_{h}.pkl") for h in (0, 1)]); G["gun"] = pd.to_datetime(G.gun).dt.floor("D")
    poz = G.groupby(["gun", "sembol"]).ort_poz.sum() / 2
    poz = poz[poz > 1e-6]                                                    # yalnız LONG
    gidx = C.index.floor("D"); Cd = C.copy(); Cd.index = gidx
    Fz = Fd.reindex_like(C).fillna(0); Fz.index = gidx
    print(f"veri {Cd.index.min().date()} → {Cd.index.max().date()} · long gün-coin {len(poz)}")
    gecmis = {k: Cd / Cd.shift(n) - 1 for k, (n, _) in GRUP.items()}
    for H in (1, 3, 7):
        ileri = (Cd.shift(-H) / Cd - 1) - Fz[::-1].rolling(H, min_periods=H).sum()[::-1].shift(-1)
        rows = []
        for (g, s), w in poz.items():
            if g not in ileri.index or s not in ileri.columns: continue
            y = ileri.at[g, s]
            if not np.isfinite(y): continue
            rows.append((g, s, y, *[gecmis[k].at[g, s] for k in GRUP]))
        T = pd.DataFrame(rows, columns=["gun", "sem", "y"] + list(GRUP)); T["y"] = T.y.clip(-0.9, 3.0)
        print(f"\n— ileri {H} gün (net long getirisi, fiyat − funding) —")
        for ad, maske in [("TÜM long", pd.Series(True, index=T.index))] + [(k, T[k] >= e) for k, (_, e) in GRUP.items()]:
            S = T[maske]; on = S[S.gun <= "2026-09-30"]; son = S[S.gun >= "2026-10-01"]
            if len(on) < 10: print(f"  {ad:9s}: örnek az ({len(on)})"); continue
            # bağımsızlık için H günde bir örnek gün
            gunler = sorted(on.gun.unique())[::H]; o2 = on[on.gun.isin(gunler)].groupby("gun").y.mean()
            t = o2.mean() / o2.std() * np.sqrt(len(o2)) if len(o2) > 2 else np.nan
            yl = on.groupby(on.gun.dt.year).y.mean() * 100; neg = int((yl < 0).sum())
            hk = ""
            if ad != "TÜM long":
                ok = on.y.mean() < -MAL and t < -2 and neg >= 4
                hk = f" → {'SHORT KAZANIRDI' if ok else 'short kazanmazdı'} (ort<−0,2 {'✓' if on.y.mean() < -MAL else '✗'} · t<−2 {'✓' if t < -2 else '✗'} · yıl {neg}/5 {'✓' if neg >= 4 else '✗'})"
            print(f"  {ad:9s}: n {len(on):6d} · ort {on.y.mean() * 100:+.2f}% · medyan {on.y.median() * 100:+.2f}% · kazanan %{(on.y > 0).mean() * 100:.0f} · t {t:+.2f}"
                  + " · yıllar " + " ".join(f"{y % 100:02d}:{v:+.1f}" for y, v in yl.items())
                  + f" | Eki-Ara 2026: n {len(son)} ort {son.y.mean() * 100:+.2f}%" + hk, flush=True)


if __name__ == "__main__":
    main()

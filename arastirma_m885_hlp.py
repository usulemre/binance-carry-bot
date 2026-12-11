#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 885 — Hyperliquid HLP kasası ikinci kitap olarak (ön kayıt KAR 885). KARAR VERMEZ.
  M783_OUT=/tmp/m783s python3 arastirma_m885_hlp.py <hlp vaultDetails json>"""
import os, sys, json
import numpy as np, pandas as pd
import arastirma_m346_prim as M
KAS = os.environ.get("M783_OUT", "/tmp/m783s")


def hlp(yol):
    p = dict(json.load(open(yol))["portfolio"])["allTime"]
    a = pd.Series({pd.Timestamp(t, unit="ms"): float(v) for t, v in p["accountValueHistory"]})
    q = pd.Series({pd.Timestamp(t, unit="ms"): float(v) for t, v in p["pnlHistory"]})
    d = pd.DataFrame({"av": a, "pnl": q}).sort_index()
    d["r"] = d.pnl.diff() / d.av.shift(1)
    return d[d.av.shift(1) > 1e6].dropna()


def main(yol):
    H = hlp(yol)
    M.CIKTI = KAS; c = sum(M.gunluk(f"M357_EK_KAS_2000_{h}") for h in (0, 1)) / 2 * 1.15; c.index = pd.to_datetime(c.index).floor("D")
    aral = H.index.to_series().diff().dt.total_seconds() / 86400
    print(f"HLP noktaları {len(H)} · {H.index[0].date()} → {H.index[-1].date()} · aralık medyan {aral.median():.1f} g, en büyük {aral.max():.1f} g")
    # carry'yi aynı aralıklara bileşik topla (gün kapanışı ≤ nokta zamanı)
    rows = []; ts = list(H.index)
    for t0, t1 in zip(ts[:-1], ts[1:]):
        x = c[(c.index > t0.floor("D")) & (c.index <= t1.floor("D"))]
        if len(x) == 0: continue
        rows.append((t1, H.r[t1], (1 + x).prod() - 1, len(x)))
    D = pd.DataFrame(rows, columns=["t", "hlp", "car", "gun"]).set_index("t")
    D["mix"] = 0.8 * D.car + 0.2 * D.hlp
    def ol(s, g):
        yil = g.sum() / 365.25; top = (1 + s).prod() - 1; e = (1 + s).cumprod(); dd = (e / e.cummax() - 1).min() * 100
        sh = s.mean() / s.std() * np.sqrt(len(s) / yil) if s.std() > 0 else np.nan
        return dict(yg=((1 + top) ** (1 / yil) - 1) * 100, sh=sh, dd=dd, top=top * 100)
    W = D["2023-06-01":"2026-09-30"]; S = D["2026-10-01":]
    print(f"Ölçüm penceresi 2023-06 → 2026-09: {len(W)} aralık, {W.gun.sum()} gün")
    for k, ad in (("car", "carry taban"), ("hlp", "HLP"), ("mix", "%80 carry + %20 HLP")):
        o = ol(W[k], W.gun)
        print(f"  {ad:20s}: yıllık {o['yg']:+.1f}% · Sharpe {o['sh']:.2f} · dd {o['dd']:.1f}% · toplam {o['top']:+.0f}% | Eki 2026 → bugün {((1 + S[k]).prod() - 1) * 100:+.1f}%")
    kor = W.car.corr(W.hlp)
    print(f"  korelasyon carry-HLP (aralık getirileri): {kor:+.2f} · yıllar HLP: " + " ".join(f"{y}:{((1 + v).prod() - 1) * 100:+.1f}" for y, v in D.hlp.groupby(D.index.year)))
    a, b, m = ol(W.car, W.gun), ol(W.hlp, W.gun), ol(W.mix, W.gun)
    ok = kor < 0.3 and m["sh"] >= a["sh"] and m["dd"] >= a["dd"]
    print(f"HÜKÜM: korelasyon<0,3 {'✓' if kor < 0.3 else '✗'} · karışım Sh ≥ carry {'✓' if m['sh'] >= a['sh'] else '✗'} ({m['sh']:.2f} vs {a['sh']:.2f}) · dd {'✓' if m['dd'] >= a['dd'] else '✗'} → " + ("ADAY" if ok else "RED"))
    print("Eki 2026 → bugün aralıklar: " + " | ".join(f"{t.date()} carry {r.car * 100:+.1f} HLP {r.hlp * 100:+.2f}" for t, r in S.iterrows()))


if __name__ == "__main__":
    main(sys.argv[1])

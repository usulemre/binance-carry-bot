#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 865 — Bu düşüş olağan mı? P3T2 (×1,15) Ekim 2026 ÖNCESİ getirileriyle: tarihsel sıklık + blok bootstrap + toparlanma süresi.
Strateji testi DEĞİL (kural yok); karar desteği. KARAR VERMEZ.
  M783_OUT=/tmp/m783q python3 arastirma_m865_olagan_mi.py"""
import os
import numpy as np, pandas as pd
import arastirma_m346_prim as M
KAS = os.environ.get("M783_OUT", "/tmp/m783q")
DD_SIMDI, IKI_AY = -20.84, -14.27          # 860: zirve 9 Eki → dip 26 Kas; Eki-Kas toplam


def main():
    M.CIKTI = KAS; P = sum(M.gunluk(f"M357_EK_KAS_2000_{h}") for h in (0, 1)) / 2; P.index = pd.to_datetime(P.index).floor("D")
    r = (P["2020-07-19":"2026-09-30"] * 1.15).values; tam = P["2020-07-19":"2026-11-30"] * 1.15
    n = len(r); print(f"örnek: {n} gün (2020-07-19 → 2026-09-30), günlük ort {r.mean() * 100:.3f} %, std {r.std() * 100:.2f} %")
    # (1) tarihsel
    e = np.cumprod(1 + r); dd = e / np.maximum.accumulate(e) - 1
    r61 = pd.Series(e).pct_change(61).dropna() * 100
    print(f"\n(1) TARİHSEL (Eki 2026 öncesi): en derin düşüş {dd.min() * 100:.1f} % · 61 g getiri ≤ {IKI_AY} olan gün oranı {(r61 <= IKI_AY).mean() * 100:.2f} % "
          f"(en kötü 61 g {r61.min():.1f} %) · 61 g getiri < 0 oranı {(r61 < 0).mean() * 100:.1f} %")
    # (2) blok bootstrap, 1 yıllık yollar
    rng = np.random.default_rng(865); B, Y, K = 20, 365, 10000
    def yol(uzun):
        bas = rng.integers(0, n - B, size=uzun // B + 1)
        return np.concatenate([r[b:b + B] for b in bas])[:uzun]
    mdd, iki = [], []
    for _ in range(K):
        x = yol(Y); ee = np.cumprod(1 + x); mdd.append((ee / np.maximum.accumulate(ee) - 1).min() * 100)
        iki.append(((pd.Series(ee).pct_change(61).dropna()) * 100).min())
    mdd, iki = np.array(mdd), np.array(iki)
    print(f"\n(2) BLOK BOOTSTRAP (20 g bloklar, {K:,} adet 1 yıllık yol):"
          f"\n   yılda en derin düşüş: medyan {np.median(mdd):.1f} · %10 kötü {np.percentile(mdd, 10):.1f} · %5 kötü {np.percentile(mdd, 5):.1f} · %1 kötü {np.percentile(mdd, 1):.1f}"
          f"\n   P(1 yıl içinde düşüş ≤ {DD_SIMDI}) = {(mdd <= DD_SIMDI).mean() * 100:.1f} % → yaklaşık her {1 / max((mdd <= DD_SIMDI).mean(), 1e-9):.0f} yılda bir"
          f"\n   P(1 yıl içinde bir 61 g dönem ≤ {IKI_AY}) = {(iki <= IKI_AY).mean() * 100:.1f} %")
    # (3) toparlanma: −20 %'ye değen yollarda, değdiği günden önceki zirveye dönüş süresi (ufuk 3 yıl)
    sure, hic = [], 0
    for _ in range(4000):
        x = yol(365 * 4); ee = np.cumprod(1 + x); zirve = np.maximum.accumulate(ee); d = ee / zirve - 1
        i = np.argmax(d <= -0.20)
        if d[i] > -0.20 or i > 365: continue
        j = np.argmax(ee[i:] >= zirve[i])
        if ee[i:][j] < zirve[i]: hic += 1; continue
        sure.append(j)
    sure = np.array(sure)
    print(f"\n(3) TOPARLANMA (bootstrap, ilk yılda −20 %'ye değen {len(sure) + hic} yol): eski zirveye dönüş medyan {np.median(sure):.0f} g · %75 {np.percentile(sure, 75):.0f} g · "
          f"%90 {np.percentile(sure, 90):.0f} g · 3 yılda dönmeyen {hic}")
    # (4) gerçek tarih: düşüş ≤ −12 % iken sonraki 30 / 60 / 90 g
    s = pd.Series(r, index=P["2020-07-19":"2026-09-30"].index); ee = (1 + s).cumprod(); d = ee / ee.cummax() - 1
    for h in (30, 60, 90):
        f = (ee.shift(-h) / ee - 1)[d <= -0.12].dropna() * 100
        print(f"(4) gerçek: düşüş ≤ −12 % olan {len(f)} günden sonra {h} g getiri: medyan {f.median():+.1f} % · eksi oranı {(f < 0).mean() * 100:.0f} %")
    # (5) şimdiki durum
    et = (1 + tam).cumprod(); dt = et / et.cummax() - 1
    print(f"\n(5) ŞİMDİ: zirve {et.idxmax().date()} · dip {et[et.idxmax():].idxmin().date()} ({dt.min() * 100:.1f}) · 30 Kas zirveden {dt.iloc[-1] * 100:.1f} % · "
          f"dipten +{(et.iloc[-1] / et[et.idxmax():].min() - 1) * 100:.1f} %")


if __name__ == "__main__":
    main()

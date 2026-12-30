#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 953 — üç yeni mimari, ayarsız (ön kayıt KAR_HARITASI 953). Motor değil, bağımsız günlük panel.
  python3 arastirma_m953_yeni_mimari.py panel   # data_genis_uzun + data_funding_uzun (+ prim) → /tmp/m953_panel.pkl
  python3 arastirma_m953_yeni_mimari.py kos     # K1 / K2 / K3 günlük getiri → /tmp/m953_seri.pkl + rapor
PRIM_DOSYA: premiumIndex 4 sa (sembol, bar, last); yoksa K3'te baz değişimi 0 sayılır (rapor eder)."""
import glob, json, os, re, sys
import numpy as np, pandas as pd

R = os.path.dirname(os.path.abspath(__file__))
PANEL = "/tmp/m953_panel.pkl"; SERI = "/tmp/m953_seri.pkl"
PRIM = os.environ.get("PRIM_DOSYA", "/home/claude/prim/premium/prim_4h.pkl")
PRIM_EK = os.environ.get("PRIM_EK", "/tmp/m953_prim_ek.pkl")
STABIL = {"USDCUSDT", "BUSDUSDT", "TUSDUSDT", "FDUSDUSDT", "USDPUSDT", "DAIUSDT", "USDEUSDT", "USD1USDT", "EURUSDT", "RLUSDUSDT"}
BAS = "2020-07-01"
DONEM = {"A 2020-07→2024-12": ("2020-07-01", "2024-12-31"), "B 2025-01→2026-09": ("2025-01-01", "2026-09-30"),
         "C 2026-10→12-29": ("2026-10-01", "2026-12-29")}
MAL = 0.0005


def tradfi():
    s = open(os.path.join(R, "carry_bot.py"), encoding="utf-8").read()
    m = re.search(r'_TRADFI_YEDEK = set\(s \+ "USDT" for s in """(.*?)"""', s, re.S)
    return {x + "USDT" for x in m.group(1).split()} if m else set()


def panel():
    dis = STABIL | tradfi(); C, V, F = {}, {}, {}
    for p in sorted(glob.glob(os.path.join(R, "data_genis_uzun", "*_4h.csv"))):
        s = os.path.basename(p)[:-7]
        if s in dis or not s.endswith("USDT"): continue
        k = pd.read_csv(p, usecols=["date", "close", "quote_volume"], parse_dates=["date"])
        g = k.set_index("date").resample("1D")
        C[s] = g.close.last(); V[s] = g.quote_volume.sum(min_count=1)
        pf = os.path.join(R, "data_funding_uzun", f"{s}.csv")
        if os.path.exists(pf):
            f = pd.read_csv(pf, usecols=["date", "funding"]); f["date"] = pd.to_datetime(f.date, format="mixed")
            # olay anı − 1 sn → o günün tutuşuna ait (00:00 ödemesi önceki güne)
            F[s] = f.groupby((f.date - pd.Timedelta(seconds=1)).dt.floor("D")).funding.sum()
    C = pd.DataFrame(C).sort_index(); V = pd.DataFrame(V).reindex(C.index); F = pd.DataFrame(F).reindex(index=C.index, columns=C.columns)
    P = None
    if os.path.exists(PRIM):
        p = pd.read_pickle(PRIM)[["sembol", "bar", "last"]]
        if os.path.exists(PRIM_EK): p = pd.concat([p, pd.read_pickle(PRIM_EK)[["sembol", "bar", "last"]]])
        p = p.drop_duplicates(["sembol", "bar"], keep="last")
        p["gun"] = p.bar.dt.floor("D")
        P = p.sort_values("bar").groupby(["gun", "sembol"])["last"].last().unstack().reindex(index=C.index, columns=C.columns)
    spot = json.load(open(os.path.join(R, "data_spot_ilk_gun.json")))
    pd.to_pickle({"C": C, "V": V, "F": F, "P": P, "spot": spot}, PANEL)
    print("panel", C.shape, C.index.min().date(), "→", C.index.max().date(), "· funding son", F.dropna(how="all").index.max().date(),
          "· prim", None if P is None else P.dropna(how="all").index.max().date())


def evren(C, V):
    r = C.pct_change(fill_method=None)
    v30 = V.rolling(30, min_periods=20).mean().shift(1)
    yas = C.notna().cumsum().shift(1)
    U = (v30 >= 20e6) & (yas >= 60) & C.shift(1).notna()
    return r, v30, U


def maliyet(W):
    return MAL * W.diff().abs().sum(axis=1).fillna(W.abs().sum(axis=1))


def k1(C, r, v30, U, F):
    W = pd.DataFrame(0.0, index=C.index, columns=C.columns)
    l = np.log(C)
    sig = sum(np.sign(l.shift(1) - l.shift(1 + n)) for n in (20, 60, 120)) / 3
    vol = r.rolling(60, min_periods=50).std().shift(1) * np.sqrt(365)
    for t in C.index[C.index >= BAS]:
        u = U.loc[t]; top = v30.loc[t][u].nlargest(20).index
        w = (sig.loc[t, top] * (0.20 / vol.loc[t, top]) / 20).fillna(0)
        g = w.abs().sum()
        if g > 2: w *= 2 / g
        W.loc[t, top] = w
    return W, (W * r.fillna(0)).sum(axis=1) - (W * F.fillna(0)).sum(axis=1) - maliyet(W)


def k2(C, r, v30, U, F):
    f3 = F.rolling(3, min_periods=3).mean().shift(1)
    btc = r["BTCUSDT"]
    beta = r.rolling(60, min_periods=50).cov(btc).div(btc.rolling(60, min_periods=50).var(), axis=0).shift(1).clip(0, 2)
    D = pd.DataFrame(0.0, index=C.index, columns=C.columns)            # o gün açılan dilim
    for t in C.index[C.index >= BAS]:
        sc = f3.loc[t][U.loc[t]].drop("BTCUSDT", errors="ignore").dropna()
        sc = sc[sc > 0].nlargest(10)
        if len(sc): D.loc[t, sc.index] = -1 / 10 / 3
    W = D + D.shift(1).fillna(0) + D.shift(2).fillna(0)
    W["BTCUSDT"] = -(W.drop(columns="BTCUSDT") * beta.drop(columns="BTCUSDT").fillna(1)).sum(axis=1)
    return W, (W * r.fillna(0)).sum(axis=1) - (W * F.fillna(0)).sum(axis=1) - maliyet(W)


def k3(C, r, v30, U, F, P, spot):
    f3 = F.rolling(3, min_periods=3).mean().shift(1)
    ok_spot = pd.DataFrame(False, index=C.index, columns=C.columns)
    for s in C.columns:
        d = spot.get(s)
        if d and not s.startswith("1000"): ok_spot[s] = C.index >= pd.Timestamp(d) + pd.Timedelta(days=1)
    dprem = P.diff() if P is not None else pd.DataFrame(0.0, index=C.index, columns=C.columns)
    H = set(); W = pd.DataFrame(0.0, index=C.index, columns=C.columns)
    for t in C.index[C.index >= BAS]:
        el = U.loc[t] & ok_spot.loc[t]
        sc = f3.loc[t][el].dropna().sort_values(ascending=False)
        ilk20 = set(sc.index[:20])
        H = {s for s in H if s in ilk20 and sc.get(s, 0) > 0}
        for s in sc.index:
            if len(H) >= 10: break
            if sc[s] * 365 > 0.10: H.add(s)
        if H: W.loc[t, list(H)] = 0.1                                   # nosyonel (short perp + long spot)
    fon = (W * F.fillna(0)).sum(axis=1)
    baz = (W * dprem.fillna(0)).sum(axis=1)
    mal = 0.0015 * W.diff().abs().sum(axis=1).fillna(W.sum(axis=1))
    kaps = (dprem.notna() & (W > 0)).sum(axis=1) / (W > 0).sum(axis=1).replace(0, np.nan)
    return W, (fon - baz - mal) / 1.5, kaps


def olc(x):
    x = x.dropna()
    if len(x) < 5: return (np.nan,) * 4
    e = (1 + x).cumprod(); n = len(x) / 365
    return (e.iloc[-1] ** (1 / n) - 1) * 100 if n > 0.5 else (e.iloc[-1] - 1) * 100, x.mean() / x.std() * np.sqrt(365), (e / e.cummax() - 1).min() * 100, (e.iloc[-1] - 1) * 100


def kos():
    d = pd.read_pickle(PANEL); C, V, F, P = d["C"], d["V"], d["F"], d["P"]
    r, v30, U = evren(C, V)
    son = F.dropna(how="all").index.max()
    S, Wd = {}, {}
    Wd["K1"], S["K1 TREND20"] = k1(C, r, v30, U, F)
    Wd["K2"], S["K2 KISA+KORUMA"] = k2(C, r, v30, U, F)
    Wd["K3"], S["K3 ALT NAKİT-TAŞIMA"], kaps = k3(C, r, v30, U, F, P, d["spot"])
    S = pd.DataFrame(S)[BAS:son]
    pd.to_pickle({"S": S, "W": Wd, "kaps": kaps}, SERI)
    ref = pd.read_csv(os.path.join(R, "referans_getiri.csv"), index_col=0, parse_dates=True).getiri
    print(f"veri {S.index.min().date()} → {son.date()} · evren medyan {int(U[BAS:].sum(axis=1).median())} coin")
    print("K3 prim kapsaması (tutulan coinlerde, dönem ort.):", {k: round(kaps[a:b].mean(), 2) for k, (a, b) in DONEM.items()})
    for k in S:
        x = S[k]; t = olc(x)
        print(f"\n{k}: TÜM yıllık {t[0]:+.1f}% · Sh {t[1]:.2f} · dd {t[2]:.1f}% · carry (ref) korelasyonu {x.corr(ref):+.2f}")
        for a, (b, c) in DONEM.items():
            o = olc(x[b:c]); print(f"   {a}: {'yıllık' if a[0] != 'C' else 'toplam'} {o[0] if a[0] != 'C' else o[3]:+.1f}% · Sh {o[1]:.2f} · dd {o[2]:.1f}%")
        y = x.groupby(x.index.year).apply(lambda z: ((1 + z).prod() - 1) * 100)
        print("   yıllar:", " · ".join(f"{i} {v:+.0f}" for i, v in y.items()))
        m = x["2026-10-01":].groupby(x["2026-10-01":].index.month).apply(lambda z: ((1 + z).prod() - 1) * 100)
        print("   Eki / Kas / Ara 2026:", " / ".join(f"{v:+.1f}" for v in m))
        A, B = olc(x[DONEM["A 2020-07→2024-12"][0]:DONEM["A 2020-07→2024-12"][1]]), olc(x[DONEM["B 2025-01→2026-09"][0]:DONEM["B 2025-01→2026-09"][1]])
        Cc = olc(x["2026-10-01":"2026-12-29"]); AB = olc(x[:"2026-09-30"])
        h = A[1] >= 0.8 and B[1] >= 0.8 and Cc[3] >= 0 and t[2] >= -30 and AB[0] > 5
        print(f"   HÜKÜM: {'AYRI DEMO ADAYI' if h else 'RED'}  (ShA {A[1]:.2f}≥0,8 · ShB {B[1]:.2f}≥0,8 · C {Cc[3]:+.1f}≥0 · dd {t[2]:.1f}≥−30 · yıllık A+B {AB[0]:.1f}>5)")
    print("\nkitaplar arası korelasyon:\n", S.corr().round(2).to_string())


if __name__ == "__main__":
    {"panel": panel, "kos": kos}[sys.argv[1]]()

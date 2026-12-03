#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 866 — token kilit açılımı takvimi (DefiLlama emissions veri deposu). Ön kayıt KAR 866. KARAR VERMEZ.
  python3 arastirma_m866_kilit.py indir    # protokol listesi + emissions + CoinGecko listesi → KILIT_DIR (vars. /tmp/llama)
  python3 arastirma_m866_kilit.py kapi"""
import glob, json, os, pickle, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd
R = os.path.dirname(os.path.abspath(__file__)); D = os.environ.get("KILIT_DIR", "/tmp/llama")


def _al(url, yol):
    if not os.path.exists(yol): subprocess.run(["curl", "-s", "-f", "-m", "60", "-o", yol, url])


def indir():
    os.makedirs(f"{D}/em", exist_ok=True)
    _al("https://defillama-datasets.llama.fi/emissionsProtocolsList", f"{D}/list.json")
    _al("https://api.coingecko.com/api/v3/coins/list", f"{D}/cglist.json")
    lst = json.load(open(f"{D}/list.json"))
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(lambda p: _al(f"https://defillama-datasets.llama.fi/emissions/{p}", f"{D}/em/{p}.json"), lst))
    cg = {c["id"]: c["symbol"].upper() for c in json.load(open(f"{D}/cglist.json"))}
    perp = {os.path.basename(x)[:-4] for x in glob.glob(os.path.join(R, "data_taker_uzun", "*.csv"))}
    es = {}
    for p in lst:
        try: d = json.load(open(f"{D}/em/{p}.json"))
        except Exception: continue
        g = d.get("gecko_id")
        if not g or g not in cg: continue
        for c in (cg[g] + "USDT", "1000" + cg[g] + "USDT", "1000000" + cg[g] + "USDT"):
            if c in perp: es[c] = (p, g, len(d.get("metadata", {}).get("events", [])))
    json.dump(es, open(f"{D}/eslesme.json", "w")); print("eşleşen perp", len(es))


def baski_kur(C):
    es = json.load(open(f"{D}/eslesme.json")); gun = C.index.floor("D")
    ts = lambda v: pd.Timestamp(int(float(v)), unit="s").floor("D")
    bas, ac = {}, {}
    for s, (p, g, n) in es.items():
        if s not in C.columns: continue
        try: d = json.load(open(f"{D}/em/{p}.json"))
        except Exception: continue
        tot = None
        for cat in d.get("documentedData", {}).get("data", []):
            try: x = pd.Series({ts(r["timestamp"]): float(r.get("unlocked") or 0) for r in cat["data"]})
            except Exception: continue
            x = x.groupby(level=0).last(); tot = x if tot is None else tot.add(x, fill_value=0)
        if tot is None: continue
        ac[s] = tot.sort_index().reindex(gun, method="ffill")
        b = pd.Series(0.0, index=gun)
        for e in d["metadata"].get("events", []):
            if e.get("unlockType") != "cliff": continue
            try: t = ts(e["timestamp"]); q = float((e.get("noOfTokens") or [0])[0] or 0)
            except Exception: continue
            if t in b.index: b[t] += q
        bas[s] = b
    bas = pd.DataFrame(bas).reindex(columns=C.columns).fillna(0.0); ac = pd.DataFrame(ac).reindex(columns=C.columns)
    ileri = bas[::-1].rolling(7, min_periods=1).sum()[::-1].shift(-1)        # (t, t+7]
    B = (ileri / ac).replace([np.inf, -np.inf], np.nan); B.index = C.index
    return B


def kapi():
    import arastirma_m389_ml_tahmin as A
    C, Fd, uy, X = A.panel()
    z = pickle.load(open("/tmp/zemin.pkl", "rb")); sk = z["sk"][z["C"].index.hour == 0].reindex_like(C)
    B = baski_kur(C)
    fwd = (C.shift(-7) / C - 1 - Fd.rolling(7).sum().shift(-7)).clip(-0.9, 3)
    ev, ad = [], []
    for t in C.index[::7]:
        if t < pd.Timestamp("2020-07-01"): continue
        u = uy.loc[t] & B.loc[t].notna() & fwd.loc[t].notna()
        h = u & (B.loc[t] >= 0.01); n = u & (B.loc[t] < 0.01)
        if h.sum() and n.sum() >= 5:
            for s in h[h].index: ev.append((t, s, fwd.loc[t, s] - fwd.loc[t, n].mean(), B.loc[t, s]))
        a = uy.loc[t] & sk.loc[t].notna() & fwd.loc[t].notna()
        if a.sum() >= 20:
            s_ = sk.loc[t][a]; k = s_[s_ <= s_.quantile(0.10)].index
            bk = [x for x in k if pd.notna(B.loc[t, x]) and B.loc[t, x] >= 0.01]; dk = [x for x in k if x not in bk]
            if bk and dk:
                for x in bk: ad.append((t, x, fwd.loc[t, x] - fwd.loc[t, dk].mean(), B.loc[t, x]))
    E = pd.DataFrame(ev, columns=["t", "s", "fazla", "baski"]).set_index("t"); AD = pd.DataFrame(ad, columns=["t", "s", "fazla", "baski"]).set_index("t")
    def oz(x, ad_):
        t = x.fazla.mean() / x.fazla.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan
        print(f"{ad_}: n {len(x)} · fazla getiri ort {x.fazla.mean() * 100:+.2f} % · medyan {x.fazla.median() * 100:+.2f} % (7 g) · t {t:.2f} · baskı medyanı {x.baski.median() * 100:.1f} %")
        return t
    on = E[:"2026-09-30"]
    tA = oz(on, "(A) EVREN 2020-07 → 2026-09")
    yil = on.groupby(on.index.year).fazla.agg(["mean", "count"])
    print("   yıllık: " + " · ".join(f"{y} {r['mean'] * 100:+.2f} (n {int(r['count'])})" for y, r in yil.iterrows()))
    neg = int((yil.loc[2022:2026, "mean"] < 0).sum())
    for esik in (0.02, 0.05):
        oz(on[on.baski >= esik], f"   (yalnız rapor) baskı ≥ %{esik * 100:.0f}")
    oz(E["2026-10":], "(A) Eki-Kas 2026 (ayrı)") if len(E["2026-10":]) else None
    tB = oz(AD[:"2026-09-30"], "(B) LONG ADAYLARI 2020-07 → 2026-09")
    if len(AD["2026-10":]): oz(AD["2026-10":], "(B) Eki-Kas 2026 (ayrı)")
    print("   en çok etkilenen adaylar:", AD[:"2026-09-30"].s.value_counts().head(8).to_dict())
    gA = on.fazla.mean() < 0 and tA < -2 and neg >= 4; gB = AD[:"2026-09-30"].fazla.mean() < 0
    print(f"KAPI: (A) ort < 0 {'✓' if on.fazla.mean() < 0 else '✗'} · t < −2 {'✓' if tA < -2 else '✗'} · yıllar {neg} / 5 < 0 {'✓' if neg >= 4 else '✗'} · "
          f"(B) ort < 0 {'✓' if gB else '✗'} → " + ("GEÇTİ (ayrı ön kayıtla motor kolu)" if gA and gB else "GEÇMEDİ → RED"))


if __name__ == "__main__":
    {"indir": indir, "kapi": kapi}[sys.argv[1]]()

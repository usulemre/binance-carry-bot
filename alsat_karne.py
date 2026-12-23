# -*- coding: utf-8 -*-
"""MADDE 938 — GİRİŞ KARNESİ: her al-sat girişini o andaki sinyalle eşler, kapanınca hangi girişlerin kazandırdığını söyler.

Kaynak borsanın kendi işlem listesi (futures_account_trades), yani hesap döneminin başından beri bütün girişler geriye dönük sayılır.
  - giriş = pozisyonu büyüten emir (parça dolumları tek giriş); `sira` = o pozisyonun kaçıncı alımı
  - kapanış girişlere açık adetleri oranında dağıtılır (borsanın ortalama giriş hesabıyla aynı toplam); komisyon kendi girişine,
    kapanış komisyonu ve funding de o an açık adetle orantılı yazılır. Açık girişler borsanın şimdiki işaret fiyatıyla
    katılır: yalnız kapananlar sayılsa bekletilen zararlar görünmez, karne olduğundan iyi çıkardı.
  - sinyal: panelin madde 936 kuralıyla aynı, girişten önce KAPANMIŞ gerçek piyasa mumlarıyla (yalnız short; 24 saatte %20+ yükselen)
Yalnız okur, emir göndermez. carry-islem içinde 10 dk'da bir; piyasa istekleri seyrek (bot aynı IP'yi kullanıyor).
"""
from __future__ import annotations

import json
import logging
import os
import time

logger = logging.getLogger("alsat_karne")
TUR_SN = 600
ISTEK_ARA_SN = 1.0        # fundingRate sınırı 500 istek / 5 dk / IP
SAAT_MS = 3_600_000
SINYAL = ("satici", "alici", "fon", "yeni", "az")


def _oku(yol: str) -> dict:
    try:
        with open(yol, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and d.get("v") == 1:
            return d
    except (OSError, ValueError):
        pass
    return {"v": 1, "donem": 0, "islem": {}, "son": {}, "sinyal": {}, "ozet": None}


def _yaz(yol: str, d: dict) -> None:
    os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
    tmp = yol + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, yol)


def girisler(T: list, F: list = ()) -> list:
    """T: [[id, t, orderId, 'B'|'S', adet, fiyat, gerçekleşen, komisyon]], F: [[t, funding]] — tek coin.
    Döner: [{t, o, yon, sira, usd, fiyat, net, acik}] ; acik = kapanmamış adet oranı."""
    olay = sorted([(int(x[1]), 1, int(x[0]), x) for x in T] + [(int(f[0]), 0, 0, f) for f in F], key=lambda z: z[:3])
    acik: list = []; out: list = []; yon = 0; sira = 0
    for t, tur, _, x in olay:
        top = sum(g["a"] for g in acik)
        if tur == 0:
            for g in acik:
                g["net"] += float(x[1]) * g["a"] / top
            continue
        sg = 1 if x[3] == "B" else -1; q, p, gk, kom = (float(v) for v in x[4:8]); tq = q; kapatti = False
        if not q > 0:
            continue
        if acik and sg != yon:                      # kapanış
            c = min(q, top)
            for g in acik:
                d = c * g["a"] / top
                g["net"] += (p - g["p"]) * d * yon - abs(kom) * d / tq
                g["a"] -= d
            q -= c; kapatti = True
            acik = [g for g in acik if g["a"] > g["q"] * 1e-6]
            if not acik:
                yon = 0; sira = 0
            if q <= tq * 1e-6:
                continue
        if abs(gk) > 1e-9 and not acik and not kapatti:   # bu dönemden önce açılmış, girişini bilmediğimiz pozisyonun kapanışı
            continue
        g = acik[-1] if acik and acik[-1]["o"] == x[2] else None
        if g is None:
            sira += 1; yon = sg
            g = {"t": t, "o": x[2], "yon": "L" if sg > 0 else "S", "sira": sira, "q": 0.0, "a": 0.0, "p": 0.0, "net": 0.0}
            acik.append(g); out.append(g)
        g["p"] = (g["p"] * g["q"] + p * q) / (g["q"] + q) if g["a"] >= g["q"] else g["p"]
        g["q"] += q; g["a"] += q; g["net"] -= abs(kom) * q / tq
    return [{"t": g["t"], "o": g["o"], "yon": g["yon"], "sira": g["sira"], "usd": round(g["q"] * g["p"], 2), "fiyat": g["p"],
             "net": round(g["net"], 4), "aq": g["a"], "acik": 0 if g["a"] <= g["q"] * 1e-6 else round(g["a"] / g["q"], 4)} for g in out]


def sinyal(t: int, K: list, F: list, liste_t: float | None) -> str | None:
    """Panelle aynı sınıflar + 'az' (24 saatte %20'den az yükselmiş). K: 1 sa mumlar, F: fundingRate kayıtları. None = veri yetersiz."""
    K = [k for k in K if int(k[6]) < t]
    if len(K) < 25:
        return None
    if float(K[-1][4]) / float(K[-25][4]) - 1 < 0.20:
        return "az"
    if liste_t and 0 <= t - liste_t <= 90 * 86400000:
        return "yeni"
    if sum(float(f["fundingRate"]) for f in F if t - 86400000 < int(f["fundingTime"]) <= t) <= -0.01:
        return "fon"
    h = sum(float(k[7]) for k in K[-3:])
    return None if h <= 0 else "alici" if sum(float(k[10]) for k in K[-3:]) / h >= 0.5 else "satici"


def ozetle(G: list) -> dict:
    """G: girisler() çıktıları + 'k' (sinyal) + açıklarda 'f' (işaret fiyatı). Fiyatı bilinmeyen açık giriş sayılmaz. Sinyal tablosu yalnız short."""
    def sat(L):
        n = len(L); kaz = sum(1 for g in L if g["net"] > 0); usd = sum(g["usd"] for g in L); net = sum(g["net"] for g in L)
        return {"n": n, "kaz": kaz, "net": round(net, 2), "yz": round(net / usd, 5) if usd > 0 else None,
                "acik": sum(1 for g in L if g["acik"])}
    B = [g if not g["acik"] else {**g, "net": g["net"] + (g["f"] - g["fiyat"]) * g["aq"] * (1 if g["yon"] == "L" else -1)}
         for g in G if not g["acik"] or g.get("f")]; S = [g for g in B if g["yon"] == "S"]
    return {"toplam": sat(B), "sinyal": {k: sat([g for g in S if g.get("k") == k]) for k in SINYAL},
            "sira": {"1": sat([g for g in B if g["sira"] == 1]), "2": sat([g for g in B if 2 <= g["sira"] <= 3]), "4": sat([g for g in B if g["sira"] >= 4])},
            "fiyatsiz": len(G) - len(B), "bekleyen": sum(1 for g in S if "k" not in g)}


class Karne:
    """tur(): yeni işlemleri al, eksik sinyalleri tamamla, özeti yaz. `piyasa(yol, params)` gerçek piyasa GET'i."""

    def __init__(self, yol: str, ic, donem_t, gelirler, piyasa, saat=time.time, uyku=time.sleep):
        self.yol, self.ic, self.donem_t, self.gelirler, self.piyasa, self.saat, self.uyku = yol, ic, donem_t, gelirler, piyasa, saat, uyku
        self.liste: dict = {}

    def _islemler(self, ic, sem: str, L: list) -> None:
        """Yalnız ekler; numara sırasıyla (fromId) sayfa sayfa."""
        for _ in range(50):
            r = ic.futures_account_trades(symbol=sem, fromId=(L[-1][0] + 1) if L else 0, limit=1000) or []
            r = sorted(r, key=lambda x: int(x["id"]))
            L += [[int(x["id"]), int(x["time"]), int(x["orderId"]), "B" if x["side"] == "BUY" else "S", float(x["qty"]), float(x["price"]),
                   float(x.get("realizedPnl") or 0), float(x.get("commission") or 0)] for x in r if not L or int(x["id"]) > L[-1][0]]
            if len(r) < 1000:
                return

    def _sinyal(self, sem: str, t: int) -> str | None:
        K = self.piyasa("klines", {"symbol": sem, "interval": "1h", "endTime": t, "limit": 27}); self.uyku(ISTEK_ARA_SN)
        F = self.piyasa("fundingRate", {"symbol": sem, "startTime": t - 86400000, "endTime": t, "limit": 100}); self.uyku(ISTEK_ARA_SN)
        if not isinstance(K, list) or not isinstance(F, list):
            raise ValueError(str(K if not isinstance(K, list) else F)[:120])
        return sinyal(t, K, F, self.liste.get(sem))

    def tur(self) -> dict:
        d = _oku(self.yol); ic = self.ic(); simdi = int(self.saat() * 1000); dt = int(self.donem_t() or 0)
        if d["donem"] != dt:                        # hesap sıfırlandı: yeni dönem
            d = {**_oku(""), "donem": dt}
        gel = self.gelirler(ic, max(dt, simdi - 90 * 86400000), simdi); son, fon = {}, {}
        for g in gel:
            s = g.get("symbol")
            if not s:
                continue
            if str(g.get("incomeType")) == "FUNDING_FEE":
                fon.setdefault(s, []).append([int(g["time"]), float(g.get("income") or 0)])
            else:
                son[s] = max(son.get(s, 0), int(g["time"]))
        for s, t in son.items():
            if d["son"].get(s, 0) < t:
                self._islemler(ic, s, d["islem"].setdefault(s, [])); d["son"][s] = t
        G = [{**g, "s": s} for s, L in d["islem"].items() for g in girisler([x for x in L if x[1] >= dt], fon.get(s, []))]
        isaret = {p["symbol"]: float(p.get("markPrice") or 0) for p in ic.futures_position_information() or [] if float(p.get("positionAmt") or 0)}
        for g in G:
            if g["acik"]:
                g["f"] = isaret.get(g["s"])
        eksik = [g for g in G if g["yon"] == "S" and f"{g['s']}:{g['o']}" not in d["sinyal"]]
        if eksik and not self.liste:
            self.liste = {x["symbol"]: float(x.get("onboardDate") or 0) for x in self.piyasa("exchangeInfo", {}).get("symbols", [])}
        self._bitir(d, G)                           # ilk kurulumda sinyaller gelene kadar toplam ve sıra görünür
        for i, g in enumerate(sorted(eksik, key=lambda g: -g["t"])):
            try:
                d["sinyal"][f"{g['s']}:{g['o']}"] = self._sinyal(g["s"], g["t"])
            except Exception as e:
                logger.info("karne sinyali alınamadı %s: %s", g["s"], str(e)[:120])
            if i % 20 == 19:
                self._bitir(d, G)
        return self._bitir(d, G)

    def _bitir(self, d: dict, G: list) -> dict:
        for g in G:
            a = f"{g['s']}:{g['o']}"
            if a in d["sinyal"]:
                g["k"] = d["sinyal"][a]
        d["ozet"] = {**ozetle(G), "t": int(self.saat() * 1000)}; _yaz(self.yol, d)
        return d["ozet"]


def ozet_oku(yol: str) -> dict | None:
    return _oku(yol).get("ozet")


def piyasa(yol: str, params: dict):
    import requests
    r = requests.get("https://fapi.binance.com/fapi/v1/" + yol, params=params, timeout=15)
    if r.status_code in (418, 429):
        raise RuntimeError(f"istek sınırı {r.status_code}")
    return r.json()

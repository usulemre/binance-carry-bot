# -*- coding: utf-8 -*-
"""MADDE 930 — AL-SAT SUNUCU İZLEYİCİSİ: fiyat alarmları ve risk uyarıları panel KAPALIYKEN de çalışır (telefona bildirim, madde 929).

Eskiden (madde 900 / 906 / 921) alarmlar ve risk eşikleri yalnız tarayıcıda (localStorage) tutuluyor, yalnız panel açıkken
denetleniyordu. Artık asıl kayıt sunucuda (defter/alsat_uyari.json); panel kurduğu alarmı / değiştirdiği eşiği buraya yazar ve
buradan okur. carry-islem içindeki iş parçacığı 20 sn'de bir:
  - gerçek piyasa işaret fiyatları + funding oranları (fapi premiumIndex, tek istek; panel de gerçek piyasayı gösterir)
  - fiyat alarmı: hedef geçilince bildirim, alarm silinir, "çalanlar"a (son 10) eklenir
  - risk (ayar açıksa, al-sat ayrı hesabı): pozisyon zararı her `kz` $, hesabın açık zararı her `hesap` $, likidasyona %`lik` /
    yarısı / beşte biri kala (ACİL), günlük funding büyüklüğün her %`fon`'u, 15 dk'da pozisyona karşı %`hiz` (30 dk'da bir)
  - çıkış (madde 937): zarardan girişe dönünce bir kez (zarar en az 20 $ ve büyüklüğün %3'ü olmuşsa), kârda her `kar` $
Kademe mantığı panelle aynı: ilk görülen durum sessizce taban olur; kademe yükselince uyarır; iki kademe düşünce taban iner.
Bildirim hatası izleyiciyi durdurmaz.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time

logger = logging.getLogger("alsat_izci")
RU_VAR = {"acik": True, "kz": 250.0, "hiz": 10.0, "hesap": 1000.0, "lik": 50.0, "fon": 3.0, "kar": 50.0}
TUR_SN = 20
HIZ_PENCERE_SN = 15 * 60
HIZ_ARA_SN = 30 * 60
_KILIT = threading.Lock()
_SEM = re.compile(r"^[A-Z0-9]{2,20}USDT$")


def bos() -> dict:
    return {"alarmlar": [], "calanlar": [], "ru": dict(RU_VAR), "durum": {}, "rev": 0}


def oku(yol: str) -> dict:
    try:
        with open(yol, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return bos()
    except (OSError, ValueError):
        return bos()
    o = bos(); o.update({k: d[k] for k in o if k in d})
    o["ru"] = {**RU_VAR, **(d.get("ru") or {})}
    return o


def yaz(yol: str, d: dict) -> None:
    os.makedirs(os.path.dirname(yol) or ".", exist_ok=True)
    tmp = yol + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, yol)


def gorunum(d: dict) -> dict:
    return {"alarmlar": d["alarmlar"], "calanlar": d["calanlar"][:10], "ru": d["ru"], "rev": d.get("rev", 0)}


def _alarm_temiz(a) -> dict | None:
    try:
        s, f, yon = str(a.get("s") or ""), float(a.get("f")), int(a.get("yon"))
    except (TypeError, ValueError, AttributeError):
        return None
    if not _SEM.match(s) or not f > 0 or yon not in (1, -1):
        return None
    o = {"id": str(a.get("id") or "")[:24] or format(int(time.time() * 1000), "x"), "s": s, "f": f, "yon": yon}
    for k in ("t", "p0"):
        try:
            if a.get(k) is not None:
                o[k] = float(a[k])
        except (TypeError, ValueError):
            pass
    return o


def ayar_guncelle(yol: str, g: dict) -> dict:
    """Panelden: {alarmlar?: tam liste, ru?: eşikler, calanlar_ek?: panelde çalan alarmlar}. Doğrulanır; kilit altında yazılır."""
    with _KILIT:
        d = oku(yol)
        if "alarmlar" in g:
            calan = {c.get("id") for c in d["calanlar"]}   # sunucuda çalmış alarm, eski panel listesiyle geri gelmesin
            L = [x for x in (_alarm_temiz(a) for a in (g.get("alarmlar") or [])[:100]) if x and x["id"] not in calan]
            d["alarmlar"] = L
        if isinstance(g.get("ru"), dict):
            r = dict(d["ru"])
            for k, v in g["ru"].items():
                if k == "acik":
                    r["acik"] = bool(v)
                elif k in RU_VAR:
                    try:
                        if float(v) > 0:
                            r[k] = float(v)
                    except (TypeError, ValueError):
                        pass
            if r != d["ru"]:
                d["ru"] = r; d["durum"] = {k: v for k, v in d["durum"].items() if k.startswith("hiz:")}   # eşik değişti: kademeler yeniden taban
        for a in (g.get("calanlar_ek") or [])[:20]:
            x = _alarm_temiz(a)
            if x:
                try:
                    x["p"] = float(a.get("p")); x["tc"] = float(a.get("tc") or time.time() * 1000)
                except (TypeError, ValueError):
                    pass
                d["calanlar"] = [x] + [c for c in d["calanlar"] if c.get("id") != x["id"]]
        d["calanlar"] = d["calanlar"][:10]
        d["rev"] = int(d.get("rev") or 0) + 1
        yaz(yol, d)
        return gorunum(d)


def fiyat_yaz(f: float) -> str:
    if f >= 1000:
        s = f"{f:,.1f}"
    elif f >= 1:
        s = f"{f:,.4f}".rstrip("0").rstrip(".")
    else:
        s = f"{f:.8f}".rstrip("0").rstrip(".") if f < 0.0001 else f"{f:.6f}".rstrip("0").rstrip(".")
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def para(v: float) -> str:
    s = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return ("−" if v < 0 else "+") + s + " $"


def yuzde(v: float, n: int = 1) -> str:
    return f"%{abs(v):.{n}f}".replace(".", ",")


class Izci:
    """tur(): bir denetim. Dışarıdan verilen fonksiyonlar test edilebilirlik için:
    fiyatlar() -> {sembol: (işaret, funding oranı)}, pozisyonlar() -> [{s, adet, giris, lik}] ya da None (hesap yok),
    fon_ara() -> {sembol: saat}, gonder(metin, acil)."""

    def __init__(self, yol: str, fiyatlar, pozisyonlar, fon_ara, gonder, saat=time.time):
        self.yol, self.fiyatlar, self.pozisyonlar, self.fon_ara, self.gonder, self.saat = yol, fiyatlar, pozisyonlar, fon_ara, gonder, saat
        self.gecmis: dict = {}

    def _bildir(self, metin: str, acil: bool = False) -> None:
        try:
            self.gonder(metin, acil)
        except Exception as e:
            logger.warning("al-sat uyarısı gönderilemedi: %s", str(e)[:120])

    @staticmethod
    def _kademe(durum: dict, anahtar: str, k: int) -> bool:
        """True = uyar. İlk görülen sessizce taban; yükselince uyar; iki kademe düşünce taban iner."""
        o = durum.get(anahtar)
        if o is None:
            durum[anahtar] = k; return False
        if k > o:
            durum[anahtar] = k; return True
        if k < o - 1:
            durum[anahtar] = k + 1
        return False

    def tur(self) -> dict:
        F = self.fiyatlar() or {}
        simdi = self.saat()
        with _KILIT:
            d = oku(self.yol); once = json.dumps(d, sort_keys=True); cikti = {"alarm": 0, "risk": 0}
            # 1) fiyat alarmları
            kalan = []
            for a in d["alarmlar"]:
                p = (F.get(a["s"]) or (None,))[0]
                if p and (p >= a["f"] if a["yon"] > 0 else p <= a["f"]):
                    ad = a["s"].replace("USDT", "")
                    self._bildir(f"🔔 Fiyat alarmı · {ad} {'yükseldi' if a['yon'] > 0 else 'düştü'}: {fiyat_yaz(p)} (alarm {fiyat_yaz(a['f'])})")
                    d["calanlar"] = [{**a, "p": p, "tc": simdi * 1000, "sunucu": True}] + d["calanlar"]
                    cikti["alarm"] += 1
                else:
                    kalan.append(a)
            d["alarmlar"] = kalan; d["calanlar"] = d["calanlar"][:10]
            # 2) risk
            R, D = d["ru"], d["durum"]
            P = self.pozisyonlar() if R.get("acik") else None
            if P is not None:
                ara = None
                acik = set()
                top = 0.0
                for x in P:
                    s, q = x["s"], float(x["adet"])
                    if not q or s not in F:
                        continue
                    acik.add(s)
                    f, r = F[s]; ad = s.replace("USDT", ""); sh = q < 0
                    kz = (f - float(x["giris"])) * q; top += kz
                    if R["kz"] > 0 and self._kademe(D, "kz:" + s, int(-kz // R["kz"]) if kz < 0 else 0):
                        self._bildir(f"Al-Sat · {ad} zararı {para(kz)} ({'short' if sh else 'long'} · eşik her {R['kz']:g} $ · fiyat {fiyat_yaz(f)})"); cikti["risk"] += 1
                    # MADDE 937: çıkış haberi borsanın kendi K/Z'siyle (demo fiyatı gerçek piyasadan sapabiliyor); yoksa hesaplanan
                    kb = kz if x.get("kz") is None else float(x["kz"])
                    dip = min(float(D.get("dip:" + s) or 0), kb)
                    if kb >= 0 and dip <= -max(20.0, 0.03 * abs(q) * float(x["giris"])):
                        D.pop("dip:" + s, None)
                        self._bildir(f"🎯 Al-Sat · {ad} başa baş: zarardan girişine döndü (en kötü {para(dip)} · fiyat {fiyat_yaz(f)})"); cikti["risk"] += 1
                    elif dip < 0:
                        D["dip:" + s] = round(dip, 2)
                    if R["kar"] > 0 and self._kademe(D, "kar:" + s, int(kb // R["kar"]) if kb > 0 else 0):
                        self._bildir(f"🎯 Al-Sat · {ad} kârı {para(kb)} ({'short' if sh else 'long'} · eşik her {R['kar']:g} $ · fiyat {fiyat_yaz(f)})"); cikti["risk"] += 1
                    lik = float(x.get("lik") or 0)
                    if R["lik"] > 0 and lik > 0:
                        u = abs(lik / f - 1) * 100
                        k = 3 if u <= R["lik"] / 5 else 2 if u <= R["lik"] / 2 else 1 if u <= R["lik"] else 0
                        if self._kademe(D, "lik:" + s, k):
                            self._bildir(f"Al-Sat · {ad} likidasyona {yuzde(u, 0)} kaldı (likidasyon {fiyat_yaz(lik)} · fiyat {fiyat_yaz(f)})", acil=k >= 2); cikti["risk"] += 1
                    if R["fon"] > 0 and r is not None:
                        if ara is None:
                            ara = self.fon_ara() or {}
                        gun = -q * f * r * 24 / (ara.get(s) or 8); oran = gun / (abs(q) * f)
                        if self._kademe(D, "fon:" + s, int(-oran * 100 // R["fon"]) if oran < 0 else 0):
                            self._bildir(f"Al-Sat · {ad} funding günde {para(gun)} (büyüklüğün {yuzde(-oran * 100)}'i · {'short' if sh else 'long'} ödüyor)"); cikti["risk"] += 1
                    if R["hiz"] > 0:
                        L = [o for o in self.gecmis.get(s, []) if simdi - o[0] < HIZ_PENCERE_SN] + [(simdi, f)]
                        self.gecmis[s] = L
                        uc = min(o[1] for o in L) if sh else max(o[1] for o in L)
                        ters = (f / uc - 1) if sh else (1 - f / uc)
                        if len(L) > 3 and ters * 100 >= R["hiz"] and simdi - float(D.get("hiz:" + s) or 0) > HIZ_ARA_SN:
                            D["hiz:" + s] = simdi
                            self._bildir(f"Al-Sat · {ad} 15 dk'da {yuzde(ters * 100)} {'yükseldi' if sh else 'düştü'} — pozisyonuna karşı ({fiyat_yaz(uc)} → {fiyat_yaz(f)} · K/Z {para(kz)})", acil=True); cikti["risk"] += 1
                if R["hesap"] > 0 and acik and self._kademe(D, "hesap", int(-top // R["hesap"]) if top < 0 else 0):
                    self._bildir(f"Al-Sat · hesabın açık zararı {para(top)} ({len(acik)} pozisyon · eşik her {R['hesap']:g} $)"); cikti["risk"] += 1
                for k in list(D):   # kapanan pozisyonun kademeleri
                    if ":" in k and k.split(":", 1)[1] not in acik and not k.startswith("hiz:"):
                        del D[k]
                for s in list(self.gecmis):
                    if s not in acik:
                        del self.gecmis[s]
            if json.dumps(d, sort_keys=True) != once:
                yaz(self.yol, d)
            return cikti


# ---------------------------------------------------------------- gerçek veri kaynakları (carry-islem içinde)
_FON_ARA = {"t": 0, "v": {}}


def piyasa_fiyatlari(_requests=None) -> dict:
    req = _requests
    if req is None:
        import requests as req
    r = req.get("https://fapi.binance.com/fapi/v1/premiumIndex", timeout=10)
    out = {}
    for x in r.json() or []:
        try:
            p = float(x.get("markPrice") or 0)
            if p > 0:
                fr = x.get("lastFundingRate")
                out[x["symbol"]] = (p, float(fr) if fr not in (None, "") else None)
        except (TypeError, ValueError, KeyError):
            pass
    return out


def fon_araliklari(_requests=None) -> dict:
    if time.time() - _FON_ARA["t"] < 6 * 3600 and _FON_ARA["v"]:
        return _FON_ARA["v"]
    req = _requests
    if req is None:
        import requests as req
    try:
        m = {x["symbol"]: int(x["fundingIntervalHours"]) for x in req.get("https://fapi.binance.com/fapi/v1/fundingInfo", timeout=10).json() or []
             if x.get("symbol") and int(x.get("fundingIntervalHours") or 0) > 0}
        _FON_ARA.update(t=time.time(), v=m)
    except Exception as e:
        logger.info("funding aralıkları okunamadı: %s", str(e)[:120])
    return _FON_ARA["v"]


def kapi_pozisyonlari(kapi) -> list | None:
    if not kapi.ayar.get("ayri"):
        return None
    L = []
    for p in kapi.ic.futures_position_information() or []:
        q = float(p.get("positionAmt") or 0)
        if q:
            L.append({"s": p["symbol"], "adet": q, "giris": float(p.get("entryPrice") or 0), "lik": float(p.get("liquidationPrice") or 0),
                      "kz": float(p["unRealizedProfit"]) if p.get("unRealizedProfit") not in (None, "") else None})
    return L

# -*- coding: utf-8 -*-
"""MADDE 929 — TELEFONA BİLDİRİM (Web Push, VAPID). Telegram'a gerek yok; panel telefonda (Tailscale HTTPS) açılıp
"Bildirimleri aç" denince o tarayıcı abone olur. bildirim.gonder() her mesajı Telegram'a (ayarlıysa) VE abonelere gönderir.

Tasarım:
  - EK PAKET YOK: VAPID imzası (ES256 = P-256 ECDSA + SHA-256) saf Python; anahtar defter/vapid.json (0600).
  - YÜKSÜZ push: push servisine (Google FCM vb.) yalnız "yeni mesaj var" gider — metin push servisinden GEÇMEZ ve şifreleme
    (aes128gcm) gerekmez. Telefondaki servis çalışanı push gelince paneldeki /api/bildirim/son'dan mesajı çeker ve gösterir.
  - Mesaj kutusu defter/push_kutu.json (son 40 mesaj); abonelikler defter/push_abone.json. Push servisi 404 / 410 dönerse
    abonelik silinir (tarayıcı aboneliği bırakmış).
  - Abonelik uç noktası YALNIZ bilinen push servislerine (https) olabilir — panel istemcisi sunucuyu rastgele adrese POST
    attıramaz (SSRF).
  - Hiçbir hata dışarı sızmaz (bildirim işlemi asla durdurmaz).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import time
from urllib.parse import urlsplit

logger = logging.getLogger("web_push")
KOK = os.path.dirname(os.path.abspath(__file__))


def _dizin() -> str:
    return os.getenv("CARRY_PUSH_DIZIN", os.path.join(KOK, "defter"))


def _yol(ad: str) -> str:
    return os.path.join(_dizin(), ad)


KUTU_N = 40
IZINLI_HOST = ("fcm.googleapis.com", "android.googleapis.com", "updates.push.services.mozilla.com", "push.services.mozilla.com",
               "web.push.apple.com", "notify.windows.com")
VAPID_SUB = "mailto:panel@carry.invalid"   # zorunlu iletişim alanı; kişisel bilgi KONMAZ

# ---------------------------------------------------------------- P-256 (secp256r1)
_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_A = _P - 3
_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
_G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
      0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def _topla(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0] and (p[1] + q[1]) % _P == 0:
        return None
    if p == q:
        m = (3 * p[0] * p[0] + _A) * pow(2 * p[1], -1, _P) % _P
    else:
        m = (q[1] - p[1]) * pow(q[0] - p[0], -1, _P) % _P
    x = (m * m - p[0] - q[0]) % _P
    return x, (m * (p[0] - x) - p[1]) % _P


def _carp(k: int, p=_G):
    r = None
    while k:
        if k & 1:
            r = _topla(r, p)
        p = _topla(p, p)
        k >>= 1
    return r


def _egride(p) -> bool:
    return p is not None and (p[1] * p[1] - (p[0] ** 3 + _A * p[0] + _B)) % _P == 0


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _b64c(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def imzala(d: int, mesaj: bytes) -> bytes:
    """ES256: ham r || s (64 bayt). k rastgele (secrets) — her imzada yeni."""
    z = int.from_bytes(hashlib.sha256(mesaj).digest(), "big")
    while True:
        k = secrets.randbelow(_N - 1) + 1
        r = _carp(k)[0] % _N
        if not r:
            continue
        s = pow(k, -1, _N) * (z + r * d) % _N
        if s:
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def dogrula(Q, mesaj: bytes, imza: bytes) -> bool:
    r, s = int.from_bytes(imza[:32], "big"), int.from_bytes(imza[32:], "big")
    if not (0 < r < _N and 0 < s < _N):
        return False
    z = int.from_bytes(hashlib.sha256(mesaj).digest(), "big")
    w = pow(s, -1, _N)
    p = _topla(_carp(z * w % _N), _carp(r * w % _N, Q))
    return p is not None and p[0] % _N == r


# ---------------------------------------------------------------- dosyalar
def _oku(ad: str, bos):
    try:
        with open(_yol(ad), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return bos


def _yaz(ad: str, veri, gizli: bool = False) -> None:
    os.makedirs(_dizin(), exist_ok=True)
    tmp = _yol(ad) + f".{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False)
    if gizli:
        os.chmod(tmp, 0o600)
    os.replace(tmp, _yol(ad))


def anahtar() -> dict:
    """{'d': özel (int), 'pub': genel anahtar b64url (65 bayt sıkıştırılmamış nokta)} — yoksa üretilir."""
    k = _oku("vapid.json", None)
    if isinstance(k, dict) and k.get("d") and k.get("pub"):
        return {"d": int(k["d"], 16), "pub": k["pub"]}
    d = secrets.randbelow(_N - 1) + 1
    x, y = _carp(d)
    pub = _b64(b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big"))
    _yaz("vapid.json", {"d": format(d, "x"), "pub": pub, "t": int(time.time())}, gizli=True)
    return {"d": d, "pub": pub}


def aboneler() -> list:
    a = _oku("push_abone.json", [])
    return a if isinstance(a, list) else []


def abone_var() -> bool:
    return os.getenv("CARRY_PUSH", "1") not in ("0", "false", "False") and bool(aboneler())


def _uc_gecerli(uc: str) -> bool:
    try:
        u = urlsplit(uc)
    except ValueError:
        return False
    h = (u.hostname or "").lower()
    return u.scheme == "https" and any(h == x or h.endswith("." + x) for x in IZINLI_HOST)


def abone_ekle(sub: dict, cihaz: str = "") -> dict:
    uc = str((sub or {}).get("endpoint") or "")
    if not _uc_gecerli(uc):
        raise ValueError("bilinmeyen push servisi")
    L = [x for x in aboneler() if x.get("endpoint") != uc]
    L.append({"endpoint": uc, "cihaz": str(cihaz)[:80], "t": int(time.time())})
    _yaz("push_abone.json", L[-10:])
    return {"abone": len(L[-10:])}


def abone_sil(uc: str) -> int:
    L = aboneler(); K = [x for x in L if x.get("endpoint") != uc]
    if len(K) != len(L):
        _yaz("push_abone.json", K)
    return len(K)


def kutu() -> list:
    k = _oku("push_kutu.json", [])
    return k if isinstance(k, list) else []


def son(n: int = 5, sonra: int = 0) -> list:
    return [m for m in kutu() if int(m.get("id") or 0) > int(sonra or 0)][-max(1, min(int(n), 20)):]


def _jwt(uc: str, k: dict) -> str:
    u = urlsplit(uc)
    bas = _b64(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    gov = _b64(json.dumps({"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": VAPID_SUB},
                          separators=(",", ":")).encode())
    girdi = f"{bas}.{gov}".encode()
    return f"{bas}.{gov}.{_b64(imzala(k['d'], girdi))}"


def gonder(baslik: str, metin: str, acil: bool = False, _requests=None) -> int:
    """Mesajı kutuya yazar ve bütün abonelere yüksüz push atar. Ulaşan abone sayısı; hata yutulur."""
    try:
        if os.getenv("CARRY_PUSH", "1") in ("0", "false", "False"):
            return 0
        L = aboneler()
        if not L:
            return 0
        K = kutu()
        mid = int(time.time() * 1000)
        if K and int(K[-1].get("id") or 0) >= mid:
            mid = int(K[-1]["id"]) + 1
        K.append({"id": mid, "t": int(time.time()), "baslik": str(baslik)[:120], "metin": str(metin)[:1500], "acil": bool(acil)})
        _yaz("push_kutu.json", K[-KUTU_N:])
        req = _requests
        if req is None:
            import requests as req
        k = anahtar(); ok = 0; ol = []
        for a in L:
            uc = a.get("endpoint") or ""
            if not _uc_gecerli(uc):
                ol.append(uc); continue
            try:
                r = req.post(uc, data=b"", timeout=8, headers={
                    "TTL": "86400", "Urgency": "high" if acil else "normal", "Content-Length": "0",
                    "Authorization": f"vapid t={_jwt(uc, k)}, k={k['pub']}"})
                sc = getattr(r, "status_code", 0)
                if sc in (200, 201, 202):
                    ok += 1
                elif sc in (404, 410):
                    ol.append(uc)
                else:
                    logger.warning("push gönderilemedi (HTTP %s)", sc)
            except Exception as e:
                logger.warning("push gönderilemedi (%s)", type(e).__name__)
        for uc in ol:
            abone_sil(uc)
        return ok
    except Exception as e:
        logger.warning("push gönderilemedi (%s)", type(e).__name__)
        return 0

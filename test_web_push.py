# -*- coding: utf-8 -*-
"""MADDE 929 testleri: P-256 ECDSA imzası, VAPID JWT, abonelik kısıtı (SSRF), yüksüz gönderim, 404/410 aboneliği siler, kutu."""
import base64
import json
import os
import sys
import tempfile

d = tempfile.mkdtemp()
os.environ["CARRY_PUSH_DIZIN"] = d
os.environ.pop("CARRY_PUSH", None)
import web_push as wp  # noqa: E402

gecen = basarisiz = 0


def kontrol(ad, sart, ek=""):
    global gecen, basarisiz
    if sart:
        gecen += 1; print(f"  [OK]   {ad}")
    else:
        basarisiz += 1; print(f"  [HATA] {ad} {ek}")


# 1. eğri ve imza
k = wp.anahtar()
pub = base64.urlsafe_b64decode(k["pub"] + "=" * (-len(k["pub"]) % 4))
Q = (int.from_bytes(pub[1:33], "big"), int.from_bytes(pub[33:], "big"))
kontrol("genel anahtar 65 bayt, 0x04 ile başlar, eğri üzerinde", len(pub) == 65 and pub[0] == 4 and wp._egride(Q))
kontrol("anahtar dosyası 0600 ve ikinci çağrıda aynı", oct(os.stat(os.path.join(d, "vapid.json")).st_mode & 0o777) == "0o600" and wp.anahtar()["pub"] == k["pub"])
im = wp.imzala(k["d"], b"merhaba")
kontrol("imza 64 bayt ve doğrulanır", len(im) == 64 and wp.dogrula(Q, b"merhaba", im))
kontrol("başka mesajla doğrulanmaz", not wp.dogrula(Q, b"merhabA", im))
kontrol("n·G = sonsuz (eğri sırası doğru)", wp._carp(wp._N) is None)

# 2. JWT
j = wp._jwt("https://fcm.googleapis.com/fcm/send/abc", k)
b, g, s = j.split(".")
gov = json.loads(base64.urlsafe_b64decode(g + "=" * (-len(g) % 4)))
kontrol("JWT aud = push servisinin kökeni, sub kişisel bilgi içermez", gov["aud"] == "https://fcm.googleapis.com" and gov["sub"] == wp.VAPID_SUB)
kontrol("JWT imzası doğrulanır", wp.dogrula(Q, f"{b}.{g}".encode(), base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))))

# 3. abonelik kısıtı
for uc in ("http://fcm.googleapis.com/x", "https://evil.example.com/x", "https://fcm.googleapis.com.evil.com/x", "https://127.0.0.1/x", ""):
    try:
        wp.abone_ekle({"endpoint": uc}); r = False
    except ValueError:
        r = True
    kontrol(f"reddedilir: {uc or '(boş)'}", r)
kontrol("abone yokken gönderim 0 ve kutuya yazmaz", wp.gonder("b", "m") == 0 and wp.kutu() == [])
wp.abone_ekle({"endpoint": "https://fcm.googleapis.com/fcm/send/A"}, "android")
wp.abone_ekle({"endpoint": "https://updates.push.services.mozilla.com/wpush/v2/B"})
wp.abone_ekle({"endpoint": "https://fcm.googleapis.com/fcm/send/A"})
kontrol("aynı uç nokta tekrar eklenmez", len(wp.aboneler()) == 2 and wp.abone_var())


# 4. gönderim
class R:
    def __init__(self, sc): self.status_code = sc


class Req:
    def __init__(self, kod): self.kod, self.cagri = kod, []

    def post(self, url, data=None, timeout=None, headers=None):
        self.cagri.append((url, data, headers)); return R(self.kod.get(url, 201))


rq = Req({"https://updates.push.services.mozilla.com/wpush/v2/B": 410})
n = wp.gonder("Carry · demo", "FIGHT likidasyona %12 kaldı", acil=True, _requests=rq)
kontrol("ulaşan 1 (biri 410)", n == 1, n)
u, dt, h = rq.cagri[0]
kontrol("yüksüz (gövde boş), TTL / Urgency / vapid başlığı", dt == b"" and h["Urgency"] == "high" and h["TTL"] and h["Authorization"].startswith("vapid t=") and f"k={k['pub']}" in h["Authorization"])
kontrol("410 dönen abonelik silindi", [x["endpoint"] for x in wp.aboneler()] == ["https://fcm.googleapis.com/fcm/send/A"])
kontrol("mesaj kutuda (başlık, metin, acil)", wp.son(1)[0]["metin"] == "FIGHT likidasyona %12 kaldı" and wp.son(1)[0]["acil"] is True)
i1 = wp.son(1)[0]["id"]
wp.gonder("b2", "ikinci", _requests=Req({}))
kontrol("son(sonra=id) yalnız yenileri verir, id artan", [m["metin"] for m in wp.son(5, i1)] == ["ikinci"] and wp.son(1)[0]["id"] > i1)
for i in range(50):
    wp.gonder("b", f"m{i}", _requests=Req({}))
kontrol("kutu en çok 40 mesaj", len(wp.kutu()) == wp.KUTU_N)


class Patlayan:
    def post(self, *a, **k): raise ConnectionError("yok")


kontrol("ağ hatası yutulur (0 döner, istisna yok)", wp.gonder("b", "m", _requests=Patlayan()) == 0)
os.environ["CARRY_PUSH"] = "0"
kontrol("CARRY_PUSH=0 kapatır", wp.gonder("b", "m", _requests=Req({})) == 0 and not wp.abone_var())
os.environ.pop("CARRY_PUSH")

# 5. bildirim.gonder push kanalı (Telegram ayarsız)
for a in ("TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID"):
    os.environ.pop(a, None)
os.environ["CARRY_BILDIRIM_DURUM"] = os.path.join(d, "bd.json")
import bildirim  # noqa: E402
bildirim.DURUM_DOSYA = os.environ["CARRY_BILDIRIM_DURUM"]
_eski = wp.gonder
wp.gonder = lambda b, m, acil=False, _requests=None: (wp.kutu().append(None), 1)[1]
kontrol("Telegram yokken bildirim.gonder push ile True döner", bildirim.gonder("deneme", anahtar="x", kisma_sn=60) is True)
kontrol("kısma push'ta da çalışır", bildirim.gonder("deneme", anahtar="x", kisma_sn=60) is False)
wp.gonder = _eski

print("\n" + "=" * 50)
print(f"GEÇEN: {gecen}   BAŞARISIZ: {basarisiz}")
if basarisiz:
    sys.exit(1)
print("Tüm web push testleri geçti.")

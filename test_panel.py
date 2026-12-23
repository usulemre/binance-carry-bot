#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MADDE 671 testleri: panel salt okunur; anahtar sızdırmaz; şifre; güvenlik başlıkları; dış arayüz şifresiz reddedilir; özet doğru."""
import os, sys, json, tempfile
os.environ["CARRY_PUSH_DIZIN"] = tempfile.mkdtemp()   # madde 929: test gerçek VAPID anahtarına / aboneliklere dokunmaz
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_h = 0
def kontrol(ad, ok, ek=""):
    global _h
    print(("  OK  " if ok else "  XX  ") + ad + (f"  [{ek}]" if ek and not ok else "")); _h += 0 if ok else 1

os.environ["TZ"] = "UTC"; __import__("time").tzset()   # madde 729: sunucu gibi UTC; panel Türkiye saatiyle (+3) gösterir
import panel
tmp = tempfile.mkdtemp(); kl = os.path.join(tmp, "carry-d1"); os.makedirs(os.path.join(kl, "defter"))
open(os.path.join(kl, "carry_bot.py"), "w").write("")
open(os.path.join(kl, ".env"), "w").write("BINANCE_MODE=demo\nBINANCE_API_KEY=GIZLIANAHTAR\nBINANCE_API_SECRET=GIZLISIR\nTELEGRAM_TOKEN=GIZLITOKEN\n")
gun = [None, 0.10, -0.05, 0.02]
with open(os.path.join(kl, "defter", "gunluk.jsonl"), "w") as f:
    for i, g in enumerate(gun):
        f.write(json.dumps({"tarih": f"2026-10-{i+1:02d}", "kitap": 1000 + i, "gun_getiri": g, "profil": "T7K", "doz": "1.15",
                            "gelir_24s": {"FUNDING_FEE": 1.0, "COMMISSION": -0.2},
                            "pozisyonlar": {"AUSDT": {"yon": "L", "usd": 100, "kar_yuzde": 1.5}}}) + "\n")
    f.write("{bozuk satır\n")
open(os.path.join(kl, "carry_bot.log"), "w").write(
    "2026-10-02 08:00:01,123 [WARNING] KOŞULLU 24 SA STOP: XUSDT 24 sa -30.0%, piyasa -5.0% -> kapatılıyor\n"
    "2026-10-02 08:00:02,000 [INFO] KOŞULLU 24 SA STOP: YUSDT 24 sa -25.0% ama piyasa -1.0% (eşik −3%) -> tutuluyor\n"
    "2026-10-03 00:00:00,000 [ERROR] tur başarısız: APIError api_key=abc123 signature=deadbeef\n"
    "2026-10-03 01:00:00,000 [INFO] sıradan satır\n")
v = panel.veri([kl], servis=False); k = v["kurulumlar"][0]
kontrol("ad ve mod", k["ad"] == "d1" and k["mod"] == "demo")
kontrol("bozuk defter satırı atlanır", len(k["seri"]) == 4)
kontrol("toplam getiri zinciri", abs(k["toplam"] - (1.10 * 0.95 * 1.02 - 1)) < 1e-9, k["toplam"])
kontrol("en büyük düşüş -5%", abs(k["dd"] + 0.05) < 1e-9, k["dd"])
kontrol("aylık", abs(k["aylik"]["2026-10"] - (1.10 * 0.95 * 1.02 - 1)) < 1e-9)
kontrol("funding / komisyon toplamı (ilk satırın penceresi başlangıç öncesi, sayılmaz — madde 742)", abs(k["funding_top"] - 3.0) < 1e-9 and abs(k["komisyon_top"] + 0.6) < 1e-9, (k["funding_top"], k["komisyon_top"]))
tur = [o["tur"] for o in k["olaylar"]]
kontrol("olaylar: stop, tutulan stop (madde 742) ve hata var, sıradan satır yok", tur == ["hata", "stop_tut", "stop"], tur)
kontrol("olay zamanı ve seviye ayıklandı", k["olaylar"][2]["zaman"] == "2026-10-02 11:00" and k["olaylar"][2]["metin"].startswith("KOŞULLU"), k["olaylar"][2])
js = json.dumps(v, ensure_ascii=False)
kontrol("anahtar / token / imza SIZMAZ", not any(x in js for x in ("GIZLIANAHTAR", "GIZLISIR", "GIZLITOKEN", "abc123", "deadbeef")), js[:300])
kontrol("boş klasör çökmez", panel.veri([os.path.join(tmp, "yok")], servis=False)["kurulumlar"][0]["toplam"] is None)
h = panel.statik_html(v)
kontrol("statik HTML veriyi gömer, </script> kaçışlı", '"d1"' in h and "</script>" not in json.dumps(v).replace("</", "<\\/"))

app = panel.uygulama([kl]).test_client()
r = app.get("/")
kontrol("sayfa 200 + güvenlik başlıkları", r.status_code == 200 and r.headers.get("X-Frame-Options") == "DENY"
        and "default-src 'none'" in r.headers.get("Content-Security-Policy", ""))
r = app.get("/api/veri"); kontrol("api 200 JSON", r.status_code == 200 and r.get_json()["kurulumlar"][0]["ad"] == "d1")
kontrol("yazma yolu yok (POST 405)", app.post("/api/veri").status_code == 405)
os.environ["CARRY_PANEL_SIFRE"] = "s3cret"
app = panel.uygulama([kl]).test_client()
kontrol("şifre: yoksa 401", app.get("/api/veri").status_code == 401)
import base64
yanlis = {"Authorization": "Basic " + base64.b64encode(b"carry:x").decode()}
dogru = {"Authorization": "Basic " + base64.b64encode(b"carry:s3cret").decode()}
kontrol("şifre: yanlış 401, doğru 200", app.get("/", headers=yanlis).status_code == 401 and app.get("/", headers=dogru).status_code == 200)
os.environ.pop("CARRY_PANEL_SIFRE")
kontrol("dış arayüz şifresiz REDDEDİLİR", panel.main(["--klasor", kl, "--host", "0.0.0.0"]) == 2)
kontrol("günlük takvim (yeşil / kırmızı) sayfada", "function takvim(" in panel.SAYFA and "Günlük takvim" in panel.SAYFA and ".hp" in panel.SAYFA)
out = os.path.join(tmp, "p.html")
kontrol("--disa-aktar", panel.main(["--klasor", kl, "--disa-aktar", out]) == 0 and os.path.getsize(out) > 5000)

# madde 674: aylık veri paketleri
pd_ = os.path.join(tmp, "paket"); os.makedirs(pd_)
open(os.path.join(pd_, "paket_2026-10.zip"), "wb").write(b"PK" + b"0" * 1000)
open(os.path.join(pd_, "gizli.env"), "w").write("BINANCE_API_KEY=X")
panel.PAKET_DIR = pd_
kontrol("paket listesi yalnız paket_YYYY-MM.zip", [p["ad"] for p in panel.paketler()] == ["paket_2026-10.zip"])
app = panel.uygulama([kl]).test_client()
r = app.get("/paket/paket_2026-10.zip")
kontrol("paket indirilir", r.status_code == 200 and r.data.startswith(b"PK") and "attachment" in r.headers.get("Content-Disposition", ""))
kontrol("başka dosya / yol gezintisi 404", app.get("/paket/gizli.env").status_code == 404
        and app.get("/paket/..%2F.env").status_code == 404 and app.get("/paket/paket_2026-11.zip").status_code == 404)
kontrol("api'de paketler", app.get("/api/veri").get_json()["paketler"][0]["ad"] == "paket_2026-10.zip")
# madde 680: PWA
r = app.get("/manifest.webmanifest"); m = r.get_json(force=True)
kontrol("PWA manifest", r.status_code == 200 and m["display"] == "standalone" and len(m["icons"]) == 2)
kontrol("PWA simgeler PNG", app.get("/ikon-192.png").data[:4] == b"\x89PNG" and app.get("/ikon-512.png").status_code == 200
        and app.get("/ikon-64.png").status_code == 404)
sw = app.get("/sw.js").data.decode()
kontrol("service worker veri / paket önbelleğe ALMAZ", "/api/" in sw and "/paket/" in sw and app.get("/sw.js").mimetype == "application/javascript")
kontrol("sayfada manifest bağlantısı", b'rel="manifest"' in app.get("/").data)
kontrol("CSP worker / manifest izni", "worker-src 'self'" in app.get("/").headers["Content-Security-Policy"])
# MADDE 729: Türkiye saati
kontrol("log saati UTC -> Türkiye (+3)", panel._log_zamani("2026-11-06 21:33") == "2026-11-07 00:33", panel._log_zamani("2026-11-06 21:33"))
kontrol("canlı saat Türkiye (+3)", panel._yerel(1_794_000_000).strftime("%H:%M") == "00:20", panel._yerel(1_794_000_000).strftime("%H:%M"))
kontrol("okunamayan log saati olduğu gibi", panel._log_zamani("bozuk") == "bozuk")

# MADDE 728: anlık pozisyon görüntüsü
import time as _t
kontrol("anlık dosya yoksa günlük defter", k["poz_kaynak"] == "günlük" and k["pozisyonlar"]["AUSDT"]["kar_yuzde"] == 1.5, k.get("poz_kaynak"))
_an = os.path.join(kl, "defter", "anlik.json")
json.dump({"zaman": int(_t.time()) - 60, "pozisyonlar": {"BUSDT": {"yon": "S", "usd": 50, "kar_yuzde": -2.25}},
           "gerceklesmemis_top": -1.12}, open(_an, "w"))
k2 = panel.veri([kl], servis=False)["kurulumlar"][0]
kontrol("taze anlık dosya: canlı tablo", k2["poz_kaynak"] == "canlı" and list(k2["pozisyonlar"]) == ["BUSDT"] and k2["gerceklesmemis"] == -1.12, k2.get("pozisyonlar"))
kontrol("canlı tablo getiri serisini DEĞİŞTİRMEZ", k2["seri"] == k["seri"] and k2["toplam"] == k["toplam"])
json.dump({"zaman": int(_t.time()) - panel.ANLIK_TAZE_SN - 5, "pozisyonlar": {"BUSDT": {}}}, open(_an, "w"))
kontrol("bayat anlık dosya: günlük deftere döner", panel.veri([kl], servis=False)["kurulumlar"][0]["poz_kaynak"] == "günlük")
open(_an, "w").write("{yarim")
kontrol("bozuk anlık dosya çökmez, günlük deftere döner", panel.veri([kl], servis=False)["kurulumlar"][0]["poz_kaynak"] == "günlük")
os.remove(_an)

# MADDE 730: hesap özkaynağı + sonraki dilim
_df = [{"tarih": "2026-11-06", "ozkaynak": 4991.53}, {"tarih": "2026-11-07", "ozkaynak": 4988.82, "gelir_24s": {"TRANSFER": 0}}]
_h1 = panel.hesap_ozet(_df, None)
kontrol("özkaynak ve başlangıçtan $ (defter)", _h1["ozkaynak"] == 4988.82 and _h1["kar_usd"] == -2.71 and _h1["kitap_canli"] is None, _h1)
_h2 = panel.hesap_ozet(_df, {"ozkaynak": 4988.76, "kitap": 1998.99})
kontrol("canlı özkaynak anlık dosyadan", _h2["ozkaynak"] == 4988.76 and _h2["kar_usd"] == -2.77, _h2)
# MADDE 731: kitap = 2.000 $ + kâr/zararın tamamı (ölçek 0,4 iken de)
_dk = [{"tarih": "2026-11-06", "ozkaynak": 4991.53, "kitap": 2000.11, "sermaye_olcek": 0.4007},
       {"tarih": "2026-11-07", "ozkaynak": 4988.82, "kitap": 1999.02, "sermaye_olcek": 0.4007, "gelir_24s": {"TRANSFER": 0}}]
_h3 = panel.hesap_ozet(_dk, {"ozkaynak": 4988.37, "kitap": 1998.84})
kontrol("canlı kitap = başlangıç + tüm kâr/zarar", abs(_h3["kitap_canli"] - (2000.11 - 3.16)) < 0.01 and _h3["kitap_bas"] == 2000.11
        and _h3["kar_usd"] == -3.16 and abs(_h3["kar_oran"] + 0.00158) < 1e-5, _h3)
_s3 = panel.ozet(_dk)["seri"]
kontrol("kitap serisi tüm kâr/zararı taşır", _s3[0]["kitap"] == 2000.11 and abs(_s3[1]["kitap"] - 1997.40) < 0.01, _s3)
_dk[1]["gelir_24s"]["TRANSFER"] = 1000.0; _dk[1]["ozkaynak"] += 1000.0
kontrol("transfer kitaba ölçekli payıyla girer", abs(panel.ozet(_dk)["seri"][1]["kitap"] - (1997.40 + 400.7)) < 0.01)
kontrol("ölçek 1: kitap = özkaynak", panel.ozet([{"ozkaynak": 100.0}, {"ozkaynak": 103.0, "gelir_24s": {"TRANSFER": 2}}])["seri"][1]["kitap"] == 103.0)
_df[1]["gelir_24s"]["TRANSFER"] = 100.0; _df[1]["ozkaynak"] = 5088.82
kontrol("transfer başlangıçtan kâra sayılmaz", panel.hesap_ozet(_df, None)["kar_usd"] == -2.71)
kontrol("defter / anlık yoksa boş", panel.hesap_ozet([], None) == {})
_dl = os.path.join(kl, "carry_dilimler.json")
kontrol("dilim dosyası yoksa None", panel.sonraki_dilim(kl, {}) is None)
json.dump({"sira": 2, "dilimler": {"0": {"A": 1}, "1": {"B": -1}, "2": {}}}, open(_dl, "w"))
os.utime(_dl, (1_794_000_000, 1_794_000_000))
_d = panel.sonraki_dilim(kl, {})
kontrol("sonraki dilim = son yazım + 120/15 sa", _d["zaman"] == 1_794_000_000 + 8 * 3600 and _d["saat"] == "08:20" and _d["dolu"] == 2 and _d["n"] == 15, _d)
_d = panel.sonraki_dilim(kl, {"CARRY_N_DILIM": "10", "CARRY_REBALANCE_H": "60"})
kontrol(".env dilim ayarı uygulanır", _d["zaman"] == 1_794_000_000 + 6 * 3600 and _d["n"] == 10, _d)
_tz = os.path.join(kl, "carry_tur_zaman.json")
json.dump({"bas": 1_794_020_000.0}, open(_tz, "w"))   # yarıda kesilen tur: başladı ama dilim dosyası yazılmadı
_d = panel.sonraki_dilim(kl, {})
kontrol("tur başlangıç dosyası varsa sonraki dilim = son tur başlangıcı + aralık (botun ızgarası)", _d["zaman"] == 1_794_020_000 + 8 * 3600 and _d["son"] == 1_794_000_000, _d)
kontrol("CARRY_TUR_IZGARA=0 → eski hesap", panel.sonraki_dilim(kl, {"CARRY_TUR_IZGARA": "0"})["zaman"] == 1_794_000_000 + 8 * 3600)
os.remove(_tz)
kontrol("panel verisinde dilim", panel.veri([kl], servis=False)["kurulumlar"][0]["dilim"]["dolu"] == 2)
kontrol("sayfada sonraki dilim kartı", "Sıradaki dilim" in app.get("/").data.decode())
os.remove(_dl)
# MADDE 733: döküm satırı
_dk = [{"tarih": "2026-11-06", "zaman": 100, "ozkaynak": 4991.53, "kitap": 2000.11, "sermaye_olcek": 0.4007},
       {"tarih": "2026-11-07", "zaman": 200, "ozkaynak": 4988.82, "kitap": 1999.02, "sermaye_olcek": 0.4007}]
_an3 = {"ozkaynak": 4988.43, "kitap": 1998.8, "gelir_bas": {"bas": 100, "son": 300, "FUNDING_FEE": 0.0923, "COMMISSION": -0.0415,
                                                             "TRANSFER": 50.0, "INSURANCE_CLEAR": -0.01}}
_d3 = panel.hesap_ozet(_dk, _an3).get("dokum")
kontrol("döküm: funding / komisyon / gerçekleşen, transfer hariç", _d3 == {"gerceklesen": 0, "funding": 0.09, "komisyon": -0.04, "diger_gelir": -0.01}, _d3)
_an3["gelir_bas"]["bas"] = 99
kontrol("başlangıç farklı kayıttansa döküm yok", "dokum" not in panel.hesap_ozet(_dk, _an3))
kontrol("anlık yoksa döküm yok", "dokum" not in panel.hesap_ozet(_dk, None))
kontrol("sayfada döküm satırı", b"dokumYaz" in app.get("/").data)
# MADDE 734: etkin ayar log'dan
_kl2 = tempfile.mkdtemp()
kontrol("log yoksa etkin ayar None", panel.etkin_ayar(_kl2) is None)
open(os.path.join(_kl2, "carry_bot.log"), "w", encoding="utf-8").write(
    "2026-11-06 20:14:56,734 [INFO] önerilen ayar etkin: profil T5 · gross 1.00x · koşullu stop 0.05 (kitap 9000 $)\n"
    "2026-11-06 20:14:56,737 [INFO] carry_bot başladı | mod=demo | 5+5 bacak | 15 dilim | gross 1.0x | akış 20%\n"
    "2026-11-06 20:50:17,342 [INFO] önerilen ayar etkin: profil T7K · gross 1.15x · koşullu stop 0.03 (kitap 2000.04 $)\n"
    "2026-11-06 20:50:18,347 [INFO] carry_bot başladı | mod=demo | 4+4 bacak (en çok 5+5) | 15 dilim | her dilim 120sa'te bir (tur: 8sa) | gross 1.15x | akış 20%\n"
    "2026-11-06 20:51:10,177 [INFO] bakiye 2000.03 USDT | dilim 2/15 yenilendi\n")
_a = panel.etkin_ayar(_kl2)
kontrol("SON başlangıçtaki önerilen ayar", _a == {"profil": "T7K", "gross": 1.15, "stop": 0.03, "onerilen": True}, _a)
open(os.path.join(_kl2, "carry_bot.log"), "a", encoding="utf-8").write(
    "2026-11-07 10:00:00,000 [INFO] carry_bot başladı | mod=demo | 5+5 bacak | 15 dilim | gross 1.30x | akış 20%\n")
_a = panel.etkin_ayar(_kl2)
kontrol("sabit profil: önceki önerilen satırı karışmaz", _a == {"profil": None, "gross": 1.3, "stop": None, "onerilen": False}, _a)
_sy = app.get("/").data
kontrol("sayfada ayar kartı, eski 'ayar ONERILEN' başlığı yok", b"ayarKart" in _sy and b"Kitap ($) \xc2\xb7 ayar" not in _sy)
# MADDE 738: SW dış istekleri (Binance) yakalamaz; sürüm değişti (eski SW eski CSP ile Binance'i engelliyordu)
_swj = app.get("/sw.js").data.decode()
kontrol("SW dış kaynaklı isteğe karışmaz", "u.origin!==location.origin" in _swj and "carry-kabuk-v4" in _swj)
# MADDE 929: SW push gelince mesajı panelden çeker, bildirime dokununca paneli açar
kontrol("SW push + bildirim tıklaması", 'addEventListener("push"' in _swj and "api/bildirim/son" in _swj and "notificationclick" in _swj)
kontrol("bildirim aboneliği CSRF başlığı olmadan reddedilir", app.post("/api/bildirim/abone", json={"sub": {}}).status_code == 403)
kontrol("bilinmeyen bildirim yolu 404", app.post("/api/bildirim/x", json={}, headers={"X-Carry-Islem": "1"}).status_code == 404)
kontrol("bildirim son: boş kutu", app.get("/api/bildirim/son").get_json() == {"ok": True, "liste": []})
# MADDE 740: gömülü yazı tipi + dosyadan simge; CSP font-src 'self'; önbelleğe alınabilir
_f = app.get("/font/inter-latin.woff2")
kontrol("yazı tipi sunuluyor (woff2, önbelleklenir)", _f.status_code == 200 and _f.data[:4] == b"wOF2" and "no-store" not in _f.headers.get("Cache-Control", ""), _f.headers.get("Cache-Control"))
kontrol("izin verilmeyen font yolu 404", app.get("/font/..%2Fpanel.py").status_code == 404 and app.get("/font/x.woff2").status_code == 404)
kontrol("CSP font-src self", "font-src 'self'" in app.get("/").headers["Content-Security-Policy"])
kontrol("sayfa hâlâ önbelleğe ALINMAZ", app.get("/").headers.get("Cache-Control") == "no-store")
kontrol("SW yazı tipini kabuğa alır", "font/inter-latin.woff2" in _swj)
_sy2 = app.get("/").data
kontrol("sayfada ısı haritası, funding, yıllık takvim, tema", all(x in _sy2 for x in (b"isiHarita", b"fundSatir", b"yillik(", b"temaDegis", b"bugunEgri")))
# MADDE 732: anlık fiyat (tarayıcı -> Binance herkese açık akış)
_csp = app.get("/").headers["Content-Security-Policy"]
kontrol("CSP yalnız Binance herkese açık akışı / REST", "connect-src 'self' wss://fstream.binance.com https://fapi.binance.com https://demo-fapi.binance.com;" in _csp, _csp)
_sy = app.get("/").data
kontrol("sayfada markPrice akışı ve canlı hücre kimlikleri", b"@markPrice@1s" in _sy and b'id="t-${x[0]}"' in _sy and b"fapi/v1/klines" in _sy and b'id="gerc"' in _sy)

# MADDE 742: panel düzeltmeleri
# (a) getirinin ait olduğu gün: 00:05 UTC'de yazılan satır ÖNCEKİ günündür; kurulum satırı aynı gün, getirisiz
_z = lambda s: int(__import__("calendar").timegm(__import__("time").strptime(s, "%Y-%m-%d %H:%M")))
_d41 = [{"tarih": "2026-11-06", "zaman": _z("2026-11-06 20:22"), "ozkaynak": 1000.0, "gun_getiri": None,
         "gelir_24s": {"FUNDING_FEE": 5.0, "COMMISSION": -9.0}},
        {"tarih": "2026-11-07", "zaman": _z("2026-11-07 00:05"), "ozkaynak": 999.0, "gun_getiri": -0.001,
         "gelir_24s": {"FUNDING_FEE": 6.0, "COMMISSION": -9.6}},
        {"tarih": "2026-11-08", "zaman": _z("2026-11-08 00:05"), "ozkaynak": 1004.0, "gun_getiri": 0.005,
         "gelir_24s": {"FUNDING_FEE": 2.4, "COMMISSION": -2.4}}]
_o41 = panel.ozet(_d41)
kontrol("gün etiketi: 7 Kas 00:05 satırı = 6 Kas, 8 Kas satırı = 7 Kas", [s["tarih"] for s in _o41["seri"]] == ["2026-11-06", "2026-11-06", "2026-11-07"], [s["tarih"] for s in _o41["seri"]])
kontrol("son gün = 7 Kas +0,5%", _o41["son_gun_tarih"] == "2026-11-07" and _o41["bugun"] == 0.005 and _o41["gun_sayisi"] == 2, _o41)
_pay = (_z("2026-11-07 00:05") - _z("2026-11-06 20:22")) / 86400
kontrol("üst üste binen 24 sa pencereleri çift sayılmaz (oransal), ilk satır sayılmaz",
        abs(_o41["funding_top"] - (6.0 * _pay + 2.4)) < 1e-9 and abs(_o41["komisyon_top"] - (-9.6 * _pay - 2.4)) < 1e-9, (_o41["funding_top"], _o41["komisyon_top"]))
kontrol("7 / 30 gün: yeterli gün yoksa boş (yanıltmasın)", _o41["g7"] is None and _o41["g30"] is None and abs(_o41["dd"] + 0.001) < 1e-9)
_d41.append({"tarih": "2026-11-08", "zaman": _z("2026-11-08 09:00"), "ozkaynak": 1006.0, "gun_getiri": 0.002})   # gün içi elle çalıştırma
_o41 = panel.ozet(_d41)
kontrol("aynı güne düşen iki getiri tek günde birleşir", len(_o41["seri"]) == 4 and _o41["seri"][-1]["tarih"] == "2026-11-08"
        and abs(_o41["seri"][-2]["gun"] - 0.005) < 1e-12, [(s["tarih"], s["gun"]) for s in _o41["seri"]])
_d42 = [{"tarih": f"2026-10-{i+1:02d}", "zaman": _z(f"2026-10-{i+1:02d} 00:05"), "ozkaynak": 100.0, "gun_getiri": None if i == 0 else 0.01} for i in range(9)]
_o42 = panel.ozet(_d42)
kontrol("7 gün: 8 günlük veride son 7 günün getirisi", abs(_o42["g7"] - (1.01 ** 7 - 1)) < 1e-9 and _o42["g30"] is None, _o42["g7"])
# (b) gün içi kitap eğrisi
_kl3 = tempfile.mkdtemp(); os.makedirs(os.path.join(_kl3, "defter"))
_gb = 1_794_009_600   # 2026-11-07 00:00 UTC
kontrol("gün eğrisi dosyası yoksa None", panel.gun_egri(_kl3, _gb + 3600) is None)
json.dump({"gun": "2026-11-07", "nok": [[_gb, 5000.0], [_gb + 300, 5001.5], [_gb + 600, 4999.0]]}, open(os.path.join(_kl3, "defter", "anlik_gun.json"), "w"))
_ge = panel.gun_egri(_kl3, _gb + 700)
kontrol("gün eğrisi: gün başına göre $ fark", _ge == {"bas": _gb, "ilk": _gb, "nok": [[_gb, 0.0], [_gb + 300, 1.5], [_gb + 600, -1.0]]}, _ge)
kontrol("başka günün dosyası kullanılmaz", panel.gun_egri(_kl3, _gb + 86400 + 60) is None)
open(os.path.join(_kl3, "defter", "anlik_gun.json"), "w").write("{bozuk")
kontrol("bozuk gün dosyası çökmez", panel.gun_egri(_kl3, _gb + 700) is None)
_sy3 = app.get("/").data.decode()
kontrol("bugün eğrisi kitaptan (gun_egri), açık pozisyonları 03:00'ten tutulmuş saymaz", "k.gun_egri" in _sy3 and "p.miktar * (f - N[0][1])" not in _sy3)
# (c) olaylar: her ERROR, kâr al, piyasa emri, dilim turu; tutulan stop günde bir
_kl4 = tempfile.mkdtemp()
open(os.path.join(_kl4, "carry_bot.log"), "w", encoding="utf-8").write(
    "2026-11-06 17:54:58,372 [ERROR] KÂR AL EMRİ KONULAMADI: 8/8 pozisyon KORUMASIZ (AUSDT)\n"
    "2026-11-06 18:14:45,801 [ERROR] TACUSDT ÇAPRAZ teminata alınamadı (APIError(code=-4067))\n"
    "2026-11-06 20:22:33,409 [INFO] KOŞULLU 24 SA STOP: AINUSDT 24 sa -60.2% ama piyasa +0.7% (eşik −3%) -> tutuluyor\n"
    "2026-11-06 20:58:06,956 [INFO] KOŞULLU 24 SA STOP: AINUSDT 24 sa -60.2% ama piyasa +0.7% (eşik −3%) -> tutuluyor\n"
    "2026-11-07 05:05:33,882 [WARNING] dolum kontrolü 2: 1 emir dolmadı - PİYASA emrine düşülüyor\n"
    "2026-11-07 05:06:00,000 [INFO] bakiye 2001.00 USDT | dilim 3/15 yenilendi | 12 pozisyon | LONG funding ort %-5/yıl\n"
    "2026-11-07 06:00:00,000 [INFO] KÂR AL doldu: AINUSDT - eski dilimlerden çıkarıldı\n"
    "2026-11-07 06:00:01,000 [INFO] MERDİVEN doldu (%50'i kapandı; long +%45 / short −%15): AINUSDT - hedefler küçültüldü\n"
    "2026-11-07 07:00:00,000 [INFO] evren: 30 sembol\n")
_t4 = [o["tur"] for o in panel.olaylar(_kl4)]
kontrol("olaylar: ERROR satırları, kâr al, piyasa emri, dilim turu; tutulan stop günde bir",
        _t4 == ["tp", "tp", "tur", "uyari", "stop_tut", "hata", "hata"], _t4)
# (d) ayar kartı: koşullu stopun coin eşiği
open(os.path.join(kl, ".env"), "a").write("CARRY_LONG_24S=0.40\n")
open(os.path.join(kl, "carry_bot.log"), "a").write(
    "2026-11-06 20:50:17,342 [INFO] önerilen ayar etkin: profil T7K · gross 1.15x · koşullu stop 0.03 (kitap 2000.04 $)\n"
    "2026-11-06 20:50:18,347 [INFO] carry_bot başladı | mod=demo | 4+4 bacak | 15 dilim | gross 1.15x | akış 20%\n")
_ay = panel.veri([kl], servis=False)["kurulumlar"][0]["ayar"]
kontrol("ayarda koşullu stopun coin eşiği (.env)", _ay["coin_esik"] == 0.40 and _ay["stop"] == 0.03, _ay)
kontrol("ayar kartı stopu açık yazar ('koşullu stop %3' değil)", ("stop: coin −%" in _sy3 or "stop: coin −\\u2060%" in _sy3) and "koşullu stop %${" not in _sy3)

# MADDE 743: haftalık log rotasyonu (copytruncate) sonrası ayar ve olaylar kaybolmaz
import gzip
_kl5 = tempfile.mkdtemp()
_eski = ("2026-11-06 20:50:17,342 [INFO] önerilen ayar etkin: profil T7K · gross 1.15x · koşullu stop 0.03 (kitap 2000.04 $)\n"
         "2026-11-06 20:50:18,347 [INFO] carry_bot başladı | mod=demo | 4+4 bacak | 15 dilim | gross 1.15x | akış 20%\n"
         "2026-11-07 21:18:00,000 [INFO] KÂR AL doldu: AUSDT - eski dilimlerden çıkarıldı\n")
with gzip.open(os.path.join(_kl5, "carry_bot.log.1.gz"), "wt", encoding="utf-8") as f:
    f.write(_eski)
open(os.path.join(_kl5, "carry_bot.log"), "w").write("")   # rotasyon: güncel dosya boşaltıldı
kontrol("rotasyon sonrası etkin ayar .1.gz'den", panel.etkin_ayar(_kl5) == {"profil": "T7K", "gross": 1.15, "stop": 0.03, "onerilen": True}, panel.etkin_ayar(_kl5))
open(os.path.join(_kl5, "carry_bot.log"), "w").write("2026-11-08 00:05:00,000 [ERROR] tur başarısız: x\n")
kontrol("rotasyon sonrası olaylar: eski + yeni dosya", [o["tur"] for o in panel.olaylar(_kl5)] == ["hata", "tp", "basla", "ayar"], [o["tur"] for o in panel.olaylar(_kl5)])
os.remove(os.path.join(_kl5, "carry_bot.log.1.gz")); open(os.path.join(_kl5, "carry_bot.log.1"), "w").write(_eski)
kontrol("sıkıştırılmamış .1 de okunur", panel.etkin_ayar(_kl5)["gross"] == 1.15)
kontrol("son_bayt sınırı eski dosyaya da uygulanır", len("\n".join(panel.log_satirlari(_kl5, 120))) <= 121)
kontrol("hiç log yoksa None", panel.log_satirlari(tempfile.mkdtemp(), 1000) is None)
kontrol("bugün grafiğinde en küçük dikey aralık", "minAralik" in app.get("/").data.decode())

# MADDE 744: döküm satırında "gerçek oranlarla olsaydı"
_dk7 = [{"tarih": "2026-11-06", "zaman": 100, "ozkaynak": 5000.0, "kitap": 2000.0, "sermaye_olcek": 0.4}]
_an7 = {"ozkaynak": 5001.0, "kitap": 2000.4, "gelir_bas": {"bas": 100, "son": 300, "FUNDING_FEE": 0.1786},
        "gercek_funding": {"bas": 100, "toplam": 0.3953, "son": 300}}
kontrol("döküm: gerçek oranlı funding", panel.hesap_ozet(_dk7, _an7)["dokum"].get("funding_gercek") == 0.4, panel.hesap_ozet(_dk7, _an7)["dokum"])
_an7["gercek_funding"]["bas"] = 99
kontrol("başlangıç farklıysa gerçek oranlı satır yok", "funding_gercek" not in panel.hesap_ozet(_dk7, _an7)["dokum"])
_an7.pop("gercek_funding")
kontrol("canlı hesapta (satır yok) döküm yine çalışır", "funding_gercek" not in panel.hesap_ozet(_dk7, _an7)["dokum"])
kontrol("sayfada gerçek oran satırı, toplama girmez", "gerçek Binance oranlarıyla olsaydı" in app.get("/").data.decode() and "Toplama girmez" in app.get("/").data.decode())

# MADDE 745: olaylarda işlemler (emir defteri + pozisyon geçmişi), salt okunur
import defter_db as _DB, sqlite3 as _sq, time as _tm
_k745 = os.path.join(tmp, "carry-i1"); os.makedirs(os.path.join(_k745, "defter")); _db745 = os.path.join(_k745, "defter", "carry.db")
_t = _tm.time() - 3600
_DB.emir_kaydet("GIRIS", "CYBERUSDT", "BUY", 55.8, db=_db745, simdi=_t, oid="1")
_DB.emir_kaydet("PIYASA_YEDEK", "ONEUSDT", "SELL", 1500, db=_db745, simdi=_t + 60, oid="2")
_DB.emir_kaydet("GIRIS", "HYPEUSDT", "SELL", 1, db=_db745, simdi=_tm.time() - 200, oid="3")
_c = _sq.connect(_db745)
_c.execute("UPDATE emir SET durum='FILLED', dolan=55.8, ort_fiyat=0.3103, maker_adet=55.8, komisyon=0.003 WHERE oid='1'")
_c.execute("UPDATE emir SET durum='FILLED', dolan=1500, ort_fiyat=0.0115, maker_adet=0, komisyon=0.007 WHERE oid='2'"); _c.commit(); _c.close()
json.dump({"s": {"CYBERUSDT": [[int(_t) - 86400, 159.1, 0.3458], [int(_t) + 300, 214.9, 0.3365]]}},
          open(os.path.join(_k745, "defter", "anlik_poz.json"), "w"))
_i = panel.islemler(_k745)
_cy = [x for x in _i["liste"] if x["sembol"] == "CYBER"][0]; _on = [x for x in _i["liste"] if x["sembol"] == "ONE"][0]
kontrol("işlem: dolum fiyatı / adet / maker", _cy["fiyat"] == 0.3103 and _cy["adet"] == 55.8 and _cy["maker"] is True and _on["maker"] is False)
kontrol("işlem: SONRAKİ görüntüden ortalama ve pozisyon", _cy["ort_sonra"] == 0.3365 and _cy["poz_sonra"] == 214.9, _cy)
kontrol("işlem: geçmişi olmayan coinde ortalama yok (hata yok)", "ort_sonra" not in _on)
kontrol("işlem: eşlenmemiş emir 'bekleyen' sayılır, listede yok", _i["bekleyen"] == 1 and len(_i["liste"]) == 2, _i)
json.dump({"s": {"CYBERUSDT": [[int(_t) + 5000, 214.9, 0.3365]]}}, open(os.path.join(_k745, "defter", "anlik_poz.json"), "w"))
_cy2 = [x for x in panel.islemler(_k745)["liste"] if x["sembol"] == "CYBER"][0]
kontrol("işlem: geç görüntü (kayıt başlamadan önceki işlem) ortalama GÖSTERMEZ", "ort_sonra" not in _cy2 and _cy2.get("kayit_yok"), _cy2)
kontrol("işlem: yeni → eski sıralı", _i["liste"][0]["sembol"] == "ONE")
kontrol("işlem: veritabanı yoksa boş", panel.islemler(os.path.join(tmp, "yok")) == {"liste": [], "bekleyen": 0})
kontrol("sayfada işlem tablosu", "islemTablo" in app.get("/").data.decode())

# MADDE 746: funding sonrası hızlı yenileme
_sy6 = app.get("/").data.decode()
kontrol("funding anı geçince veri hemen yeniden istenir", "function fundTakip(" in _sy6 and "fundTakip();" in _sy6)
_tm = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy", "carry-anlik-funding.timer")).read()
kontrol("funding sonrası ek zamanlayıcı anlık servisi çalıştırır", "Unit=carry-anlik.service" in _tm and "*:00:40 UTC" in _tm)
kontrol("kurulum betiği ek zamanlayıcıyı kurar", "carry-anlik-funding.timer" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy", "sunucu_kur.sh")).read())

# MADDE 748: sayaç tahmini yalnız o saatte ödeyenler; demoda demo hesap satırı
_sy8 = app.get("/").data.decode()
kontrol("funding tahmini yalnız sıradaki saatte ödeyen pozisyonlar", "Math.abs(F.T - T) < 60e3" in _sy8)
kontrol("demoda demo hesabın sıradaki funding satırı", "demo hesap: " in _sy8 and "k.demo_funding" in _sy8)
json.dump({"zaman": int(__import__("time").time()) - 30, "pozisyonlar": {"BUSDT": {"yon": "S", "usd": 50, "miktar": -5, "giris": 10, "isaret": 10}},
           "gerceklesmemis_top": 0, "demo_funding": {"T": 1800003600, "tahmin": 0.12, "n": 3}}, open(os.path.join(kl, "defter", "anlik.json"), "w"))
kontrol("panel verisinde demo funding", panel.veri([kl], servis=False)["kurulumlar"][0].get("demo_funding", {}).get("n") == 3)
os.remove(os.path.join(kl, "defter", "anlik.json"))

# MADDE 749: funding ödemeleri olaylarda
_kl9 = tempfile.mkdtemp(); os.makedirs(os.path.join(_kl9, "defter"))
_n9 = 1_794_225_600
json.dump({"d": {str(_n9 * 1000): {"AUSDT": 0.1, "BUSDT": -0.07}}, "g": {str(_n9 * 1000): {"AUSDT": 0.12, "BUSDT": 0.001}, str((_n9 + 3600) * 1000): {"HUSDT": 0.1}}},
          open(os.path.join(_kl9, "defter", "funding_olay.json"), "w"))
_f9 = panel.fundingler(_kl9, simdi=_n9 + 7200)
kontrol("fundingler: ödeme anı başına demo + gerçek, yeniden eskiye", len(_f9) == 2 and _f9[0]["demo"] is None and _f9[0]["gercek"] == 0.1
        and abs(_f9[1]["demo"] - 0.03) < 1e-9 and _f9[1]["demo_n"] == 2 and _f9[1]["gercek_n"] == 2 and _f9[1]["coin"][0]["s"] == "A", _f9)
kontrol("fundingler: 7 günden eski gösterilmez", panel.fundingler(_kl9, simdi=_n9 + 8 * 86400) == [])
kontrol("fundingler: dosya yoksa boş", panel.fundingler(tempfile.mkdtemp()) == [])
kontrol("sayfada funding olayı ve coin tablosu", "fonTablo(o)" in app.get("/").data.decode() and "funding ödemesi" in app.get("/").data.decode())

# MADDE 750: olaylarda kısmi / tam kapanışların gerçekleşen kârı
_kk = panel.kapanis_kar
kontrol("kapanış: short küçültme (HYPE örneği, Binance realizedPnl 0,7833)",
        _kk("BUY", 0.22, 73.527, [0, -2.14, 77.08740654205], [1, -1.92, 77.08740654205]) == {"kapanan": 0.22, "kapanis_kar": 0.7833, "tam": False})
kontrol("kapanış: önceki görüntü yoksa küçültmede sonraki ortalama", _kk("BUY", 0.22, 73.527, None, [1, -1.92, 77.08740654205])["kapanis_kar"] == 0.7833)
kontrol("kapanış: long tam kapanış zararla", _kk("SELL", 10, 0.9, [0, 10, 1.0], [1, 0, 0]) == {"kapanan": 10, "kapanis_kar": -1.0, "tam": True})
kontrol("kapanış: yön değişiminde yalnız eski pozisyon kadar", _kk("BUY", 15, 0.9, [0, -10, 1.0], [1, 5, 0.9]) == {"kapanan": 10, "kapanis_kar": 1.0, "tam": True})
kontrol("kapanış: aynı yönde ekleme kapanış değil", _kk("BUY", 5, 1, [0, 10, 1.0], [1, 15, 1.0]) is None)
kontrol("kapanış: pozisyon bilinmiyorsa yok", _kk("SELL", 5, 1, None, None) is None and _kk("BUY", 5, 1, None, [1, 0, 0]) is None)
_k750 = os.path.join(tmp, "carry-i2"); os.makedirs(os.path.join(_k750, "defter")); _db750 = os.path.join(_k750, "defter", "carry.db")
_t5 = __import__("time").time() - 3600
_DB.emir_kaydet("PIYASA_YEDEK", "HYPEUSDT", "BUY", 0.22, db=_db750, simdi=_t5, oid="9")
_DB.emir_kaydet("TP", "ADAUSDT", "BUY", 96, db=_db750, simdi=_t5 - 600, oid="8")
_DB.emir_kaydet("GIRIS", "ADAUSDT", "BUY", 50, db=_db750, simdi=_t5 - 300, oid="7")
_c = _sq.connect(_db750)
for _o, _a, _f in (("9", 0.22, 73.527), ("8", 96, 0.1755), ("7", 50, 0.17)):
    _c.execute("UPDATE emir SET durum='FILLED', dolan=?, ort_fiyat=? WHERE oid=?", (_a, _f, _o))
_c.commit(); _c.close()
json.dump({"s": {"HYPEUSDT": [[int(_t5) - 9000, -2.14, 77.08740654205], [int(_t5) + 120, -1.92, 77.08740654205]],
                 "ADAUSDT": [[int(_t5) - 9000, -96.0, 0.1837], [int(_t5) + 120, 50.0, 0.17]]}},
          open(os.path.join(_k750, "defter", "anlik_poz.json"), "w"))
_l5 = {x["sembol"] + x["tur"]: x for x in panel.islemler(_k750)["liste"]}
kontrol("işlem listesinde kısmi kapanış kârı", _l5["HYPEpiyasa"].get("kapanis_kar") == 0.7833 and _l5["HYPEpiyasa"]["tam"] is False, _l5)
kontrol("görüntüden sonraki İLK dolum kapanışı doğru (tam)", _l5["ADAkâr al"].get("kapanis_kar") == 0.7872 and _l5["ADAkâr al"]["tam"] is True, _l5)
kontrol("arada başka dolum varsa eski görüntüyle kâr UYDURULMAZ", "kapanis_kar" not in _l5["ADAlimit"], _l5)
kontrol("sayfada kapanış satırı", 'kapanış ${isaretli(top)}' in app.get("/").data.decode())

# MADDE 748: gerçek funding görünümü — kitap / kâr farkı, gün kırılımı olan gün düzeltilir, olmayan dokunulmaz
_k8 = os.path.join(tmp, "carry-g8"); os.makedirs(os.path.join(_k8, "defter"))
_d8 = [{"tarih": "2026-11-07", "zaman": 1794268800 + 300, "ozkaynak": 5000.0, "sermaye_olcek": 0.4, "kitap": 2000.0, "gun_getiri": None},
       {"tarih": "2026-11-08", "zaman": 1794355200 + 300, "ozkaynak": 4990.0, "sermaye_olcek": 0.4, "kitap": 1996.0, "gun_getiri": -0.005,
        "gelir_24s": {"FUNDING_FEE": -0.40}},
       {"tarih": "2026-11-09", "zaman": 1794441600 + 300, "ozkaynak": 4980.0, "sermaye_olcek": 0.4, "kitap": 1992.0, "gun_getiri": -0.005,
        "gelir_24s": {"FUNDING_FEE": -0.20}}]
json.dump({"gun": {panel.gun_etiketi(_d8[2]): 0.60}}, open(os.path.join(_k8, "defter", "gercek_funding.json"), "w"))
_o8 = {"dokum": {"funding": -0.60, "funding_gercek": 1.00}, "kitap_canli": 1990.0, "kar_usd": -10.0, "kitap_bas": 2000.0}
_g8 = panel.gercek_gorunum(_d8, _o8, _k8)
kontrol("gerçek: kitap ve kâr = demo + (gerçek − demo funding)", _g8["kitap_canli"] == 1991.6 and _g8["kar_usd"] == -8.4 and _g8["fark"] == 1.6, _g8)
_gs = [s_["gun"] for s_ in _g8["seri"] if s_["gun"] is not None]
kontrol("gerçek: kırılımı olan gün düzeltilir (−0,5% + (0,60+0,20)/1996), olmayana kalan fark dağıtılır (madde 759)",
        abs(_gs[0] - (-0.005 + 0.80 / 2000.0)) < 1e-9 and abs(_gs[1] - (-0.005 + 0.80 / 1996.0)) < 1e-9
        and _g8["duzeltilen"] == 1 and _g8["duzeltilmeyen"] == 1, (_gs, _g8))
kontrol("gerçek: gün zinciri kitapla tutarlı (son gün sonu + bugün farkı = canlı kitap)", abs(_g8["seri"][-1]["kitap"] - 1981.6) < 1e-6 and abs(_g8["kitap_canli"] - _g8["seri"][-1]["kitap"] - (1990.0 - 1980.0)) < 1e-6, _g8["seri"][-1])
kontrol("gerçek: veri yoksa None", panel.gercek_gorunum(_d8, {"dokum": {"funding": 1}}, _k8) is None)
_html = app.get("/").data.decode()
kontrol("madde 784: sayfada canlı funding etiketi, demo seçici YOK", "canlı funding" in _html and "fgSec" not in _html and "const FG = true" in _html)

# MADDE 753: başlangıç kesimi, stop durumu, coin bazında özet, karar fiyatına göre kayma, sayfa öğeleri
_dfk = [{"tarih": "2026-11-06", "zaman": 1793996574}]
_ilk = panel._yerel(1793996574).strftime("%Y-%m-%d %H:%M")
_ol = [{"zaman": "2026-10-11 05:06", "tur": "basla"}, {"zaman": _ilk[:11] + "00:00", "tur": "basla"}, {"zaman": "2026-12-01 00:00", "tur": "basla"}]
kontrol("başlangıç: defterden önceki SON başlama olayı", panel.baslangic_kesim(_dfk, _ol) == _ilk[:11] + "00:00", panel.baslangic_kesim(_dfk, _ol))
kontrol("başlangıç: başlama olayı yoksa defterin ilk satırı", panel.baslangic_kesim(_dfk, []) == _ilk)
kontrol("başlangıç: defter yoksa None", panel.baslangic_kesim([], _ol) is None)
_k53 = os.path.join(tmp, "carry-753"); os.makedirs(os.path.join(_k53, "defter"))
json.dump({"zaman": 1000, "medyan": -0.05, "piyasa_sart": True, "coin": {"AKEUSDT": -0.42}}, open(os.path.join(_k53, "defter", "stop_durum.json"), "w"))
_st = panel.stop_oku(_k53, simdi=1000 + 60)
kontrol("stop: dosya okunur, USDT soneki atılır, taze", _st["coin"] == {"AKE": -0.42} and _st["bayat"] is False, _st)
kontrol("stop: 3 saatten eski = bayat", panel.stop_oku(_k53, simdi=1000 + 4 * 3600)["bayat"] is True)
kontrol("stop: dosya yoksa None", panel.stop_oku(os.path.join(tmp, "yok")) is None)
json.dump({"coin": {"AKEUSDT": {"REALIZED_PNL": -5.26, "FUNDING_FEE": 0.1, "COMMISSION": -0.02}, "HYPEUSDT": {"REALIZED_PNL": 3.0}}},
          open(os.path.join(_k53, "defter", "gelir_birikim.json"), "w"))
_co = panel.coin_ozet(_k53, {"pozisyonlar": {"AKEUSDT": {"gerceklesmemis": -28.0, "yon": "L"}, "ZECUSDT": {"gerceklesmemis": -15.0, "yon": "L"}}})
kontrol("coin özeti: kapanan + funding + komisyon + açık, en kötüden",
        [x["s"] for x in _co] == ["AKE", "ZEC", "HYPE"] and _co[0]["toplam"] == -33.18 and _co[1]["toplam"] == -15.0 and _co[2]["yon"] is None, _co)
kontrol("coin özeti: kayıt yoksa None", panel.coin_ozet(os.path.join(tmp, "yok"), None) is None)
json.dump({"coin": {"AKEUSDT": 0.5, "INITUSDT": 2.0}}, open(os.path.join(_k53, "defter", "gercek_funding.json"), "w"))
_cg = {x["s"]: x for x in panel.coin_ozet(_k53, {"pozisyonlar": {"AKEUSDT": {"gerceklesmemis": -28.0, "yon": "L"}}})}
kontrol("madde 784: coin özeti funding'i GERÇEK oranlı (demo ayrı alanda), toplam ona göre",
        _cg["AKE"]["funding"] == 0.5 and _cg["AKE"]["funding_demo"] == 0.1 and abs(_cg["AKE"]["toplam"] - (-5.26 + 0.5 - 0.02 - 28.0)) < 1e-9
        and _cg["INIT"]["funding"] == 2.0 and _cg["HYPE"]["funding"] == 0.0, _cg)
os.remove(os.path.join(_k53, "defter", "gercek_funding.json"))
kontrol("madde 830: elle kaydı yokken hiçbir coinde elle işareti yok", not any(x.get("elle") for x in panel.coin_ozet(_k53, None)))
json.dump({"elle": {"AKEUSDT": {"t": 1}}, "birakilan": {}}, open(os.path.join(_k53, "carry_elle.json"), "w"))
_ce = {x["s"]: x for x in panel.coin_ozet(_k53, {"pozisyonlar": {"AKEUSDT": {"gerceklesmemis": -28.0, "yon": "S"}}})}
kontrol("madde 830: elle yönetilen coin işaretli, toplam birleşik hesapta aynı formülle",
        _ce["AKE"].get("elle") is True and "elle" not in _ce["HYPE"]
        and abs(_ce["AKE"]["toplam"] - (_ce["AKE"]["kapanan"] + _ce["AKE"]["funding"] + _ce["AKE"]["komisyon"] + _ce["AKE"]["acik"])) < 1e-9, _ce)
kontrol("madde 830: sayfa elle rozetini çiziyor", "✋ elle" in panel.SAYFA)
os.remove(os.path.join(_k53, "carry_elle.json"))
_db53 = os.path.join(_k53, "defter", "carry.db"); _t53 = __import__("time").time() - 3600
_DB.emir_kaydet("GIRIS", "KOMAUSDT", "BUY", 100, db=_db53, simdi=_t53, oid="a", ref=1.0)
_DB.emir_kaydet("PIYASA_YEDEK", "KOMAUSDT", "BUY", 100, db=_db53, simdi=_t53 + 370, oid="b", ref=1.0)
_DB.emir_kaydet("GIRIS", "ONEUSDT", "SELL", 300, db=_db53, simdi=_t53 + 5, oid="c", ref=1.0)
_c = _sq.connect(_db53)
_c.execute("UPDATE emir SET durum='FILLED', dolan=100, ort_fiyat=1.0023 WHERE oid='b'")
_c.execute("UPDATE emir SET durum='FILLED', dolan=300, ort_fiyat=1.0005 WHERE oid='c'"); _c.commit(); _c.close()
_kk = panel.karar_kayma(_k53)
kontrol("kayma: karar fiyatına göre, yol başına ve tutar ağırlıklı",
        _kk["piyasa"] == 23.0 and _kk["giris"] == -5.0 and _kk["n"] == 2 and abs(_kk["bp"] - round((23.0 * 100.23 - 5.0 * 300.15) / 400.38, 1)) < 0.11, _kk)
_sf5 = app.get("/").data.decode()
kontrol("sayfada: canlı gün, coin tablosu, stop durumu, saatlik funding, post-only, hashchange",
        all(x in _sf5 for x in ("seriCanli", "coinTablo", "stopDurum", "Saatlik funding", "postonly", "hashchange", "TOPLAM kayma")))

# MADDE 754: mobil tasarım — sıkı pozisyon listesi, ölçülerek sığdırılan ısı haritası, sade olay metinleri
_sf6 = app.get("/").data.decode()
kontrol("sayfada mobil liste, harita sığdırma, sade olay metni",
        all(x in _sf6 for x in ("satirIc", "pozAc", "isiSigdir", "MOBIL()", "emir limitte dolmadı", ".sat .ust")))

# MADDE 756: sade geçmiş (büyük toplam, dönem seçici, günlük çubuklar, gün listesi; eski ayrıntılar kapalı bölümde)
_sf7 = app.get("/").data.decode()
kontrol("sayfada sade geçmiş ve ayrıntılar bölümü", all(x in _sf7 for x in ("gecmisSade", "gecGunler", "gecDonem", "Ayrıntılar", ".gcub")))

# MADDE 757: D tasarımı — durum cümlesi, dikkat kartları, filtreli pozisyon listesi + alt sayfa, filtreli olaylar, simgeli menü
_sf8 = app.get("/").data.decode()
kontrol("sayfada D tasarımı öğeleri", all(x in _sf8 for x in ("durumCumle", "dikkatler", "nerdenHtml", "sheetAc", "satirD", "pozFiltre", "olayFiltre", "NAV_SVG", 'id="sheet"', 'id="gsade"')))

# MADDE 759: tek "bugün" hesabı (Özet = Geçmiş), dünün kaydı yazılmadan önce dün ayrı gün
_sf9 = app.get("/").data.decode()
kontrol("sayfada tek bugün hesabı", "function bugunKZ" in _sf9 and "kesinlesiyor" in _sf9 and "B.dunEk" in _sf9)

# MADDE 787: çıkış takvimi — dilim j, (j − sira) mod N tur sonra yenilenir; short ara dengelemesi adim'ın katlarında
_k87 = tempfile.mkdtemp()
json.dump({"sira": 3, "dilimler": {"3": {"AUSDT": 10.0, "XUSDT": -20.0}, "4": {"AUSDT": 10.0}, "10": {"AUSDT": 20.0}, "1": {"XUSDT": -20.0}},
           "dilim_fiyat": {"3": {"AUSDT": 1.0, "XUSDT": 2.0}, "4": {"AUSDT": 1.0}, "10": {"AUSDT": 2.0}, "1": {"XUSDT": 2.0}}},
          open(os.path.join(_k87, "carry_dilimler.json"), "w"))
_c = panel.cikis_takvimi(_k87, {"CARRY_N_DILIM": "15", "CARRY_REBALANCE_H": "120", "CARRY_SHORT_ARA_SAAT": "40"}, {"zaman": 1000})
kontrol("çıkış takvimi: long k = (j − sira) mod N, pay adet oranı", [(x["k"], x["zaman"], x["pay"]) for x in _c["AUSDT"]] == [(0, 1000, 0.3333), (1, 1000 + 8 * 3600, 0.3333),
                                                                                 (7, 1000 + 7 * 8 * 3600, 0.3333)], _c["AUSDT"])
kontrol("çıkış takvimi: giriş fiyatı ve alış zamanı (long 15 tur, short 5 tur önce)", _c["AUSDT"][2]["giris"] == 2.0 and _c["AUSDT"][0]["alis"] == 1000 - 15 * 8 * 3600
        and _c["XUSDT"][1]["alis"] == 1000 + (3 - 5) * 8 * 3600, (_c["AUSDT"], _c["XUSDT"]))
kontrol("çıkış takvimi: short ara dengelemeyle (dilim 1 → 3 tur sonra sira 6, 6−1=5)", [x["k"] for x in _c["XUSDT"]] == [0, 3], _c["XUSDT"])
kontrol("çıkış takvimi: dosya yoksa None", panel.cikis_takvimi(tempfile.mkdtemp(), {}) is None)
kontrol("sayfada çıkış takvimi", "function cikisIc" in app.get("/").data.decode())
# MADDE 841: elle coin (kayıtta ya da panel işaretinde) çıkış süresi göstermez — bot dilimden çıkarmadan önce de
json.dump({"elle": {"XUSDT": {"t": 1}}}, open(os.path.join(_k87, "carry_elle.json"), "w"))
_v41 = panel.uygulama([_k87]).test_client().get("/api/veri").get_json()["kurulumlar"][0].get("cikis") or {}
kontrol("madde 841: elle coinin çıkış süresi yok, bot coininki duruyor", "XUSDT" not in _v41 and "AUSDT" in _v41, _v41)
os.remove(os.path.join(_k87, "carry_elle.json"))
os.makedirs(os.path.join(_k87, "defter"), exist_ok=True)
import time as _zm41; json.dump({"XUSDT": int(_zm41.time() * 1000)}, open(os.path.join(_k87, "defter", "carry_elle_panel.json"), "w"))
_v41 = panel.uygulama([_k87]).test_client().get("/api/veri").get_json()["kurulumlar"][0].get("cikis") or {}
kontrol("madde 841: panelden yeni alınan coin (yalnız panel işareti) de süre göstermez", "XUSDT" not in _v41 and "AUSDT" in _v41, _v41)
_s42 = app.get("/").data.decode()
kontrol("madde 842: elle coin ayrıntısında açıklama kutusu, satırda rozet, bot hedefi / süresi gizli",
        all(x in _s42 for x in ("function elleMi", "function elleKutu", "Bunu sen yönetiyorsun.", "elle ? elleKutu(s, p, f) : cikisIc(s, usd, k)",
                                 'kutu("Yöneten"', "✋ elle</span>`", "function ellePayHtml", "Senin aldığın", "İşlem geçmişi (", "stop yok</b>", "${elleKisa(x)}")))
kontrol("madde 844: elle pozisyonlar listeye kapının canlı yanıtıyla hemen eklenir",
        all(x in _s42 for x in ("function elleBirlestir", "VERI = gorunum(await r.json()); elleBirlestir();", "elle_canli: true")))
kontrol("madde 845: işlem kapısı durumu sayfa açılışında sorulur, elle coin ayrıntısı açılınca özet tazelenir",
        "islDurum().then(()=>{ if (ISL_DURUM && ISL_DURUM.acik" in _s42 and "BEKLEMEDEN, onunla aynı anda" in _s42 and "if (elleMi(k, s) && ISL_DURUM && ISL_DURUM.acik && Date.now() - (elleYukle.t||0) > 5e3) elleYukle();" in _s42)
_h790 = app.get("/").data.decode()
kontrol("madde 790: çıkış takvimi tur başına, 'yine seçilirse kalır' açıklaması, kademe + kâr al kutusu",
        "turun hepsini göster" in _h790 and "dilime bölündü" in _h790 and "dilim payı" in _h790 and "yine seçilirse" in _h790 and "Kademe · kâr al" in _h790 and "satılacak</span>" not in _h790)
kontrol("madde 790: panel CARRY_GIRIS_DILIM'i .env'den okur", "CARRY_GIRIS_DILIM" in open(panel.__file__, encoding="utf-8").read().split("def _env")[1].split("return d")[0])

# MADDE 828: zorunlu kapanış + yeniden açılışın gerçekleşen zararı, pozisyon açıkken "Açık"a taşınır
_kl8 = tempfile.mkdtemp(); os.makedirs(os.path.join(_kl8, "defter"))
_t8 = 1_795_000_000
json.dump({"t_acilis": _t8, "coin": {"AUSDT": {"r": -10.0, "adet": 100.0}, "BUSDT": {"r": 4.0, "adet": -50.0},
                                     "CUSDT": {"r": -3.0, "adet": 10.0}}}, open(os.path.join(_kl8, "defter", "devir_duzeltme.json"), "w"))
json.dump({"s": {"AUSDT": [[_t8 - 600, 100, 1.2], [_t8 + 300, 100, 1.0]],
                 "BUSDT": [[_t8 + 300, -50, 2.0], [_t8 + 900, -25, 2.0], [_t8 + 1800, -50, 2.1]],
                 "CUSDT": [[_t8 + 300, 10, 1.0], [_t8 + 900, 0, 0]]}}, open(os.path.join(_kl8, "defter", "anlik_poz.json"), "w"))
_an8 = {"pozisyonlar": {"AUSDT": {"miktar": 100, "giris": 1.0, "isaret": 1.1, "gerceklesmemis": 10.0, "kar_yuzde": 10.0},
                        "BUSDT": {"miktar": -50, "giris": 2.1, "isaret": 2.0, "gerceklesmemis": 5.0, "kar_yuzde": 4.76},
                        "CUSDT": {"miktar": 10, "giris": 1.0, "isaret": 1.0, "gerceklesmemis": 0.0}},
        "gerceklesmemis_top": 15.0}
_d8 = panel.devir_uygula(_kl8, _an8)
_pa = _an8["pozisyonlar"]["AUSDT"]
kontrol("devir: tam açık pozisyonda r Açık'a taşınır, giriş ≈ eski giriş (1,1)",
        _d8.get("AUSDT") == -10.0 and abs(_pa["giris"] - 1.1) < 1e-12 and _pa["gerceklesmemis"] == 0.0 and _pa["giris_borsa"] == 1.0, (_d8, _pa))
kontrol("devir: arada yarıya küçülen pozisyonda yalnız yarısı (sonradan büyüme diriltmez)", abs(_d8.get("BUSDT", 0) - 2.0) < 1e-12, _d8)
kontrol("devir: arada tamamen kapanan pozisyonda taşıma yok", "CUSDT" not in _d8, _d8)
kontrol("devir: gerçekleşmemiş toplam güncellendi", _an8["gerceklesmemis_top"] == round(15.0 - 10.0 + 2.0, 2), _an8["gerceklesmemis_top"])
kontrol("devir: dosya yoksa dokunmaz", panel.devir_uygula(tempfile.mkdtemp(), {"pozisyonlar": {"AUSDT": {"miktar": 1, "giris": 1}}}) == {})
kontrol("devir: veri() dökümde Kapanan'dan düşer", "devir_uygula(kl, an)" in open(panel.__file__, encoding="utf-8").read()
        and 'o["dokum"]["gerceklesen"] - sum(_devir.values())' in open(panel.__file__, encoding="utf-8").read())

_s48 = open(panel.__file__, encoding="utf-8").read()
kontrol("madde 848: coin penceresi ve pozisyon ayrıntısında 24 sa / 3 gün / hafta / ay / 3 ay özeti",
        all(x in _s48 for x in ("function donemHtml", '["3 gün", 72, "s"]', '["1 ay", 30, "g"]', "ISL.donAc ? donemHtml(I.s, f)", "SH_DON ? donemHtml(s, f)", "donemBoya(ISL.s)")))   # madde 869: pencerede katlı

_s49 = open(panel.__file__, encoding="utf-8").read()
kontrol("madde 849: elle pozisyon botun toplamlarına girmez, ayrı bölüm ve özet satırı",
        all(x in _s49 for x in ("def elle_ayir", "elle_ayir(o, an)", "PE = PT.filter(x=>elleMi(k, x[0]))", "function alsatSayfa",
                                 "if (elleMi(k, s)) continue;", "k.pozisyonlar[s].elle)")))

kontrol("madde 850: elle kartı muhasebeden (senin K/Z, devraldığın, botun payı sabit)",
        all(x in _s49 for x in ("const M = x.muhasebe;", "Botun payı", "botta kalıyor, sana geçmedi")))
kontrol("madde 851: ☰ menü, Bot / Al-Sat ayrı alanlar, bot listesine al-sat birleştirilmez",
        all(x in _s49 for x in ('id="hmb"', "function menuAc", "function alanSec", 'const SAYFA_BOT = [["ozet","Özet"],["poz","Pozisyonlar"],["gecmis","Geçmiş"],["olay","Olaylar"]]',
                                 'const SAYFA_AS = [["alsat","Pozisyonlarım"],["piyasa","Piyasa"],["asgecmis","Geçmiş"]]', 'sayfa=="alsat" ? alsatSayfa(k)',
                                 "return false;   // madde 851: al-sat kendi alanında")))

import tempfile as _tf51, json as _js51, os as _os51
_d51 = _tf51.mkdtemp(); _os51.makedirs(_os51.path.join(_d51, "defter"))
_js51.dump({"coin": {"BUSDT": {"giris": 0.5, "adet": -100}, "CUSDT": {"giris": 1.0, "adet": 10}}}, open(_os51.path.join(_d51, "defter", "giris_duzeltme.json"), "w"))
_an51 = {"gerceklesmemis_top": -15.0, "pozisyonlar": {"BUSDT": {"miktar": -100.0, "giris": 0.6, "isaret": 0.7, "gerceklesmemis": -10.0},
                                                    "CUSDT": {"miktar": 12.0, "giris": 0.9, "isaret": 1.1, "gerceklesmemis": 2.4}}}
_o51 = panel.giris_duzelt(_d51, _an51)
kontrol("madde 852: Al-Sat geçmiş sekmesi (eğri + günlük çubuk + gün tablosu, /api/islem/gecmis)",
        all(x in _s49 for x in ("function asGecmisSayfa", "function asEgri", '@app.get("/api/islem/gecmis")', 'islIstek("gecmis")')))
kontrol("madde 855/868: Al-Sat geçmişi bottakiyle aynı bileşenler (hafta/ay/tümü, takvim, son 1 yıl) + coinler kart listesi, ayrıntılar katlı",
        all(x in _s49 for x in ("function asK(A)", "ust: gecmisSade(K)", "tak: takvim(K)", "${yillik(asK(A || AS_GEC))}", "coin: asCoinListe(A.coin_ozet || [])",
                                 "function asCoinListe(C)", "olayAc('asay')", 'k._baslik || "Geçmiş"')))
kontrol("madde 857: Al-Sat geçmişi canlı (işaret akışıyla açık K/Z; yalnız değişen bölümler 2 sn'de bir)",
        all(x in _s49 for x in ("function asGecmisCanliVeri", "function asGecmisCanli", "asGecmisCanli();   // madde 857", 'id="as-coin"')))
kontrol("madde 853: coin penceresinde fiyat hemen (REST) + coinin kendi akışı, kapanınca kapanır",
        all(x in _s49 for x in ("function islFiyatGetir", "fapi/v1/ticker/24hr?symbol=", "market/stream?streams=${s.toLowerCase()}@ticker",
                                 "islFiyatGetir(s); islAkisBagla(s);", "function islKapat(){ islAkisKapat();")))
kontrol("madde 857: 'taşımadan önce' bilgisi Al-Sat'tan kaldırıldı (kafa karıştırıyordu)",
        all(x not in _s49 for x in ("taşımadan önce kesinleşen", "const On = E.onceki", "Elle toplamı")))
kontrol("madde 856: Al-Sat canlı K/Z (işaret akışı, yerinde güncelleme), Al-Sat'ta 60 sn yenilemesi sayfayı baştan çizmez",
        all(x in _s49 for x in ("function asAkisBagla", "@markPrice@1s", "const asKz = x =>", "asCanliBoya();   // madde 856", 'id="askz-${x.sembol}"',
                                 'if (ilk || ALAN != "alsat" || ISL) ciz();')))
kontrol("madde 851: giriş düzeltmesi — botun kendi girişi (−100 @ 0,5 → açık −20, −10 taşındı), adet değişen coine dokunulmaz",
        abs(_an51["pozisyonlar"]["BUSDT"]["giris"] - 0.5) < 1e-12 and abs(_an51["pozisyonlar"]["BUSDT"]["gerceklesmemis"] + 20) < 1e-9
        and _o51 == {"BUSDT": -10.0} and _an51["pozisyonlar"]["CUSDT"]["giris"] == 0.9 and abs(_an51["gerceklesmemis_top"] + 25) < 1e-9)

kontrol("madde 884: toplu stop — mevcut TP korunur (tp gönderilir), PIN + basılı tut, yanlış PIN'de durur, yeni uç yok",
        all(x in _s49 for x in ("function tsAc()", 'islIstek("tpsl", {sembol: x.sembol, tp: x.tp || "", sl: tsStop(x), pin: TS.pin})',
                                 "onpointerdown=\"tsTutBasla(event)\"", "/PIN/i.test(d.hata||\"\")", 'onclick="tsAc()"')))

kontrol("madde 887: ağ hatası yakalanır — islIstek fırlatmaz, emirde 'gitmiş olabilir' der, Al-Sat son veriyi tutar",
        all(x in _s49 for x in ("return {ok:false, ag:true, hata:", "İşlem gitmiş olabilir", "ELLE_OZ.baglanti = d.hata", "ab.abort()")))

print(f"\n{'HEPSİ GEÇTİ' if _h == 0 else f'{_h} HATA'}")
sys.exit(1 if _h else 0)

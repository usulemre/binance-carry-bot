# -*- coding: utf-8 -*-
"""MADDE 930 testleri: sunucu fiyat alarmı, kademeli risk uyarıları (zarar / hesap / likidasyon / funding / hızlı hareket),
taban mantığı, kapanan pozisyon temizliği, panel eşitlemesi (doğrulama, çalan alarm geri gelmez, eşik değişince taban)."""
import os
import sys
import tempfile

import alsat_izci as az

gecen = basarisiz = 0


def kontrol(ad, sart, ek=""):
    global gecen, basarisiz
    if sart:
        gecen += 1; print(f"  [OK]   {ad}")
    else:
        basarisiz += 1; print(f"  [HATA] {ad} {ek}")


yol = os.path.join(tempfile.mkdtemp(), "uyari.json")
B = []
F = {"FIGHTUSDT": (0.0130, 0.0001), "EULUSDT": (1.17, -0.008)}
P = [{"s": "FIGHTUSDT", "adet": -1000.0, "giris": 0.0130, "lik": 0.0260}]
saat = [1_000_000.0]
iz = az.Izci(yol, lambda: F, lambda: P, lambda: {"EULUSDT": 1}, lambda m, a: B.append((m, a)), saat=lambda: saat[0])

# 1. eşitleme / doğrulama
g = az.ayar_guncelle(yol, {"alarmlar": [{"id": "a1", "s": "FIGHTUSDT", "f": 0.0140, "yon": 1}, {"id": "x", "s": "../etc", "f": 1, "yon": 1},
                                        {"id": "y", "s": "EULUSDT", "f": -1, "yon": 1}, {"id": "a2", "s": "EULUSDT", "f": 1.0, "yon": -1}]})
kontrol("geçersiz alarmlar atılır", [a["id"] for a in g["alarmlar"]] == ["a1", "a2"] and g["rev"] == 1, g)
g = az.ayar_guncelle(yol, {"ru": {"kz": "abc", "lik": -5, "fon": 2, "acik": 1, "bilinmeyen": 9}})
kontrol("eşik doğrulama (bozuk / negatif yok sayılır)", g["ru"]["kz"] == 250 and g["ru"]["lik"] == 50 and g["ru"]["fon"] == 2 and "bilinmeyen" not in g["ru"])

# 2. ilk tur: taban, uyarı yok
kontrol("ilk tur sessiz (alarm geçilmedi, risk taban)", iz.tur() == {"alarm": 0, "risk": 0} and not B, B)

# 3. fiyat alarmı
F["FIGHTUSDT"] = (0.0141, 0.0001)
r = iz.tur()
kontrol("yukarı alarm çalar, silinir, çalanlara girer", r["alarm"] == 1 and any("FIGHT yükseldi" in m for m, _ in B) and
        [a["id"] for a in az.oku(yol)["alarmlar"]] == ["a2"] and az.oku(yol)["calanlar"][0]["id"] == "a1", B)
g = az.ayar_guncelle(yol, {"alarmlar": [{"id": "a1", "s": "FIGHTUSDT", "f": 0.0140, "yon": 1}, {"id": "a2", "s": "EULUSDT", "f": 1.0, "yon": -1}]})
kontrol("çalmış alarm eski panel listesiyle geri gelmez", [a["id"] for a in g["alarmlar"]] == ["a2"])
g = az.ayar_guncelle(yol, {"alarmlar": [], "calanlar_ek": [{"id": "a2", "s": "EULUSDT", "f": 1.0, "yon": -1, "p": 0.99}]})
kontrol("panelde çalan alarm sunucuya bildirilir (tekrar çalmaz)", g["alarmlar"] == [] and g["calanlar"][0]["id"] == "a2")

# 4. zarar kademesi: short 1000 adet, fiyat yükselir
B.clear(); P[0]["adet"] = -100000.0; F["FIGHTUSDT"] = (0.0130, 0.0001); iz.gecmis.clear()
az.ayar_guncelle(yol, {"ru": {"kz": 250, "hesap": 1000, "lik": 50, "fon": 3, "hiz": 10}})   # taban sıfırlanır
iz.tur(); B.clear()
saat[0] += 3600; F["FIGHTUSDT"] = (0.0156, 0.0001)   # −260 $
iz.tur()
kontrol("pozisyon zararı 250 $ kademesi → uyarı", any("FIGHT zararı" in m and "260" in m for m, _ in B), B)
n = len(B); saat[0] += 60; iz.tur()
kontrol("aynı kademede tekrar uyarmaz", len(B) == n)

# 5. likidasyon kademeleri (lik 0,0260; fiyat yaklaşır) + acil
B.clear(); saat[0] += 3600; F["FIGHTUSDT"] = (0.0236, 0.0001); iz.tur()   # uzaklık %10,2 → kademe 2 (≤ %25)
kontrol("likidasyona yaklaşınca uyarı, %25 altı ACİL", any("likidasyona" in m and a for m, a in B), B)

# 6. hesap zararı
kontrol("hesap zararı 1.000 $ kademesi", any("hesabın açık zararı" in m for m, _ in B), B)

# 7. hızlı ters hareket (15 dk'da %10+)
iz2 = az.Izci(yol, lambda: F2, lambda: P2, lambda: {}, lambda m, a: B.append((m, a)), saat=lambda: saat[0])
F2 = {"ABCUSDT": (1.0, 0.0)}; P2 = [{"s": "ABCUSDT", "adet": 10.0, "giris": 1.0, "lik": 0}]
B.clear()
for i, f in enumerate((1.0, 0.99, 0.97, 0.95, 0.88)):
    saat[0] += 120; F2["ABCUSDT"] = (f, 0.0); iz2.tur()
kontrol("long'da 15 dk'da %12 düşüş → ACİL uyarı (bir kez)", sum("15 dk'da" in m for m, _ in B) == 1 and any(a for m, a in B if "15 dk'da" in m), B)

# 8. funding yükü: EUL short, oran −%0,8 / 1 sa → günde %19,2
B.clear(); P.append({"s": "EULUSDT", "adet": -700.0, "giris": 1.12, "lik": 0}); iz.tur()   # ilk görüş: taban
kontrol("funding yükü: ilk görüşte sessiz (taban)", not any("funding" in m for m, _ in B))
saat[0] += 60; F["EULUSDT"] = (1.17, -0.016); iz.tur()   # %38,4 → kademe 12 > 6
kontrol("funding yükü artınca uyarı", any("EUL funding günde" in m for m, _ in B), B)

# 9. kapanan pozisyonun kademeleri silinir; risk kapalıyken sessiz
P[:] = [x for x in P if x["s"] != "FIGHTUSDT"]; iz.tur()
kontrol("kapanan pozisyonun kademeleri temizlenir", not any(k.endswith(":FIGHTUSDT") and not k.startswith("hiz:") for k in az.oku(yol)["durum"]))
az.ayar_guncelle(yol, {"ru": {"acik": False}}); B.clear(); F["EULUSDT"] = (1.17, -0.05); saat[0] += 60; iz.tur()
kontrol("risk uyarıları kapalıyken sessiz", not B, B)

# 9b. madde 937: çıkış haberi (başa baş + kâr kademesi), borsanın K/Z'si esas
yol4 = yol + "4"; P4 = [{"s": "ABCUSDT", "adet": -1000.0, "giris": 1.0, "lik": 0, "kz": 5.0}]; F4 = {"ABCUSDT": (1.0, 0.0)}
iz4 = az.Izci(yol4, lambda: F4, lambda: P4, lambda: {}, lambda m, a: B.append((m, a)), saat=lambda: saat[0])
B.clear(); iz4.tur(); P4[0]["kz"] = -10.0; iz4.tur(); P4[0]["kz"] = 3.0; iz4.tur()
kontrol("küçük zarardan dönüş haber vermez", not B, B)
P4[0]["kz"] = -80.0; iz4.tur(); P4[0]["kz"] = -5.0; iz4.tur()
kontrol("zarar sürerken başa baş demez", not B, B)
P4[0]["kz"] = 1.0; iz4.tur(); P4[0]["kz"] = -4.0; iz4.tur(); P4[0]["kz"] = 2.0; iz4.tur()
kontrol("zarardan girişe dönünce bir kez haber", sum("başa baş" in m and "80" in m for m, _ in B) == 1 and len(B) == 1, B)
B.clear(); P4[0]["kz"] = 55.0; iz4.tur(); iz4.tur(); P4[0]["kz"] = 48.0; iz4.tur(); P4[0]["kz"] = 52.0; iz4.tur()
kontrol("kâr 50 $ kademesi bir kez (sınırda gidip gelince tekrarlamaz)", sum("kârı" in m for m, _ in B) == 1 and len(B) == 1, B)
P4[0]["kz"] = 101.0; iz4.tur(); kontrol("sonraki kademe yeniden haber", len(B) == 2, B)
P4.clear(); iz4.tur(); kontrol("kapanan pozisyonun dip / kâr kaydı silinir", not any(k.startswith(("dip:", "kar:")) for k in az.oku(yol4)["durum"]), az.oku(yol4)["durum"])

# 10. bildirim hatası turu durdurmaz
az.ayar_guncelle(yol, {"alarmlar": [{"id": "z", "s": "EULUSDT", "f": 1.0, "yon": 1}]})
iz3 = az.Izci(yol, lambda: F, lambda: None, lambda: {}, lambda m, a: (_ for _ in ()).throw(RuntimeError("ağ yok")), saat=lambda: saat[0])
kontrol("bildirim hatası yutulur, alarm yine işlenir", iz3.tur()["alarm"] == 1 and az.oku(yol)["alarmlar"] == [])
kontrol("fiyat biçimi", az.fiyat_yaz(0.012345) == "0,012345" and az.fiyat_yaz(1234.5) == "1.234,5" and az.para(-1234.5) == "−1.234,50 $")

print("\n" + "=" * 50)
print(f"GEÇEN: {gecen}   BAŞARISIZ: {basarisiz}")
if basarisiz:
    sys.exit(1)
print("Tüm al-sat izleyici testleri geçti.")

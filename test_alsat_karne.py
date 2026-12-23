# -*- coding: utf-8 -*-
"""MADDE 938 testleri: giriş eşleme (parça dolum, ekleme, kısmi kapanış, ters dönüş, dönem öncesi), funding / komisyon dağıtımı,
sinyal sınıfları, özet, artımlı okuma ve hata dayanıklılığı."""
import os, sys, tempfile
import alsat_karne as ak
gecen = kalan = 0
def kontrol(ad, sart, ek=""):
    global gecen, kalan
    print(f"  [{'OK' if sart else 'HATA'}] {ad}" + ("" if sart else f" {ek}"))
    if sart: gecen += 1
    else: kalan += 1
yk = lambda a, b: abs(a - b) < 1e-3

# 1. short: parça dolumlu giriş + ekleme + kısmi + tam kapanış
T = [[1, 100, 11, "S", 5, 10.0, 0, .01], [2, 101, 11, "S", 5, 10.2, 0, .01], [3, 200, 12, "S", 10, 12.0, 0, .02],
     [4, 300, 13, "B", 10, 9.0, 20.5, .02], [5, 400, 14, "B", 10, 13.0, -19.5, .02]]
G = ak.girisler(T, [[250, 2.0]])
kontrol("parça dolum tek giriş, ekleme ikinci", [(g["sira"], g["yon"], g["acik"]) for g in G] == [(1, "S", 0), (2, "S", 0)], G)
kontrol("toplam = borsanın gerçekleşeni + funding − komisyon", yk(sum(g["net"] for g in G), 20.5 - 19.5 + 2 - .08), G)
kontrol("giriş kendi fiyatıyla: ilk −9,05+…, ikinci daha iyi", yk(G[0]["net"], 5 * (10.1 - 9) + 5 * (10.1 - 13) + 1 - .04) and yk(G[1]["net"], 5 * 3 + 5 * -1 + 1 - .04), G)
# 2. sonradan ekleme önceki kapanıştan pay almaz; açık kalan karneye girmez
G = ak.girisler([[1, 1, 1, "S", 10, 10, 0, 0], [2, 2, 2, "B", 5, 8, 10, 0], [3, 3, 3, "S", 5, 12, 0, 0], [4, 4, 4, "B", 5, 11, 0, 0]])
kontrol("yarısı açık girişler açık sayılır", G[0]["acik"] == .25 and G[1]["acik"] == .5 and yk(G[1]["net"], 2.5), G)
o = ak.ozetle(G); kontrol("fiyatı bilinmeyen açık giriş sayılmaz", o["toplam"]["n"] == 0 and o["fiyatsiz"] == 2, o)
o = ak.ozetle([{**g, "f": 14.0} for g in G]); kontrol("açık girişler şimdiki fiyatla katılır (kapanan 7,5+… , açık −15)", o["toplam"]["n"] == 2 and o["toplam"]["acik"] == 2 and
        yk(o["toplam"]["net"], 5 * 2 + 2.5 * (10 - 11) + 2.5 * (12 - 11) + 2.5 * (10 - 14) + 2.5 * (12 - 14)), o)
# 3. ters dönüş + yeni pozisyonda sıra baştan + dönem öncesi kapanış
G = ak.girisler([[1, 1, 1, "S", 10, 10, 0, 0], [2, 2, 2, "B", 15, 9, 10, .3], [3, 3, 3, "S", 5, 9.5, 2.5, 0], [4, 4, 4, "S", 1, 9, 0, 0]])
kontrol("ters dönüş: short kapanır, long açılır, sıra baştan", [(g["yon"], g["sira"], g["acik"]) for g in G] == [("S", 1, 0), ("L", 1, 0), ("S", 1, 1)] and yk(G[0]["net"], 9.8) and yk(G[1]["net"], 2.4), G)
kontrol("girişi bilinmeyen kapanış giriş sayılmaz", ak.girisler([[1, 1, 1, "B", 10, 10, 5.0, 0]]) == [])
kontrol("pozisyon yokken funding hata vermez", ak.girisler([], [[1, 3.0]]) == [])

# 4. sinyal
S = ak.SAAT_MS; t = 100 * S + 60000
def mum(son, alici, kac=27): return [[(100 - kac + i) * S, 0, 0, 0, son if i >= kac - 3 else 1.0, 0, (100 - kac + i + 1) * S - 1, 100.0, 0, 0, alici * 100] for i in range(kac)]
kontrol("sınıflar", [ak.sinyal(t, mum(1.1, .4), [], None), ak.sinyal(t, mum(1.3, .4), [], None), ak.sinyal(t, mum(1.3, .5), [], None),
        ak.sinyal(t, mum(1.3, .4), [{"fundingTime": t - S, "fundingRate": "-0.012"}], None), ak.sinyal(t, mum(1.3, .4), [], t - 5 * 86400000)] == ["az", "satici", "alici", "fon", "yeni"])
kontrol("24 saatten eski funding sayılmaz; kısa geçmiş → None", ak.sinyal(t, mum(1.3, .4), [{"fundingTime": t - 25 * S, "fundingRate": "-0.5"}], None) == "satici" and ak.sinyal(t, mum(1.3, .4, 10), [], None) is None)
kontrol("henüz kapanmamış mum kullanılmaz", ak.sinyal(t, mum(1.3, .4) + [[100 * S, 0, 0, 0, 0.5, 0, 101 * S - 1, 1e9, 0, 0, 1e9]], [], None) == "satici")

# 5. tur: artımlı okuma, eksik sinyal yeniden denenir, dönem değişince sıfırdan
class IC:
    L = [{"id": 5, "time": t, "orderId": 1, "side": "SELL", "qty": "10", "price": "10", "realizedPnl": "0", "commission": "0.1"},
         {"id": 9, "time": t + S, "orderId": 2, "side": "BUY", "qty": "10", "price": "9", "realizedPnl": "10", "commission": "0.1"}]
    c = []
    def futures_position_information(self): return [{"symbol": "AUSDT", "positionAmt": "-1", "markPrice": "8"}]
    def futures_account_trades(self, symbol, fromId, limit): self.c.append(fromId); return [x for x in self.L if x["id"] >= fromId]
yol = os.path.join(tempfile.mkdtemp(), "k.json"); ic = IC(); boz = [True]; don = [50 * S]
def piy(y, p):
    if y == "exchangeInfo": return {"symbols": [{"symbol": "AUSDT", "onboardDate": 0}]}
    if boz[0]: raise RuntimeError("istek sınırı 429")
    return mum(1.3, .4) if y == "klines" else []
gel = lambda ic, a, b: [{"symbol": "AUSDT", "incomeType": "COMMISSION", "time": x["time"], "income": "-0.1"} for x in ic.L]
k = ak.Karne(yol, lambda: ic, lambda: don[0], gel, piy, saat=lambda: (t + 9 * S) / 1000, uyku=lambda s: None)
o = k.tur(); kontrol("piyasa hatasında toplam yine yazılır, sinyal bekler", o["toplam"]["n"] == 1 and yk(o["toplam"]["net"], 9.8) and o["bekleyen"] == 1, o)
boz[0] = False; o = k.tur(); kontrol("sonraki turda sinyal tamamlanır, işlem yeniden okunmaz", o["sinyal"]["satici"]["n"] == 1 and o["bekleyen"] == 0 and ic.c == [0], (o, ic.c))
ic.L = ic.L + [{"id": 12, "time": t + 2 * S, "orderId": 3, "side": "SELL", "qty": "1", "price": "10", "realizedPnl": "0", "commission": "0"}]
o = k.tur(); kontrol("yeni işlem kaldığı yerden okunur", ic.c == [0, 10] and o["toplam"]["acik"] == 1 and ak.ozet_oku(yol)["toplam"]["n"] == 2 and yk(o["toplam"]["net"], 11.8), (o, ic.c))
don[0] = t + 90 * 60000; o = k.tur(); kontrol("dönem değişince öncesi sayılmaz", o["toplam"]["n"] == 1 and o["toplam"]["acik"] == 1, o)
kontrol("bozuk / olmayan dosya", ak.ozet_oku("/yok/x") is None)
print("=" * 50); print(f"GEÇEN: {gecen}   BAŞARISIZ: {kalan}"); sys.exit(1 if kalan else 0)

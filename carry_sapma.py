"""CANLI / BACKTEST SAPMA KONTROLÜ (madde 151).

Bot her turda bakiyesini `carry_equity.csv` dosyasına yazar. Bu araç o
kayıtlardan GERÇEKLEŞEN getiriyi çıkarır ve backtest'in AYNI UZUNLUKTAKİ
dönemlerde ürettiği dağılımla karşılaştırır.

Sorduğu soru şudur: "bu sonuç, strateji backtest'teki gibi çalışıyorken
de görülebilir mi?" Cevap hayırsa strateji canlıda beklendiği gibi
çalışmıyor demektir.

NEDEN BÖYLE: strateji ayların yaklaşık üçte birini zararda kapatıyor.
"İki hafta eksideyiz" tek başına hiçbir şey ifade etmez. Ölçüt, aynı
uzunlukta backtest dönemlerinin dağılımıdır.

KULLANIM:
    python carry_sapma.py                 # carry_equity.csv'yi okur
    python carry_sapma.py --dosya x.csv --referans referans_getiri.csv

ÖNEMLİ: bu araç FİYAT ya da POZİSYON bilmez; sadece bakiye serisine
bakar. Funding tahsilatı, maker oranı ve komisyon için `carry_izleme.py`
kullanın - ikisi birbirini tamamlar.
"""
from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd

R = os.path.dirname(os.path.abspath(__file__))
REFERANS = os.path.join(R, "referans_getiri.csv")
EQUITY = os.path.join(R, "carry_equity.csv")
MIN_GUN = 7          # altında istatistik anlamsız
BLOK = 5             # blok örnekleme uzunluğu (gün) - günlük getiriler bağımsız değil
N_ORNEK = 4000
DUSUK_YUZDELIK = 5.0     # bunun altı "beklenenin altında"
COK_DUSUK_YUZDELIK = 1.0  # bunun altı "ciddi sapma"


def bakiye_oku(dosya: str = None) -> pd.DataFrame:
    """carry_equity.csv -> zaman, bakiye, ölçek. Bozuk satırlar atlanır."""
    yol = dosya or EQUITY
    if not os.path.exists(yol):
        return pd.DataFrame(columns=["zaman", "bakiye", "olcek", "transfer"])
    satirlar = []
    with open(yol, encoding="utf-8") as fh:
        for s in fh:
            p = s.strip().split(",")
            if len(p) < 2:
                continue
            try:
                z, b = float(p[0]), float(p[1])
                o = float(p[2]) if len(p) >= 3 else 1.0
                t = float(p[3]) if len(p) >= 4 else float("nan")
            except ValueError:
                continue
            if b > 0 and o > 0:
                satirlar.append((z, b, o, t))
    d = pd.DataFrame(satirlar, columns=["zaman", "bakiye", "olcek", "transfer"]).sort_values("zaman")
    # MADDE 658: birikimli net transfer (yatırma +, çekme −). Eski satırlarda yok -> son bilinen / 0.
    d["transfer"] = d["transfer"].ffill().fillna(0.0)
    d["tarih"] = pd.to_datetime(d.zaman, unit="s")
    return d


def sermaye_olcek_oku(klasor: str = None) -> float:
    """MADDE 922: CARRY_SERMAYE_OLCEK (ortam ya da klasördeki .env). Bulunamazsa / bozuksa 1,0."""
    v = os.getenv("CARRY_SERMAYE_OLCEK")
    if v is None:
        try:
            with open(os.path.join(klasor or R, ".env"), encoding="utf-8") as fh:
                for s in fh:
                    k, _, x = s.strip().partition("=")
                    if k.strip() == "CARRY_SERMAYE_OLCEK":
                        v = x.strip().strip("'\"")
        except OSError:
            v = None
    try:
        o = float(v) if v not in (None, "") else 1.0
        return o if 0 < o <= 1.0 else 1.0
    except ValueError:
        return 1.0


def gunluk_getiri(d: pd.DataFrame, sermaye_olcek: float = 1.0) -> pd.Series:
    """Bakiye kayıtlarından KALDIRAÇSIZ günlük getiri.

    Bot günde bir tur atar ama tur saati kayabilir; aynı güne düşen
    birden fazla kayıttan SONUNCUSU alınır. Getiri, o dönemde uygulanan
    ölçeğe bölünür - böylece kaldıraçlı ve kaldıraçsız dönemler
    karşılaştırılabilir olur (madde 140.1 ile aynı mantık)."""
    if len(d) < 2:
        return pd.Series(dtype=float)
    g = d.set_index("tarih").resample("1D").last().dropna(subset=["bakiye"])
    # MADDE 658: çekim / yatırma getiri DEĞİLDİR: (bakiye − o günkü net transfer) / dünkü bakiye − 1
    _tr = g["transfer"].diff().fillna(0.0) if "transfer" in g else 0.0
    if sermaye_olcek < 1.0:
        # MADDE 922: çoklu demoda (CARRY_SERMAYE_OLCEK < 1) bakiye = özkaynak × ölçek, ama pozisyonlar KİTABA göre açılır →
        # hesabın kâr/zararının TAMAMI kitabındır (panel madde 731). Ölçekli bakiyenin değişimi kâr/zararı ölçek kadar
        # küçük gösterir (0,4'te 2,5 kat): getiri = (Δbakiye / ölçek) / gerçek kitap.
        b = g.bakiye.values; tr = _tr.values if hasattr(_tr, "values") else np.zeros(len(b))
        kit, out = b[0], [np.nan]
        for i in range(1, len(b)):
            kz = (b[i] - b[i - 1] - tr[i]) / sermaye_olcek
            out.append(kz / kit if kit > 0 else np.nan)
            kit = kit + kz + tr[i]
        ham = pd.Series(out, index=g.index)
    else:
        ham = (g.bakiye - _tr) / g.bakiye.shift(1) - 1
    olcek = g.olcek.shift(1).where(lambda x: x > 0, 1.0)
    return (ham / olcek).dropna()


KITAP_REFERANS = {
    # MADDE 330: referans serisi KITABA baglidir. `referans_getiri.csv`
    # 15x5 TAM evren serisidir (tam donem dusus -%14,54 = KITAP_DUSUS
    # ["15x5"] ile BIREBIR). 2.000 $'da bot 15x4/D8 kosar ve o kitabin
    # dususu -%19,07'dir: SAGLIKLI bir kitabi 15x5 dagilimiyla kiyaslamak
    # kuyrukta yanlis alarm uretir (olculdu: INCELE %6,4-7,2 yerine %5,
    # DURDUR %1,7-2,2 yerine %1 - yani DURDUR yanlis alarmi ~IKI KAT).
    # Dogru referansla oranlar birebir %5,0 / %1,0 cikiyor.
    "15x5": "referans_getiri.csv",
    "15x4": "referans_getiri_15x4.csv",
}
VARSAYILAN_KITAP = "15x5"


def referans_dosyasi(bakiye: float = None) -> tuple:
    """(yol, kitap, uyari). Kosan kitabin referans serisini secer.

    MADDE 330: bakiye verilmezse ya da o kitabin serisi uretilmemisse
    15x5 serisine DUSULUR ve UYARI dondurulur - sessizce yanlis
    dagilimla kiyaslamak, madde 329'un devre kesicide bulunan
    arizasinin aynisidir.
    """
    kitap = VARSAYILAN_KITAP
    if bakiye is not None:
        try:
            import carry_rapor as _cr
            kitap = _cr.kitap_anahtari(bakiye=float(bakiye))
        except Exception:
            kitap = VARSAYILAN_KITAP
    ad = KITAP_REFERANS.get(kitap)
    if ad is None:
        return (os.path.join(R, KITAP_REFERANS[VARSAYILAN_KITAP]),
                VARSAYILAN_KITAP,
                "UYARI: '%s' kitabinin referans serisi URETILMEDI - "
                "kiyas %s serisiyle yapiliyor, kuyruk alarmlari YANLIS "
                "oranla tetikler (madde 330)" % (kitap, VARSAYILAN_KITAP))
    yol = os.path.join(R, ad)
    if not os.path.exists(yol):
        return (os.path.join(R, KITAP_REFERANS[VARSAYILAN_KITAP]),
                VARSAYILAN_KITAP,
                "UYARI: %s dosyasi YOK - %s serisine dusuldu (madde 330)"
                % (ad, VARSAYILAN_KITAP))
    return yol, kitap, ""


def referans_oku(dosya: str = None, bakiye: float = None) -> pd.Series:
    """MADDE 330: `bakiye` verilirse KOSAN kitabin serisi okunur."""
    if dosya is None and bakiye is not None:
        dosya = referans_dosyasi(bakiye)[0]
    yol = dosya or REFERANS
    d = pd.read_csv(yol, parse_dates=["tarih"]).set_index("tarih")["getiri"]
    return d.dropna()


def bant(ref: pd.Series, gun: int, n_ornek: int = N_ORNEK,
         blok: int = BLOK, tohum: int = 0) -> dict:
    """Backtest getirilerinden `gun` günlük dönemlerin dağılımı.

    Blok örnekleme: günlük getiriler bağımsız değil (düşüşler kümeleniyor),
    tek tek karıştırmak dağılımı DAR gösterir ve her sapmayı alarma
    çevirirdi."""
    v = ref.values
    if len(v) < blok * 2 or gun < 1:
        return {}
    rng = np.random.default_rng(tohum)
    n_blok = int(np.ceil(gun / blok))
    bas = rng.integers(0, len(v) - blok, size=(n_ornek, n_blok))
    ix = (bas[:, :, None] + np.arange(blok)[None, None, :]).reshape(n_ornek, -1)[:, :gun]
    toplam = np.prod(1.0 + v[ix], axis=1) - 1.0
    return {
        "p1": float(np.percentile(toplam, 1)),
        "p5": float(np.percentile(toplam, 5)),
        "p25": float(np.percentile(toplam, 25)),
        "orta": float(np.percentile(toplam, 50)),
        "p75": float(np.percentile(toplam, 75)),
        "p95": float(np.percentile(toplam, 95)),
        "artida_olasilik": float((toplam > 0).mean()),
    }


def yuzdelik(ref_bant_ornekleri: np.ndarray, deger: float) -> float:
    return float((ref_bant_ornekleri < deger).mean() * 100)


def degerlendir(getiriler: pd.Series, ref: pd.Series, tohum: int = 0) -> dict:
    """Gerçekleşen getiriyi referans dağılımıyla karşılaştırır."""
    gun = len(getiriler)
    if gun < MIN_GUN:
        return {"durum": "YETERSİZ", "gun": gun,
                "mesaj": f"{gun} gün veri var, en az {MIN_GUN} gün gerekiyor."}
    gercek = float(np.prod(1.0 + getiriler.values) - 1.0)
    v = ref.values
    rng = np.random.default_rng(tohum)
    n_blok = int(np.ceil(gun / BLOK))
    bas = rng.integers(0, len(v) - BLOK, size=(N_ORNEK, n_blok))
    ix = (bas[:, :, None] + np.arange(BLOK)[None, None, :]).reshape(N_ORNEK, -1)[:, :gun]
    ornek = np.prod(1.0 + v[ix], axis=1) - 1.0
    yuzde = float((ornek < gercek).mean() * 100)
    if yuzde < COK_DUSUK_YUZDELIK:
        durum = "CİDDİ SAPMA"
    elif yuzde < DUSUK_YUZDELIK:
        durum = "BEKLENENİN ALTINDA"
    elif yuzde > 100 - COK_DUSUK_YUZDELIK:
        durum = "BEKLENENİN ÇOK ÜSTÜNDE"
    else:
        durum = "NORMAL"
    return {
        "durum": durum, "gun": gun, "gercek": gercek, "yuzdelik": yuzde,
        "guc": guc(ref, gun, 1.0, n=120, tohum=tohum + 11),
        "bant": {k: float(np.percentile(ornek, p))
                 for k, p in (("p1", 1), ("p5", 5), ("orta", 50), ("p95", 95))},
        "gunluk_ort": float(getiriler.mean()), "gunluk_std": float(getiriler.std()),
        "ref_gunluk_ort": float(ref.mean()), "ref_gunluk_std": float(ref.std()),
        "en_kotu_gun": float(getiriler.min()),
        "dusus": float(((1 + getiriler).cumprod() / (1 + getiriler).cumprod().cummax() - 1).min()),
    }


def guc(ref: pd.Series, gun: int, kayip: float = 1.0,
        n: int = 300, esik: float = DUSUK_YUZDELIK, tohum: int = 1) -> float:
    """Bu testin AYIRT ETME GÜCÜ: getirisi `kayip` oranında kaybolmuş bir
    strateji, `gun` günde yüzde kaç olasılıkla yakalanır?

    Gerekli, çünkü strateji zaten oynak: 30 günde ÖLÜ bir strateji bile
    çoğunlukla "normal" görünür. Bunu söylemeyen bir araç yanlış
    güven verir."""
    v = ref.values
    if len(v) < BLOK * 2 or gun < 1:
        return 0.0
    mu = float(v.mean())
    rng = np.random.default_rng(tohum)
    n_blok = int(np.ceil(gun / BLOK))
    yakalanan = 0
    for _ in range(n):
        bas = rng.integers(0, len(v) - BLOK, size=n_blok)
        ix = (bas[:, None] + np.arange(BLOK)[None, :]).reshape(-1)[:gun]
        r = float(np.prod(1.0 + (v[ix] - kayip * mu)) - 1.0)
        b = rng.integers(0, len(v) - BLOK, size=(1500, n_blok))
        jx = (b[:, :, None] + np.arange(BLOK)[None, None, :]).reshape(1500, -1)[:, :gun]
        orn = np.prod(1.0 + v[jx], axis=1) - 1.0
        if (orn < r).mean() * 100 < esik:
            yakalanan += 1
    return yakalanan / n * 100


def rapor(sonuc: dict) -> str:
    if sonuc.get("durum") == "YETERSİZ":
        return f"YETERSİZ VERİ: {sonuc['mesaj']}"
    b = sonuc["bant"]
    y = ["=" * 62, f"CANLI / BACKTEST KARŞILAŞTIRMASI - {sonuc['gun']} gün", "=" * 62,
         f"  gerçekleşen getiri : {sonuc['gercek']*100:+.2f}%",
         f"  backtest ortancası : {b['orta']*100:+.2f}%",
         f"  backtest %5-%95    : {b['p5']*100:+.2f}% ... {b['p95']*100:+.2f}%",
         f"  bulunduğu yüzdelik : %{sonuc['yuzdelik']:.0f}",
         f"  günlük oynaklık    : canlı %{sonuc['gunluk_std']*100:.2f} / "
         f"backtest %{sonuc['ref_gunluk_std']*100:.2f}",
         f"  en kötü gün        : {sonuc['en_kotu_gun']*100:+.2f}%",
         f"  düşüş              : {sonuc['dusus']*100:.2f}%",
         "", f"  DURUM: {sonuc['durum']}"]
    if sonuc["durum"] == "NORMAL":
        y.append("  Sonuç backtest dağılımının içinde. Bu, stratejinin kâr")
        y.append("  ettiğini DEĞİL, canlı sonucun beklenenden sapmadığını gösterir.")
        if sonuc.get("guc") is not None and sonuc["guc"] < 50:
            y.append(f"  DİKKAT: bu sürede testin gücü sadece %{sonuc['guc']:.0f}. Yani")
            y.append("  edge tamamen ölmüş olsa bile büyük olasılıkla 'NORMAL' görünürdü.")
            y.append("  Toplam kâr çok gürültülü; asıl kanıt BİLEŞENLERDEDİR:")
            y.append("  python carry_izleme.py --gun 7  (funding tahsilatı, maker oranı, komisyon)")
    elif sonuc["durum"] == "BEKLENENİN ALTINDA":
        y.append("  Backtest dönemlerinin %95'i bundan iyi. Bir kez daha bakın:")
        y.append("  carry_izleme.py ile funding tahsilatı, maker oranı, komisyon.")
    elif sonuc["durum"] == "CİDDİ SAPMA":
        y.append("  Backtest dönemlerinin %99'u bundan iyi. Strateji canlıda")
        y.append("  backtest gibi çalışmıyor. ÖNCE SEBEBİ BULUN, kaldıraç ARTIRMAYIN.")
        y.append("  Sık sebepler: kayma, dolmayan limit emirler, funding'in")
        y.append("  tahsil edilmemesi, evren/bacak sayısının beklenenden farkı.")
    else:
        y.append("  Backtest dönemlerinin %99'undan iyi. Şanslı bir dönem de")
        y.append("  olabilir; kaldıraç kararı için birkaç ay daha bekleyin.")
    if sonuc["gun"] < 30:
        y.append("")
        y.append(f"  NOT: {sonuc['gun']} gün kısa bir süre. Bu testin ayırt etme")
        y.append("  gücü 30 günden sonra anlamlı olmaya başlar.")
    y.append("=" * 62)
    return "\n".join(y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dosya", default=None, help="bakiye geçmişi (carry_equity.csv)")
    ap.add_argument("--referans", default=None, help="referans günlük getiriler")
    ap.add_argument("--bakiye", type=float, default=None,
                    help="MADDE 330: verilirse KOŞAN kitabın referans "
                         "serisi seçilir (2.000 $ -> 15x4)")
    a = ap.parse_args()
    d = bakiye_oku(a.dosya)
    if d.empty:
        print("Bakiye geçmişi yok. Bot en az birkaç tur çalışmalı "
              "(carry_equity.csv her turda yazılır).")
        return
    _so = sermaye_olcek_oku()
    if _so < 1.0:
        print("sermaye ölçeği %.4f: kâr/zararın tamamı kitaba yazılıyor (madde 922)" % _so)
    g = gunluk_getiri(d, _so)
    _bak = a.bakiye
    if _bak is None and not d.empty:        # madde 330: ilk bakiye
        _bak = float(d.bakiye.iloc[0])
    _yol, _kitap, _uyari = referans_dosyasi(_bak)
    if a.referans is None:
        print("referans serisi: %s  (kitap %s)" % (os.path.basename(_yol), _kitap))
        if _uyari:
            print("  [!] " + _uyari)
    ref = referans_oku(a.referans, None if a.referans else _bak)
    print(rapor(degerlendir(g, ref)))
    print("\nBU TESTİN GÜCÜ (edge tamamen ölseydi yakalama olasılığı):")
    for gun in (30, 90, 180, 365):
        print(f"  {gun:>3} gün: %{guc(ref, gun, 1.0, n=120, tohum=gun):.0f}")
    print("  Bu yüzden tek başına bu araca bakarak kaldıraç kararı VERMEYİN.")


if __name__ == "__main__":
    main()

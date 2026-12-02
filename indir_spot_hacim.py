#!/usr/bin/env python3
"""MADDE 863: spotlu perp'lerin Binance SPOT günlük quote hacmi (data.binance.vision spot 1d aylık kline).
Girdi data_spot_varlik.json (386). Çıktı data_spot_hacim/<PERP>.csv (date, spot_qv). Ekim / Kasım 2026 aylık dosyaları da denenir.
  python3 indir_spot_hacim.py"""
import io, json, os, zipfile, subprocess
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
R = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(R, "data_spot_hacim"); os.makedirs(OUT, exist_ok=True)
U = "https://data.binance.vision/data/spot/monthly/klines/{s}/1d/{s}-1d-{a}.zip"
EK = ["2026-10", "2026-11"]


def ay(s, a):
    r = subprocess.run(["curl", "-sS", "-f", "-m", "60", "--retry", "3", U.format(s=s, a=a)], capture_output=True)
    if r.returncode != 0 or not r.stdout: return None
    try:
        z = zipfile.ZipFile(io.BytesIO(r.stdout)); d = pd.read_csv(z.open(z.namelist()[0]), header=None)
    except Exception:
        return None
    d = d[pd.to_numeric(d[0], errors="coerce").notna()]
    t = pd.to_numeric(d[0]); t = t.where(t < 1e14, t // 1000)   # 2025+ mikrosaniye
    return pd.DataFrame({"date": pd.to_datetime(t, unit="ms").dt.floor("D"), "spot_qv": pd.to_numeric(d[7])})


def bir(item):
    p, v = item
    yol = os.path.join(OUT, p + ".csv")
    if os.path.exists(yol): return p, "var"
    aylar = sorted(set(v["aylar"]) | set(EK))
    parcalar = [x for x in (ay(v["spot"], a) for a in aylar) if x is not None]
    if not parcalar: return p, "boş"
    d = pd.concat(parcalar).drop_duplicates("date").sort_values("date")
    d.to_csv(yol + ".tmp", index=False); os.replace(yol + ".tmp", yol)
    return p, f"{len(d)} gün"


if __name__ == "__main__":
    j = json.load(open(os.path.join(R, "data_spot_varlik.json")))
    isler = [(p, v) for p, v in j.items() if v["spot"]]
    n = 0
    with ThreadPoolExecutor(16) as ex:
        for p, durum in ex.map(bir, isler):
            n += 1
            if n % 50 == 0 or durum == "boş": print(n, p, durum, flush=True)
    print("TAMAM", n, "sembol;", len(os.listdir(OUT)), "dosya", flush=True)

# MADDE 886 — gerçek para boyutu: ölçek başına düşüş dağılımı (blok bootstrap 20 g, 4000). KARAR VERMEZ. PYTHONPATH=. python3 arastirma_m886_boyut.py
import numpy as np, pandas as pd, arastirma_m346_prim as M
M.CIKTI="/tmp/m783s"; c=sum(M.gunluk(f"M357_EK_KAS_2000_{h}") for h in (0,1))/2; c.index=pd.to_datetime(c.index).floor("D"); c=c["2020":]
print("veri", c.index[0].date(), "→", c.index[-1].date(), len(c), "gün")
rng=np.random.default_rng(885); x=c.values; B=20; N=4000
for k in (1.15,1.0,0.75,0.5):
    s=x*k; e=np.cumprod(1+s); dd=(e/np.maximum.accumulate(e)-1).min()*100
    yl=pd.Series(s,index=c.index).groupby(c.index.year).apply(lambda v:((1+v).prod()-1)*100)
    m=[]
    for _ in range(N):
        i=np.concatenate([np.arange(j,j+B) for j in rng.integers(0,len(s)-B,365//B+1)])[:365]
        ee=np.cumprod(1+s[i]); m.append((ee/np.maximum.accumulate(ee)-1).min()*100)
    m=np.array(m)
    print(f"×{k:.2f}: gerçek en büyük düşüş {dd:.1f}% · 1 yıl içinde düşüş: tipik {np.median(m):.1f}%, %5 ihtimalle {np.percentile(m,5):.1f}%, %1 ihtimalle {np.percentile(m,1):.1f}% · en kötü yıl {yl.min():+.0f}% · 2026 {yl.iloc[-1]:+.0f}%")

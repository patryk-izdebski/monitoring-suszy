
import pandas as pd
import numpy as np
from config import engine
import matplotlib.pyplot as plt
from scipy.stats import norm
from matplotlib.ticker import FuncFormatter


df = pd.read_sql("""SELECT w.teryt, w.rok, w.miesiac, w.ndvi, w.ndmi, g.nazwa from wskazniki as w
                        JOIN gminy as g ON
                        g.teryt = w.teryt""", engine)

print(df.head())

df = df[df["miesiac"].isin([4,5,6,7,8,9])]
sezon =df.groupby(["teryt", "nazwa", "rok"])[["ndvi","ndmi"]].median().reset_index()
print(sezon)

def mann_kendall(y):
    y = list(y)
    n = len(y)
    s = 0
    for k in range(n-1):
      for j in range(k+1, n):
          s = s + np.sign(y[j] - y[k])
    var = n * (n-1) * (2 * n + 5) / 18
    if s>0:
      z = (s-1) / np.sqrt(var)
    elif s<0:
      z = (s+1) / np.sqrt(var)
    else:
       z = 0
    p = 2 *  (1 - norm.cdf(abs(z)))
    tau = s / ( n * (n-1) / 2)

    return s, z, p, tau
lista = list(range(1,10))

wynik = mann_kendall(lista)

print(wynik)


def nachylenie_sena(lata, y):
    lata = list(lata)
    y = list(y)
    n = len(y)
    nachylenie = []
    for k in range(n-1):
        for j in range(k + 1, n):
          zmiana = (y[j] - y[k]) / (lata[j] - lata[k])
          nachylenie.append(zmiana)
    q = np.median(nachylenie)
    b = np.median(np.array(y) - q * np.array(lata))
    return q, b

print(nachylenie_sena([2018, 2019, 2020], [10, 12, 14]))

wyniki = []

for (teryt, nazwa), jedna in sezon.groupby(["teryt", "nazwa"]):
    jedna = jedna.sort_values("rok")
    s,z,p,tau = mann_kendall(jedna["ndvi"])
    q,b = nachylenie_sena(jedna["rok"], jedna["ndvi"])
    if  p < 0.05:
        if s > 0:
            trend = "rosnacy"
        else:
            trend = "malejacy"
    else:
        trend = "brak istotnego"
    wyniki.append({"teryt": teryt, "nazwa": nazwa, "tau": tau, "p": p, "nachylenie": q, "wyraz_wolny": b, "trend": trend})
trend_df = pd.DataFrame(wyniki)
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", None)
print(trend_df)
trend_df.to_sql("trend", engine, if_exists="replace", index=False)
sezon.to_sql("sezon", engine, if_exists="replace", index=False)
trend_df.to_csv("../output/trend.csv", sep=";", decimal=",", index=False)
print("Zapisano")

gminy = trend_df["nazwa"].tolist()
plt.rcParams["font.family"] = "Times New Roman"
fig, osie = plt.subplots(5, 3, figsize=(9, 12), sharex=True, sharey=True)

for ax, nazwa in zip(osie.flat, gminy):
    g = sezon[sezon["nazwa"] == nazwa]
    t = trend_df[trend_df["nazwa"] == nazwa].iloc[0]
    ax.plot(g["rok"], g["ndvi"], "o-", markersize=3)
    kolor = "red" if t["p"] < 0.05 else "gray"
    ax.plot(g["rok"], t["wyraz_wolny"] + t["nachylenie"] * g["rok"], "--", color=kolor)
    ax.set_title(f"{nazwa}\np = {t['p']:.3f}".replace(".", ","), fontsize=9)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.1f}".replace(".", ",")))

for ax in list(osie.flat)[len(gminy):]:
    ax.axis("off")
for i, ax in enumerate(list(osie.flat)[:len(gminy)]):
    if i + 3 >= len(gminy):
        ax.tick_params(labelbottom=True)
fig.supylabel("Mediana NDVI (IV–IX)")
fig.tight_layout()
fig.savefig("../output/trend_gminy.png", dpi=300)
plt.show()

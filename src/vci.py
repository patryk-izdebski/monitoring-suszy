import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import geopandas as gpd

from config import engine, OUTPUT, POWIATY

PROGI = [0, 10, 20, 30, 40, 100]
KLASY = ["ekstremalna", "silna", "umiarkowana", "łagodna", "brak"]


def wskaznik_kondycji(tabela, kolumna):
    grupy = tabela.groupby(["teryt", "miesiac"])[kolumna]
    minimum = grupy.transform("min")
    maksimum = grupy.transform("max")
    return (tabela[kolumna] - minimum) / (maksimum - minimum) * 100


df = pd.read_csv(OUTPUT / "wielolecie.csv", sep=";", decimal=",", dtype={"teryt": str})
df["data"] = pd.to_datetime(df["data"])
df["rok"] = df["data"].dt.year
df["miesiac"] = df["data"].dt.month

miesiac = (df.groupby(["teryt", "nazwa", "powiat", "rok", "miesiac"])[["ndvi", "ndmi"]]
             .median().reset_index())
miesiac["vci_ndvi"] = wskaznik_kondycji(miesiac, "ndvi")
miesiac["vci_ndmi"] = wskaznik_kondycji(miesiac, "ndmi")
miesiac["vci"] = np.fmax(miesiac["vci_ndvi"], miesiac["vci_ndmi"])
miesiac["klasa"] = pd.cut(miesiac["vci"], bins=PROGI, labels=KLASY, include_lowest=True)

miesiac.to_csv(OUTPUT / "wskaznik_kondycji.csv", sep=";", decimal=",", index=False)

do_bazy = miesiac[["teryt", "rok", "miesiac", "ndvi", "ndmi", "vci_ndvi", "vci_ndmi", "vci", "klasa"]].round(
    {"ndvi": 3, "ndmi": 3, "vci_ndvi": 1, "vci_ndmi": 1, "vci": 1})
do_bazy.to_sql("wskazniki", engine, if_exists="replace", index=False)

for teryt, jedna in miesiac.groupby("teryt"):
    nazwa = jedna["nazwa"].iloc[0]
    siatka = jedna.pivot(index="rok", columns="miesiac", values="vci")
    plt.figure(figsize=(7, 6))
    plt.imshow(siatka, cmap="RdYlGn", vmin=0, vmax=100)
    plt.colorbar(label="Wskaźnik kondycji [%]", pad=0.08)
    plt.title(f"Wskaźnik kondycji roślinności – gmina {nazwa}, 2018–2026", pad=15)
    plt.xlabel("Miesiąc", labelpad=10)
    plt.ylabel("Rok")
    plt.yticks(range(len(siatka.index)), siatka.index)
    plt.xticks(range(len(siatka.columns)), siatka.columns)
    plt.savefig(OUTPUT / f"heatmapa_{teryt}.png", dpi=150)
    plt.close()

gminy = gpd.read_postgis("SELECT * FROM gminy", engine, geom_col="geometry")


def mapa_vci(rok, mies, powiat):
    wybrany = miesiac[(miesiac["rok"] == rok) & (miesiac["miesiac"] == mies)]
    mapa = gminy[gminy["powiat"] == powiat].merge(
        wybrany.drop(columns=["nazwa", "powiat"]), on="teryt", how="left")
    mapa.plot(column="vci", cmap="RdYlGn", vmin=0, vmax=100, legend=True, edgecolor="black",
              missing_kwds={"color": "lightgrey", "label": "brak danych"})
    for _, g in mapa.iterrows():
        punkt = g.geometry.representative_point()
        plt.annotate(g["nazwa"], (punkt.x, punkt.y), ha="center", fontsize=8)
    plt.title(f"Wskaźnik kondycji roślinności – powiat {powiat}, {mies:02d}.{rok}")
    plt.axis("off")
    plt.savefig(OUTPUT / f"mapa_{powiat}_{rok}_{mies:02d}.png", dpi=150)
    plt.close()


for powiat in POWIATY.values():
    mapa_vci(2022, 5, powiat)
    mapa_vci(2026, 6, powiat)

print("Zapisano do bazy:", len(do_bazy), "wierszy")


import re
from datetime import date, timedelta

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.mask import mask

from config import engine, OUTPUT, PROJEKT

KATALOG = "https://www.star.nesdis.noaa.gov/pub/corp/scsb/wguo/data/Blended_VH_4km/geo_TIFF/"
TERMINY = [(2020, 5), (2022, 5), (2024, 5), (2026, 5), (2026, 6), (2021, 7)]
DANE = PROJEKT / "data" / "noaa"


def lista_plikow() -> dict:
    """Czyta spis plików z serwera NOAA: (rok, tydzień) -> nazwa pliku VCI."""
    html = requests.get(KATALOG, timeout=60).text
    pliki = {}
    for m in re.finditer(r"(VHP\.G04\.C07\.\w+\.P(\d{4})(\d{3})\.VH\.VCI\.tif)", html):
        pliki[(int(m.group(2)), int(m.group(3)))] = m.group(1)
    return pliki


def tygodnie_miesiaca(rok: int, miesiac: int) -> list:
    """Tygodnie NOAA (1–52)"""
    wynik = []
    for t in range(1, 53):
        srodek = date(rok, 1, 1) + timedelta(days=(t - 1) * 7 + 3)
        if srodek.year == rok and srodek.month == miesiac:
            wynik.append(t)
    return wynik


def pobierz(nazwa: str):
    sciezka = DANE / nazwa
    if not sciezka.exists():
        print(f"  pobieram {nazwa} ...")
        with requests.get(KATALOG + nazwa, stream=True, timeout=120) as odp:
            odp.raise_for_status()
            with open(sciezka, "wb") as f:
                for kawalek in odp.iter_content(1 << 20):
                    f.write(kawalek)
    return sciezka


def vci_dla_gmin(sciezka, gminy) -> dict:
    """Średnie VCI NOAA dla każdej gminy (piksele dotykające gminy, bez braków danych)."""
    wynik = {}
    with rasterio.open(sciezka) as src:
        g = gminy.to_crs(src.crs)
        for _, gm in g.iterrows():
            dane, _ = mask(src, [gm.geometry], crop=True, all_touched=True, filled=False)
            v = dane[0].astype("float64")
            v = np.ma.masked_where((v < 0) | (v > 100), v)  # brak danych (np. -999) poza skalą 0–100
            wynik[gm.teryt] = (float(v.mean()) if v.count() else np.nan, int(v.count()))
    return wynik


DANE.mkdir(parents=True, exist_ok=True)
OUTPUT.mkdir(exist_ok=True)
gminy = gpd.read_postgis("SELECT teryt, nazwa, powiat, geometry FROM gminy", engine, geom_col="geometry")
pliki = lista_plikow()
if not pliki:
    raise SystemExit("Nie znaleziono plików VCI w katalogu NOAA – sprawdź adres KATALOG w przeglądarce.")
lata = sorted({r for r, _ in pliki})
print(f"Na serwerze NOAA są pliki VCI z lat {lata[0]}–{lata[-1]} ({len(pliki)} tygodni).")

wiersze = []
for rok, miesiac in TERMINY:
    tygodnie = [t for t in tygodnie_miesiaca(rok, miesiac) if (rok, t) in pliki]
    if not tygodnie:
        print(f"BRAK danych NOAA dla {miesiac:02d}.{rok}")
        continue
    print(f"{miesiac:02d}.{rok}: tygodnie {tygodnie}")
    for t in tygodnie:
        for teryt, (vci, piks) in vci_dla_gmin(pobierz(pliki[(rok, t)]), gminy).items():
            wiersze.append({"teryt": teryt, "rok": rok, "miesiac": miesiac, "tydzien": t, "vci": vci, "pikseli": piks})

tyg = pd.DataFrame(wiersze)
mies = (tyg.groupby(["teryt", "rok", "miesiac"])
           .agg(vci_noaa=("vci", "mean"), tygodni=("vci", "count"), pikseli=("pikseli", "mean"))
           .reset_index())
mies = mies.merge(gminy[["teryt", "nazwa", "powiat"]], on="teryt")
if mies["vci_noaa"].max() > 100 or mies["vci_noaa"].min() < 0:
    print("UWAGA: wartości VCI poza zakresem 0–100 – możliwe, że NOAA zapisuje je w innej skali.")

mies.to_sql("noaa", engine, if_exists="replace", index=False)
mies.to_csv(OUTPUT / "noaa.csv", index=False, sep=";", decimal=",", encoding="utf-8-sig")
print(mies[["nazwa", "rok", "miesiac", "vci_noaa", "tygodni", "pikseli"]].round(1).to_string(index=False))
print(f"\nZapisano {len(mies)} wierszy do tabeli 'noaa' i pliku {OUTPUT / 'noaa.csv'}")

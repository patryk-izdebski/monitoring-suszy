import math
from collections import Counter

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds
from shapely.geometry import box, shape

from config import engine, OUTPUT, POWIATY

STAC = "https://earth-search.aws.element84.com/v1"
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{kafel}_Map.tif")
LATA = range(2018, 2027)
MAKS_CHMUR_SCENY = 40
MAKS_CHMUR_OBSZARU = 20
KLASA_POLA = 40


def wyszukaj_sceny(bbox, od, do, max_chmur=MAKS_CHMUR_SCENY):
    klient = Client.open(STAC)
    wyniki = klient.search(
        collections=["sentinel-2-l2a"],
        bbox=list(bbox),
        datetime=f"{od}/{do}",
        query=[f"eo:cloud_cover<{max_chmur}"],
    )
    return list(wyniki.items())


def kafel_sceny(scena):
    return scena.id.split("_")[1]


def wybierz_kafel(bbox):
    sceny = wyszukaj_sceny(bbox, "2024-04-01", "2024-09-30")
    obszar = box(*bbox)
    pelne = [kafel_sceny(s) for s in sceny if shape(s.geometry).contains(obszar)]
    if not pelne:
        raise ValueError(f"Żaden kafel Sentinel-2 nie obejmuje w całości obszaru {bbox}")
    return Counter(pelne).most_common(1)[0][0]


def kafle_worldcover(bbox):
    minx, miny, maxx, maxy = bbox
    adresy = []
    for lat in range(math.floor(miny / 3) * 3, math.floor(maxy / 3) * 3 + 1, 3):
        for lon in range(math.floor(minx / 3) * 3, math.floor(maxx / 3) * 3 + 1, 3):
            adresy.append(WORLDCOVER.format(kafel=f"N{lat:02d}E{lon:03d}"))
    return adresy


def odczytaj_offset(scena):
    if scena.properties.get("earthsearch:boa_offset_applied"):
        return 0
    pasma = scena.assets["red"].extra_fields.get("raster:bands") or [{}]
    return round(-pasma[0].get("offset", 0) / pasma[0].get("scale", 0.0001))


def wczytaj_wycinek(adres, bbox, rozmiar=None, metoda=Resampling.nearest):
    with rasterio.open(adres) as src:
        granice = transform_bounds("EPSG:4326", src.crs, *bbox)
        okno = from_bounds(*granice, transform=src.transform)
        if rozmiar is None:
            return src.read(1, window=okno)
        return src.read(1, window=okno, out_shape=rozmiar, resampling=metoda)


def geo_wycinka(adres, bbox):
    with rasterio.open(adres) as src:
        granice = transform_bounds("EPSG:4326", src.crs, *bbox)
        okno = from_bounds(*granice, transform=src.transform)
        return src.window_transform(okno), src.crs


def wczytaj_na_siatke(adres, transform, crs, ksztalt):
    with rasterio.open(adres) as src:
        with WarpedVRT(src, crs=crs, transform=transform,
                       width=ksztalt[1], height=ksztalt[0],
                       resampling=Resampling.nearest) as vrt:
            return vrt.read(1)


def maska_pol(obszar, transform, crs, ksztalt):
    klucz = (tuple(transform), str(crs), ksztalt)
    if obszar.get("klucz_pol") != klucz:
        klasy = np.zeros(ksztalt, dtype="uint8")
        for adres in obszar["worldcover"]:
            kawalek = wczytaj_na_siatke(adres, transform, crs, ksztalt)
            klasy = np.where(klasy > 0, klasy, kawalek)
        obszar["pole"] = klasy == KLASA_POLA
        obszar["klucz_pol"] = klucz
        print(f"  udział pól w obszarze: {obszar['pole'].mean():.2f}")
    return obszar["pole"]


def oblicz_ndvi(red, nir, offset=0):
    brak_danych = (red == 0) | (nir == 0)
    red = red.astype("float32") - offset
    nir = nir.astype("float32") - offset
    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi = (nir - red) / (nir + red)
    ndvi[brak_danych | (red <= 0) | (nir <= 0)] = np.nan
    return ndvi


def oblicz_ndmi(nir, swir, offset=0):
    brak_danych = (nir == 0) | (swir == 0)
    nir = nir.astype("float32") - offset
    swir = swir.astype("float32") - offset
    with np.errstate(divide="ignore", invalid="ignore"):
        ndmi = (nir - swir) / (nir + swir)
    ndmi[brak_danych | (nir <= 0) | (swir <= 0)] = np.nan
    return ndmi


def maskuj_chmury(wskaznik, scl):
    maska = np.isin(scl, [0, 1, 3, 6, 8, 9, 10])
    wskaznik[maska] = np.nan
    return wskaznik


def przetworz_scene(scena, obszar):
    bbox = obszar["bbox"]
    transform, crs = geo_wycinka(scena.assets["red"].href, bbox)
    gminy_utm = obszar["gminy"].to_crs(crs)
    offset = odczytaj_offset(scena)

    red = wczytaj_wycinek(scena.assets["red"].href, bbox)
    nir = wczytaj_wycinek(scena.assets["nir"].href, bbox)
    scl = wczytaj_wycinek(scena.assets["scl"].href, bbox, rozmiar=red.shape)
    swir = wczytaj_wycinek(scena.assets["swir16"].href, bbox, rozmiar=red.shape,
                           metoda=Resampling.bilinear)
    pole = maska_pol(obszar, transform, crs, red.shape)

    ndvi = maskuj_chmury(oblicz_ndvi(red, nir, offset), scl)
    ndmi = maskuj_chmury(oblicz_ndmi(nir, swir, offset), scl)

    wyniki = []
    for _, gmina in gminy_utm.iterrows():
        maska = geometry_mask([gmina.geometry], out_shape=ndvi.shape,
                              transform=transform, invert=True) & pole
        if np.isnan(ndvi[maska]).all():
            continue
        wyniki.append({
            "teryt": gmina["teryt"],
            "nazwa": gmina["nazwa"],
            "powiat": gmina["powiat"],
            "data": scena.datetime.date(),
            "ndvi": np.nanmedian(ndvi[maska]),
            "ndmi": np.nanmedian(ndmi[maska]),
            "chmury_proc": np.isnan(ndvi[maska]).mean() * 100,
        })
    return wyniki


def szereg_dla_roku(rok, obszar):
    sceny = wyszukaj_sceny(obszar["bbox"], f"{rok}-04-01", f"{rok}-09-30")
    sceny_ok = [s for s in sceny
                if kafel_sceny(s) == obszar["kafel"]
                and s.properties["s2:processing_baseline"] >= "04.00"]
    print(f"  {rok}: {len(sceny)} scen -> {len(sceny_ok)} po filtrze")
    if not sceny_ok:
        return pd.DataFrame()

    wyniki = []
    for scena in sceny_ok:
        wyniki.extend(przetworz_scene(scena, obszar))

    df = pd.DataFrame(wyniki)
    if df.empty:
        return df
    df = df.sort_values(by="chmury_proc")
    df = df[df["chmury_proc"] <= MAKS_CHMUR_OBSZARU]
    df = df.drop_duplicates(subset=["data", "teryt"])
    return df.sort_values(by=["data", "nazwa"])


def przygotuj_obszar(kod, nazwa, gminy):
    gminy_powiatu = gminy[gminy["teryt"].str.startswith(kod)]
    bbox = tuple(gminy_powiatu.total_bounds)
    obszar = {
        "nazwa": nazwa,
        "gminy": gminy_powiatu,
        "bbox": bbox,
        "kafel": wybierz_kafel(bbox),
        "worldcover": kafle_worldcover(bbox),
    }
    print(f"Powiat {nazwa}: {len(gminy_powiatu)} gmin, kafel {obszar['kafel']}")
    return obszar


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=True)
    gminy = gpd.read_postgis("SELECT * FROM gminy", engine, geom_col="geometry")

    wyniki = []
    for kod, nazwa in POWIATY.items():
        obszar = przygotuj_obszar(kod, nazwa, gminy)
        for rok in LATA:
            wyniki.append(szereg_dla_roku(rok, obszar))

    df = pd.concat(wyniki, ignore_index=True)
    df.to_csv(OUTPUT / "wielolecie.csv", sep=";", decimal=",", index=False)
    print(df)

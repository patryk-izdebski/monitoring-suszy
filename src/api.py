import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import geopandas as gpd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from matplotlib.patches import Rectangle

from config import engine

STRONA = Path(__file__).resolve().parent / "index.html"

app = FastAPI(title="Monitoring suszy")


@app.get("/")
def strona_glowna():
    return FileResponse(STRONA)


@app.get("/powiaty")
def lista_powiatow():
    df = pd.read_sql("SELECT DISTINCT powiat FROM gminy ORDER BY powiat", engine)
    return df["powiat"].tolist()


@app.get("/gminy")
def lista_gmin():
    df = pd.read_sql("SELECT teryt, nazwa, powiat FROM gminy ORDER BY powiat, nazwa", engine)
    return df.to_dict(orient="records")


@app.get("/gminy/{teryt}/wskazniki")
def wskazniki_gminy(teryt: str):
    df = pd.read_sql("""SELECT rok, miesiac, ndvi, ndmi, vci_ndvi, vci_ndmi, vci, klasa
                        FROM wskazniki WHERE teryt = %(teryt)s ORDER BY rok, miesiac""",
                     engine, params={"teryt": teryt})
    return df.to_dict(orient="records")


@app.get("/ostatni")
def ostatni_okres():
    df = pd.read_sql("SELECT rok, miesiac FROM wskazniki ORDER BY rok DESC, miesiac DESC LIMIT 1", engine)
    return df.to_dict(orient="records")[0]


@app.get("/mapa")
def mapa(rok: int, miesiac: int, powiat: str | None = None):
    sql = """SELECT g.teryt, g.nazwa, g.powiat, g.geometry,
                    w.vci, w.vci_ndvi, w.vci_ndmi, w.klasa, w.ndvi, w.ndmi
             FROM gminy g
             LEFT JOIN wskazniki w
                    ON g.teryt = w.teryt AND w.rok = %(rok)s AND w.miesiac = %(miesiac)s"""
    params = {"rok": rok, "miesiac": miesiac}
    if powiat:
        sql += " WHERE g.powiat = %(powiat)s"
        params["powiat"] = powiat
    df = gpd.read_postgis(sql, engine, params=params, geom_col="geometry")
    df = df.to_crs(4326)
    return json.loads(df.to_json())


@app.get("/raport/{teryt}")
def raport(teryt: str, rok: int, miesiac: int):
    df = pd.read_sql("""SELECT g.nazwa, g.powiat, w.rok, w.miesiac, w.ndvi, w.ndmi,
                               w.vci_ndvi, w.vci_ndmi, w.vci, w.klasa
                        FROM wskazniki w JOIN gminy g ON g.teryt = w.teryt
                        WHERE w.teryt = %(teryt)s""", engine, params={"teryt": teryt})
    if df.empty:
        raise HTTPException(status_code=404, detail="Brak danych dla tej gminy")

    nazwa = df["nazwa"].iloc[0]
    powiat = df["powiat"].iloc[0]
    wybrany = df[(df["rok"] == rok) & (df["miesiac"] == miesiac)]

    fig = plt.figure(figsize=(8.27, 11.69))
    fig.text(0.1, 0.92, f"Raport stanu roślinności – gmina {nazwa}", fontsize=18, weight="bold")
    fig.text(0.1, 0.89, f"Powiat {powiat}, okres: {miesiac:02d}.{rok}", fontsize=12)

    if wybrany.empty:
        fig.text(0.1, 0.84, "Brak danych dla wybranego okresu (zachmurzenie).", fontsize=12)
    else:
        w = wybrany.iloc[0]
        fig.text(0.1, 0.84, f"Wskaźnik kondycji roślinności: {w['vci']:.1f}", fontsize=12)
        fig.text(0.1, 0.81, f"Klasa suszy: {w['klasa']}", fontsize=12)
        fig.text(0.1, 0.78, f"z NDVI: {w['vci_ndvi']:.1f}    z NDMI: {w['vci_ndmi']:.1f}", fontsize=11)
        fig.text(0.1, 0.75, f"NDVI: {w['ndvi']:.3f}    NDMI: {w['ndmi']:.3f}", fontsize=11)

    fig.text(0.1, 0.71, "Klasy (Kogan): <10 ekstremalna, 10–20 silna, 20–30 umiarkowana, "
                        "30–40 łagodna, >40 brak suszy", fontsize=9, color="dimgray")

    siatka = df.pivot(index="rok", columns="miesiac", values="vci")
    ax = fig.add_axes([0.12, 0.1, 0.7, 0.55])
    obraz = ax.imshow(siatka, cmap="RdYlGn", vmin=0, vmax=100)
    fig.colorbar(obraz, ax=ax, label="Wskaźnik kondycji [%]")
    ax.set_xticks(range(len(siatka.columns)), siatka.columns)
    ax.set_yticks(range(len(siatka.index)), siatka.index)
    ax.set_xlabel("Miesiąc")
    ax.set_ylabel("Rok")
    ax.set_title("Wskaźnik kondycji w latach 2018–2026")
    if rok in siatka.index and miesiac in siatka.columns:
        x = list(siatka.columns).index(miesiac)
        y = list(siatka.index).index(rok)
        ax.add_patch(Rectangle((x - 0.5, y - 0.5), 1, 1, fill=False, edgecolor="black", linewidth=2))

    fig.text(0.1, 0.03, "Źródło: Sentinel-2 L2A (Copernicus), ESA WorldCover 2021, opracowanie własne",
             fontsize=8)

    bufor = io.BytesIO()
    fig.savefig(bufor, format="pdf")
    plt.close(fig)
    return Response(bufor.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=raport_{teryt}_{rok}_{miesiac:02d}.pdf"})

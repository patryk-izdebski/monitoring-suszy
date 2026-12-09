# Monitoring suszy rolniczej z danych Sentinel-2

System, który na podstawie zdjęć satelitarnych Sentinel-2 ocenia kondycję upraw i wykrywa suszę rolniczą w gminach. Wyniki trafiają do bazy PostGIS i są pokazywane na interaktywnej mapie z wykresami i raportem PDF dla każdej gminy.

Projekt powstał w ramach pracy inżynierskiej na kierunku Geoinformatyka (Politechnika Krakowska). Obszar badań: powiaty proszowicki i radziejowski, lata 2018–2026.
![Mapa](docs/mapa.png)



## Jak to działa

1. **Wyszukiwanie scen** – katalog STAC (Earth Search) zwraca sceny Sentinel-2 L2A dla obszaru i miesiąca, z filtrem zachmurzenia.
2. **Odczyt tylko potrzebnych danych** – z plików COG pobierane są wyłącznie fragmenty obejmujące gminy (kilka MB zamiast setek GB).
3. **Maskowanie** – chmury i cienie usuwane warstwą SCL, a obliczenia dotyczą tylko pól uprawnych (ESA WorldCover, klasa 40).
4. **Wskaźniki** – NDVI (stan roślinności) i NDMI (wilgotność), mediana dla każdej gminy i miesiąca.
5. **VCI** – porównanie z tym samym miesiącem w innych latach (Kogan): `VCI = (X − min) / (max − min) · 100`. Wartości poniżej 40 oznaczają suszę.
6. **Trend** – test Manna-Kendalla i nachylenie Sena dla mediany sezonowej (IV–IX).
7. **Udostępnianie** – REST API (FastAPI) i mapa w przeglądarce (Leaflet, Chart.js).

## Walidacja

- Porównanie z systemem monitorowania suszy rolniczej IUNG-PIB (dane pobierane skryptem `iung.py`).
- Porównanie z globalnym wskaźnikiem VCI NOAA (`noaa.py`): korelacja Spearmana 0,51 (p ≈ 0,001).

## Technologie

Python (GeoPandas, rasterio, NumPy, pandas, SciPy) · PostgreSQL + PostGIS · FastAPI · HTML, CSS, JavaScript · Leaflet · Chart.js · STAC · Sentinel-2

## Struktura

```
src/
├── config.py     # ustawienia, połączenie z bazą
├── gminy.py      # granice gmin
├── wyszukaj.py   # wyszukiwanie scen i obliczanie wskaźników
├── vci.py        # wskaźnik VCI i klasy suszy
├── trend.py      # test Manna-Kendalla, nachylenie Sena
├── iung.py       # pobieranie danych IUNG do walidacji
├── noaa.py       # pobieranie VCI NOAA do walidacji
├── api.py        # REST API
└── index.html    # mapa
```

## Uruchomienie

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

Skopiuj `.env.example` do `.env` i wpisz dane do swojej bazy PostgreSQL z rozszerzeniem PostGIS. Następnie:

```bash
cd src
python gminy.py
python wyszukaj.py
python vci.py
python trend.py
uvicorn api:app --reload
```

Mapa: http://127.0.0.1:8000 · dokumentacja API: http://127.0.0.1:8000/docs

## Autor

Patryk Izdebski

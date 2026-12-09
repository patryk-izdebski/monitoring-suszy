import geopandas as gpd
import matplotlib.pyplot as plt

from config import engine, PROJEKT, POWIATY

PLIK_GMINY = PROJEKT / "data" / "raw" / "prg" / "A03_Granice_gmin.shp"
RODZAJ_GMINY = {"1": " (miasto)", "2": " (gmina wiejska)", "3": ""}

gminy = gpd.read_file(PLIK_GMINY)
gminy = gminy[gminy["JPT_KOD_JE"].str.startswith(tuple(POWIATY))]
gminy = gminy[["JPT_KOD_JE", "JPT_NAZWA_", "geometry"]]
gminy = gminy.rename(columns={"JPT_KOD_JE": "teryt", "JPT_NAZWA_": "nazwa"})
gminy["powiat"] = gminy["teryt"].str[:4].map(POWIATY)

powtorzone = gminy["nazwa"].duplicated(keep=False)
gminy.loc[powtorzone, "nazwa"] = gminy.loc[powtorzone, "nazwa"] + gminy.loc[powtorzone, "teryt"].str[-1].map(RODZAJ_GMINY)

print(gminy[["teryt", "nazwa", "powiat"]].sort_values("teryt").to_string(index=False))
gminy.to_postgis("gminy", engine, if_exists="replace")

gminy.plot(column="powiat", legend=True, edgecolor="black")
plt.show()

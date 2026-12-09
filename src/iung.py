import re
import time

import lxml.html
import pandas as pd
import requests

from config import engine, OUTPUT

LATA = range(2020, 2027)
UPRAWY = ["Zboża ozime", "Zboża jare", "Kukurydza na ziarno", "Kukurydza na kiszonkę",
          "Rzepak i rzepik", "Ziemniak", "Burak cukrowy"]

ADRES = "https://susza.iung.pulawy.pl/wykazy/{rok},{teryt}/"
NAGLOWEK = "udział powierzchni zagrożonej"


def tekst(el) -> str:
    return " ".join(el.text_content().split())


def liczba(s: str):
    s = s.replace("\xa0", " ").replace("%", "").strip().replace(",", ".")
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def wiersze_tabeli(tab):
    return [[tekst(c) for c in tr.xpath("./th|./td")] for tr in tab.xpath(".//tr")]


def wybierz_tabele(doc):
    kandydaci = []
    for tab in doc.xpath("//table"):
        w = wiersze_tabeli(tab)
        if not w or not any(r and r[0].startswith("Zboża jare") for r in w):
            continue
        poprzedni = " ".join(t.strip() for t in tab.xpath("preceding::text()[normalize-space()][position()<=6]")).lower()
        liczb = sum(liczba(c) is not None for r in w for c in r[1:])
        kandydaci.append((NAGLOWEK in poprzedni, liczb, w))
    if not kandydaci:
        return None
    kandydaci.sort(key=lambda k: (k[0], k[1]), reverse=True)
    return kandydaci[0][2]


def tabela_gminy(teryt: str, rok: int) -> pd.DataFrame:
    odp = requests.get(ADRES.format(rok=rok, teryt=teryt), timeout=30,
                       headers={"User-Agent": "praca-inzynierska-PK (monitoring suszy)"})
    odp.raise_for_status()
    if not odp.encoding or odp.encoding.lower() == "iso-8859-1":
        odp.encoding = odp.apparent_encoding
    w = wybierz_tabele(lxml.html.fromstring(odp.text))
    if w is None:
        (OUTPUT / "iung_debug.html").write_text(odp.text, encoding="utf-8")
        raise ValueError("brak tabeli z 'Zboża jare' – strona zapisana w output/iung_debug.html")
    okresy = [re.sub(r"\D", "", c).zfill(2) for c in w[0][1:]]
    dane = []
    for r in w[1:]:
        nazwa = next((u for u in UPRAWY if r and r[0].startswith(u)), None)
        if nazwa:
            for okres, wart in zip(okresy, r[1:]):
                dane.append({"uprawa": nazwa, "okres": okres, "procent": liczba(wart)})
    return pd.DataFrame(dane)


OUTPUT.mkdir(exist_ok=True)
wyniki = []
bledy = 0
gminy = pd.read_sql("SELECT teryt, nazwa, powiat FROM gminy ORDER BY powiat, nazwa", engine)
for _, g in gminy.iterrows():
    for rok in LATA:
        try:
            t = tabela_gminy(g.teryt, rok)
        except Exception as e:
            print(f"BŁĄD {g.nazwa} {rok}: {e}")
            bledy += 1
            if bledy >= 3 and not wyniki:
                raise SystemExit("Trzy błędy z rzędu na starcie – wyślij plik output/iung_debug.html.")
            continue
        t["teryt"], t["nazwa"], t["powiat"], t["rok"] = g.teryt, g.nazwa, g.powiat, rok
        wyniki.append(t)
        jare02 = t.loc[(t.uprawa == "Zboża jare") & (t.okres == "02"), "procent"]
        print(f"OK   {g.nazwa} {rok}  (zboża jare, okres 02: {jare02.iloc[0] if len(jare02) else 'brak'})")
        time.sleep(1)

if not wyniki:
    raise SystemExit("Nic nie pobrano – sprawdź komunikaty BŁĄD powyżej.")

wynik = pd.concat(wyniki, ignore_index=True)[["teryt", "nazwa", "powiat", "rok", "uprawa", "okres", "procent"]]
wynik.to_sql("iung", engine, if_exists="replace", index=False)
wynik.to_csv(OUTPUT / "iung.csv", index=False, sep=";", decimal=",", encoding="utf-8-sig")
print(f"\nZapisano {len(wynik)} wierszy, w tym {wynik['procent'].notna().sum()} z liczbą "
      f"(reszta to 'x' – uprawa nie monitorowana w danym okresie).")
print(f"Tabela 'iung' w bazie i plik {OUTPUT / 'iung.csv'}")
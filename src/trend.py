
import pandas as pd
import numpy as np
from config import engine

from scipy.stats import norm


df = pd.read_sql("""SELECT w.teryt, w.rok, w.miesiac, w.ndvi, w.ndmi, g.nazwa from wskazniki as w
                        JOIN gminy as g ON
                        g.teryt = w.teryt""", engine)

print(df.head())

df = df[df["miesiac"].isin([4,5,6,7,8,9])]
wynik =df.groupby(["teryt", "nazwa", "rok"])[["ndvi","ndmi"]].median()
print(wynik)

def man_kendall(y):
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

wynik = man_kendall(lista)
print(wynik)
print(wynik)
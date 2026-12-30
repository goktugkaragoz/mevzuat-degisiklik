# 2.5: Belgelerin eki olan PDF'leri, 2.3'teki kodla metne çevirir
import sys

from ortak import proje
from pdf_oku import ay, ayi_oku, metinler, yil

sonuc = proje / "sonuc" / f"ek_okuma_{yil}-{ay:02d}.csv"

if __name__ == "__main__":
    ayi_oku("ek", sonuc, metinler / "ek_farkli_okunanlar.csv", sys.argv[1:])

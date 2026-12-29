# 1.2: İndirilen içindekiler sayfasındaki belgeleri listeler
import re
from pathlib import Path

from bs4 import BeautifulSoup

# Hangi günün sayfası okunacak
gun = "20200102"

# 1.1'de indirilen dosyayı bul ve Türkçe harfleri bozmadan oku
proje = Path(__file__).resolve().parent.parent
sayfa = proje / "veri" / "ham" / gun[:4] / gun[4:6] / f"{gun}.htm"
agac = BeautifulSoup(sayfa.read_bytes().decode("windows-1254"), "html.parser")

# Mevzuat belgesi kalıbı: 20200102-1.htm veya 20200102-4.pdf
kalip = re.compile(rf"{gun}-\d+\.(htm|pdf)")

belgeler = {}
tur = ""
for parca in agac.find_all(["p", "a"]):
    yazi = " ".join(parca.get_text(" ").split())
    dosya = parca.get("href", "")
    if kalip.fullmatch(dosya):
        baslik = yazi.lstrip("–- ")
        if dosya in belgeler:
            # Başlık iki bağlantıya bölünmüşse birleştir
            belgeler[dosya]["baslik"] += " " + baslik
        else:
            belgeler[dosya] = {"tur": tur, "baslik": baslik}
    elif parca.name == "p" and yazi.isupper():
        # Büyük harfli satır yeni bir bölüm başlığıdır
        tur = yazi

for dosya, bilgi in belgeler.items():
    print(f"{dosya:16} | {bilgi['tur']} | {bilgi['baslik'][:70]}")

html = sum(dosya.endswith(".htm") for dosya in belgeler)
print()
print("Toplam belge:", len(belgeler))
print("HTML:", html)
print("PDF :", len(belgeler) - html)

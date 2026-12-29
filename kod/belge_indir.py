# 1.3: Listelenen belgeleri indirir ve her birini belgeler.csv'ye kaydeder
import csv
import hashlib
import time

import requests

# 1.2'nin kodunu çalıştırır, bulduğu belge listesini buraya alır
from belge_listele import belgeler, gun, proje, sayfa

site = f"https://www.resmigazete.gov.tr/eskiler/{gun[:4]}/{gun[4:6]}/"
kimlik = {"User-Agent": "Mozilla/5.0 (academic research)"}
tablo = proje / "veri" / "belgeler.csv"
sutunlar = ["tarih", "dosya", "tur", "baslik", "format", "boyut", "adres", "sha256"]

# Tablo daha önce oluştuysa satırlarını oku, aynı belge iki kez yazılmasın
satirlar = {}
if tablo.exists():
    with tablo.open(encoding="utf-8-sig", newline="") as f:
        satirlar = {satir["dosya"]: satir for satir in csv.DictReader(f, delimiter=";")}

print()
yeni = hazir = 0
hatali = []
for dosya, bilgi in belgeler.items():
    hedef = sayfa.parent / dosya
    if hedef.exists():
        # Daha önce inmiş, siteden yeniden isteme
        icerik = hedef.read_bytes()
        hazir += 1
    else:
        try:
            yanit = requests.get(site + dosya, headers=kimlik, timeout=60)
            yanit.raise_for_status()
        except requests.RequestException as hata:
            print("HATA ", dosya, hata)
            hatali.append(dosya)
            continue
        icerik = yanit.content
        # Belge yerine boş dosya ya da hata sayfası geldiyse kaydetme
        beklenen = b"%pdf" if dosya.endswith(".pdf") else b"<html"
        if beklenen not in icerik[:2000].lower():
            print("HATA ", dosya, "içeriği beklenen türde değil")
            hatali.append(dosya)
            continue
        hedef.write_bytes(icerik)
        yeni += 1
        print("İndi ", dosya, f"{len(icerik) / 1_000_000:.2f} MB")
        time.sleep(1)  # siteyi yormamak için bekle

    satirlar[dosya] = {
        "tarih": f"{gun[:4]}-{gun[4:6]}-{gun[6:]}",
        "dosya": dosya,
        "tur": bilgi["tur"],
        "baslik": bilgi["baslik"],
        "format": "PDF" if dosya.endswith(".pdf") else "HTML",
        "boyut": len(icerik),
        "adres": site + dosya,
        "sha256": hashlib.sha256(icerik).hexdigest(),
    }

with tablo.open("w", encoding="utf-8-sig", newline="") as f:
    yazici = csv.DictWriter(f, sutunlar, delimiter=";")
    yazici.writeheader()
    yazici.writerows(satirlar.values())

tamam = yeni + hazir
print()
print("Yeni indirilen:", yeni)
print("Zaten vardı   :", hazir)
print("Hatalı        :", len(hatali), *hatali)
print(f"Başarı oranı  : {tamam}/{len(belgeler)} (%{100 * tamam / len(belgeler):.1f})")
print("Tablo         :", tablo)

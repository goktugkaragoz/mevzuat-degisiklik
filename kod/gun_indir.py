# 1.1: Resmî Gazete'nin tek bir gününün içindekiler sayfasını indirir
from datetime import date
from pathlib import Path

import requests

# Hangi gün indirilecek (yıl, ay, gün)
gun = date(2020, 1, 2)

# Sayfanın adresi tarihten oluşuyor
adres = f"https://www.resmigazete.gov.tr/eskiler/{gun:%Y/%m/%Y%m%d}.htm"
kimlik = {"User-Agent": "Mozilla/5.0 (academic research)"}

# Sayfayı iste, açılmazsa dur
yanit = requests.get(adres, headers=kimlik, timeout=30)
yanit.raise_for_status()

# Proje klasöründe veri/ham/yıl/ay içine olduğu gibi kaydet
proje = Path(__file__).resolve().parent.parent
hedef = proje / "veri" / "ham" / f"{gun:%Y/%m/%Y%m%d}.htm"
hedef.parent.mkdir(parents=True, exist_ok=True)
hedef.write_bytes(yanit.content)

print("Adres:", adres)
print("Durum:", yanit.status_code)
print("Boyut:", len(yanit.content), "bayt")
print("Dosya:", hedef)

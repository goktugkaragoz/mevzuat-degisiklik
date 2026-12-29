# Ortak: diğer kodların birlikte kullandığı klasör, adres, indirme ve tablo işleri
import csv
import hashlib
import time
from pathlib import Path

import requests

# "sayi" her yerde gazetenin adıdır: "20200102", mükerrerse "20200102M1"
proje = Path(__file__).resolve().parent.parent
tablo = proje / "veri" / "belgeler.csv"
kimlik = {"User-Agent": "Mozilla/5.0 (academic research)"}
sutunlar = ["tarih", "dosya", "cesit", "ana_belge", "tur", "baslik",
            "format", "boyut", "adres", "sha256"]


def klasor(sayi):
    return proje / "veri" / "ham" / sayi[:4] / sayi[4:6]


def site(sayi):
    return f"https://www.resmigazete.gov.tr/eskiler/{sayi[:4]}/{sayi[4:6]}/"


def dogru_mu(ad, icerik):
    """Gelen dosya beklediğimiz türde mi, yoksa boş ya da hata sayfası mı?"""
    bas = icerik[:2000].lower()
    if ad.lower().endswith(".pdf"):
        return b"%pdf" in bas
    if ad.lower().endswith(".htm"):
        return b"<html" in bas
    return len(icerik) > 0 and b"<html" not in bas


def indir(adres, hedef):
    """Dosyayı indirir; sonucu 'hazir', 'yeni', 'yok' ya da 'hata' olarak söyler."""
    if hedef.exists():
        return "hazir"
    for deneme in range(3):
        time.sleep(1)  # siteyi yormamak için bekle
        try:
            yanit = requests.get(adres, headers=kimlik, timeout=60)
        except requests.RequestException:
            continue
        if yanit.status_code == 404:
            return "yok"
        if yanit.ok and dogru_mu(hedef.name, yanit.content):
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_bytes(yanit.content)
            return "yeni"
    return "hata"


def satir_yap(sayi, dosya, bilgi, cesit="belge", ana_belge=""):
    """İnmiş bir dosyanın tablodaki satırını hazırlar."""
    icerik = (klasor(sayi) / dosya).read_bytes()
    uzanti = dosya.rsplit(".", 1)[-1].upper()
    return {
        "tarih": f"{sayi[:4]}-{sayi[4:6]}-{sayi[6:8]}",
        "dosya": dosya,
        "cesit": cesit,
        "ana_belge": ana_belge,
        "tur": bilgi["tur"],
        "baslik": bilgi["baslik"],
        "format": "HTML" if uzanti == "HTM" else uzanti,
        "boyut": len(icerik),
        "adres": site(sayi) + dosya,
        "sha256": hashlib.sha256(icerik).hexdigest(),
    }


def tablo_oku():
    if not tablo.exists():
        return {}
    with tablo.open(encoding="utf-8-sig", newline="") as f:
        return {satir["dosya"]: satir for satir in csv.DictReader(f, delimiter=";")}


def tablo_yaz(hedef, sutun_adlari, satirlar):
    # utf-8-sig ve noktalı virgül: Excel Türkçe harfleri ve sütunları doğru açsın
    with hedef.open("w", encoding="utf-8-sig", newline="") as f:
        yazici = csv.DictWriter(f, sutun_adlari, delimiter=";")
        yazici.writeheader()
        yazici.writerows(satirlar)

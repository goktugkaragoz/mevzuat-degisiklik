# 1.5: Kalan aylarda yalnız HTML belgeleri ve ekleri indirir; PDF belgelerin metni veri setinde var
import json
import sys
from calendar import monthrange
from collections import Counter, defaultdict
from datetime import date

import requests
from bs4 import BeautifulSoup

from belge_listele import belgeleri_bul
from gun_indir import sayfa_indir
from ocr import veri_seti_adresi, veri_seti_klasoru
from ortak import (indir, kimlik, klasor, proje, satir_yap, site, sutunlar, tablo, tablo_oku,
                   tablo_yaz)

YILLAR = range(2020, 2027)
rapor_sutunlari = ["gazete", "sayi_no", "belge", "html", "hazir_pdf", "inen_pdf", "ek", "resim",
                   "veri_setinde_yok", "sayfada_yok", "hatali"]


def yili_indir(yil):
    """Veri setinin yıl dosyasını indirir, aylara böler: veri/veri_seti/2021-03.jsonl"""
    print(f"{yil} yılının hazır metinleri iniyor...", flush=True)
    gecici = veri_seti_klasoru / f"{yil}.yarim"
    veri_seti_klasoru.mkdir(parents=True, exist_ok=True)
    with (requests.get(f"{veri_seti_adresi}/{yil}.jsonl", headers=kimlik, stream=True,
                       timeout=120) as yanit, gecici.open("wb") as f):
        yanit.raise_for_status()
        for parca in yanit.iter_content(1_000_000):
            f.write(parca)
    aylar = defaultdict(list)
    for satir in gecici.read_bytes().splitlines():
        aylar[json.loads(satir)["tarih"][:7]].append(satir)
    for ay, satirlar in aylar.items():
        hedef = veri_seti_klasoru / f"{ay}.jsonl"
        if not hedef.exists():
            hedef.write_bytes(b"\n".join(satirlar))
    gecici.unlink()


def hazir_belgeler(ay):
    """Veri setinin o ayını verir: {dosya: belge}."""
    hedef = veri_seti_klasoru / f"{ay}.jsonl"
    if not hedef.exists():
        yili_indir(ay[:4])
    return {b["id"]: b for b in map(json.loads, hedef.read_bytes().splitlines())}


def ekleri_bul(sayi, dosya):
    """HTML belgenin içindeki ekleri ve resimleri bulur (ay_indir.py'dekinin aynısı)."""
    metin = (klasor(sayi) / dosya).read_bytes().decode("windows-1254", "replace")
    ana = dosya.removesuffix(".htm")
    ekler = {}
    for parca in BeautifulSoup(metin, "html.parser").find_all(["a", "img"]):
        ad = (parca.get("href") or parca.get("src") or "").removeprefix(site(sayi))
        if ad.startswith((ana + "-", ana + "_")):
            ekler[ad] = "ek" if parca.name == "a" else "resim"
    return ekler


def inmeyen_satir(sayi, dosya, bilgi):
    """PDF'i indirilmeyen belgenin tablodaki satırı: boyutu 0, özeti (sha256) boş."""
    return {"tarih": f"{sayi[:4]}-{sayi[4:6]}-{sayi[6:8]}", "dosya": dosya, "cesit": "belge",
            "ana_belge": "", "tur": bilgi["tur"], "baslik": bilgi["baslik"], "format": "PDF",
            "boyut": 0, "adres": site(sayi) + dosya, "sha256": ""}


def sayi_isle(sayi, hazir, satirlar):
    """Bir sayının HTML belgelerini ve eklerini indirir, özet satırını verir."""
    belgeler, sayac, hatali = belgeleri_bul(sayi), Counter(), []

    def al(dosya, bilgi, cesit="belge", ana_belge=""):
        """Dosyayı indirir, tabloya yazar; inmediyse hatalılara ekler."""
        if indir(site(sayi) + dosya, klasor(sayi) / dosya) not in ("yeni", "hazir"):
            hatali.append(dosya)
            return False
        satirlar[dosya] = satir_yap(sayi, dosya, bilgi, cesit, ana_belge)
        return True

    for dosya, bilgi in belgeler.items():
        if dosya.endswith(".pdf"):
            if dosya in hazir and not (klasor(sayi) / dosya).exists():
                satirlar[dosya] = inmeyen_satir(sayi, dosya, bilgi)
                sayac["hazir_pdf"] += 1
            else:  # veri setinde yoksa PDF'in kendisi iner
                sayac["inen_pdf"] += al(dosya, bilgi)
        elif al(dosya, bilgi):
            sayac["html"] += 1
            for ad, cesit in ekleri_bul(sayi, dosya).items():
                sayac[cesit] += al(ad, bilgi, cesit, dosya)

    gunluk = {d for d in hazir if d.split("-")[0] == sayi}
    return {"gazete": sayi, "sayi_no": next((hazir[d]["sayi"] for d in gunluk), ""),
            "belge": len(belgeler),
            **{s: sayac[s] for s in ("html", "hazir_pdf", "inen_pdf", "ek", "resim")},
            "veri_setinde_yok": " ".join(sorted(set(belgeler) - gunluk)),
            "sayfada_yok": " ".join(sorted(gunluk - set(belgeler))),
            "hatali": " ".join(hatali)}


def ayi_indir(ay):
    """Ayın bütün sayılarını indirir, günlük özeti yazar; hatalı dosya sayısını verir."""
    hazir, satirlar, gunluk = hazir_belgeler(ay), tablo_oku(), []
    for gun in range(1, monthrange(int(ay[:4]), int(ay[5:]))[1] + 1):
        tarih = f"{ay.replace('-', '')}{gun:02d}"
        sayi, mukerrer = tarih, 0
        # Önce günün asıl sayısı, sonra varsa mükerrerleri (M1, M2, ...)
        while (durum := sayfa_indir(sayi)) in ("yeni", "hazir"):
            gunluk.append(sayi_isle(sayi, hazir, satirlar))
            mukerrer += 1
            sayi = f"{tarih}M{mukerrer}"
        if durum == "hata" or mukerrer == 0:
            gunluk.append(dict.fromkeys(rapor_sutunlari, "") | {"gazete": sayi,
                                                                "hatali": "sayfa"})
    tablo_yaz(tablo, sutunlar, satirlar.values())
    # Veri setinde olup sitede hiç açılmayan sayı kaldı mı?
    for sayi in sorted({d.split("-")[0] for d in hazir} - {g["gazete"] for g in gunluk}):
        gunluk.append(dict.fromkeys(rapor_sutunlari, "") | {"gazete": sayi, "hatali": "sayfa"})
    tablo_yaz(rapor(ay), rapor_sutunlari, gunluk)

    toplam = {s: sum(g[s] or 0 for g in gunluk) for s in rapor_sutunlari[2:8]}
    farkli = {s: sum(len(g[s].split()) for g in gunluk) for s in rapor_sutunlari[8:]}
    print(f"{ay} | {toplam['belge']:3} belge: {toplam['html']} HTML indi, "
          f"{toplam['hazir_pdf']} PDF hazır, {toplam['inen_pdf']} PDF indi | "
          f"{toplam['ek']} ek, {toplam['resim']} resim | "
          f"veri setinde yok {farkli['veri_setinde_yok']}, sayfada yok {farkli['sayfada_yok']}, "
          f"hatalı {farkli['hatali']}", flush=True)
    return farkli["hatali"]


def rapor(ay):
    return proje / "sonuc" / f"kalan_indirme_{ay}.csv"


def bitti_mi(ay):
    """Ay daha önce (1.4 ile ya da bu kodla) hatasız indiyse yeniden bakılmaz."""
    if (proje / "sonuc" / f"indirme_{ay}.csv").exists():
        return True
    if not rapor(ay).exists():
        return False
    return all(satir.endswith(";") for satir in
               rapor(ay).read_text(encoding="utf-8-sig").splitlines()[1:])


if __name__ == "__main__":
    # "kalan_indir.py" bütün ayları, "kalan_indir.py 2021" o yılı, "... 2021-03" o ayı indirir
    istenen = sys.argv[1:] or [str(yil) for yil in YILLAR]
    aylar = [f"{yil}-{ay:02d}" for yil in YILLAR for ay in range(1, 13)]
    aylar = [ay for ay in aylar if any(ay.startswith(i) for i in istenen)
             and ay < f"{date.today():%Y-%m}" and not bitti_mi(ay)]  # bitmemiş ay inmez
    print(len(aylar), "ay inecek")
    hatali = sum(ayi_indir(ay) for ay in aylar)
    print("Hatalı:", hatali, "" if not hatali else "(aynı komut yalnız hatalı ayları tamamlar)")

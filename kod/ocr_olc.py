# 2.2: OCR'ın harf hata oranını, doğru metni bilinen sayfalarda ölçer
import csv
import html
import random
import re
import time
from collections import Counter

import pypdfium2 as pdfium
import requests
from bs4 import BeautifulSoup, Comment
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

import ocr
from ortak import kimlik, klasor, proje, tablo_oku, tablo_yaz

# Hangi ay, her karardan kaç sayfa
yil, ay = 2020, 1
SAYFA = 2
# Kurallar bu listedeki sayfalara bakılarak yazıldı; ölçüme katılmaz
gelistirme = proje / "sonuc" / "ocr_gelistirme_sayfalari.csv"
kontrol = proje / "veri" / "kontrol"

aym = "https://kararlarbilgibankasi.anayasa.gov.tr/api/core/public/search"
okuyanlar = ["tesseract", "mac", "veri seti", "birleşik"]


def aym_sor(**soru):
    time.sleep(1)  # siteyi yormamak için bekle
    yanit = requests.post(aym, json={"kararTipi": "BireyselBasvuru", "page": "0",
                                     "size": "5", **soru}, headers=kimlik, timeout=60)
    yanit.raise_for_status()
    return yanit.json()["data"]


def dogru_metin(basvuru_no):
    """Kararın yazısını Anayasa Mahkemesi'nin sitesinden alır (bir kez indirir)."""
    hedef = proje / "veri" / "aym" / (basvuru_no.replace("/", "-") + ".htm")
    if not hedef.exists():
        kararlar = [k for k in aym_sor(basvuruNo=basvuru_no) if k["basvuruNo"] == basvuru_no]
        if len(kararlar) != 1:
            return ""
        icerik = aym_sor(id=kararlar[0]["id"])[0].get("icerik") or ""
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(icerik, encoding="utf-8")
    sayfa = BeautifulSoup(hedef.read_text(encoding="utf-8"), "html.parser")
    for parca in sayfa(["script", "style", "head", "xml"]):
        parca.decompose()
    for not_ in sayfa.find_all(string=lambda y: isinstance(y, Comment)):
        not_.extract()
    for blok in sayfa(["p", "br", "div", "td", "li", "h1", "h2", "h3"]):
        blok.append(" ")
    return " ".join(sayfa.get_text().split())


def bolumu_bul(tam, okunan):
    """Sayfanın, kararın tam metninde nereden nereye kadar olduğunu bulur."""
    okunan = " ".join(okunan.split())
    bas = fuzz.partial_ratio_alignment(okunan[:90], tam)
    # Sonu, sayfanın uzunluğuna göre beklenen yerin çevresinde ara
    en_az = max(0, len(okunan) - 300)
    kalan = tam[bas.dest_start: bas.dest_start + len(okunan) + 900]
    son = fuzz.partial_ratio_alignment(okunan[-90:], kalan[en_az:])
    if son is None or min(bas.score, son.score) < 85:
        return ""
    return kalan[:en_az + son.dest_end]


def site_duzelt(metin):
    """Site metni kendiliğinden değiştirmiş: "35. maddesi" -> "35. Maddesi" gibi."""
    metin = re.sub(r"(?<=\d\.)(\s?)(Madde|Ve\b)", lambda b: b.group().lower(), metin)
    return metin.replace("©", "(c)").replace("½", "1/2")


def sade(metin):
    """Boşluğu ve tırnak/tire biçimini saymadan karşılaştırmak için."""
    return ocr.anahtar("".join(ocr.temizle(metin).split())).replace("''", '"')


def en_yakin(belge, dogru):
    """Veri setinde sayfa ayrımı yok; doğru metne en çok benzeyen parçayı alır."""
    belge, dogru = sade(" ".join(belge)), sade(dogru)
    bas = fuzz.partial_ratio_alignment(dogru[:80], belge).dest_start
    adaylar = (belge[bas:bas + n] for n in range(len(dogru) - 400, len(dogru) + 401))
    return min(adaylar, key=lambda aday: Levenshtein.distance(dogru, aday))


def isaretler(kelimeler, supheliler):
    """Birleşik metnin her harfi için: şüpheli diye işaretlenmiş mi?"""
    return [i in supheliler for i, k in enumerate(kelimeler) for _ in sade(k)]


def kontrol_sayfasi(kalanlar):
    """Her farkın taramadaki resmini yan yana gösteren sayfayı yazar."""
    satirlar = "".join(
        f"<tr><td>{i}</td><td>{k['dosya']}<br>sayfa {k['sayfa']}</td>"
        f"<td><img src='{i}.png' width=760></td>"
        f"<td>{html.escape(k['site'])}</td><td>{html.escape(k['okunan'])}</td>"
        f"<td>{k['isaretli']}</td></tr>" for i, k in enumerate(kalanlar, 1))
    (kontrol / "kontrol.html").write_text(
        "<meta charset=utf-8><title>OCR kontrol</title><style>body{font:15px sans-serif}"
        "td,th{border:1px solid #bbb;padding:6px}table{border-collapse:collapse}</style>"
        "<h2>Doğru metinle birleşik okumanın ayrıştığı yerler</h2>"
        "<table><tr><th>No<th>Belge<th>Taramada<th>Sitede<th>Bizim okuma<th>Şüpheli mi</tr>"
        + satirlar + "</table>", encoding="utf-8")


if __name__ == "__main__":
    kararlar = {}
    for satir in tablo_oku().values():
        no = re.search(r"(\d{4}/\d+) Başvuru Numaralı", satir["baslik"])
        if no and satir["format"] == "PDF" and satir["tarih"].startswith(f"{yil}-{ay:02d}"):
            kararlar[satir["dosya"]] = no.group(1)
    with gelistirme.open(encoding="utf-8-sig", newline="") as f:
        gorulen = {(s["dosya"], int(s["sayfa"])) for s in csv.DictReader(f, delimiter=";")}

    kontrol.mkdir(parents=True, exist_ok=True)
    rastgele = random.Random(2020)  # aynı sayı, her çalıştırmada aynı sayfalar
    tesseract, veri_seti = ocr.tesseract_ac(), ocr.veri_seti_oku(yil, ay)
    harf, hata, durumlar, sayfalar, kalanlar = 0, Counter(), Counter(), [], []

    for dosya, basvuru_no in sorted(kararlar.items()):
        yol, tam = klasor(dosya) / dosya, dogru_metin(basvuru_no)
        with pdfium.PdfDocument(yol) as pdf:  # kapak ve imza sayfaları dışarıda
            aralik = [n for n in range(2, len(pdf)) if (dosya, n) not in gorulen]
        for no in sorted(rastgele.sample(aralik, min(SAYFA, len(aralik)))):
            resim = ocr.sayfa_resmi(yol, no)
            t, m = ocr.tesseract_oku(tesseract, resim), ocr.mac_oku(resim)
            satirlar = ocr.satirlari_al(tesseract)
            kelimeler, supheliler, yerler = ocr.birlestir(t, m, veri_seti.get(dosya))
            dogru = bolumu_bul(tam, t)
            if not dogru:
                print(f"{dosya} s.{no}: doğru metinde bulunamadı, ölçülmedi")
                continue

            d, b = sade(dogru), "".join(sade(k) for k in kelimeler)
            okumalar = {"tesseract": sade(t), "mac": sade(m), "birleşik": b,
                        "veri seti": en_yakin(veri_seti.get(dosya, []), dogru)}
            sonuc = {ad: Levenshtein.distance(d, o) for ad, o in okumalar.items()}
            harf += len(d)
            hata.update(sonuc)
            hata["gerçek"] += Levenshtein.distance(
                sade(site_duzelt(dogru)).translate(ocr.SAPKASIZ), b.translate(ocr.SAPKASIZ))
            durumlar.update(y["durum"] for y in yerler)
            supheli = sum(y["durum"] == "şüpheli" for y in yerler)
            sayfalar.append({"dosya": dosya, "sayfa": no, "harf": len(d), **sonuc,
                             "supheli": supheli})
            print(f"{dosya} s.{no}: {len(d)} harf, hata:",
                  ", ".join(f"{ad} {sonuc[ad]}" for ad in okuyanlar), f"| şüpheli {supheli}")

            isaret = isaretler(kelimeler, supheliler)
            for ayni, d1, d2, b1, b2 in ocr.farklar(d, b):
                if ayni:
                    continue
                okunan = b[max(0, b1 - 15): b2 + 10]
                kutu = max(satirlar, key=lambda s: fuzz.partial_ratio(okunan, sade(s[0])))[1]
                kalanlar.append({
                    "dosya": dosya, "sayfa": no, "okunan": okunan,
                    "site": d[max(0, d1 - 15): d2 + 10],
                    "isaretli": "evet" if any(isaret[max(0, b1 - 1): b2 + 1]) else "hayır"})
                resim.crop((0, max(0, kutu[1] - 75), resim.width, kutu[3] + 75)).save(
                    kontrol / f"{len(kalanlar)}.png")

    ek = f"{yil}-{ay:02d}.csv"
    tablo_yaz(proje / "sonuc" / f"ocr_olcum_{ek}",
              ["dosya", "sayfa", "harf", *okuyanlar, "supheli"], sayfalar)
    tablo_yaz(kontrol / f"kalan_{ek}",
              ["dosya", "sayfa", "site", "okunan", "isaretli"], kalanlar)
    kontrol_sayfasi(kalanlar)

    print(f"\n{len(sayfalar)} sayfa, {harf} harf")
    for ad in okuyanlar:
        print(f"   {ad:10}: {hata[ad]:4} hata  (%{100 * hata[ad] / harf:.2f})")
    print(f"   birleşik, sitenin değiştirdikleri ve î/â/û sayılmazsa: {hata['gerçek']} hata "
          f"(%{100 * hata['gerçek'] / harf:.2f})")
    print("Farklı okunan yerler:", dict(durumlar))
    print(f"Birleşik metinde kalan fark: {len(kalanlar)} yer,",
          sum(k["isaretli"] == "evet" for k in kalanlar), "tanesi zaten şüpheli diye işaretli")
    print("Kontrol sayfası:", kontrol / "kontrol.html")

# 2.2-2.3: OCR'ın harf hata oranını, doğru metni bilinen sayfalarda ölçer
import csv
import html
import random
import re
from collections import Counter

import pypdfium2 as pdfium
from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

import aym
import ocr
from ortak import klasor, proje, tablo_oku, tablo_yaz

# Hangi ay, kaçıncı sınav, her karardan kaç sayfa. Bir sınavın yanlışlarına bakıp
# kural değiştirince o sayfalar aşağıdaki listeye geçer, yeni sınav yeni sayfalarla olur
yil, ay = 2020, 1
SINAV = 2
SAYFA = 3
# Kurallar bu listedeki sayfalara bakılarak yazıldı; ölçüme katılmaz
gelistirme = proje / "sonuc" / "ocr_gelistirme_sayfalari.csv"
kontrol = proje / "veri" / "kontrol"

okuyanlar = ["tesseract", "mac", "veri seti", "birleşik"]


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


def isaretler(kelimeler):
    """Birleşik metnin her harfi için: şüpheli diye işaretlenmiş mi?"""
    return [supheli for _, k, supheli in kelimeler for _ in sade(k)]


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
        tur, no = aym.karar_no(satir["baslik"]) or ("", "")
        if (tur == "BireyselBasvuru" and satir["format"] == "PDF"
                and satir["tarih"].startswith(f"{yil}-{ay:02d}")):
            kararlar[satir["dosya"]] = no
    with gelistirme.open(encoding="utf-8-sig", newline="") as f:
        gorulen = {(s["dosya"], int(s["sayfa"])) for s in csv.DictReader(f, delimiter=";")}

    kontrol.mkdir(parents=True, exist_ok=True)
    rastgele = random.Random(2019 + SINAV)  # aynı sayı, her çalıştırmada aynı sayfalar
    tesseract, veri_seti = ocr.tesseract_ac(), ocr.veri_seti_oku(yil, ay)
    harf, hata, durumlar, sayfalar, kalanlar = 0, Counter(), Counter(), [], []

    for dosya, basvuru_no in sorted(kararlar.items()):
        yol = klasor(dosya) / dosya
        tam = " ".join(aym.karar_metni("BireyselBasvuru", basvuru_no).split())
        with pdfium.PdfDocument(yol) as pdf:  # kapak ve imza sayfaları dışarıda
            aralik = [n for n in range(2, len(pdf)) if (dosya, n) not in gorulen]
        for no in sorted(rastgele.sample(aralik, min(SAYFA, len(aralik)))):
            resim = ocr.sayfa_resmi(yol, no)
            parcalar = ocr.sayfa_oku(tesseract, resim)
            sonuclar, yerler = ocr.birlestir(parcalar, veri_seti.get(dosya))
            kelimeler = [k for parca in sonuclar for k in parca]
            t, m = (" ".join(p[i] for p in parcalar) for i in (1, 2))
            dogru = bolumu_bul(tam, t)
            if not dogru:
                print(f"{dosya} s.{no}: doğru metinde bulunamadı, ölçülmedi")
                continue

            d, b = sade(dogru), "".join(sade(k) for _, k, _ in kelimeler)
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

            isaret, satirlar = isaretler(kelimeler), ocr.tesseract_oku(tesseract, resim)[1]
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
    tablo_yaz(proje / "sonuc" / f"ocr_olcum{SINAV}_{ek}",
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

# 2.3: Bir ayın PDF belgelerini metne çevirir, sonucu hazır veri setiyle karşılaştırır
import csv
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import cache

import objc
import pypdfium2 as pdfium

import aym
import ocr
from ortak import klasor, proje, tablo_oku, tablo_yaz

# Hangi ay okunacak, aynı anda kaç sayfa okunacak
yil, ay = 2020, 1
ISCI = 4

# Sayfadaki şüpheli kelime payı bunu geçerse sayfa "zor"dur: harita, formül, yabancı dil
ZOR = 0.20

metinler = proje / "veri" / "metin" / f"{yil}" / f"{ay:02d}"
sonuc = proje / "sonuc" / f"pdf_okuma_{yil}-{ay:02d}.csv"
sutunlar = ["dosya", "tur", "kaynak", "sayfa", "tablo", "zor_sayfa", "kelime", "supheli",
            "ortak_yuzde", "bizde_eksik", "veri_setinde_eksik"]
yer_sutunlari = ["dosya", "sayfa", "durum", "once", "tesseract", "mac", "veri_seti", "secilen"]

BASLIK = re.compile(r"^.*Resm. Gazete +Say.*\n?", re.M)
tesseract = cache(ocr.tesseract_ac)  # her işçi bunları bir kez açar
veri_seti = cache(ocr.veri_seti_oku)


def sayfa_isle(is_):
    """Bir sayfayı okur: (yazı, kelime sayısı, şüpheli kelime sayısı, tablo mu, yerler)."""
    dosya, no = is_
    with objc.autorelease_pool():  # Mac'in OCR'ı belleği sayfa bitince boşaltsın
        parcalar = ocr.sayfa_oku(tesseract(), ocr.sayfa_resmi(klasor(dosya) / dosya, no))
    if no == 1:  # "2 Ocak 2020 PERŞEMBE  Resmî Gazete  Sayı : 30996" satırı metin değil
        parcalar[0] = tuple(BASLIK.sub("", p) for p in parcalar[0])
    kelimeler, yerler = ocr.birlestir(parcalar, veri_seti(yil, ay).get(dosya))
    supheliler = [supheli for parca in kelimeler for _, _, supheli in parca]
    yerler = [{"dosya": dosya, "sayfa": no, **y} for y in yerler
              if y["durum"] in ("şüpheli", "veri seti farklı")]
    tablo = any(bitis == " | " for bitis, _, _ in parcalar)
    return (ocr.yaziya_cevir(parcalar, kelimeler), len(supheliler), sum(supheliler),
            tablo, yerler)


def eksikler(a, b, dizi=3, en_az=10):
    """a'da olup b'de hiç geçmeyen, en az 10 kelimelik bölümlerin toplam uzunluğu."""
    var = {tuple(b[i:i + dizi]) for i in range(len(b))}
    toplam = art_arda = 0
    for i in range(len(a) + 1):
        if i < len(a) and tuple(a[i:i + dizi]) not in var:
            art_arda += 1
            continue
        toplam += art_arda if art_arda >= en_az else 0
        art_arda = 0
    return toplam


def karsilastir(metin, belge):
    """Metni veri setindekiyle karşılaştırır; sıraya değil ortak kelimelere bakar."""
    if not belge:
        return {}
    a = [ocr.anahtar(k) for k in metin.split() if k != "|"]
    b = [ocr.anahtar(k) for k in belge]
    ortak = (Counter(a) & Counter(b)).total()
    return {"ortak_yuzde": round(200 * ortak / (len(a) + len(b)), 1),
            "bizde_eksik": eksikler(b, a), "veri_setinde_eksik": eksikler(a, b)}


def belge_oku(satir, isciler):
    """Belgenin metnini, özetini ve farklı okunan yerlerini verir."""
    dosya = satir["dosya"]
    with pdfium.PdfDocument(klasor(dosya) / dosya) as pdf:
        sayfa = len(pdf)
    ozet = {"dosya": dosya, "tur": satir["tur"], "sayfa": sayfa}

    karar = satir["cesit"] == "belge" and aym.karar_no(satir["baslik"])
    if karar and (metin := aym.karar_metni(*karar, satir["baslik"])):
        ozet |= {"kaynak": "AYM sitesi", "kelime": len(metin.split()), "supheli": 0,
                 "tablo": 0, "zor_sayfa": 0}
        return metin, ozet, []

    sayfalar = list(isciler.map(sayfa_isle, [(dosya, no) for no in range(1, sayfa + 1)]))
    metin = "\n".join(f"[sayfa {no}]\n{s[0]}" for no, s in enumerate(sayfalar, 1))
    ozet |= {"kaynak": "OCR", "kelime": sum(s[1] for s in sayfalar),
             "supheli": sum(s[2] for s in sayfalar), "tablo": sum(s[3] for s in sayfalar),
             "zor_sayfa": sum(s[2] > ZOR * s[1] for s in sayfalar)}
    return metin, ozet, [yer for s in sayfalar for yer in s[4]]


def eskiyi_oku(yol):
    if not yol.exists():
        return []
    with yol.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def ayi_oku(cesit, sonuc, yer_dosyasi, yeniden=()):
    """Ayın belgelerini ("belge") ya da eklerini ("ek") okur, metinleri ve özeti yazar."""
    metinler.mkdir(parents=True, exist_ok=True)
    tesseract(), veri_seti(yil, ay)  # indirilecek dosyalar işçilerden önce insin
    belgeler = [s for s in tablo_oku().values() if s["format"] == "PDF"
                and s["cesit"] == cesit and s["tarih"].startswith(f"{yil}-{ay:02d}")]
    sirasi = {s["dosya"]: i for i, s in enumerate(belgeler)}

    # Yarıda kesilirse kaldığı belgeden sürer; "yeniden" istenenleri baştan okur
    ozetler, yerler = eskiyi_oku(sonuc), eskiyi_oku(yer_dosyasi)
    bitenler = {o["dosya"] for o in ozetler if (metinler / f"{o['dosya']}.txt").exists()}
    bitenler -= set(yeniden)
    ozetler = [o for o in ozetler if o["dosya"] in bitenler]
    yerler = [y for y in yerler if y["dosya"] in bitenler]

    with ProcessPoolExecutor(ISCI) as isciler:
        for sira, satir in enumerate(belgeler, 1):
            dosya = satir["dosya"]
            if dosya in bitenler:
                continue
            metin, ozet, farkli = belge_oku(satir, isciler)
            ozet |= karsilastir(metin.replace("[sayfa ", " ["), veri_seti(yil, ay).get(dosya))
            (metinler / f"{dosya}.txt").write_text(metin, encoding="utf-8")
            ozetler = sorted([*ozetler, ozet], key=lambda o: sirasi[o["dosya"]])
            yerler = sorted([*yerler, *farkli], key=lambda y: sirasi[y["dosya"]])
            tablo_yaz(sonuc, sutunlar, ozetler)
            tablo_yaz(yer_dosyasi, yer_sutunlari, yerler)
            print(f"{sira}/{len(belgeler)} {dosya}: {ozet['kaynak']}, {ozet['sayfa']} sayfa, "
                  f"{ozet['kelime']} kelime, {ozet['supheli']} şüpheli, "
                  f"veri setiyle ortak %{ozet.get('ortak_yuzde', '-')}", flush=True)

    print()
    for kaynak in ("AYM sitesi", "OCR"):
        grup = [o for o in ozetler if o["kaynak"] == kaynak]
        if not grup:
            continue
        kelime, supheli = (sum(int(o[s]) for o in grup) for s in ("kelime", "supheli"))
        print(f"{kaynak}: {len(grup)} belge, {sum(int(o['sayfa']) for o in grup)} sayfa, "
              f"{kelime} kelime, {supheli} şüpheli (%{100 * supheli / max(kelime, 1):.2f})")
    print("Metinler:", metinler)


if __name__ == "__main__":
    # Belge adı verilirse yalnız onlar yeniden okunur: pdf_oku.py 20200102-5.pdf
    ayi_oku("belge", sonuc, metinler / "farkli_okunanlar.csv", sys.argv[1:])

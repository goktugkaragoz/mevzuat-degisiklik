# 2.8: Kalan aylarda yalnız mevzuatı değiştiren PDF'leri bulur, indirir ve OCR ile kendimiz okuruz
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import cache

import objc
import pypdfium2 as pdfium

import ocr
from degisiklik import degisiklikler
from degisiklik_cikar import ATLANAN
from hazir_metin import markdowndan, ocr_okundu_mu
from kalan_indir import hazir_belgeler
from ortak import indir, klasor, proje, site, tablo_oku, tablo_yaz
from pdf_oku import BASLIK, ISCI, eskiyi_oku, karsilastir

# Hazır veri setinin metnine dokunulmaz; bizim okumamız ayrı klasörde durur
metinler = proje / "veri" / "metin_ocr"
sonuc = proje / "sonuc" / "degisen_pdf.csv"
sutunlar = ["dosya", "tur", "neden", "sayfa", "kelime", "supheli", "ortak_yuzde",
            "bizde_eksik", "veri_setinde_eksik"]

# Başlığı değişiklik bildiren belgeler: "... Değişiklik Yapılmasına Dair", "... Ek Karar"
DEGISIKLIK = re.compile(r"değişiklik|değiştirilmesi|yürürlükten kaldır|eklenmesi|ek karar")
KADRO = re.compile(r"kadrolar\w* değişiklik")  # yalnız personel sayısı listesi, mevzuat metni değil
tesseract = cache(ocr.tesseract_ac)  # her işçi bunu bir kez açar


def neden(satir, markdown):
    """Belge neden okunacak: "metin" (kurallar değişiklik buldu), "başlık", ikisi ya da ""."""
    baslik = " ".join(satir["baslik"].replace("İ", "i").replace("I", "ı").lower().split())
    if KADRO.search(baslik):
        return ""
    bulunan = ["metin"] if degisiklikler(markdowndan(markdown), True) else []
    return " + ".join(bulunan + (["başlık"] if DEGISIKLIK.search(baslik) else []))


def ayi_sec(is_):
    """Ayın okunacak PDF'lerini verir: [(satır, neden, veri setindeki metin)]"""
    ay, satirlar = is_
    hazir, secilen = hazir_belgeler(ay), []
    for satir in satirlar:
        belge = hazir.get(satir["dosya"])
        if belge and (n := neden(satir, belge["markdown"])):
            secilen.append((satir, n, belge["markdown"], belge.get("sayfa") or 0))
    return secilen


def sec(istenen):
    """Metni veri setinden gelen aylardaki bütün adaylar, kısa belgeler önce."""
    aylar = {}
    for satir in tablo_oku().values():
        ay = satir["tarih"][:7]
        if (satir["cesit"] == "belge" and satir["format"] == "PDF" and not ocr_okundu_mu(ay)
                and not any(a in satir["tur"] for a in ATLANAN)
                and (not istenen or any(ay.startswith(i) for i in istenen))):
            aylar.setdefault(ay, []).append(satir)
    for ay in aylar:  # inmemiş yıl dosyası varsa işçilerden önce, bir kez insin
        hazir_belgeler(ay)
    with ProcessPoolExecutor(ISCI) as isciler:
        adaylar = [a for ay in isciler.map(ayi_sec, aylar.items()) for a in ay]
    return sorted(adaylar, key=lambda a: a[3])


def sayfa_isle(is_):
    """Bir sayfayı iki OCR ile okur, veri setiyle birleştirir: (yazı, kelime, şüpheli)"""
    dosya, no, belge = is_
    with objc.autorelease_pool():
        parcalar = ocr.sayfa_oku(tesseract(), ocr.sayfa_resmi(klasor(dosya) / dosya, no))
    if no == 1:
        parcalar[0] = tuple(BASLIK.sub("", p) for p in parcalar[0])
    kelimeler, _ = ocr.birlestir(parcalar, belge)
    supheliler = [supheli for parca in kelimeler for _, _, supheli in parca]
    return ocr.yaziya_cevir(parcalar, kelimeler), len(supheliler), sum(supheliler)


def belge_oku(satir, markdown, isciler):
    """Belgenin bizim okuduğumuz metnini ve özetini verir."""
    dosya, belge = satir["dosya"], ocr.duz_yazi(markdown).split()
    with pdfium.PdfDocument(klasor(dosya) / dosya) as pdf:
        sayfa = len(pdf)
    sayfalar = list(isciler.map(sayfa_isle, [(dosya, no, belge) for no in range(1, sayfa + 1)]))
    metin = "\n".join(f"[sayfa {no}]\n{s[0]}" for no, s in enumerate(sayfalar, 1))
    ozet = {"dosya": dosya, "tur": satir["tur"], "sayfa": sayfa,
            "kelime": sum(s[1] for s in sayfalar), "supheli": sum(s[2] for s in sayfalar)}
    return metin, ozet | karsilastir(metin.replace("[sayfa ", " ["), belge)


if __name__ == "__main__":
    # "degisen_pdf.py" bütün ayları, "degisen_pdf.py 2021-03" yalnız o ayı okur
    tesseract(), ocr.sozluk()
    adaylar = sec(sys.argv[1:])
    ozetler = [o for o in eskiyi_oku(sonuc)
               if (metinler / o["dosya"][:4] / o["dosya"][4:6] / f"{o['dosya']}.txt").exists()]
    bitenler, inmeyen = {o["dosya"] for o in ozetler}, []
    kalan = [a for a in adaylar if a[0]["dosya"] not in bitenler]
    print(f"{len(adaylar)} aday belge, {sum(a[3] for a in adaylar)} sayfa; "
          f"kalan {len(kalan)} belge, {sum(a[3] for a in kalan)} sayfa", flush=True)

    with ProcessPoolExecutor(ISCI) as isciler:
        for sira, (satir, n, markdown, _) in enumerate(kalan, 1):
            dosya = satir["dosya"]
            if indir(site(dosya) + dosya, klasor(dosya) / dosya) not in ("yeni", "hazir"):
                inmeyen.append(dosya)
                continue
            metin, ozet = belge_oku(satir, markdown, isciler)
            hedef = metinler / dosya[:4] / dosya[4:6] / f"{dosya}.txt"
            hedef.parent.mkdir(parents=True, exist_ok=True)
            hedef.write_text(metin, encoding="utf-8")
            ozetler.append(ozet | {"neden": n})
            tablo_yaz(sonuc, sutunlar, ozetler)
            print(f"{sira}/{len(kalan)} {dosya}: {ozet['sayfa']} sayfa, {ozet['kelime']} kelime, "
                  f"{ozet['supheli']} şüpheli, veri setiyle ortak %{ozet['ortak_yuzde']}",
                  flush=True)
    print("İnmeyen:", " ".join(inmeyen) or "yok")

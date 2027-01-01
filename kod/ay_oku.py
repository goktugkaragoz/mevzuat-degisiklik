# 2.9: Ayların bütün PDF'lerini sırayla indirir ve OCR ile kendimiz okuruz; hazır metne dokunmaz
import os
import shutil
import sys
import time
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from functools import cache, lru_cache

import objc
import pypdfium2 as pdfium

import aym
import ocr
from ortak import indir, klasor, proje, site, tablo_oku, tablo_yaz
from pdf_oku import BASLIK, ZOR, eskiyi_oku, karsilastir

# Argüman verilmezse: önce 2020'nin kalan ayları, sonra öteki yıllar sırayla
AYLAR = [f"2020-{ay:02d}" for ay in range(7, 13)]
AYLAR += [f"{yil}-{ay:02d}" for yil in range(2021, 2027) for ay in range(1, 13)]
ISCI = 7  # aynı anda okunan sayfa
YENILE = 2500  # bu kadar sayfada bir işçiler kapatılıp yenileri açılır (bellek birikmesin)
BUYUK = 300  # bundan uzun belgeler yılın sonuna kalır; küçükler onları beklemesin
EN_AZ_YER = 12  # diskte bu kadar GB boş yer kalırsa durur

metinler = proje / "veri" / "metin_ocr"
dur = proje / "veri" / "OCR_DUR"  # bu adla boş bir dosya konursa sıradaki belgeden önce durur
sutunlar = ["dosya", "cesit", "tur", "kaynak", "sayfa", "tablo", "zor_sayfa", "kelime",
            "supheli", "ortak_yuzde", "bizde_eksik", "veri_setinde_eksik"]
tesseract = cache(ocr.tesseract_ac)  # her işçi bunları bir kez açar


@cache
def yilin_sozlugu(yil):
    dosya = ocr.veri_seti_klasoru / f"sozluk-{yil}.txt"
    return set(dosya.read_text(encoding="utf-8").split())


@lru_cache(maxsize=2)
def veri_seti(ay):
    return ocr.veri_seti_oku(int(ay[:4]), int(ay[5:]))


def sayfa_isle(is_):
    """Bir sayfayı okur: (yazı, kelime sayısı, şüpheli kelime sayısı, tablo mu)."""
    dosya, no = is_
    ay = f"{dosya[:4]}-{dosya[4:6]}"
    ocr.sozluk = lambda: yilin_sozlugu(ay[:4])
    yol = klasor(dosya) / dosya
    with objc.autorelease_pool():  # Mac'in OCR'ı belleği sayfa bitince boşaltsın
        resim = ocr.sayfa_resmi(yol, no)
        parcalar = ocr.sayfa_oku(tesseract(), resim,
                                 lambda temiz: ocr.buyuk_resim(yol, no, resim, temiz))
    if no == 1:  # "2 Ocak 2020 PERŞEMBE  Resmî Gazete  Sayı : 30996" satırı metin değil
        parcalar[0] = tuple(BASLIK.sub("", p) for p in parcalar[0])
    kelimeler, _ = ocr.birlestir(parcalar, veri_seti(ay).get(dosya))
    supheliler = [supheli for parca in kelimeler for _, _, supheli in parca]
    return (ocr.yaziya_cevir(parcalar, kelimeler), len(supheliler), sum(supheliler),
            any(bitis == " | " for bitis, _, _ in parcalar))


def ozet_yolu(ay):
    return proje / "sonuc" / f"ocr_{ay}.csv"


def okunacaklar(ay, belgeler):
    """Ayın daha okunmamış PDF'leri: [(satır, sayfa sayısı)]; inmemiş olanı indirir."""
    bitenler = {o["dosya"] for o in eskiyi_oku(ozet_yolu(ay))}
    for satir in belgeler:
        dosya = satir["dosya"]
        if dosya in bitenler and (metinler / ay[:4] / ay[5:] / f"{dosya}.txt").exists():
            continue
        if indir(site(dosya) + dosya, klasor(dosya) / dosya) not in ("yeni", "hazir"):
            print(f"   {dosya}: indirilemedi", flush=True)
            continue
        try:
            with pdfium.PdfDocument(klasor(dosya) / dosya) as pdf:
                yield satir, len(pdf)
        except pdfium.PdfiumError:
            print(f"   {dosya}: açılmadı", flush=True)


def yaz(satir, sayfa, sayfalar):
    """Belgenin metnini ve ayın özetindeki satırını yazar."""
    dosya, ay = satir["dosya"], satir["tarih"][:7]
    ozet = {"dosya": dosya, "cesit": satir["cesit"], "tur": satir["tur"], "sayfa": sayfa}
    if isinstance(sayfalar, str):
        metin = sayfalar
        ozet |= {"kaynak": "AYM sitesi", "kelime": len(metin.split()), "supheli": 0,
                 "tablo": 0, "zor_sayfa": 0}
    else:
        metin = "\n".join(f"[sayfa {no}]\n{s[0]}" for no, s in enumerate(sayfalar, 1))
        ozet |= {"kaynak": "OCR", "kelime": sum(s[1] for s in sayfalar),
                 "supheli": sum(s[2] for s in sayfalar), "tablo": sum(s[3] for s in sayfalar),
                 "zor_sayfa": sum(s[2] > ZOR * s[1] for s in sayfalar)}
    ozet |= karsilastir(metin.replace("[sayfa ", " ["), veri_seti(ay).get(dosya))
    hedef = metinler / ay[:4] / ay[5:] / f"{dosya}.txt"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text(metin, encoding="utf-8")
    ozetler = [o for o in eskiyi_oku(ozet_yolu(ay)) if o["dosya"] != dosya]
    tablo_yaz(ozet_yolu(ay), sutunlar, sorted([*ozetler, ozet], key=lambda o: o["dosya"]))
    print(f"{time.strftime('%H:%M')} {dosya}: {ozet['kaynak']}, {sayfa} sayfa, "
          f"{ozet['kelime']} kelime, {ozet['supheli']} şüpheli, "
          f"veri setiyle ortak %{ozet.get('ortak_yuzde', '-')}", flush=True)


def duralim_mi():
    yer = shutil.disk_usage(proje).free / 1e9
    if yer < EN_AZ_YER:
        print(f"Diskte {yer:.0f} GB kaldı, durdum", flush=True)
    return dur.exists() or yer < EN_AZ_YER


def oku(isler):
    """Belgelerin sayfalarını işçilere sürekli dağıtır; biten belgeyi yazar. Durduysa False."""
    # İşçileri max_tasks_per_child ile yeniletmiyoruz: Python 3.12'de hepsi aynı anda dolunca
    # yerlerine yenisi açılmıyor ve program sonsuza kadar bekliyor
    isciler, verilen = ProcessPoolExecutor(ISCI), 0
    sirada = deque()

    def yazilacak(en_cok):
        while sirada and sum(len(s) for _, _, s in sirada if s != "aym") > en_cok:
            satir, sayfa, sayfalar = sirada.popleft()
            try:
                yaz(satir, sayfa, [s.result() for s in sayfalar])
            except Exception as sorun:  # bozuk bir sayfa bütün geceyi durdurmasın
                print(f"   {satir['dosya']}: OKUNAMADI {sorun!r}", flush=True)

    for satir, sayfa in isler:
        if duralim_mi():
            yazilacak(0)
            isciler.shutdown()
            return False
        karar = satir["cesit"] == "belge" and aym.karar_no(satir["baslik"])
        if karar and (metin := aym.karar_metni(*karar, satir["baslik"])):
            yaz(satir, sayfa, metin)
            continue
        if verilen >= YENILE:
            yazilacak(0)
            isciler.shutdown()
            isciler, verilen = ProcessPoolExecutor(ISCI), 0
        verilen += sayfa
        sirada.append((satir, sayfa, [isciler.submit(sayfa_isle, (satir["dosya"], no))
                                      for no in range(1, sayfa + 1)]))
        yazilacak(4 * ISCI)
    yazilacak(0)
    isciler.shutdown()
    return True


if __name__ == "__main__":
    # "ay_oku.py" hepsini, "ay_oku.py 2021" yalnız o yılı, "ay_oku.py 2021-03" o ayı okur;
    # "ay_oku.py liste.txt" yalnız adı o dosyada yazan belgeleri okur
    os.nice(5)  # bilgisayarı yavaşlatmasın
    secili = {ad for a in sys.argv[1:] if a.endswith(".txt") for ad in open(a).read().split()}
    donem = [a for a in sys.argv[1:] if not a.endswith(".txt")] or [""]
    istenen = [a for a in AYLAR if any(a.startswith(i) for i in donem)]
    pdfler = {}
    for satir in tablo_oku().values():
        if (satir["format"] == "PDF" and satir["cesit"] in ("belge", "ek")
                and (not secili or satir["dosya"] in secili)):
            pdfler.setdefault(satir["tarih"][:7], []).append(satir)
    tesseract()
    for yil in sorted({a[:4] for a in istenen}):
        buyukler = []
        for ay in (a for a in istenen if a.startswith(yil) and a in pdfler):
            veri_seti(ay)
            print(f"--- {ay}: {len(pdfler[ay])} PDF", flush=True)

            def kucukler(ay=ay, buyukler=buyukler):
                for satir, sayfa in okunacaklar(ay, pdfler[ay]):
                    if sayfa > BUYUK:
                        buyukler.append((satir, sayfa))
                    else:
                        yield satir, sayfa
            if not oku(kucukler()):
                sys.exit("DURDU")
            print(f"=== {ay} BİTTİ", flush=True)
            veri_seti.cache_clear()
        print(f"--- {yil}: uzun belgeler ({len(buyukler)})", flush=True)
        if not oku(sorted(buyukler, key=lambda b: b[1])):
            sys.exit("DURDU")
    print("HEPSİ BİTTİ", flush=True)

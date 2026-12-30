# 2.6: HTML belgelerine resim olarak konmuş tabloları okur
import cv2
import numpy as np
import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image, ImageOps

import ocr
from ortak import indir, klasor, proje, site, tablo_oku, tablo_yaz
from pdf_oku import ay, metinler, tesseract, yil

sonuc = proje / "sonuc" / f"resim_okuma_{yil}-{ay:02d}.csv"
sutunlar = ["dosya", "ana_belge", "kaynak", "gazete_sayfasi", "benzerlik", "en", "gazetede_en",
            "tablo", "kelime", "supheli"]
AYNI_RESIM = 0.8  # iki resmin benzerliği bunu geçerse aynı tablodur
AYNI_PARCA = 0.6  # tablo gazetede sayfalara bölünmüşse her parça için sınır
EN = 1450  # gazetede tam satır genişliği, 300 dpi'da (piksel)


def kirp(resim):
    """Tablonun çevresindeki boş kenarları atar; iki resmin kenar payı farklıdır."""
    resim = np.array(resim)
    zemin = np.median(resim)
    y, x = np.nonzero(cv2.medianBlur((abs(resim - zemin) > 80).astype(np.uint8), 3))
    return resim[y.min():y.max() + 1, x.min():x.max() + 1] if len(y) else resim


def bulanik(resim):
    """Taramalar bir iki piksel kaymış olabilir; ince ayrıntıyı yumuşatır."""
    return cv2.GaussianBlur(resim, (0, 0), 2)


def benzerlik(kucuk, buyuk):
    """İki resim aynı mı: 1 tıpatıp aynı, 0 ilgisiz, -1 aynı ama renkleri ters."""
    a, b = kirp(kucuk), kirp(buyuk)
    # HTML'deki resim enine ya da boyuna biraz basık olabiliyor
    if not 0.8 < (b.shape[1] / b.shape[0]) / (a.shape[1] / a.shape[0]) < 1.25:
        return 0
    b = cv2.resize(b, a.shape[::-1], interpolation=cv2.INTER_AREA)
    a, b = (bulanik(x).astype(float).ravel() for x in (a, b))
    return float(np.corrcoef(a, b)[0, 1]) if a.std() and b.std() else 0


def parca_benzerligi(kucuk, buyuk):
    """Gazetedeki resim, küçük resmin bir bölümü mü: benzerlik (-1 ile 1 arası)."""
    a, b = kirp(kucuk), kirp(buyuk)
    boy = round(b.shape[0] * a.shape[1] / b.shape[1])
    if not 40 <= boy <= 0.9 * a.shape[0]:
        return 0
    b = cv2.resize(b, (a.shape[1], boy), interpolation=cv2.INTER_AREA)
    puan = cv2.matchTemplate(bulanik(a), bulanik(b), cv2.TM_CCOEFF_NORMED)
    return float(max(puan.max(), puan.min(), key=abs))


def gazetede_bul(kucuk, gazete):
    """Resmin günlük gazete PDF'indeki daha net hâli: [(benzerlik, sayfa, resim)]."""
    resimler = []
    with pdfium.PdfDocument(gazete) as pdf:
        for no, sayfa in enumerate(pdf, 1):
            for nesne in sayfa.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
                resim = nesne.get_bitmap().to_pil().convert("L")
                if resim.width > kucuk.width:
                    resimler.append((no, resim))

    def ara(olcu, sinir):
        puanlar = [(olcu(kucuk, resim), no, resim) for no, resim in resimler]
        return [(abs(b), no, ImageOps.invert(resim) if b < 0 else resim)
                for b, no, resim in puanlar if abs(b) >= sinir]

    if tam := ara(benzerlik, AYNI_RESIM):
        return [max(tam, key=lambda t: t[0])]
    return ara(parca_benzerligi, AYNI_PARCA)


def resmi_oku(resim):
    """Tabloyu iki OCR'la okur: (yazı, kelime, şüpheli, tablo mu)."""
    resim = resim.resize((EN, round(resim.height * EN / resim.width)), Image.LANCZOS)
    parcalar = ocr.sayfa_oku(tesseract(), ImageOps.expand(resim, 40, 255))
    kelimeler, _ = ocr.birlestir(parcalar, None)
    supheliler = [supheli for parca in kelimeler for _, _, supheli in parca]
    tablo = any(bitis == " | " for bitis, _, _ in parcalar)
    return ocr.yaziya_cevir(parcalar, kelimeler), len(supheliler), sum(supheliler), tablo


if __name__ == "__main__":
    resimler = [s for s in tablo_oku().values() if s["cesit"] == "resim"
                and s["tarih"].startswith(f"{yil}-{ay:02d}")]
    ozetler = []
    for sira, satir in enumerate(resimler, 1):
        dosya, sayi = satir["dosya"], satir["ana_belge"].split("-")[0]
        kucuk = Image.open(klasor(sayi) / dosya).convert("L")
        gazete = proje / "veri" / "gazete" / f"{sayi}.pdf"
        durum = indir(site(sayi) + gazete.name, gazete)
        bulunan = gazetede_bul(kucuk, gazete) if gazete.exists() else []
        okunan = [resmi_oku(resim) for _, _, resim in bulunan] or [resmi_oku(kucuk)]
        metin = "\n".join(yazi for yazi, _, _, _ in okunan)
        kelime, supheli, tablo = (sum(o[i] for o in okunan) for i in (1, 2, 3))

        # "[resim: X]" notunun karşılığı "X.txt" dosyasıdır
        hedef = metinler / f"{dosya}.txt"
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(metin, encoding="utf-8")
        ozetler.append({
            "dosya": dosya, "ana_belge": satir["ana_belge"],
            "kaynak": "günlük gazete" if bulunan else f"belgedeki resim ({durum})",
            "gazete_sayfasi": "+".join(str(no) for _, no, _ in bulunan),
            "benzerlik": "+".join(f"{b:.2f}" for b, _, _ in bulunan), "en": kucuk.width,
            "gazetede_en": "+".join(str(resim.width) for _, _, resim in bulunan),
            "tablo": tablo, "kelime": kelime, "supheli": supheli})
        print(f"{sira}/{len(resimler)} {dosya}: {ozetler[-1]['kaynak']}, "
              f"sayfa {ozetler[-1]['gazete_sayfasi'] or '-'}, "
              f"{kelime} kelime, {supheli} şüpheli", flush=True)
    tablo_yaz(sonuc, sutunlar, ozetler)
    print()
    print(f"{sum(o['kaynak'] == 'günlük gazete' for o in ozetler)}/{len(ozetler)} resim "
          f"gazetede bulundu, {sum(o['kelime'] for o in ozetler)} kelime, "
          f"{sum(o['supheli'] for o in ozetler)} şüpheli")

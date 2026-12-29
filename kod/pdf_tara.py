# 2.1: İndirilen PDF'lerin hangisi taranmış, hangisinden metin alınabiliyor, onu bulur
from collections import Counter

import pypdfium2 as pdfium
from pypdfium2 import raw

from ortak import klasor, proje, tablo_oku, tablo_yaz

# Hangi ay incelenecek
yil, ay = 2020, 1

# Sayfadaki yazı bundan azsa yalnızca başlık, tarih ya da imza satırıdır
EN_AZ_HARF = 300
# Bundan dar resimler (bayrak gibi) metin taşımaz; pay, sayfa genişliğine göredir
EN_AZ_GENISLIK = 0.30

sutunlar = ["dosya", "cesit", "tur", "sayfa", "harf",
            "metin", "karisik", "taranmis", "bos", "sonuc"]


def sayfa_turu(sayfa):
    """Sayfanın türünü ve görünen harf sayısını verir."""
    sol, alt, sag, ust = sayfa.get_cropbox()
    # Yalnızca sayfada görünen yazıyı al; kenarda gizli kalan baskı notlarını sayma
    yazi = sayfa.get_textpage().get_text_bounded(sol, alt, sag, ust)
    harf = len("".join(yazi.split()))

    resim_var = False
    for resim in sayfa.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
        x1, _, x2, _ = resim.get_bounds()
        if (min(x2, sag) - max(x1, sol)) / (sag - sol) >= EN_AZ_GENISLIK:
            resim_var = True

    if resim_var:
        return ("karisik" if harf >= EN_AZ_HARF else "taranmis"), harf
    return ("metin" if harf else "bos"), harf


def pdf_turu(yol):
    """PDF'nin sayfalarını tek tek inceler, türlerini sayar."""
    turler, harfler = Counter(), 0
    with pdfium.PdfDocument(yol) as pdf:
        for sayfa in pdf:
            tur, harf = sayfa_turu(sayfa)
            turler[tur] += 1
            harfler += harf
    if turler["bos"] == turler.total():
        sonuc = "boş"
    elif turler["taranmis"] + turler["karisik"] == 0:
        sonuc = "metin var"
    elif turler["metin"] + turler["karisik"] == 0:
        sonuc = "taranmış"
    else:
        sonuc = "karışık"
    return turler, harfler, sonuc


if __name__ == "__main__":
    rapor = []
    for satir in tablo_oku().values():
        if satir["format"] != "PDF" or not satir["tarih"].startswith(f"{yil}-{ay:02d}"):
            continue
        ozet = {"dosya": satir["dosya"], "cesit": satir["cesit"], "tur": satir["tur"]}
        try:
            turler, harf, sonuc = pdf_turu(klasor(satir["dosya"]) / satir["dosya"])
        except pdfium.PdfiumError:
            turler, harf, sonuc = Counter(), 0, "açılmadı"
        ozet |= {"sayfa": turler.total(), "harf": harf, "sonuc": sonuc}
        ozet |= {ad: turler[ad] for ad in ("metin", "karisik", "taranmis", "bos")}
        rapor.append(ozet)

    hedef = proje / "sonuc" / f"pdf_turleri_{yil}-{ay:02d}.csv"
    tablo_yaz(hedef, sutunlar, rapor)

    for cesit in ("belge", "ek"):
        grup = [o for o in rapor if o["cesit"] == cesit]
        sayfa = sum(o["sayfa"] for o in grup)
        ocr = sum(o["taranmis"] + o["karisik"] for o in grup)
        print(f"{cesit.upper()}: {len(grup)} PDF, {sayfa} sayfa")
        for sonuc, adet in Counter(o["sonuc"] for o in grup).most_common():
            print(f"   {sonuc:10}: {adet} PDF")
        print(f"   OCR gereken sayfa: {ocr}/{sayfa} (%{100 * ocr / max(sayfa, 1):.1f})")
        print()
    print("Metni de resmi de olan PDF'ler:",
          ", ".join(o["dosya"] for o in rapor if o["sonuc"] == "karışık") or "yok")
    print("Tablo:", hedef)

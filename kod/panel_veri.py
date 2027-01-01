# 4.1: Web panelinin okuyacağı veri dosyalarını hazırlar (panel/veri/*.js)
import csv
import json
from collections import Counter, defaultdict
from functools import cache

from madde import MADDE, kararlara_bol, madde_no, paragraflar
from mevzuat import Mevzuatlar
from ortak import proje, tablo_oku

csv.field_size_limit(10**9)
hedef = proje / "panel" / "veri"
sonuc = proje / "sonuc"
ISLEMLER = ["metin değiştirme", "metin ekleme", "hüküm kaldırma", "ibare değiştirme",
            "ibare ekleme", "ibare kaldırma", "başlık değiştirme", "ad değiştirme",
            "mevzuatı kaldırma"]
EN_UZUN = 3000  # bundan uzun yeni metnin başı gösterilir, tamamı Gazete'dedir
CUMLE = 700


def oku(yol):
    if not yol.exists():
        return []
    with yol.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


@cache
def talimatlar(dosya):
    """Değiştiren belgenin maddelerinin ilk cümleleri: {(karar, madde): cümle}"""
    yol = proje / "veri" / "metin" / dosya[:4] / dosya[4:6] / f"{dosya}.txt"
    sonuclar = {}
    if not yol.exists():
        return sonuclar
    kararlar = kararlara_bol(paragraflar(yol.read_text(encoding="utf-8"),
                                         dosya.endswith(".pdf")))
    for sira, bolum in enumerate(kararlar, 1):
        no = 0
        for paragraf in bolum:
            if bas := MADDE.match(paragraf):
                no = madde_no(bas[1])
            sonuclar.setdefault((str(sira), str(no)), " ".join(paragraf.split()))
    return sonuclar


def kes(yazi, uzunluk):
    yazi = yazi.strip()
    return yazi if len(yazi) <= uzunluk else yazi[:uzunluk].rsplit(" ", 1)[0] + " …"


def js_yaz(ad, degisken, veri):
    """Tarayıcı dosyayı sunucu olmadan da açabilsin diye JSON değil JS yazılır."""
    yazi = json.dumps(veri, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    (hedef / ad).write_text(f"{degisken}={yazi};\n", encoding="utf-8")
    return len(yazi.encode())


def sayilar(aylar):
    """Gazetenin günü -> sayısı: "20260501" -> "33240" """
    sonuclar = {}
    for ay in aylar:
        for ad in ("indirme", "kalan_indirme"):
            for satir in oku(sonuc / f"{ad}_{ay}.csv"):
                sonuclar[satir["gazete"]] = satir["sayi_no"]
    return sonuclar


def ay_durumu(ay, belgeler):
    """Ayın "Veri durumu" satırı."""
    ana = [b for b in belgeler if b["cesit"] == "belge"]
    kendi = oku(sonuc / f"pdf_okuma_{ay}.csv")  # metni baştan bizim OCR'dan gelen aylar
    ocr = oku(sonuc / f"ocr_{ay}.csv")
    okunan = {o["dosya"] for o in ocr} | {o["dosya"] for o in kendi} | {
        o["dosya"] for o in oku(sonuc / f"ek_okuma_{ay}.csv")}
    pdfler = [b for b in belgeler if b["format"] == "PDF" and b["cesit"] in ("belge", "ek")]
    kelime = sum(int(o["kelime"]) for o in ocr or kendi)
    supheli = sum(int(o["supheli"]) for o in ocr or kendi)
    return {
        "html": sum(b["format"] == "HTML" for b in ana),
        "pdf": sum(b["format"] == "PDF" for b in ana),
        "ek": sum(b["cesit"] == "ek" for b in belgeler),
        "resim": sum(b["cesit"] == "resim" for b in belgeler),
        "metin": "OCR" if kendi else "veri seti",
        "okunacak": len(pdfler), "okunan": sum(b["dosya"] in okunan for b in pdfler),
        "supheli": round(100 * supheli / kelime, 1) if kelime else None}


if __name__ == "__main__":
    hedef.mkdir(parents=True, exist_ok=True)
    aylik = defaultdict(list)
    for satir in tablo_oku().values():
        aylik[satir["tarih"][:7]].append(satir)
    aylar = [ay for ay in sorted(aylik)
             if (proje / "veri" / "degisiklik" / f"{ay}.csv").exists()]
    gazete, mevzuatlar = sayilar(aylar), Mevzuatlar()
    dizin, ozet, boyut = [], {}, 0

    for ay in aylar:
        belgeler = [b for b in aylik[ay] if b["cesit"] == "belge"]
        sirasi = {b["dosya"]: i for i, b in enumerate(belgeler)}
        kayitlar, cumleler, cumle_no, sayac = [], [], {}, Counter()
        for r in oku(proje / "veri" / "degisiklik" / f"{ay}.csv"):
            m = mevzuatlar.bul(r["mevzuat"], r["mevzuat_tarihi"], r["mevzuat_sayisi"],
                               r["mukerrer"])
            yeri = (r["dosya"], r["karar"], r["madde"])
            if yeri not in cumle_no:
                cumle_no[yeri] = len(cumleler)
                cumleler.append(kes(talimatlar(r["dosya"]).get(yeri[1:], ""), CUMLE))
            islem = ISLEMLER.index(r["islem"])
            sayac[r["islem"]] += 1
            kayitlar.append([sirasi[r["dosya"]], int(r["karar"]), int(r["madde"]), m, r["yer"],
                             islem, kes(r["eski"], EN_UZUN), kes(r["yeni"], EN_UZUN),
                             r["konum"], r["yeni_birim"], r["not"], cumle_no[yeri]])
            # Arama dizini: [ay, aydaki sıra, belge, mevzuat, yer, işlem, notlu mu]
            dizin.append([aylar.index(ay), len(kayitlar) - 1, sirasi[r["dosya"]], m,
                          kes(r["yer"], 60), islem, int(bool(r["not"]))])
        talimatlar.cache_clear()
        boyut += js_yaz(f"{ay}.js", f'(window.AYLAR??={{}})["{ay}"]', {
            "belgeler": [[b["dosya"], b["tur"], " ".join(b["baslik"].split()), b["format"]]
                         for b in belgeler],
            "sayilar": {g: s for g, s in gazete.items() if g.startswith(ay.replace("-", ""))},
            "kayitlar": kayitlar, "cumleler": cumleler})
        ozet[ay] = {"kayit": len(kayitlar), "belge": len(belgeler),
                    "degisen": len({k[0] for k in kayitlar}),
                    "gazete": len({b["dosya"].split("-")[0] for b in belgeler}),
                    "notlu": sum(bool(k[10]) for k in kayitlar),
                    "islem": [sayac[i] for i in ISLEMLER], **ay_durumu(ay, aylik[ay])}
        print(f"{ay}: {len(belgeler)} belge, {len(kayitlar)} değişiklik", flush=True)

    boyut += js_yaz("ozet.js", "window.OZET", {
        "islemler": ISLEMLER, "aylar": ozet, "mevzuatlar": mevzuatlar.yaz()})
    boyut += js_yaz("dizin.js", "window.DIZIN", dizin)
    print(f"{len(aylar)} ay, {len(dizin)} değişiklik, {len(mevzuatlar.liste)} mevzuat, "
          f"{boyut / 1e6:.0f} MB -> {hedef}")

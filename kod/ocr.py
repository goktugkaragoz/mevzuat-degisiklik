# 2.2-2.3: Taranmış sayfayı iki OCR ile okur; ayrıştıkları yerde hazır veri setine sorar
import html
import io
import json
import re
from collections import Counter
from functools import cache

import numpy as np
import pypdfium2 as pdfium
import requests
import tesserocr
import Vision
from Foundation import NSData
from PIL import Image, ImageFilter, ImageOps
from rapidfuzz.distance import Levenshtein

from ortak import kimlik, proje
from tablo import tablolari_bul

# Sayfa resmi bu incelikte çizilir (inç başına nokta)
DPI = 300

# İki OCR anlaşamazsa resim sırayla bunlarla düzeltilip yeniden okunur:
# soluk yazıyı kalınlaştır, noktalı gölgeyi temizle, gölgeyi yumuşat
# Minik yazılı yerlerde önce sayfanın daha büyük çizimine bakılır (300 yerine 600 nokta)
KAT = 2
SUZGECLER = [ImageFilter.MinFilter(3), ImageFilter.MedianFilter(3),
             ImageFilter.GaussianBlur(1.5)]

model_klasoru = proje / "veri" / "model"
veri_seti_klasoru = proje / "veri" / "veri_seti"
# Sürümler sabit: dosyalar sitede değişse bile sonuç aynı kalsın
model_surumu = "9ddc24e750eec0994223a9edc3fcb434a2244f3b"
veri_seti_surumu = "c2c095e97dd3d0c0df7a8d506b8d09f9b07f164f"
model_adresi = ("https://github.com/tesseract-ocr/tessdata_best"
                f"/raw/{model_surumu}/tur.traineddata")
veri_seti_adresi = ("https://huggingface.co/datasets/morfagen/ResmiGazete_Jsonl"
                    f"/resolve/{veri_seti_surumu}/data")

# Tesseract'ın Türkçe alfabesinde bu işaretler yoktur, hiçbir zaman okuyamaz
TESSERACT_BILMEZ = set("§[]îû≤≥=•")
# Aynı işaretin farklı biçimleri; karşılaştırırken aynı sayılır
AYNI = str.maketrans({"“": '"', "”": '"', "’": "'", "‘": "'", "–": "-", "—": "-"})
# Mac bazen Romence ș ya da görünüşü aynı olan Kiril harfleri yazıyor
DUZELT = str.maketrans("șȘțАВЕКМНОРСТХаегорсух", "şŞţABEKMHOPCTXaeropcyx") | {ord("…"): "..."}
SAPKASIZ = str.maketrans("âîûÂÎÛ", "aiuAİU")
# Bent başındaki tek harfi OCR'lar rakama ya da başka işarete benzetiyor: "ı)" -> "1)"
BENT = {"ç": "c", "f": "£t", "g": "8", "ğ": "8g", "ı": "1li", "i": "1ı", "l": "1ıi",
        "o": "0", "ö": "0o", "s": "5", "ş": "$s", "ü": "u", "z": "2"}
# Geniş boşluğu "—", tablo çizgisini "|" sanıyor
BOSLUK = re.compile(r"(?<=\S) +[—|](?=\s)|^[—|] (?=\S)", re.M)
# Tesseract § yerine $, veri seti Ş yazıyor; ", $ 57" gibi yerlerde paragraf işaretidir
PARAGRAF = re.compile(r"(?<=[,;(]\s)[$§Şş]{1,2}(?=\s?\d)")
# Türkçe yazılmış sayı: 7   7,45   1.031,10   2.925
SAYI = re.compile(r"\d{1,3}(\.\d{3})*(,\d+)?")
# Yalnızca rakam ve sayı işareti: 7   %18   2710.19.43   17/5/2018
RAKAMLI = re.compile(r"[\d.,/%+-]*\d[\d.,/%+-]*")
# Rakama benzediği için onun yerine okunan harfler
BENZER = str.maketrans("SsOoIlıİ|!BZz", "5500111111822")


def anahtar(parca):
    return parca.translate(AYNI)


def temizle(yazi):
    """OCR'ların hep aynı biçimde yaptığı, karışmayacak hataları düzeltir."""
    yazi = yazi.translate(DUZELT)
    yazi = re.sub(r"[•.]{3}", "...", yazi)
    yazi = re.sub(r"\b([Ff])ikra", r"\1ıkra", yazi)  # "fikra" diye bir kelime yok
    yazi = re.sub(r"(?<=\d)(\s?)m\?", r"\1m²", yazi)  # 40.900 m? -> 40.900 m²
    return PARAGRAF.sub(lambda bulunan: "§" * len(bulunan.group()), yazi)


# ---- 1) Okuyucular ----

def sayfa_resmi(yol, no, kat=1):
    """PDF'nin istenen sayfasını gri resme çevirir (ilk sayfa 1)."""
    with pdfium.PdfDocument(yol) as pdf:
        return pdf[no - 1].render(scale=kat * DPI / 72, grayscale=True).to_pil()


def buyuk_resim(yol, no, resim, temiz):
    """Sayfanın büyük çizimi; tablo çizgileri küçük resimde silindiyse burada da silinir."""
    buyuk = sayfa_resmi(yol, no, KAT).resize((resim.width * KAT, resim.height * KAT))
    once, sonra = np.array(resim), np.array(temiz)
    silinen = ((sonra == 255) & (once < 255)).repeat(KAT, axis=0).repeat(KAT, axis=1)
    cevrilen = ((sonra != once) & (sonra != 255)).repeat(KAT, axis=0).repeat(KAT, axis=1)
    noktalar = np.array(buyuk)
    noktalar[cevrilen] = 255 - noktalar[cevrilen]  # siyah zemine beyaz yazılmış başlıklar
    noktalar[silinen] = 255
    return Image.fromarray(noktalar)


def tesseract_ac():
    """Türkçe modeli ilk seferde indirir, Tesseract'ı hazırlar."""
    model = model_klasoru / "tur.traineddata"
    if not model.exists():
        yanit = requests.get(model_adresi, headers=kimlik, timeout=120)
        yanit.raise_for_status()
        model_klasoru.mkdir(parents=True, exist_ok=True)
        model.write_bytes(yanit.content)
    return tesserocr.PyTessBaseAPI(path=str(model_klasoru), lang="tur")


def tesseract_oku(tesseract, resim, hucre=False):
    """Okunan yazıyı ve satırları verir: (yazı, [(satır yazısı, kutu)])."""
    # Sayfa tek sütun, hücre tek blok sayılır; yoksa yan yana yazıları ayrı ayrı okuyor
    duzen = tesserocr.PSM.SINGLE_BLOCK if hucre else tesserocr.PSM.SINGLE_COLUMN
    tesseract.SetPageSegMode(duzen)
    tesseract.SetImage(resim)
    tesseract.SetSourceResolution(DPI)
    yazi, satir = tesseract.GetUTF8Text(), tesserocr.RIL.TEXTLINE
    if not yazi.strip():
        return "", []
    satirlar = [(s.GetUTF8Text(satir), s.BoundingBox(satir))
                for s in tesserocr.iterate_level(tesseract.GetIterator(), satir)]
    return temizle(BOSLUK.sub("", yazi)).strip(), satirlar


def mac_kelimeleri(resim):
    """macOS'un OCR'ı ile okur: [(kelime, orta noktasının yeri x, y)]."""
    png = io.BytesIO()
    resim.save(png, "PNG")
    veri = NSData.dataWithBytes_length_(png.getvalue(), len(png.getvalue()))
    istek = Vision.VNRecognizeTextRequest.alloc().init()
    istek.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    istek.setRecognitionLanguages_(["tr-TR"])
    istek.setUsesLanguageCorrection_(True)
    kelimeler = []
    okuyucu = Vision.VNImageRequestHandler.alloc().initWithData_options_(veri, None)
    tamam, hata = okuyucu.performRequests_error_([istek], None)
    if not tamam:
        raise RuntimeError(f"Mac OCR çalışmadı: {hata}")
    for parca in istek.results():
        aday = parca.topCandidates_(1)[0]
        for kelime in re.finditer(r"\S+", aday.string()):
            aralik = (kelime.start(), len(kelime.group()))
            kutu = aday.boundingBoxForRange_error_(aralik, None)[0].boundingBox()
            # Mac yeri sayfaya oranla ve alttan yukarı verir
            x = (kutu.origin.x + kutu.size.width / 2) * resim.width
            y = (1 - kutu.origin.y - kutu.size.height / 2) * resim.height
            kelimeler.append((kelime.group(), x, y))
    return kelimeler


def mac_oku(resim, satirlar):
    """Mac'in okuduğu kelimeleri Tesseract'ın satır sırasına dizer."""
    kutular = [kutu for _, kutu in satirlar]
    satirda = {}
    for kelime, x, y in mac_kelimeleri(resim):
        satirda.setdefault(satir_bul(x, y, kutular), []).append((x, kelime))
    # Mac bazen koca bir satırı atlıyor; atladığını tek başına bir daha okut
    for i, (yazi, (x1, y1, x2, y2)) in enumerate(satirlar):
        if (i, 0) not in satirda and len(yazi.split()) > 1:
            kesit = resim.crop((max(0, x1 - 20), max(0, y1 - 10), x2 + 20, y2 + 10))
            satirda[i, 0] = [(x, kelime) for kelime, x, _ in mac_kelimeleri(kesit)]
    return temizle("\n".join(" ".join(k for _, k in sorted(satirda[no]))
                             for no in sorted(satirda)))


def satir_bul(x, y, kutular):
    """Noktanın hangi satıra düştüğünü verir: (satırın sırası, satır dışı yükseklik)."""
    icinde = [(max(x1 - x, 0, x - x2), abs(y - (y1 + y2) / 2), i)
              for i, (x1, y1, x2, y2) in enumerate(kutular) if y1 <= y <= y2]
    if icinde:
        return min(icinde)[2], 0
    # Tesseract bu satırı görmemiş; kendinden önceki satırın ardına ayrı satır olur
    alttaki = [i for i, (_, y1, _, y2) in enumerate(kutular) if (y1 + y2) / 2 > y]
    return min(alttaki, default=len(kutular)) - 1, 1 + round(y / 30)


def iki_oku(tesseract, resim, hucre):
    yazi, satirlar = tesseract_oku(tesseract, resim, hucre)
    return yazi, mac_oku(resim, satirlar)


def anlasma(a, b):
    """İki okumanın aynı olan kelimelerinin oranı (0 ile 1 arası)."""
    if not (a and b):
        return 0
    return Levenshtein.normalized_similarity(anahtar(a).split(), anahtar(b).split())


def puan(a, b):
    """İki okumanın anlaştığı kelime artı, anlaşamadığı eksi puandır.

    Yalnız orana bakılırsa az kelime görüp anlaşan okuma kazanıyor, yazının yarısı kayboluyor.
    """
    kelime = max(len(a.split()), len(b.split()))
    return (anlasma(a, b) - 0.1) * kelime


def bos_mu(resim):
    """Resimde harf olabilecek kadar koyu nokta var mı?"""
    return sum(resim.histogram()[:128]) < 15


def satir_kutulari(resim):
    """Hücredeki yazı satırlarını verir: [(kutu, tire mi)]."""
    koyu = np.array(resim) < 128
    satirlar, kutular = np.flatnonzero(np.diff(np.pad(koyu.any(axis=1), 1).astype(int))), []
    for y1, y2 in satirlar.reshape(-1, 2).tolist():
        if kutular and y1 - kutular[-1][3] <= 3:  # harfin noktası ayrı satır sayılmasın
            y1 = kutular.pop()[1]
        sutun = np.flatnonzero(koyu[y1:y2].any(axis=0))
        kutular.append((int(sutun[0]), y1, int(sutun[-1]) + 1, y2))
    sonuc = []
    for x1, y1, x2, y2 in kutular:
        en, boy, dolu = x2 - x1, y2 - y1, np.count_nonzero(koyu[y1:y2, x1:x2])
        if dolu >= 15 and boy >= 3:  # daha küçüğü tarama lekesidir
            tire = 6 <= en <= 35 and boy <= 9 and en >= 1.3 * boy and dolu > 0.5 * en * boy
            sonuc.append(((x1, y1, x2, y2), tire))
    return sonuc


def alt_alta_oku(tesseract, resim, t, m):
    """Hücrede alt alta sayılar varsa her satırı ayrı okur; yoksa okumaya dokunmaz.

    Satırlar birlikte okununca "-" atlanıyor, sayılar yanlış satıra kayıyor.
    """
    satirlar = satir_kutulari(resim)
    if satirlar and all(tire for _, tire in satirlar):
        return ("\n".join("-" * len(satirlar)),) * 2
    kelimeler = t.split() + m.split()
    sayili = sum(bool(RAKAMLI.fullmatch(k)) or k == "-" for k in kelimeler)
    if len(satirlar) < 2 or sayili < 0.6 * len(kelimeler) or len(t.split()) > len(satirlar):
        return t, m
    okunan = []
    for (x1, y1, x2, y2), tire in satirlar:
        kesit = ImageOps.expand(resim.crop((x1 - 4, y1 - 4, x2 + 4, y2 + 4)), 20, 255)
        okunan.append(("-", "-") if tire else
                      sayiyi_oku(tesseract, kesit, *iki_oku(tesseract, kesit, True)))
    return tuple("\n".join(x) for x in zip(*okunan, strict=True))


def sayi_sutunlari(satirlar, parcalar):
    """Tablonun, çoğu hücresi sayı olan sütunlarını verir: [[hücrenin sırası]]."""
    sutunlar = []
    for sira, (x1, _, x2, _) in enumerate(h for satir in satirlar for h in satir):
        for sutun in sutunlar:  # tarama eğik olabilir, bir üstteki hücreyle karşılaştır
            if abs(sutun["sol"] - x1) <= 15 and abs(sutun["sag"] - x2) <= 15:
                break
        else:
            sutunlar.append(sutun := {"hucreler": []})
        sutun["hucreler"].append(sira)
        sutun |= {"sol": x1, "sag": x2}

    def sayili(i):  # alt alta yazılmış sayılar da olabilir
        return any(x and all(k == "-" or RAKAMLI.fullmatch(k) for k in x.split())
                   for x in parcalar[i][1:])
    sonuc = []
    for sutun in sutunlar:
        dolu = [i for i in sutun["hucreler"] if any(parcalar[i][1:])]
        if sum(map(sayili, dolu)) >= max(2, 0.6 * len(dolu)):
            sonuc.append(dolu)
    # Tabloda ilk sayının geçtiği satırdan önceki satırlar başlıktır
    satir_no = [no for no, satir in enumerate(satirlar) for _ in satir]
    ilk = min((satir_no[i] for sutun in sonuc for i in sutun if sayili(i)), default=0)
    return [[i for i in sutun if satir_no[i] >= ilk
             and all(len(x.split()) < 2 for x in parcalar[i][1:])]  # "1 - 250" sayı değil
            for sutun in sonuc]


def sayiyi_oku(tesseract, resim, t, m):
    """Sayı olması beklenen hücreyi büyütüp yeniden okur: (tesseract, mac)."""
    def rakamlari(x):
        return re.sub(r"[.,]", "", x)

    if rakamlari(t) == rakamlari(m) and (RAKAMLI.fullmatch(t) or len(t) > 4
                                         or not re.search(r"\w", t)):
        return t, m  # yalnızca noktası ya da virgülü farklıysa oylama karar verir

    def gecerli(okumalar):
        return [x for x in okumalar if RAKAMLI.fullmatch(x)]
    serbest_t, serbest_m, rakamlar = [t], [m], []
    for kat in (2, 3):  # iki kat yetmezse üç kat büyüt
        buyuk = resim.resize((resim.width * kat, resim.height * kat), Image.Resampling.LANCZOS)
        t2, m2 = iki_oku(tesseract, buyuk, True)
        tesseract.SetVariable("tessedit_char_whitelist", "0123456789.,")  # yalnız rakam ara
        rakam = tesseract_oku(tesseract, buyuk, True)[0]
        tesseract.SetVariable("tessedit_char_whitelist", "")
        # "S0" görüp S'yi atarak "0" diyen okuma sayılmaz
        benzer = t2.translate(BENZER)
        rakamlar = [*[rakam] * (len(rakam) >= len(t2)), *[benzer] * (benzer != t2), *rakamlar]
        serbest_t.insert(0, t2)
        serbest_m.insert(0, m2)
        t_sayi, m_sayi = gecerli(serbest_t + rakamlar), gecerli(serbest_m)
        tumu = [*map(rakamlari, t_sayi + m_sayi)]
        ortak = {*map(rakamlari, t_sayi)} & {*map(rakamlari, m_sayi)}
        if ortak and len({*tumu}) == 1:
            break
    if ortak:  # en çok görülen, eşitse uzun olan (rakam uydurmaktan çok düşürüyorlar)
        sayi = max(ortak, key=lambda x: (tumu.count(x), len(x)))
        t_sayi, m_sayi = ([x for x in y if rakamlari(x) == sayi] for y in (t_sayi, m_sayi))
    elif not gecerli(serbest_t + serbest_m):  # rakam aranmadan hiç sayı görülmedi
        return t, "" if t == m and yalin(t) not in sozluk() else m  # aynı harfler: şüpheli
    return tuple(max(x, key=x.count, default="") for x in (t_sayi, m_sayi))


def dik_yazi_mi(kesit):
    """Hücre dar ve uzunsa içindeki yazı büyük olasılıkla yan çevrilmiştir."""
    koyu = np.array(kesit) < 128
    satir, sutun = np.flatnonzero(koyu.any(axis=1)), np.flatnonzero(koyu.any(axis=0))
    return len(satir) and np.ptp(satir) > 1.5 * np.ptp(sutun) and np.ptp(satir) > 60


def sayfa_oku(tesseract, resim, buyugu=None):
    """Sayfayı yukarıdan aşağıya okur; tabloları hücre hücre ayırır.

    buyugu: temizlenmiş sayfayı alıp büyük çizimini veren işlev (yalnız gerekirse çağrılır).
    Döndürür: [(bitiş, tesseract, mac)]. bitiş, parçadan sonra ne geldiğidir:
    hücre bitince " | ", satır ya da yazı bitince yeni satır.
    """
    tablolar, temiz = tablolari_bul(resim)
    parcalar, buyuk, okunan = [], [], []  # okunan: okunmuş hücrelerin kutuları
    olcut = puan if buyugu else anlasma  # 2.3'teki ayların sonucu değişmesin
    ilk_temiz = temiz.copy()

    def buyuk_kesit(kutu, hucre):
        if not buyuk:
            buyuk.append(buyugu(ilk_temiz))
        kesit = buyuk[0].crop([KAT * x for x in kutu])
        if hucre:
            return ImageOps.expand(kesit, 20 * KAT, 255)
        x0, y0 = kutu[:2]
        for x1, y1, x2, y2 in okunan:  # silinmezse tablo düz yazı olarak bir daha okunur
            kesit.paste(255, [KAT * x for x in (x1 - x0, y1 - y0, x2 - x0, y2 - y0)])
        return kesit

    def oku(kesit, bitis, kutu, hucre=False):
        if min(kesit.size) <= 2 or bos_mu(kesit):  # Mac bu kadar ince şeridi okumuyor
            parcalar.append((bitis, "", ""))
            return
        t, m = iki_oku(tesseract, kesit, hucre)
        denenecek = [lambda s=s: kesit.filter(s) for s in SUZGECLER]
        if buyugu:
            denenecek.insert(0, lambda: buyuk_kesit(kutu, hucre))
        if buyugu and hucre and dik_yazi_mi(kesit):
            denenecek[:0] = [lambda: kesit.rotate(-90, expand=True),
                             lambda: kesit.rotate(90, expand=True)]
        for dene in denenecek:
            if anlasma(t, m) >= 0.85:
                break
            t2, m2 = iki_oku(tesseract, dene(), hucre)
            if olcut(t2, m2) > olcut(t, m):
                t, m = t2, m2
        parcalar.append((bitis, t, m))

    ust = 0
    for (_, y1, _, _), satirlar in tablolar:
        if y1 > ust:
            kutu = (0, ust, temiz.width, y1)
            oku(temiz.crop(kutu), "\n", kutu)
        # Kenara yapışık harfleri OCR atlıyor, hücrenin çevresine boşluk ekle
        kutular = [h for s in satirlar for h in s]
        kesitler = [ImageOps.expand(temiz.crop(h), 20, 255) for h in kutular]
        bitisler = [" | " if h is not s[-1] else "\n" for s in satirlar for h in s]
        ilk = len(parcalar)
        for kesit, bitis, kutu in zip(kesitler, bitisler, kutular, strict=True):
            oku(kesit, bitis, kutu, True)
            parcalar[-1] = (bitis, *alt_alta_oku(tesseract, kesit, *parcalar[-1][1:]))
        for sutun in sayi_sutunlari(satirlar, parcalar[ilk:]):
            for i in sutun:
                bitis, t, m = parcalar[ilk + i]
                parcalar[ilk + i] = (bitis, *sayiyi_oku(tesseract, kesitler[i], t, m))
        for hucre in kutular:
            temiz.paste(255, hucre)
        okunan += kutular
        ust = max(ust, y1)  # hücrelerin dışında yazı kaldıysa sonraki kesitte okunur
    kutu = (0, ust, *temiz.size)
    oku(temiz.crop(kutu), "\n", kutu)
    return parcalar


# ---- 2) Hazır veri seti (üçüncü okuma) ----

def duz_yazi(markdown):
    """Resim, etiket ve tablo işaretlerini atar, yalnızca yazı kalır."""
    yazi = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>|^[ |:-]*---[ |:-]*$", " ", markdown,
                  flags=re.M)
    return temizle(re.sub(r"[*#|\\]", " ", html.unescape(yazi)))


def veri_seti_indir(yil, ay, hedef, sozluk_dosyasi):
    """Yılın dosyasını indirir; istenen ayı ve yılın sözlüğünü saklar."""
    yanit = requests.get(f"{veri_seti_adresi}/{yil}.jsonl", headers=kimlik,
                         stream=True, timeout=120)
    yanit.raise_for_status()
    ayin_satirlari, sayac = [], Counter()
    for satir in filter(None, yanit.iter_lines()):
        belge = json.loads(satir)
        if belge["tarih"].startswith(f"{yil}-{ay:02d}"):
            ayin_satirlari.append(satir)
        if belge["kaynak"] == "html":  # bunlar gazetenin kendi yazısı, OCR değil
            sayac.update(map(yalin, duz_yazi(belge["markdown"]).split()))
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_bytes(b"\n".join(ayin_satirlari))
    # Üçten az geçen kelime yazım hatası olabilir
    kelimeler = sorted(k for k, adet in sayac.items() if adet >= 3 and k.isalpha())
    sozluk_dosyasi.write_text("\n".join(kelimeler), encoding="utf-8")


def veri_seti_oku(yil, ay):
    """Veri setinin o ayını verir: {dosya: kelimeler}."""
    hedef = veri_seti_klasoru / f"{yil}-{ay:02d}.jsonl"
    sozluk_dosyasi = veri_seti_klasoru / f"sozluk-{yil}.txt"
    if not (hedef.exists() and sozluk_dosyasi.exists()):
        veri_seti_indir(yil, ay, hedef, sozluk_dosyasi)
    belgeler = map(json.loads, hedef.read_bytes().splitlines())
    return {b["id"]: duz_yazi(b["markdown"]).split() for b in belgeler}


def yalin(kelime):
    """Kelimenin noktalamasız, eksiz ("Bankası'nın" -> "bankası"), küçük harfli hâli."""
    kelime = re.split("['’]", kelime.strip("\"“”'‘’()"))[0]
    kelime = re.sub(r"^\W+|\W+$", "", kelime)
    return kelime.replace("I", "ı").replace("İ", "i").lower()


@cache
def sozluk():
    """Gazetenin HTML belgelerinde geçen kelimeler."""
    return {kelime for dosya in veri_seti_klasoru.glob("sozluk-*.txt")
            for kelime in dosya.read_text(encoding="utf-8").split()}


def sayfayi_bul(kelimeler, belge, komsu=4):
    """Veri setinde sayfa ayrımı yok; sayfanın belgede nereye düştüğünü bulur."""
    def diziler(liste):
        sozluk = {}
        for i in range(len(liste) - komsu + 1):
            sozluk.setdefault(tuple(map(anahtar, liste[i:i + komsu])), []).append(i)
        return sozluk
    burada, orada = diziler(kelimeler), diziler(belge)
    # İki tarafta da yalnızca bir kez geçen kelime dizileri güvenilir işarettir
    ciftler = [(y[0], orada[d][0]) for d, y in burada.items()
               if len(y) == 1 and len(orada.get(d, [])) == 1]
    if not ciftler:
        return []
    orta = sorted(o - b for b, o in ciftler)[len(ciftler) // 2]
    ciftler = sorted(c for c in ciftler if abs(c[1] - c[0] - orta) < 200)
    (b1, o1), (b2, o2) = ciftler[0], ciftler[-1]
    return belge[max(0, o1 - b1 - 3): o2 + len(kelimeler) - b2 + 3]


# ---- 3) Birleştirme ----

def farklar(a, b):
    """İki diziyi hizalar: (aynı mı, a'da baş, son, b'de baş, son) listesi."""
    liste = []
    for i in Levenshtein.opcodes([anahtar(x) for x in a], [anahtar(x) for x in b]):
        ayni = i.tag == "equal"
        if liste and not ayni and not liste[-1][0]:  # yan yana farklar tek yer sayılır
            liste[-1] = (False, liste[-1][1], i.src_end, liste[-1][3], i.dest_end)
        else:
            liste.append((ayni, i.src_start, i.src_end, i.dest_start, i.dest_end))
    return liste


def karsilik(a, b, uc=True):
    """a'nın bir aralığının b'deki karşılığını veren işlev; komşuları tutmuyorsa None."""
    es = {}
    for ayni, a1, a2, b1, _ in farklar(a, b):
        if ayni:
            es.update({a1 + k: b1 + k for k in range(a2 - a1)})

    def bul(i1, i2):
        # uc: iki dizinin başı ve sonu birbirine denk mi (kelimede evet, sayfada hayır)
        sol = es.get(i1 - 1) if i1 or not uc else -1
        sag = es.get(i2) if i2 < len(a) or not uc else len(b)
        if not i1 and not uc and sag is not None:  # sayfanın ilk kelimeleri
            sol = max(-1, sag - i2 - 1)
        if sol is None or sag is None or sag <= sol:
            return None
        return b[sol + 1: sag]
    return bul


def harf_sec(t, m, v):
    """Ayrışan kelimede harf harf karar verir: (seçilen, durum)."""
    ucuncu = karsilik(t, v) if v else lambda i1, i2: None
    secilen, kesin = "", True
    for ayni, t1, t2, m1, m2 in farklar(t, m):
        th, mh = t[t1:t2], m[m1:m2]
        vh = None if ayni else ucuncu(t1, t2)
        if ayni or (vh is not None and anahtar(vh) == anahtar(th)):
            secilen += th
        elif vh is not None and anahtar(vh) == anahtar(mh):
            secilen += mh
        elif "%" in mh:
            secilen, kesin = secilen + mh, False  # Tesseract %'yi çoğu kez yanlış okuyor
        elif set(mh) & TESSERACT_BILMEZ:
            secilen += mh  # Tesseract bu işareti zaten okuyamaz
        else:
            secilen += th
            kesin = False
    return secilen, "harf" if kesin else "şüpheli"


def bent_mi(kelime, v):
    """Veri setinde "ı)" yazan yer "1)" gibi okunmuşsa bent harfidir."""
    return (len(kelime) == len(v) > 1 and v[-1] == kelime[-1] == ")"
            and all(a in BENT.get(b, "") + b
                    for a, b in zip(kelime[:-1].replace("İ", "i").lower(), v[:-1], strict=True)))


def sayi_sec(t, m, v):
    """Rakamları aynı, yalnızca noktası ya da virgülü farklı sayılarda karar verir."""
    okumalar = [x for x in (t, m, v) if x]
    if len({re.sub(r"[.,]", "", x) for x in okumalar}) != 1 or not okumalar[0][0].isdigit():
        return None
    # Küçücük virgül kolay kaybolur, olmayan virgül görülmez: Türkçe yazılmış ve
    # işareti en çok olan okuma
    duzgun = [x for x in okumalar if SAYI.fullmatch(x)] or okumalar
    return max(duzgun, key=lambda x: (len(re.findall(r"[.,]", x)), okumalar.count(x), x == v))


def sec(t, m, v):
    """Üç okumadan birini seçer: (seçilen, neye göre seçildiği)."""
    sade_t, sade_m = (anahtar(x).replace(" ", "") for x in (t, m))
    sade_v = None if v is None else anahtar(v).replace(" ", "")
    if sade_m in (sade_t, sade_v):
        return m, "çoğunluk"
    if sade_t == sade_v:
        return t, "çoğunluk"
    if v and (bent_mi(t, v) or bent_mi(m, v)):
        return v, "bent"
    if t and m and (sayi := sayi_sec(t, m, v)):
        return sayi, "sayı" if SAYI.fullmatch(sayi) else "şüpheli"
    if not m and not v and not re.search(r"[\w:.]", t):
        return "", "çizgi"  # Tesseract tablo çizgisini işaret sanmış
    if v is None and not (t and m):
        return t or m, "şüpheli"  # birinin hiç görmediği yazı atılmaz, işaretlenir
    gecerli = [x for x in (t, m) if len(yalin(x)) > 1 and yalin(x) in sozluk()]
    if len(gecerli) == 1 and t and m:
        return gecerli[0], "sözlük"  # yalnızca biri gazetede geçen bir kelime
    return harf_sec(t, m, v)


def ortak_okumayi_denetle(kelime, v):
    """İki OCR aynı, veri seti farklı okumuşsa: (seçilen, durum)."""
    if v.translate(SAPKASIZ) == kelime.translate(SAPKASIZ):
        return v, "şapka"  # iki OCR î ve û'yu düz harf okuyabiliyor
    if bent_mi(kelime, v):
        return v, "bent"
    if (sayi := sayi_sec(kelime, kelime, v)) and not SAYI.fullmatch(kelime):
        return sayi, "sayı"
    if (yalin(v) in sozluk() and yalin(kelime) not in sozluk() and yalin(kelime).isalpha()
            and Levenshtein.distance(kelime, v) <= 2):
        return v, "sözlük"  # "vüksek" diye bir kelime yok
    return kelime, "veri seti farklı"


def kelimelere_ayir(yazi):
    """Kelimeleri ve her birinden önceki boşluğu (satır başı mı) verir."""
    parcalar = re.findall(r"(\s*)(\S+)", yazi)
    return [k for _, k in parcalar], ["\n" if "\n" in b else " " for b, _ in parcalar]


def birlestir(parcalar, belge=None):
    """Sayfanın iki okumasını parça parça birleştirir.

    Döndürür: her parça için [(önündeki boşluk, kelime, şüpheli mi)] ve farklı
    okunan yerler.
    """
    tumu = [k for _, t, _ in parcalar for k in t.split()]
    vk = sayfayi_bul(tumu, belge) if belge else []
    ucuncu = karsilik(tumu, vk, uc=False) if vk else lambda i1, i2: None
    sonuc, yerler, bas = [], [], 0

    for _, tesseract, mac in parcalar:
        (tk, bosluk), mk, kelimeler = kelimelere_ayir(tesseract), mac.split(), []

        def yaz(durum, t, m, v, secilen):
            yerler.append({"once": " ".join(k for _, k, _ in kelimeler[-4:]),
                           "tesseract": t, "mac": m, "veri_seti": v or "",
                           "secilen": secilen, "durum": durum})

        for ayni, t1, t2, m1, m2 in farklar(tk, mk):
            if ayni:
                # İki OCR aynı: metin kabul. Veri seti başka diyorsa yine de bak
                for i in range(t1, t2):
                    kelime, v = tk[i], " ".join(ucuncu(bas + i, bas + i + 1) or [])
                    if v and " " not in v and anahtar(v) != anahtar(kelime):
                        secilen, durum = ortak_okumayi_denetle(kelime, v)
                        yaz(durum, kelime, kelime, v, secilen)
                        kelime = secilen
                    kelimeler.append((bosluk[i], kelime, False))
                continue
            v = ucuncu(bas + t1, bas + t2)
            uclu = [(t1, tk[t1:t2], mk[m1:m2], v)]
            if t2 - t1 == m2 - m1:  # kelime sayısı tutuyorsa tek tek karar ver
                uclu = [(t1 + k, [tk[t1 + k]], [mk[m1 + k]],
                         [v[k]] if v and len(v) == t2 - t1 else None) for k in range(t2 - t1)]
            for yer, t, m, v in uclu:
                t, m, v = " ".join(t), " ".join(m), None if v is None else " ".join(v)
                secilen, durum = sec(t, m, v)
                yaz(durum, t, m, v, secilen)
                for sira, kelime in enumerate(secilen.split()):
                    kelimeler.append((bosluk[min(yer + sira, t2 - 1)] if t2 > t1 else " ",
                                      kelime, durum == "şüpheli"))
        sonuc.append(kelimeler)
        bas += len(tk)
    return sonuc, yerler


def yaziya_cevir(parcalar, sonuc):
    """Birleştirilmiş kelimeleri satırları ve tabloları belli olacak biçimde yazar."""
    yazi = ""
    for (bitis, _, _), kelimeler in zip(parcalar, sonuc, strict=True):
        if bitis == "\n" and "|" not in yazi.rsplit("\n", 1)[-1]:
            yazi += "".join(b + k for b, k, _ in kelimeler).strip() + bitis
        else:  # hücrenin içindeki satırlar tabloyu bozmasın
            yazi += " ".join(k for _, k, _ in kelimeler) + bitis
    return re.sub(r"\n{2,}", "\n", yazi).strip()

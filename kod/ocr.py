# 2.2: Taranmış sayfayı iki OCR ile okur; ayrıştıkları yerde hazır veri setine sorar
import html
import io
import json
import re

import pypdfium2 as pdfium
import requests
import tesserocr
import Vision
from Foundation import NSData
from rapidfuzz.distance import Levenshtein

from ortak import kimlik, proje

# Sayfa resmi bu incelikte çizilir (inç başına nokta)
DPI = 300

model_klasoru = proje / "veri" / "model"
# Sürümler sabit: dosyalar sitede değişse bile sonuç aynı kalsın
model_surumu = "9ddc24e750eec0994223a9edc3fcb434a2244f3b"
veri_seti_surumu = "c2c095e97dd3d0c0df7a8d506b8d09f9b07f164f"
model_adresi = ("https://github.com/tesseract-ocr/tessdata_best"
                f"/raw/{model_surumu}/tur.traineddata")
veri_seti_adresi = ("https://huggingface.co/datasets/morfagen/ResmiGazete_Jsonl"
                    f"/resolve/{veri_seti_surumu}/data")

# Tesseract'ın Türkçe alfabesinde bu işaretler yoktur, hiçbir zaman okuyamaz
TESSERACT_BILMEZ = set("§[]îû≤≥=")
# Aynı işaretin farklı biçimleri; karşılaştırırken aynı sayılır
AYNI = str.maketrans({"“": '"', "”": '"', "’": "'", "‘": "'", "–": "-", "—": "-"})
# Mac bazen ş yerine Romence ș, B yerine Kiril В yazıyor; görünüşleri aynıdır
DUZELT = str.maketrans({"ș": "ş", "Ș": "Ş", "ț": "ţ", "В": "B", "А": "A", "О": "O",
                        "…": "..."})
SAPKASIZ = str.maketrans("âîûÂÎÛ", "aiuAİU")
# Tesseract § yerine $, veri seti Ş yazıyor; ", $ 57" gibi yerlerde paragraf işaretidir
PARAGRAF = re.compile(r"(?<=[,;(]\s)[$§Şş]{1,2}(?=\s?\d)")


def anahtar(parca):
    return parca.translate(AYNI)


def temizle(yazi):
    """OCR'ların hep aynı biçimde yaptığı, karışmayacak hataları düzeltir."""
    yazi = yazi.translate(DUZELT)
    yazi = re.sub(r"\b([Ff])ikra", r"\1ıkra", yazi)  # "fikra" diye bir kelime yok
    yazi = re.sub(r"(?<=\d)(\s?)m\?", r"\1m²", yazi)  # 40.900 m? -> 40.900 m²
    return PARAGRAF.sub(lambda bulunan: "§" * len(bulunan.group()), yazi)


# ---- 1) Okuyucular ----

def sayfa_resmi(yol, no):
    """PDF'nin istenen sayfasını gri resme çevirir (ilk sayfa 1)."""
    with pdfium.PdfDocument(yol) as pdf:
        return pdf[no - 1].render(scale=DPI / 72, grayscale=True).to_pil()


def tesseract_ac():
    """Türkçe modeli ilk seferde indirir, Tesseract'ı hazırlar."""
    model = model_klasoru / "tur.traineddata"
    if not model.exists():
        yanit = requests.get(model_adresi, headers=kimlik, timeout=120)
        yanit.raise_for_status()
        model_klasoru.mkdir(parents=True, exist_ok=True)
        model.write_bytes(yanit.content)
    return tesserocr.PyTessBaseAPI(path=str(model_klasoru), lang="tur",
                                   psm=tesserocr.PSM.AUTO)


def tesseract_oku(tesseract, resim):
    tesseract.SetImage(resim)
    tesseract.SetSourceResolution(DPI)
    return temizle(tesseract.GetUTF8Text())


def satirlari_al(tesseract):
    """Son okunan sayfanın satırlarını yerleriyle verir: [(yazı, kutu)]."""
    satir = tesserocr.RIL.TEXTLINE
    return [(s.GetUTF8Text(satir), s.BoundingBox(satir))
            for s in tesserocr.iterate_level(tesseract.GetIterator(), satir)]


def mac_oku(resim):
    """Sayfayı macOS'un kendi OCR'ı ile okur."""
    png = io.BytesIO()
    resim.save(png, "PNG")
    veri = NSData.dataWithBytes_length_(png.getvalue(), len(png.getvalue()))
    istek = Vision.VNRecognizeTextRequest.alloc().init()
    istek.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    istek.setRecognitionLanguages_(["tr-TR"])
    istek.setUsesLanguageCorrection_(True)
    okuyucu = Vision.VNImageRequestHandler.alloc().initWithData_options_(veri, None)
    tamam, hata = okuyucu.performRequests_error_([istek], None)
    if not tamam:
        raise RuntimeError(f"Mac OCR çalışmadı: {hata}")
    satirlar = [s.topCandidates_(1)[0].string() for s in istek.results()]
    return temizle("\n".join(satirlar))


# ---- 2) Hazır veri seti (üçüncü okuma) ----

def veri_seti_oku(yil, ay):
    """Veri setinin o ayını indirir; {dosya: kelimeler} olarak verir."""
    hedef = proje / "veri" / "veri_seti" / f"{yil}-{ay:02d}.jsonl"
    if not hedef.exists():
        yanit = requests.get(f"{veri_seti_adresi}/{yil}.jsonl", headers=kimlik,
                             stream=True, timeout=120)
        yanit.raise_for_status()
        satirlar = [s for s in yanit.iter_lines()
                    if s and json.loads(s)["tarih"].startswith(f"{yil}-{ay:02d}")]
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_bytes(b"\n".join(satirlar))
    belgeler = {}
    for satir in hedef.read_bytes().splitlines():
        belge = json.loads(satir)
        yazi = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>]+>|[*#|\\]", " ", belge["markdown"])
        belgeler[belge["id"]] = temizle(html.unescape(yazi)).split()
    return belgeler


def sayfayi_bul(kelimeler, belge, komsu=4):
    """Veri setinde sayfa ayrımı yok; sayfanın belgede nereye düştüğünü bulur."""
    def diziler(liste):
        sozluk = {}
        for i in range(len(liste) - komsu + 1):
            sozluk.setdefault(tuple(map(anahtar, liste[i:i + komsu])), []).append(i)
        return sozluk
    burada, orada = diziler(kelimeler), diziler(belge)
    # İki tarafta da yalnızca bir kez geçen kelime dizileri güvenilir işarettir
    yerler = sorted(orada[d][0] - y[0] for d, y in burada.items()
                    if len(y) == 1 and len(orada.get(d, [])) == 1)
    if not yerler:
        return []
    bas = yerler[len(yerler) // 2]
    return belge[max(0, bas - 60): bas + len(kelimeler) + 60]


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
        if sol is None or sag is None or sag <= sol:
            return None
        return b[sol + 1: sag]
    return bul


def harf_sec(t, m, v):
    """Ayrışan kelimede harf harf karar verir: (seçilen, kesin mi)."""
    ucuncu = karsilik(t, v) if v else lambda i1, i2: None
    secilen, kesin = "", True
    for ayni, t1, t2, m1, m2 in farklar(t, m):
        th, mh = t[t1:t2], m[m1:m2]
        vh = None if ayni else ucuncu(t1, t2)
        if ayni or (vh is not None and anahtar(vh) == anahtar(th)):
            secilen += th
        elif vh is not None and anahtar(vh) == anahtar(mh):
            secilen += mh
        elif set(mh) & TESSERACT_BILMEZ:
            secilen += mh  # Tesseract bu işareti zaten okuyamaz
        else:
            secilen += th
            kesin = False
    return secilen, kesin


def sec(t, m, v):
    """Üç okumadan birini seçer: önce kelimeye, olmazsa tek tek harflere bakar."""
    sade_t, sade_m = (anahtar(x).replace(" ", "") for x in (t, m))
    sade_v = None if v is None else anahtar(v).replace(" ", "")
    if sade_m in (sade_t, sade_v):
        return m, True
    if sade_t == sade_v:
        return t, True
    return harf_sec(t, m, v)


def birlestir(tesseract, mac, belge=None):
    """İki okumayı birleştirir.

    Döndürür: kelimeler, bunlardan şüpheli olanların sırası, farklı okunan yerler.
    """
    tk, mk = tesseract.split(), mac.split()
    vk = sayfayi_bul(tk, belge) if belge else []
    ucuncu = karsilik(tk, vk, uc=False) if vk else lambda i1, i2: None
    kelimeler, supheliler, yerler = [], set(), []

    def yaz(durum, t, m, v, secilen):
        yerler.append({"once": " ".join(kelimeler[-4:]), "tesseract": t, "mac": m,
                       "veri_seti": v or "", "secilen": secilen, "durum": durum})

    for ayni, t1, t2, m1, m2 in farklar(tk, mk):
        if ayni:
            # İki OCR aynı: metin kabul. Veri seti başka diyorsa yine de not et
            for i in range(t1, t2):
                kelime, v = tk[i], " ".join(ucuncu(i, i + 1) or [])
                if v and anahtar(v) != anahtar(kelime):
                    # İki OCR î ve û'yu düz harf okuyabiliyor; şapka uydurulmaz
                    if v.translate(SAPKASIZ) == kelime.translate(SAPKASIZ):
                        yaz("şapka", kelime, kelime, v, v)
                        kelime = v
                    else:
                        yaz("veri seti farklı", kelime, kelime, v, kelime)
                kelimeler.append(kelime)
            continue
        t, m, v = " ".join(tk[t1:t2]), " ".join(mk[m1:m2]), ucuncu(t1, t2)
        v = " ".join(v) if v is not None else None
        secilen, kesin = sec(t, m, v)
        yaz("çözüldü" if kesin else "şüpheli", t, m, v, secilen)
        if not kesin:
            supheliler.update(range(len(kelimeler), len(kelimeler) + len(secilen.split())))
        kelimeler += secilen.split()
    return kelimeler, supheliler, yerler

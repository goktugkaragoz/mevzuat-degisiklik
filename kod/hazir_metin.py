# 2.7: PDF belgelerin metnini hazır veri setinden alır, HTML belgeleri 2.4'teki kodla çevirir
import html
import re
import sys

from html_oku import BASLIK, NOT
from html_oku import belge_oku as html_belge_oku
from kalan_indir import hazir_belgeler
from ocr import duz_yazi
from ortak import proje, tablo_oku, tablo_yaz
from pdf_oku import karsilastir

metinler = proje / "veri" / "metin"
sutunlar = ["dosya", "tur", "kaynak", "sayfa", "satir", "kelime", "ortak_yuzde", "bizde_eksik",
            "veri_setinde_eksik"]

ETIKET = re.compile(r"</?(sup|sub|b|i|u|em|strong|p|div|span|table|tr|td|th|thead|tbody|center"
                    r"|a|img|hr|h\d)\b[^<>\n]*>", re.I)
KALIN = re.compile(r"\*\*|(?<!\w)\*(?=\S)|(?<=\S)\*(?!\w)|(?<!\w)_(?=\S)|(?<=\S)_(?!\w)")
# Bazı sayfalarda paragraflar tek satıra yapışık; yeni paragraf şuralarda başlar:
MADDE_BASI = re.compile(r"(\S+) (?=[“\"]?((GEÇİCİ|EK|Geçici|Ek) )?(MADDE|Madde) \d+"
                        r"(/[A-ZÇĞİÖŞÜ])?\s?[-–—])")
MADDE_ONU = re.compile(r"[“\"]?(GE[ÇC][İI][ÇC][İI]|Geçici|EK|Ek)")
YAPISIK = [
    # "... eklenmiştir. “ö) Birim"
    re.compile(r"(?<=(?:tir|tır|tur|tür|dir|dır|dur|dür)[.:]) (?=[“\"])"),
    # "... uygulanır.” “(3) Kurum"
    re.compile(r"(?<=[,.;:]”) (?=[“\"])"),
    # "... yapılır. (2) Başvurular", "... belgesi, b) Kimlik"
    re.compile(r"(?<=[.,:;”]) (?=(?:\(\d+\)|[a-zçğıöşü]{1,2}\)|\d+\)) [A-ZÇĞİÖŞÜ“\"])"),
]


def satir_duzelt(satir):
    """Markdown satırını bizim metinlerin biçimine çevirir; tabloda hücreler " | " ile ayrılır."""
    satir = satir.strip()
    if re.fullmatch(r"[ |:-]*---[ |:-]*", satir):  # tablonun ayraç satırı
        return ""
    if satir.startswith("|"):
        satir = " | ".join(hucre.strip() for hucre in satir.strip("|").split("|"))
    satir = re.sub(r"^#+\s*", "", satir)
    satir = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~])", r"\1", satir)
    satir = KALIN.sub("", satir)
    satir = re.sub(r"^[-•]\s+(?=[a-zçğıöşü]\))", "", satir)
    return " ".join(satir.split())


def paragraf_ayir(satir):
    """Tek satıra yapışmış maddeleri, fıkraları ve bentleri ayrı satırlara böler."""
    if " | " in satir:
        return satir
    satir = MADDE_BASI.sub(
        lambda m: m[0] if MADDE_ONU.fullmatch(m[1]) else m[1] + "\n", satir)
    for kalip in YAPISIK:
        satir = kalip.sub("\n", satir)
    return satir


def markdowndan(yazi):
    """Veri setindeki metni bizim metinlerin düzenine çevirir: her paragraf bir satır."""
    yazi = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", yazi)  # resim adresleri
    yazi = html.unescape(ETIKET.sub("", re.sub(r"<br\s*/?>", " ", yazi)))
    satirlar = [satir_duzelt(s) for s in yazi.split("\n")]
    metin = "\n".join(paragraf_ayir(s) for s in satirlar if s)
    # "2 Ocak 2020 PERŞEMBE Resmî Gazete Sayı : 30996" satırı metin değil
    return re.sub(rf"\A{BASLIK.pattern}\s*", "", metin)


def belge_oku(satir, hazir):
    """Belgenin metnini ve özetini verir; metne ulaşılamıyorsa None."""
    dosya, ozet = satir["dosya"], {"dosya": satir["dosya"], "tur": satir["tur"]}
    belge = hazir.get(dosya)
    if satir["format"] == "HTML":
        metin, _ = html_belge_oku(dosya)
        ozet["kaynak"] = "HTML"
        if belge:
            ozet |= karsilastir(NOT.sub("", metin), duz_yazi(belge["markdown"]).split())
    elif belge:
        metin = markdowndan(belge["markdown"])
        ozet |= {"kaynak": "veri seti", "sayfa": belge.get("sayfa") or ""}
    else:
        return None, ozet
    kelime = sum(k != "|" for k in NOT.sub("", metin).split())
    return metin, ozet | {"satir": len(metin.splitlines()), "kelime": kelime}


def ayi_oku(ay, belgeler):
    """Ayın metinlerini ve özet tablosunu yazar; metni bulunamayan belgeleri verir."""
    hazir, hedef = hazir_belgeler(ay), metinler / ay[:4] / ay[5:]
    hedef.mkdir(parents=True, exist_ok=True)
    ozetler, eksik = [], []
    for satir in belgeler:
        metin, ozet = belge_oku(satir, hazir)
        if metin is None:
            eksik.append(satir["dosya"])
            continue
        (hedef / f"{satir['dosya']}.txt").write_text(metin, encoding="utf-8")
        ozetler.append(ozet)
    tablo_yaz(proje / "sonuc" / f"hazir_metin_{ay}.csv", sutunlar, ozetler)

    yuzdeler = [o["ortak_yuzde"] for o in ozetler if "ortak_yuzde" in o]
    print(f"{ay} | {sum(o['kaynak'] == 'HTML' for o in ozetler)} HTML, "
          f"{sum(o['kaynak'] == 'veri seti' for o in ozetler)} PDF (veri setinden) | "
          f"{sum(o['kelime'] for o in ozetler)} kelime | "
          f"HTML'lerde veri setiyle ortak %{sum(yuzdeler) / max(len(yuzdeler), 1):.1f}, "
          f"en düşük %{min(yuzdeler, default=0)} | metni olmayan: {len(eksik)}", flush=True)
    return eksik


def ocr_okundu_mu(ay):
    """Ayın PDF'leri 2.3'te OCR ile okunduysa o metinlere dokunulmaz."""
    return (proje / "sonuc" / f"pdf_okuma_{ay}.csv").exists()


if __name__ == "__main__":
    # "hazir_metin.py" inmiş bütün ayları, "hazir_metin.py 2021-03" yalnız o ayı çevirir
    aylar = {}
    for satir in tablo_oku().values():
        if satir["cesit"] == "belge" and not ocr_okundu_mu(satir["tarih"][:7]):
            aylar.setdefault(satir["tarih"][:7], []).append(satir)
    istenen, eksik = sys.argv[1:], []
    for ay in sorted(aylar):
        if not istenen or any(ay.startswith(i) for i in istenen):
            eksik += ayi_oku(ay, aylar[ay])
    print("Metni olmayan (OCR gerekir):", " ".join(eksik) or "yok")

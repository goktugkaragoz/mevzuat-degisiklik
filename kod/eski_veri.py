# 3.2: 2005-2019'un hazır metinlerini indirir, belge listesini ve o yılların değişikliklerini çıkarır
# Tezin kapsamı 2020-2026'dır; bu yıllar yalnız maddelerin eski hâlini bulmak için kullanılır
import csv
import json
import re
import signal
from multiprocessing import Pool

import requests

from degisiklik import degisiklikler
from degisiklik_cikar import satir_yap
from degisiklik_cikar import sutunlar as degisiklik_sutunlari
from hazir_metin import markdowndan
from mevzuat import DEGISTIREN, fihrist_yolu, kucuk
from ocr import veri_seti_adresi, veri_seti_klasoru
from ortak import kimlik, proje, tablo_yaz

YILLAR = range(2005, 2020)
eski_klasoru = proje / "veri" / "veri_seti_eski"
eski_degisiklikler = proje / "veri" / "degisiklik_eski"
fihrist_sutunlari = ["dosya", "tarih", "tur", "no", "baslik"]
# Bu türler mevzuatı değiştirmez
ATLANAN = re.compile("VEK[ÂA]LET|ATAMA|ANDLAŞMA|ANLAŞMA|MAHKEME|YARGITAY|DANIŞTAY|UYUŞMAZLIK"
                     "|SAYIŞTAY|SEÇİM KURULU|İLAN|KADRO")
EN_UZUN_SURE = 90  # saniye; takılan belge atlanır


def buyuk(yazi):
    return (yazi or "").replace("i", "İ").replace("ı", "I").upper()


def yili_indir(yil):
    """Veri setinin yıl dosyasını indirir: veri/veri_seti_eski/2012.jsonl"""
    hedef = eski_klasoru / f"{yil}.jsonl"
    if hedef.exists():
        return
    print(f"{yil} iniyor...", flush=True)
    gecici = hedef.with_suffix(".yarim")
    with (requests.get(f"{veri_seti_adresi}/{yil}.jsonl", headers=kimlik, stream=True,
                       timeout=120) as yanit, gecici.open("wb") as f):
        yanit.raise_for_status()
        for parca in yanit.iter_content(1_000_000):
            f.write(parca)
    gecici.rename(hedef)


def belgeler(yol):
    with yol.open(encoding="utf-8") as f:
        yield from map(json.loads, f)


def numara(belge):
    """Kanunun, kararnamenin ya da kararın numarası: ("Kanun", "7256"); yoksa ("", "")"""
    tur, baslik = buyuk(belge["kategori"]), belge["baslik"] or ""
    metin = (belge["markdown"] or "")[:3000]
    if "HÜKMÜNDE" in tur:
        return "", ""
    if "KANUN" in tur:
        m = (re.match(r"\D{0,12}(\d{4})\b", baslik)
             or re.search(r"Kanun\s+No\.?\s*:?\s*\**\s*(\d{4})", metin[:900]))
        return ("Kanun", m[1]) if m else ("", "")
    if "KARARNAME" in tur:
        m = re.search(r"Kararname\s+Numarası\s*:\s*\**\s*(\d+)", metin, re.I)
        return ("Cumhurbaşkanlığı Kararnamesi", m[1]) if m else ("", "")
    m = re.match(r"\s*((?:19|20)\d{2}/\d{1,6})\b", baslik)
    return ("Karar", m[1]) if m and not DEGISTIREN.search(kucuk(baslik)) else ("", "")


def fihrist_yaz():
    """2005'ten bugüne bütün belgelerin adı ve numarası: veri/fihrist.csv"""
    satirlar = []
    for yol in sorted(eski_klasoru.glob("*.jsonl")) + sorted(veri_seti_klasoru.glob("*.jsonl")):
        for belge in belgeler(yol):
            tur, no = numara(belge)
            satirlar.append({"dosya": belge["id"], "tarih": belge["tarih"], "tur": tur, "no": no,
                             "baslik": " ".join((belge["baslik"] or "").split())})
    tablo_yaz(fihrist_yolu, fihrist_sutunlari, satirlar)
    print(f"{len(satirlar)} belge -> {fihrist_yolu}", flush=True)


def sure_doldu(*_):
    raise TimeoutError


def yili_oku(yil):
    """Yılın değişikliklerini 3.1'deki kurallarla çıkarır."""
    signal.signal(signal.SIGALRM, sure_doldu)
    satirlar, okunan, hatali = [], 0, []
    for belge in belgeler(eski_klasoru / f"{yil}.jsonl"):
        if ATLANAN.search(buyuk(belge["kategori"])):
            continue
        dosya, okunan = belge["id"], okunan + 1
        signal.alarm(EN_UZUN_SURE)
        try:
            metin = markdowndan(belge["markdown"] or "")
            if re.search("değiştiril|eklen|kaldırıl|çıkarıl", metin):
                satirlar += [satir_yap(dosya, k)
                             for k in degisiklikler(metin, dosya.endswith(".pdf"))]
        except TimeoutError:
            hatali.append(dosya)
        finally:
            signal.alarm(0)
    tablo_yaz(eski_degisiklikler / f"{yil}.csv", degisiklik_sutunlari, satirlar)
    return yil, okunan, len(satirlar), hatali


if __name__ == "__main__":
    csv.field_size_limit(10**9)
    eski_klasoru.mkdir(parents=True, exist_ok=True)
    eski_degisiklikler.mkdir(parents=True, exist_ok=True)
    for yil in YILLAR:
        yili_indir(yil)
    fihrist_yaz()
    with Pool(3) as isciler:
        for yil, okunan, adet, hatali in isciler.imap(yili_oku, YILLAR):
            print(f"{yil}: {okunan} belge, {adet} değişiklik", *hatali, flush=True)

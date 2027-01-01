# 2.3: Anayasa Mahkemesi kararlarının yazısını mahkemenin kendi sitesinden alır
import re
import time

import requests
from bs4 import BeautifulSoup, NavigableString

from ortak import kimlik, proje

adres = "https://kararlarbilgibankasi.anayasa.gov.tr/api/core/public/search"


def karar_no(baslik):
    """Başlıktan kararın türünü ve numarasını bulur; mahkeme kararı değilse None."""
    if no := re.search(r"(\d{4}/\d+) Başvuru Numaralı", baslik):
        return "BireyselBasvuru", no.group(1)
    no = re.search(r"E: ?(\d{4}/\d+)", baslik)
    if no and baslik.startswith("Anayasa Mahkemesi"):
        return ("SiyasiParti" if "Siyasi Parti" in baslik else "NormDenetimi"), no.group(1)
    return None


def sor(tur, **soru):
    """Siteye sorar; bağlantı koparsa bekleyip iki kez daha dener."""
    for deneme in range(3):
        time.sleep(1 + 5 * deneme)  # siteyi yormamak için bekle
        try:
            yanit = requests.post(adres, headers=kimlik, timeout=60, json={
                "kararTipi": tur, "page": "0", "size": "5", **soru})
            yanit.raise_for_status()
            return yanit.json()["data"]
        except requests.RequestException as sorun:
            son = sorun
    raise RuntimeError("Anayasa Mahkemesi sitesine ulaşılamadı, biraz sonra "
                       "yeniden çalıştır (kaldığı yerden sürer)") from son


def gun(yazi, once, sonra=""):
    """Yazıdaki karar tarihini (gün, ay, yıl) olarak verir: "5/7/2018" ya da "05.07.2018"."""
    tarih = re.search(once + r"(\d+)[./]+(\d+)[./]+(\d{4})" + sonra, yazi)
    return tarih and tuple(map(int, tarih.groups()))


def karar_metni(tur, no, baslik=""):
    """Kararın yazısını verir (bir kez indirir); sitede yoksa boş döner.

    Aynı esas numarası parti kapatma gibi "Değişik İşler" dosyalarında da kullanılıyor.
    Sitedeki kararın tarihi Gazete'deki başlıkla aynı değilse o başka bir karardır.
    """
    hedef = proje / "veri" / "aym" / (no.replace("/", "-") + ".htm")
    if tur != "BireyselBasvuru":  # numaralar türler arasında çakışabilir
        hedef = hedef.with_name(f"{tur}-{hedef.name}")
    if not hedef.exists():
        alan = "basvuruNo" if tur == "BireyselBasvuru" else "esasNo"
        kararlar = [k for k in sor(tur, **{alan: no}) if k[alan] == no]
        # Sitede yoksa boş dosya kalır, her seferinde yeniden sorulmaz
        icerik = (sor(tur, id=kararlar[0]["id"])[0].get("icerik") or ""
                  if len(kararlar) == 1 else "")
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(icerik, encoding="utf-8")

    sayfa = BeautifulSoup(hedef.read_text(encoding="utf-8"), "html.parser")
    for parca in sayfa(["script", "style", "head", "xml"]):
        parca.decompose()
    for yazi in sayfa.find_all(string=True):
        if type(yazi) is not NavigableString:  # Word'ün gizli notları
            yazi.extract()
        else:  # HTML'deki satır sonları yalnızca görünüştür; yeni satırı paragraf başlatır
            yazi.replace_with(re.sub(r"\s+", " ", yazi))
    for blok in sayfa(["p", "br", "div", "tr", "li", "h1", "h2", "h3"]):
        blok.append("\n")
    for hucre in sayfa("td"):
        hucre.append(" ")
    satirlar = (" ".join(s.split()) for s in sayfa.get_text().split("\n"))
    metin = "\n".join(s for s in satirlar if s).lstrip("\ufeff \n")
    if baslik and gun(baslik, "", " [Tt]arihli") != gun(metin, r"Karar Tarihi\s*:?\s*"):
        return ""
    return metin

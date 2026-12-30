# 2.4: Bir ayın HTML belgelerini metne çevirir, sonucu iki ayrı kaynakla karşılaştırır
import re
import subprocess

from bs4 import BeautifulSoup
from bs4.element import NavigableString, PreformattedString

from ortak import klasor, proje, tablo_oku, tablo_yaz
from pdf_oku import karsilastir, veri_seti

# Hangi ay okunacak
yil, ay = 2020, 1

metinler = proje / "veri" / "metin" / f"{yil}" / f"{ay:02d}"
sonuc = proje / "sonuc" / f"html_okuma_{yil}-{ay:02d}.csv"
sutunlar = ["dosya", "tur", "satir", "kelime", "tablo", "resim", "ek", "harf", "mac_ayni",
            "ortak_yuzde", "bizde_eksik", "veri_setinde_eksik"]

NOT = re.compile(r"\[(resim|ek): [^]]*\]")  # metne bizim eklediğimiz notlar
# "2 Ocak 2020 PERŞEMBE  Resmî Gazete  Sayı : 30996" satırı metin değil
BASLIK = re.compile(r"\d+ \w+ \d{4} \w+ Resm. Gazete Sayı ?: ?\d+( ?\(\w+\))?")
UST_SIMGE = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")  # m2 değil m²
BLOK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6"}
# Gazete her belgeyi iç içe iki tabloya yerleştirir; bundan derindekiler gerçek tablodur
YERLESIM = 2


def duzelt(yazi):
    """Satır sonlarını ve art arda gelen boşlukları tek boşluğa indirir."""
    return " ".join(yazi.split())


def satirlari(tablo):
    """Tablonun kendi satırlarını verir, içindeki başka tablolarınkini vermez."""
    return [s for s in tablo.find_all("tr") if s.find_parent("table") is tablo]


def hucreleri(satir):
    return satir.find_all(["td", "th"], recursive=False)


def tabloyu_yaz(tablo):
    """Her satırı "hücre | hücre" diye yazar; PDF'lerdeki tablolarla aynı biçim."""
    uzayan = {}  # {sütun: kaç satır daha sürüyor}, birden çok satıra yayılan hücreler
    for satir in satirlari(tablo):
        yazilar, sutun = [], 0
        for hucre in [*hucreleri(satir), None]:
            while uzayan.get(sutun):  # yukarıdan uzayan hücrenin yeri boş kalsın
                uzayan[sutun] -= 1
                yazilar.append("")
                sutun += 1
            if hucre is None:
                break
            yazilar.append(duzelt(" ".join(parcala(hucre, YERLESIM))))
            for _ in range(int(hucre.get("colspan", 1))):
                uzayan[sutun] = int(hucre.get("rowspan", 1)) - 1
                sutun += 1
        if any(yazilar):
            yield " | ".join(yazilar)


def parcala(etiket, derinlik=0):
    """Etiketin içindeki yazıyı satır satır verir: her paragraf bir satır."""
    satir = ""
    for ic in etiket.children:
        if isinstance(ic, PreformattedString):  # Word'ün gizli notları
            continue
        if isinstance(ic, NavigableString):
            satir += ic
        elif ic.name == "img":
            satir += f" [resim: {ic.get('src')}] "
        elif ic.name == "sup":
            satir += ic.get_text().translate(UST_SIMGE)
        elif ic.name == "table":
            yield duzelt(satir)
            satir = ""
            if derinlik >= YERLESIM:
                yield from tabloyu_yaz(ic)
                continue
            for sira in satirlari(ic):
                if not BASLIK.fullmatch(duzelt(sira.get_text(" "))):
                    for hucre in hucreleri(sira):
                        *onceki, son = parcala(hucre, derinlik + 1)
                        yield from onceki
                        yield duzelt(son)
        else:
            blok = ic.name in BLOK
            if blok:
                yield duzelt(satir)
                satir = ""
            *onceki, son = parcala(ic, derinlik)
            for parca in onceki:
                yield duzelt(satir) + parca
                satir = ""
            satir += son
            if ic.name == "a" and (ic.get("href") or "").endswith(".pdf"):
                satir += f" [ek: {ic['href']}]"
            if blok:
                yield duzelt(satir)
                satir = ""
    yield satir


def belge_oku(dosya):
    """Belgenin metnini ve tablo sayısını verir: her paragraf, her tablo satırı bir satır."""
    sayfa = BeautifulSoup((klasor(dosya) / dosya).read_bytes(), "html.parser",
                          from_encoding="windows-1254")
    tablo = sum(len(t.find_parents("table")) == YERLESIM for t in sayfa.find_all("table"))
    return "\n".join(s for s in parcala(sayfa.body) if s.strip()), tablo


def harfler(metin):
    """Yalnız harf, rakam ve işaretler: boşluklar ve bizim eklediklerimiz çıkar."""
    metin = NOT.sub("", metin).replace("|", "").replace("\ufffc", "")
    duz = {ust: rakam for rakam, ust in UST_SIMGE.items()}  # ² ile 2 aynı sayılsın
    return "".join(metin.translate(duz).split())


def mac_metni(dosya):
    """Aynı belgeyi Mac'in kendi çeviricisi (textutil) nasıl okuyor."""
    yanit = subprocess.run(["textutil", "-convert", "txt", "-stdout", klasor(dosya) / dosya],
                           capture_output=True, text=True, check=True)
    return BASLIK.sub("", " ".join(yanit.stdout.split()), count=1)


def denetle(dosya, metin):
    """Metinde eksik ya da fazla harf var mı, iki ayrı kaynakla bakar."""
    biz, mac = harfler(metin), harfler(mac_metni(dosya))
    return {"harf": len(biz), "mac_ayni": "evet" if biz == mac else "HAYIR",
            **karsilastir(NOT.sub("", metin), veri_seti(yil, ay).get(dosya))}


if __name__ == "__main__":
    metinler.mkdir(parents=True, exist_ok=True)
    belgeler = [s for s in tablo_oku().values() if s["format"] == "HTML"
                and s["cesit"] == "belge" and s["tarih"].startswith(f"{yil}-{ay:02d}")]
    ozetler = []
    for sira, satir in enumerate(belgeler, 1):
        dosya = satir["dosya"]
        metin, tablo = belge_oku(dosya)
        (metinler / f"{dosya}.txt").write_text(metin, encoding="utf-8")
        kelime = sum(k != "|" for k in NOT.sub("", metin).split())
        ozet = {"dosya": dosya, "tur": satir["tur"], "satir": len(metin.splitlines()),
                "kelime": kelime, "tablo": tablo, "resim": metin.count("[resim: "),
                "ek": metin.count("[ek: "), **denetle(dosya, metin)}
        ozetler.append(ozet)
        print(f"{sira}/{len(belgeler)} {dosya}: {kelime} kelime, {tablo} tablo, "
              f"Mac ile aynı: {ozet['mac_ayni']}, "
              f"veri setiyle ortak %{ozet.get('ortak_yuzde', '-')}")
    tablo_yaz(sonuc, sutunlar, ozetler)

    print()
    for ad, sutun in (("Kelime", "kelime"), ("Tablo", "tablo"), ("Resim", "resim"),
                      ("Ek", "ek"), ("Harf", "harf")):
        print(f"{ad}: {sum(o[sutun] for o in ozetler)}")
    print(f"Mac ile harfi harfine aynı: {sum(o['mac_ayni'] == 'evet' for o in ozetler)}"
          f"/{len(ozetler)} belge")
    print("Metinler:", metinler)

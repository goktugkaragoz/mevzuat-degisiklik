# 3.3: Değişen her maddenin değişiklikten önceki hâlini bulur
# Yol: mevzuatın ilk metni alınır, aradaki bütün değişiklikler tarih sırasıyla üstüne işlenir
import csv
import itertools
import json
import re
from collections import Counter, defaultdict

from birim import (BUTUN, Parca, ibare_kalibi, madde_parcala, maddelerine_ayir, metni_al,
                   uygula, yer_coz)
from eski_veri import eski_degisiklikler, eski_klasoru
from hazir_metin import markdowndan
from mevzuat import Mevzuatlar
from ortak import proje, tablo_yaz

csv.field_size_limit(10**9)
ILK_YIL = "2020"  # bundan önceki değişikliklerin eski metni yazılmaz, yalnız metne işlenir
metinler = proje / "veri" / "metin"
hedef = proje / "veri" / "eski_metin.csv"  # metinler uzun, depoya girmez
ozet = proje / "sonuc" / "eski_metin.csv"
ARANAN = ("metin değiştirme", "başlık değiştirme", "hüküm kaldırma")
sutunlar = ["dosya", "karar", "madde", "mevzuat", "mevzuat_tarihi", "yer", "islem", "eski",
            "yeni", "kaynak", "uyari"]


def gazete_sirasi(dosya):
    """"20170126M1-2.htm" → ("20170126", 1, [2]); mükerrerler o günün asıl sayısından sonradır"""
    m = re.match(r"(\d{8})(?:M(\d))?-?(.*)\.", dosya)
    return m[1], int(m[2] or 0), [int(s) for s in re.findall(r"\d+", m[3])]


def degisiklikleri_oku():
    """2005'ten bugüne bütün değişiklikler, yayımlandıkları sırayla."""
    satirlar = []
    for klasor in (eski_degisiklikler, proje / "veri" / "degisiklik"):
        for yol in sorted(klasor.glob("*.csv")):
            with yol.open(encoding="utf-8-sig", newline="") as f:
                satirlar += csv.DictReader(f, delimiter=";")
    return sorted(satirlar, key=lambda s: gazete_sirasi(s["dosya"]))


def eski_metinleri_oku(dosyalar):
    """2020'den önce çıkmış belgelerin metni: {dosya: metin}"""
    sonuc = {}
    for yil in sorted({d[:4] for d in dosyalar}):
        with (eski_klasoru / f"{yil}.jsonl").open(encoding="utf-8") as f:
            for belge in map(json.loads, f):
                if belge["id"] in dosyalar:
                    sonuc[belge["id"]] = markdowndan(belge["markdown"] or "")
    return sonuc


def ilk_hali(belge, eski_metinler):
    """Mevzuatın yayımlandığı günkü maddeleri: {"5": {yol: Parca}}"""
    if belge < ILK_YIL:
        metin = eski_metinler.get(belge, "")
    else:
        yol = metinler / belge[:4] / belge[4:6] / f"{belge}.txt"
        metin = yol.read_text(encoding="utf-8") if yol.exists() else ""
    return {no: {BUTUN: Parca(govde, belge, baslik=baslik)}
            for no, (baslik, govde) in maddelerine_ayir(metin, belge.endswith(".pdf")).items()}


def eskisini_bul(maddeler, kayit):
    """Kaydın değiştirdiği yerin o günkü metni: (durum, metin, kaynaklar, uyarılar)"""
    yerler = yer_coz(kayit["yer"])
    if yerler is None:
        return "madde dışı yer", "", set(), set()
    metinler_, kaynaklar, uyarilar = [], set(), set()
    for madde, yol, cumle in yerler:
        parcalar = maddeler.get(madde, {})
        if kayit["islem"] == "başlık değiştirme":
            parca = next(iter(parcalar.values()), None)
            metin, kaynak = (parca.baslik or None, parca.kaynak) if parca else (None, None)
        else:
            metin, kaynak, uyari, baslik = metni_al(parcalar, yol, cumle)
            uyarilar |= uyari
            if metin is not None and yol == BUTUN and not cumle and (
                    kayit["islem"] == "metin değiştirme"):
                # Yeni metin başlığıyla yazılmışsa eskisi de başlığıyla gösterilir
                ust = baslik + "\n" if baslik and madde_parcala(kayit["yeni"])[1] else ""
                metin = f"{ust}MADDE {madde} – {metin}"
        metinler_.append(metin)
        kaynaklar |= {kaynak} if kaynak else set()
    if None in metinler_ or not any(m.strip() for m in metinler_):
        return "bulunamadı", "", kaynaklar, uyarilar
    return "bulundu", "\n".join(metinler_), kaynaklar, uyarilar


def kayda_uyarilar(kayit, metin, belge):
    """Metnin kendisinden anlaşılan, elle bakılması gereken durumlar."""
    yeni, yer = kayit["yeni"].strip(), kayit["yer"]
    if not belge:
        yield "ilk metin yok, önceki değişiklikten alındı"
    if kayit["islem"] != "metin değiştirme":
        return
    if yeni[:1] in ("&", "|") or " | " in yeni[:250] + metin[:250]:
        yield "tablo içeriyor"
    if "resim:" in metin and len(metin) < 150:
        yield "eski metin resim"
    if re.match(r"\(i+\):", yeni):
        yield "tablo dipnotu"
    etiket, fikra = re.match(r"\((\d+)\)\s", yeni), re.search(r" f\.([\d,]+)$", yer)
    if etiket and fikra and etiket[1] not in fikra[1].split(","):
        yield "yer ile yeni metnin numarası tutmuyor"


def ibare_var_mi(ibare, metin):
    """Sınama: Gazete'nin yazdığı eski ibare, bizim bulduğumuz eski metinde geçiyor mu?"""
    def sade(yazi):
        yazi = yazi.replace("İ", "i").replace("I", "ı").lower()
        return re.sub(r"[^a-zçğıöşü0-9]", "", yazi.translate(str.maketrans("âîû", "aiu")))
    return bool(ibare_kalibi(ibare).search(metin) or ibare_kalibi(ibare, True).search(metin)
                or sade(ibare) in sade(metin))


def mevzuati_izle(mevzuat, kayitlar, eski_metinler, sayac):
    """Mevzuatı ilk gününden bugüne getirir, her değişiklikten hemen önceki metni verir."""
    belge, maddeler = mevzuat["belge"], {}
    if belge:
        maddeler = ilk_hali(belge, eski_metinler)
        kayitlar = [k for k in kayitlar if gazete_sirasi(k["dosya"]) > gazete_sirasi(belge)]
    for dosya, grup in itertools.groupby(kayitlar, key=lambda k: k["dosya"]):
        grup = list(grup)
        for kayit in grup if dosya >= ILK_YIL else ():
            islem = kayit["islem"]
            if islem not in ARANAN and not islem.startswith("ibare"):
                continue
            durum, metin, kaynaklar, uyarilar = eskisini_bul(maddeler, kayit)
            if durum == "bulunamadı" and not belge and not kaynaklar:
                durum = "kaynak yok"
            if islem in ARANAN:
                sayac[islem, durum] += 1
                if durum == "bulundu":
                    uyarilar = sorted(uyarilar) + list(kayda_uyarilar(kayit, metin, belge))
                    sayac[islem, "uyarısız"] += not uyarilar
                    yield kayit | {"eski": metin, "kaynak": ", ".join(sorted(kaynaklar)),
                                   "uyari": "; ".join(uyarilar)}
            elif durum == "bulundu" and kayit["eski"].strip():
                grubu = "uyarılı" if uyarilar else "uyarısız"
                sayac["sınama", grubu] += 1
                sayac["sınama", grubu + " doğru"] += ibare_var_mi(kayit["eski"], metin)
        for kayit in grup:
            uygula(maddeler, kayit)


if __name__ == "__main__":
    mevzuatlar, gruplar = Mevzuatlar(), defaultdict(list)
    for kayit in degisiklikleri_oku():
        gruplar[mevzuatlar.bul(kayit["mevzuat"], kayit["mevzuat_tarihi"],
                               kayit["mevzuat_sayisi"], kayit["mukerrer"])].append(kayit)
    gruplar.pop(-1, None)  # hangi mevzuatın değiştiği anlaşılamayanlar
    # Yalnız 2020'den sonra değişmiş mevzuatlar gerekli
    gruplar = {i: k for i, k in gruplar.items() if k[-1]["dosya"] >= ILK_YIL}
    gereken = {mevzuatlar.liste[i]["belge"] for i in gruplar} - {None}
    eski_metinler = eski_metinleri_oku({b for b in gereken if b < ILK_YIL})
    print(len(gruplar), "mevzuat,", len(gereken), "tanesinin ilk metni elimizde", flush=True)

    sayac, satirlar = Counter(), []
    for i, kayitlar in gruplar.items():
        satirlar += mevzuati_izle(mevzuatlar.liste[i], kayitlar, eski_metinler, sayac)
    satirlar.sort(key=lambda s: gazete_sirasi(s["dosya"]))
    tablo_yaz(hedef, sutunlar, [{s: k[s] for s in sutunlar} for k in satirlar])

    DURUMLAR = ["bulundu", "uyarısız", "bulunamadı", "kaynak yok", "madde dışı yer"]
    tablo_yaz(ozet, ["islem", "toplam", *DURUMLAR],
              [{"islem": i, "toplam": sum(sayac[i, d] for d in DURUMLAR if d != "uyarısız"),
                **{d: sayac[i, d] for d in DURUMLAR}} for i in ARANAN])
    for i in ARANAN:
        print(f"{i}:", ", ".join(f"{d} {sayac[i, d]}" for d in DURUMLAR))
    for g in ("uyarısız", "uyarılı"):
        hepsi, dogru = sayac["sınama", g], sayac["sınama", g + " doğru"]
        print(f"Sınama, {g}: eski ibare {hepsi} kaydın {dogru} tanesinde var "
              f"(%{100 * dogru / max(hepsi, 1):.1f})")
    print("Eski metinler:", hedef)

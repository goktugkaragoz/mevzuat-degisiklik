# Ortak: maddenin içindeki yeri (fıkra, bent, alt bent, cümle) bulur, değişikliği metne uygular
import re
from dataclasses import dataclass, field

from degisiklik import ALFABE, ETIKET, etiket_adi, sirada_mi
from madde import paragraflar

ALT_DUZEYLER = ("fikra", "bent", "altbent")
KISALTMA = {"f": "fikra", "b": "bent", "ab": "altbent"}
BUTUN = (None, None, None)  # yol: (fıkra, bent, alt bent); hepsi boşsa maddenin tamamı
YER = re.compile(r"m\.((?:(?:geçici|ek|mükerrer) )?[^ ]+(?:, ?(?:geçici|ek) [^ ]+)*)"
                 r"(?: f\.(\S+))?(?: b\.(\S+))?(?: ab\.(\S+))?(?: c\.(\S+))?")
MADDE_BASI = re.compile(r"^[“\"]?((?:GE[ÇC][İI][ÇC][İI] |Geçici |EK |Ek |MÜKERRER |Mükerrer )?"
                        r"(?:MADDE|Madde)\s*\d+(?:/[A-ZÇĞİÖŞÜ]+)?)\s*[-–—.:]*\s*")
ETIKETLI = re.compile(r"[“\"]?\(?\w{1,3}\)\s")  # "(1) ", "a) "
# "4.2.14.C - Başlık": maddeleri böyle numaralanan tebliğler (Sağlık Uygulama Tebliği gibi)
NUMARALI = re.compile(r"^(\d{1,2}(?:\.(?:\d{1,2}|[A-ZÇĞİÖŞÜ](?:-\d{1,2})?))+)\.?\s*[-–—.]?\s+(?=\S)")
CUMLE_SONU = re.compile(r"(?<!\bNo)(?<!\bvb)(?<!\bmd)(?<!\bDr)(?<!\bvs)(?<!\d)"
                        r"[.!?]\s+(?=[A-ZÇĞİÖŞÜ“\"(0-9])|\n")


@dataclass
class Parca:
    """Maddenin bilinen bir parçasının o günkü hâli."""
    metin: str
    kaynak: str  # metnin alındığı belge
    uyari: set = field(default_factory=set)
    baslik: str = ""


def yer_coz(yer):
    """"m.4 f.1 b.a,b" → [("4", ("1", "a", None), None), ("4", ("1", "b", None), None)]
    Her eleman (madde, yol, cümle). Ek, tablo, bölüm gibi madde dışı yerlerde None."""
    yerler = []
    for grup in yer.split("; "):
        m = YER.fullmatch(grup.strip())
        if not m:
            return None
        maddeler, fikralar, bentler, altbentler, cumleler = [
            x.split(",") if x else [None] for x in m.groups()]
        yerler += [(madde.strip(), (f, b, ab), c) for madde in maddeler for f in fikralar
                   for b in bentler for ab in altbentler for c in cumleler]
    return yerler


def birim_yerleri(metin, duzey):
    """Birimlerin metindeki yeri: [("1", 0, 120), ("2", 120, 300)]"""
    baslar = []
    for m in ETIKET[duzey].finditer(metin):
        if not baslar or (m[1] not in [ad for ad, _ in baslar]
                          and sirada_mi(baslar[-1][0], m[1])):
            baslar.append((m[1], m.start()))
    sonlar = [bas for _, bas in baslar[1:]] + [len(metin)]
    return [(ad, bas, son) for (ad, bas), son in zip(baslar, sonlar)]


def yerini_bul(metin, yol, metnin_yolu=BUTUN):
    """Yolun metindeki başı, sonu ve varsa uyarı. Bulunamazsa (None, None, neden)."""
    bas, son, uyari = 0, len(metin), None
    for i, duzey in enumerate(ALT_DUZEYLER):
        if metnin_yolu[i] is not None or yol[i] is None:
            continue
        parca = metin[bas:son]
        if i and (m := ETIKET[ALT_DUZEYLER[i - 1]].match(parca)):  # "(1) a) ..." → "a) ..."
            bas, parca = bas + m.end(), parca[m.end():]
        birimler = birim_yerleri(parca, duzey)
        if bulunan := next((b for b in birimler if b[0] == yol[i]), None):
            bas, son = bas + bulunan[1], bas + bulunan[2]
            continue
        if duzey == "fikra" and not birimler and yol[i].isdigit():
            # Eski mevzuatta fıkralar numarasızdır: her paragraf bir fıkra
            fikralar = [m for m in re.finditer(r"^.+$", parca, re.M) if not ETIKETLI.match(m[0])]
            sira = int(yol[i])
            if sira == 1 and (yol[1] or len(fikralar) == 1):
                continue
            if 0 < sira <= len(fikralar):
                son = bas + (fikralar[sira].start() if sira < len(fikralar) else len(parca))
                bas, uyari = bas + fikralar[sira - 1].start(), "paragraf sayıldı"
                continue
        return None, None, "yer metinde yok"
    return bas, son, uyari


def cumle_bul(metin, cumle):
    """"2", "ilk" ya da "son" cümlenin yeri: (baş, son); yoksa None"""
    bas = m.end() if (m := ETIKETLI.match(metin)) else 0
    yerler, ilk = [], bas
    for m in CUMLE_SONU.finditer(metin[ilk:]):
        yerler.append((bas, ilk + m.end()))
        bas = ilk + m.end()
    yerler = [y for y in yerler + [(bas, len(metin))] if metin[y[0]:y[1]].strip()]
    sira = {"ilk": 1, "son": len(yerler)}.get(cumle) or (int(cumle) if cumle.isdigit() else 0)
    return yerler[sira - 1] if 0 < sira <= len(yerler) else None


def madde_parcala(yazi):
    """"Ek süre ⏎ MADDE 5- (1) ..." → ("5", "Ek süre", "(1) ..."); madde yoksa (None, "", yazı)"""
    satirlar = yazi.strip().strip("“”\"").split("\n")
    for i, satir in enumerate(satirlar[:3]):
        if m := MADDE_BASI.match(satir):
            govde = "\n".join([satir[m.end():]] + satirlar[i + 1:])
            return etiket_adi(m[1], "madde"), " ".join(satirlar[:i]).strip(), govde
    return None, "", yazi


def baslik_mi(satir):
    return (len(satir) < 160 and not re.search(r"[.;:,”]$", satir)
            and not ETIKETLI.match(satir) and " | " not in satir)


def numarali_maddeler(satirlar):
    """"1.2.3 - Başlık" diye numaralanan tebliğin maddeleri: {"1.2.3": (başlık, gövde)}"""
    maddeler, no = {}, None
    for satir in satirlar:
        m = NUMARALI.match(satir)
        if m and " | " not in satir and len(satir) < 2500 and m[1] not in maddeler:
            no, kalan = m[1], satir[m.end():]
            maddeler[no] = [kalan, ""] if len(satir) < 200 else ["", kalan]
        elif no:
            maddeler[no][1] += ("\n" if maddeler[no][1] else "") + satir
    return maddeler if len(maddeler) >= 8 else {}


def maddelerine_ayir(metin, taranmis):
    """Mevzuatın ilk metnini maddelerine böler: {"5": (başlık, gövde), "geçici 1": ...}"""
    maddeler, no, baslik, govde = {}, None, "", []
    satirlar = paragraflar(metin, taranmis)
    for satir in satirlar + ["MADDE 0"]:  # sondaki, son maddeyi kapatmak için
        m = MADDE_BASI.match(satir)
        if not m or satir[0] in "“\"":
            govde.append(satir)
            continue
        sonraki = []  # maddenin sonundaki kısa satırlar bir sonraki maddenin başlığıdır
        while len(govde) > (1 if no else 0) and baslik_mi(govde[-1]):
            sonraki.insert(0, govde.pop())
        if no:
            maddeler.setdefault(no, (baslik, "\n".join(govde)))
        no, baslik = etiket_adi(m[1], "madde"), sonraki[-1] if sonraki else ""
        govde = [satir[m.end():]]
    return numarali_maddeler(satirlar) | maddeler


def kapsar(ust, alt):
    """(1, None, None) yolu (1, "a", None) yolunu kapsar."""
    return all(u is None or u == a for u, a in zip(ust, alt))


def metni_al(parcalar, yol, cumle):
    """Yerin o günkü metni, kaynağı, uyarıları ve madde başlığı."""
    for parca_yolu in sorted(parcalar, key=lambda y: sum(x is not None for x in y)):
        if not kapsar(parca_yolu, yol):
            continue
        parca = parcalar[parca_yolu]
        bas, son, uyari = yerini_bul(parca.metin, yol, parca_yolu)
        uyarilar = parca.uyari | ({uyari} if uyari else set())
        if bas is None:
            return None, parca.kaynak, uyarilar, parca.baslik
        metin = parca.metin[bas:son].strip("\n ")
        if cumle:
            if not (yeri := cumle_bul(metin, cumle)):
                return None, parca.kaynak, uyarilar | {"cümle yok"}, parca.baslik
            metin = metin[yeri[0]:yeri[1]].strip()
        return metin, parca.kaynak, uyarilar, parca.baslik
    return None, None, set(), ""


def ibare_kalibi(ibare, esnek=False):
    """İbareyi metinde arayan kalıp; esnek olan şapka, kesme ve büyük harf farkına bakmaz."""
    if not esnek:
        return re.compile(r"\s+".join(re.escape(k) for k in ibare.split()))
    parcalar = [re.escape(k).replace("â", "[âa]").replace("î", "[îi]").replace("û", "[ûu]")
                .replace("’", "[’'‘]") for k in ibare.split()]
    return re.compile(r"\s*".join(parcalar), re.I)


def ibare_isle(metin, kayit):
    """İbare değişikliğini yapar: (yeni metin, yapıldı mı)"""
    eski, yeni, islem = kayit["eski"].strip(), kayit["yeni"].strip(), kayit["islem"]
    if not eski:
        if islem == "ibare ekleme":
            return metin.rstrip() + " " + yeni, True
        return metin, False
    kalip = ibare_kalibi(eski)
    if not kalip.search(metin):
        kalip = ibare_kalibi(eski, esnek=True)
    if not kalip.search(metin):
        return metin, False
    if islem == "ibare değiştirme":
        return kalip.sub(lambda m: yeni, metin), True
    if islem == "ibare kaldırma":
        return re.sub("  +", " ", kalip.sub("", metin)), True
    if re.search("önce|başı", kayit["konum"]):
        return kalip.sub(lambda m: f"{yeni} {m[0]}", metin), True
    ara = "" if re.match(r"[,;.:)’]", yeni) else " "
    return kalip.sub(lambda m: m[0] + ara + yeni, metin), True


def numaralari_kaydir(metin, duzey, ilk, adet):
    """Araya birim eklenince ilk'ten sonrakilerin harfi ya da numarası adet kadar ilerler."""
    if not (ilk.isdecimal() if duzey != "bent" else len(ilk) == 1 and ilk in ALFABE):
        return metin
    for ad, bas, _ in reversed(birim_yerleri(metin, duzey)):
        if duzey == "bent":
            if len(ad) != 1 or ALFABE.find(ad) < ALFABE.index(ilk):
                continue
            sira = ALFABE.index(ad) + adet
            if sira >= len(ALFABE):
                continue
            yeni = ALFABE[sira]
        elif int(ad) < int(ilk):
            continue
        else:
            yeni = str(int(ad) + adet)
        metin = metin[:bas] + re.sub(r"\w+", yeni, metin[bas:bas + 8], count=1) + metin[bas + 8:]
    return metin


def sonra_mi(ad, ilk, duzey):
    """Metindeki "ad" birimi, eklenecek "ilk"ten sonra mı gelir?"""
    if duzey != "bent":
        return ilk.isdecimal() and int(ad) > int(ilk)
    return (ilk.isalpha() and len(ad) == len(ilk)
            and ALFABE.find(ad[0]) > ALFABE.find(ilk[0]))


def birim_ekle(parca, bas, son, kayit):
    """Yeni fıkrayı, bendi ya da cümleyi parçanın [bas:son] aralığındaki yerine koyar."""
    metin, yeni, birim = parca.metin[bas:son], kayit["yeni"].strip(), kayit["yeni_birim"]
    satir_sonu = "\n" if metin.endswith("\n") else ""
    m = re.match(r"(f|b|ab)\.(\S+)$", birim)
    if not m or "cümle" in birim:
        parca.uyari.add("cümle eklenmiş" if "cümle" in birim else "ek yapılmış")
        metin = metin.rstrip() + " " + yeni + satir_sonu
    else:
        duzey, adlar = KISALTMA[m[1]], m[2].split(",")
        ust, etiket = ALT_DUZEYLER.index(duzey) - 1, ""
        if ust >= 0 and (b := ETIKET[ALT_DUZEYLER[ust]].match(metin)):
            etiket, metin = b[0], metin[b.end():]
        if any(ad == adlar[0] for ad, _, _ in birim_yerleri(metin, duzey)):
            metin = numaralari_kaydir(metin, duzey, adlar[0], len(adlar))
            parca.uyari.add("numaralar kaymış")
        yer = next((b for ad, b, _ in birim_yerleri(metin, duzey)
                    if sonra_mi(ad, adlar[0], duzey)), len(metin))
        metin = (metin[:yer].rstrip("\n") + ("\n" if yer else "") + yeni + "\n"
                 + metin[yer:]).rstrip("\n")
        metin = etiket + metin + ("\n" if satir_sonu or son < len(parca.metin) else "")
    parca.metin = parca.metin[:bas] + metin + parca.metin[son:]


def parcaya_uygula(parca, yol, cumle, kayit, yeni, parca_yolu):
    """Değişikliği bilinen parçanın içinde yapar; yerini bulup bulmadığını söyler."""
    islem = kayit["islem"]
    yapilamadi = f"önceki değişiklik yerine konamadı: {kayit['yer']} {islem}"
    bas, son, _ = yerini_bul(parca.metin, yol, parca_yolu)
    if bas is None:
        parca.uyari.add(yapilamadi)
        return False
    metin = parca.metin[bas:son]
    yeri = cumle_bul(metin, cumle) if cumle else None
    if islem.startswith("ibare"):
        if yeri:
            bas, son = bas + yeri[0], bas + yeri[1]
        metin, oldu = ibare_isle(parca.metin[bas:son], kayit)
        if not oldu:
            parca.uyari.add(f"önceki ibare bulunamadı: {kayit['yer']}")
    elif (kayit["not"] and "kaydı" not in kayit["not"]) or (
            islem == "metin değiştirme" and yeni is None and not cumle):
        parca.uyari.add("araya belirsiz değişiklik girmiş")
        return True
    elif islem == "metin ekleme":
        birim_ekle(parca, bas, son, kayit)
        return True
    elif cumle:
        parca.uyari.add("cümle değişmiş" if yeri or islem == "hüküm kaldırma" else yapilamadi)
        if not yeri:
            return True
        konacak = "" if islem == "hüküm kaldırma" else kayit["yeni"].strip() + (
            " " if metin[yeri[1] - 1].isspace() else "")
        metin = metin[:yeri[0]] + konacak + metin[yeri[1]:]
    elif islem == "hüküm kaldırma":
        metin = ""
    else:  # metin değiştirme
        metin = yeni + ("\n" if metin.endswith("\n") else "")
    parca.metin = parca.metin[:bas] + metin + parca.metin[son:]
    return True


def maddeyi_degistir(parcalar, madde, kayit, tek_yer):
    """Maddenin tamamı yeniden yazılmışsa eldeki hâli bırakılır, yenisi konur."""
    no, baslik, govde = madde_parcala(kayit["yeni"].strip())
    if kayit["not"] or (not tek_yer and no != madde):
        for parca in parcalar.values():
            parca.uyari.add("araya belirsiz değişiklik girmiş")
        return
    eski_baslik = parcalar[BUTUN].baslik if BUTUN in parcalar else ""
    parcalar.clear()
    parcalar[BUTUN] = Parca(govde, kayit["dosya"], baslik=baslik or eski_baslik)


def kendi_metni(yeni, yol):
    """Birkaç birim birlikte değişmişse yeni metinden bu birime ait olanı ayırır."""
    i = max((i for i, x in enumerate(yol) if x), default=None)
    if i is None:
        return None
    return next((yeni[bas:son].strip() for ad, bas, son in birim_yerleri(yeni, ALT_DUZEYLER[i])
                 if ad == yol[i]), None)


def uygula(maddeler, kayit):
    """Değişikliği mevzuatın o günkü hâline işler. maddeler: {"5": {yol: Parca}}"""
    yerler, islem, yeni = yer_coz(kayit["yer"]), kayit["islem"], kayit["yeni"].strip()
    if yerler is None:
        if islem.startswith("ibare") and (kayit["yer"] in ("tamamı", "")
                                          or re.search("tüm|muhtelif", kayit["yer"])):
            for parca in (p for parcalar in maddeler.values() for p in parcalar.values()):
                parca.metin = ibare_isle(parca.metin, kayit)[0]
        return
    birim = kayit["yeni_birim"]
    if islem == "metin ekleme" and "madde" in birim and "alt" not in birim:  # yeni madde
        no, baslik, govde = madde_parcala(yeni)
        if no:
            maddeler[no] = {BUTUN: Parca(govde, kayit["dosya"], baslik=baslik)}
        return
    for madde, yol, cumle in yerler:
        parcalar = maddeler.setdefault(madde, {})
        butun = yol == BUTUN and not cumle
        if islem == "başlık değiştirme":
            for parca in parcalar.values():
                parca.baslik = yeni
        elif islem == "metin değiştirme" and butun:
            maddeyi_degistir(parcalar, madde, kayit, len(yerler) == 1)
        elif islem == "hüküm kaldırma" and butun:
            parcalar.clear()
            parcalar[BUTUN] = Parca("", kayit["dosya"], {"madde kaldırılmış"})
        else:
            birime_uygula(parcalar, yol, cumle, kayit, yeni, len(yerler) == 1)


def birime_uygula(parcalar, yol, cumle, kayit, yeni, tek_yer):
    """Maddenin bir fıkrasındaki, bendindeki ya da cümlesindeki değişikliği işler."""
    islem, islendi = kayit["islem"], False
    if islem == "metin değiştirme" and not tek_yer:
        yeni = None if cumle else kendi_metni(yeni, yol)
    for parca_yolu in list(parcalar):
        if kapsar(parca_yolu, yol):
            islendi |= parcaya_uygula(parcalar[parca_yolu], yol, cumle, kayit, yeni, parca_yolu)
        elif kapsar(yol, parca_yolu):
            del parcalar[parca_yolu]  # üst birim baştan değişti, aşağıda yenisi konur
    if islendi or cumle or kayit["not"]:
        return
    # Maddenin geri kalanı elimizde yok, ama bu birimin bundan sonraki hâli belli
    if islem == "metin değiştirme" and yeni:
        parcalar[yol] = Parca(yeni, kayit["dosya"])
    elif islem == "metin ekleme" and (m := re.match(r"(f|b|ab)\.(\w+)$", kayit["yeni_birim"])):
        alt = list(yol)
        alt[ALT_DUZEYLER.index(KISALTMA[m[1]])] = m[2]
        parcalar[tuple(alt)] = Parca(kayit["yeni"].strip(), kayit["dosya"])

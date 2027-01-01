# Ortak: Resmî Gazete metnini maddelere, her maddeyi de talimat ve yeni metin olarak ayırır
import re

# Değişikliği bildiren fiiller: "değiştirilmiştir", "eklenmiş", "yürürlükten kaldırılmıştır" ...
FIIL = re.compile(
    r"(yürürlükten\s+kaldırılmış|(?<![’'][ea] )(?<![’']y[ea] )çıkar(?:ıl|t)mış"
    r"|yeniden\s+düzenlenmiş|değiştirilmiş|eklenmiş|ilave\s+edilmiş"
    r"|(?:teselsül\s+ettiril|birleştiril|numaralandırıl|düzeltil|iptal\s+edil)miş)"
    r"(tir|tır|tur|tür)?", re.I)
# "MADDE 5 –"; gazetede 1 yerine küçük L yazıldığı da oluyor: "MADDE l-"
MADDE = re.compile(r"^(?:MADDE|Madde)\s*(\d+|[lI](?=\s*[-–—]))(?![\d/])\s*[-–—.:]*\s*(.*)$", re.S)
BOZUK_MADDE = re.compile(r"(?:MADDE|Madde)\s*(\S{1,3}?)\s*[-–—]\s*"
                         r"((?:Aynı|Bu|\d+/\d+/\d{4})\s.*)$", re.S)
SAYILI = re.compile(r"(\d{1,2}/\d{1,2}/\d{4} tarihli ve )?[\d/]+(?:-\d+)? say[ıi]?lı"
                    r"|\d{1,2}/\d{1,2}/\d{4} tarih(?:li)?")
AC, KAPA = "“\"«", "”\"»"  # tırnak işaretleri


def tirnak_duzelt(metin):
    """Gazetede ve OCR'da tırnak türlü türlü yazılıyor: ‘‘X’’, ''X'', ”X”. Hepsini “X” yapar."""
    metin = metin.replace("‘‘", "“").replace("’’", "”")
    metin = re.sub(r"(?<![\w.,;)])''(?=\w)", "“", metin).replace("''", "”")
    metin = re.sub(r"(?<=[\s(])”(?=\w[^“”\n]*”)", "“", metin)
    metin = re.sub(r"(?<=\s)[‘']([^‘’'“”\n]{1,200})[’'](?=\s*(?:ibare|ifade|kelime|olarak\s+değiş"
                   r"|şeklinde\s+değiş))", r"“\1”", metin)
    return re.sub(r"(“[^“”\n]*\w)“(?=[\s.,;])", r"\1”", metin)


def madde_no(yazi):
    return 1 if yazi in "lI" else int(yazi)


def yeni_paragraf_mi(onceki, satir):
    """Taranmış sayfada bu satır yeni bir paragraf mı, öncekinin devamı mı?"""
    bitti = (re.search(r"[.:;,][”\"]?$|[”\"]$", onceki)
             and not re.search(r"\b(No|md|vb|s)\.$", onceki))
    if re.match(r"(GEÇİCİ |EK )?MADDE\s*\d", satir) or " | " in satir or " | " in onceki:
        return True
    if re.search(r"\([^()]*:$", onceki):  # "(İthalat:" gibi açık kalan ayraç
        return False
    if satir[0] in AC:
        return bool(bitti) and not re.search(r"(ibaresi|yer alan|,)$", onceki)
    if re.match(r"(\(\d+\)|[a-zçğıöşü]{1,2}\)|\d+\))\s", satir):
        liste = re.match(r"[a-zçğıöşü]\)\s+(Listede|Listeye|Aynı|\d+ \w+ madde)", satir)
        return bool(bitti or liste)
    if satir[0].islower():
        return False
    return bool(re.search(r"[.:][”\"]?$|[”\"]$", onceki) and bitti) or len(onceki) < 45


def paragraflar(metin, taranmis):
    """Metni paragraflara ayırır; taranmış sayfalarda bölünen satırları birleştirir."""
    satirlar = [s.strip() for s in tirnak_duzelt(metin.replace("ȋ", "î")).split("\n")]
    satirlar = [s for s in satirlar if s and not re.fullmatch(r"\[sayfa \d+\]", s)]
    if not taranmis:
        return [p for s in satirlar for p in yapisik_maddeler(s)]
    satirlar = [re.sub(r"(?<=\d )n ?c ?([iı])\b", r"nc\1", s) for s in satirlar]  # "2 n c i"
    sonuc, onceki = [], ""  # sonuc: her paragrafın satırları, onceki: son paragrafın sonu
    for satir in satirlar:
        if not sonuc or yeni_paragraf_mi(onceki, satir):
            sonuc.append([satir])
            onceki = satir
            continue
        if re.search(r"[a-zçğıöşü]-$", onceki) and satir[0].islower():
            sonuc[-1][-1] = sonuc[-1][-1][:-1]  # satır sonunda bölünen kelime
        else:
            satir = " " + satir
        sonuc[-1].append(satir)
        onceki = (onceki + satir)[-500:]
    return ["".join(p) for p in sonuc]


def yapisik_maddeler(satir):
    """Bütün maddeleri tek paragrafa yapışmış belgeyi maddelerinden böler."""
    parcalar, bas = [], 0
    for m in re.finditer(r"(?<=[.”\"\d])\s+(?=MADDE \d+\s?[-–])", satir):
        if acik_tirnak(satir[bas:m.start()]) <= 0:
            parcalar.append(satir[bas:m.start()])
            bas = m.end()
    return parcalar + [satir[bas:]]


AMAC = re.compile(r"\(1\)\s*Bu\s+\w+(?:\s+\w+)?\s+(?:amacı|kapsamı)")  # "(1) Bu Tebliğin amacı"


def yeni_mevzuat_mi(paragraf):
    """İlk maddesi (1) ile başlayan belge yeni bir mevzuattır, başkasını değiştirmez."""
    for p in paragraf:
        m = MADDE.match(p)
        if m and madde_no(m[1]) == 1:
            return bool(AMAC.match(m[2]) or re.match(r"\(1\)", m[2]) and not FIIL.search(m[2]))
    return False


KARAR_BASI = re.compile(r"(?:KURUL|CUMHURBAŞKANI)\s+KARARI\s*$|Karar\s+(?:No|Sayısı)\s*:")


def kararlara_bol(paragraf):
    """Bir PDF'te art arda birkaç karar olabilir; madde numarası her birinde 1'den başlar.
    Paragrafları kararlarına ayırır. Kararın bittiğini "yürürlüğe girer" maddesinden anlar."""
    bolumler, bas, onceki, bitis = [], 0, 0, 0
    for i, p in enumerate(paragraf):
        m = MADDE.match(p)
        if onceki >= 2 and bitis <= bas and KARAR_BASI.match(p):
            bitis = i  # "yürürlüğe girer" maddesi yok ama yeni bir karar başlığı var
        if m and madde_no(m[1]) == 1 and onceki >= 2 and bitis > bas:
            bolumler.append(paragraf[bas:bitis])
            bas, onceki = bitis, 1
        elif m:
            onceki = madde_no(m[1])
        if onceki >= 2 and re.search(r"yürürlüğe\s+girer|\byürütür", p):
            bitis = i + 1
    return bolumler + [paragraf[bas:]]


def yeni_metin_eksik_mi(icerik):
    """Son "aşağıdaki şekilde değiştirilmiştir"in yeni metni daha gelmedi mi?"""
    son = [m.end() for m in re.finditer(r"aşağıda[^.“”\"]*(?:mış|miş)t[ıi]r", icerik)]
    return bool(son) and not re.search(r"[”\"»]", icerik[son[-1]:])


def kesin_talimat_mi(yazi):
    """"Aynı Tebliğin ... eklenmiştir": tırnak kapanmamış bile olsa belgenin kendi maddesidir."""
    return bool(re.match(r"(?:\(1\)\s*)?Aynı\s+[A-ZÇĞİÖŞÜ]", yazi)
                and any(f[2] for f in FIIL.finditer(tirnak_sakla(yazi)[0])))


def maddeler(paragraf):
    """Belgenin kendi maddelerini verir; tırnak içindeki yeni metnin maddelerini almaz."""
    sonuc = []  # [(madde numarası, paragrafları)]
    for p in paragraf:
        m, son = MADDE.match(p), sonuc[-1][0] if sonuc else 0
        no = madde_no(m[1]) if m else 0
        if m and no == son + 1:
            icerik = "\n".join(sonuc[-1][1]) if sonuc else ""
            # "MADDE 5- (1) ..." yeni metnin maddesi de olabilir: tırnaklar kapanmış mı?
            if not re.match(r"\(1\)\s", m[2]) or kesin_talimat_mi(m[2]) or (
                    acik_tirnak(icerik) <= 0 and not yeni_metin_eksik_mi(icerik)) or (
                    # bütün maddeleri "(1) 20/10/2022 tarihli ve ..." diye başlayan karar
                    re.match(r"\(1\)", sonuc[0][1][0] if sonuc and sonuc[0][1] else "")
                    and SAYILI.match(m[2][3:].strip()) and FIIL.search(m[2])):
                sonuc.append((no, [m[2]] if m[2] else []))
                continue
        # Bir madde okunamadıysa sıradaki, değişiklik cümlesi taşıyorsa yine belgenin maddesidir
        if m and son < no <= son + 5 and (kesin_talimat_mi(m[2]) or sonuc and acik_tirnak(
                "\n".join(sonuc[-1][1])) <= 0 and talimat_mi(tirnak_sakla(m[2])[0])):
            sonuc.append((no, [m[2]]))
            continue
        # OCR numarayı okuyamamış ("MADDE &-") ya da bir maddeyi atlamış olabilir
        m = BOZUK_MADDE.match(p)
        if m and sonuc and acik_tirnak("\n".join(sonuc[-1][1])) <= 0:
            no = int(m[1]) if m[1].isdecimal() else son + 1
            if son < no <= son + 3:
                sonuc.append((no, [m[2]]))
                continue
        if sonuc:
            sonuc[-1][1].append(p)
    return [(no, [p for p in icerik if p]) for no, icerik in sonuc]


def tirnak_sakla(metin):
    """Tırnak içlerini ⟦0⟧, ⟦1⟧ ile değiştirir; kurallar yalnız talimat cümlesine bakar."""
    icler = []

    def sakla(m):
        icler.append(m[1].strip())
        return f"⟦{len(icler) - 1}⟧"

    metin = re.sub(r"“([^“”]*(?:“[^“”]*”[^“”]*)*)[”\"]", sakla, metin)
    return re.sub(r"\"([^\"”]*)[\"”]", sakla, metin), icler


def acik_tirnak(metin):
    """Açılıp kapanmamış tırnak sayısı."""
    sayi = 0
    for i, harf in enumerate(metin):
        if harf in "“«":
            sayi += 1
        elif harf in "”»":
            sayi -= 1
        elif harf == '"':
            sayi += 1 if i == 0 or metin[i - 1] in " (\n" else -1
    return sayi


def degistiren_fikra_mi(yazi):
    """Fıkra başka bir mevzuatı mı değiştiriyor, yoksa kendi kuralını mı koyuyor?"""
    # "7194 sayılı Kanunun 13 üncü maddesi ile 193 sayılı Kanunun ..." yalnız anlatıyor
    anlatim = re.match(r"[^⟦;]{0,200}madde(?:si\s+ile|siyle|leri\s+ile|leriyle)\s", yazi)
    kaldirma = re.search(r"(?:madde|fıkra|bend|cümle|ibare|ek)\w*\s+yürürlükten\s+kaldırılmıştır",
                         yazi)
    return bool(any(f[2] for f in FIIL.finditer(yazi)) and SAYILI.match(yazi)
                and (not anlatim or kaldirma)
                and ("⟦" in yazi or "aşağıda" in yazi or kaldirma)
                and re.search(r"madde|ibare|bölüm|liste|fıkra|cetvel|tarife|tablo|\bek(?:i|inde)\b",
                              yazi))


def icindeki_degisiklikler(paragraf):
    """Yeni bir kanunun "Değiştirilen hükümler" gibi maddelerinde başka mevzuatı
    değiştiren fıkraları verir."""
    fikralar, no, acik = [], 0, 0  # acik: kapanmamış tırnak
    for p in paragraf:
        m = MADDE.match(p) if acik <= 0 else None
        if m:
            no, p = madde_no(m[1]), m[2]
        elif acik > 0 and (m := MADDE.match(p)) and madde_no(m[1]) == no + 1 and (
                re.match(r"\(1\)\s*(?:Bu|\d{1,2}/\d{1,2}/\d{4})\s", m[2])):
            no, p, acik = no + 1, m[2], 0  # bir yerde tırnak kapatılmamış
        if acik <= 0 and (m or re.match(r"\(\d+\)\s", p)):
            acik = 0
            fikralar.append((no, [re.sub(r"^\(\d+\)\s*", "", p)]))
        elif fikralar:
            fikralar[-1][1].append(p)
        acik += acik_tirnak(p) if fikralar else 0
    sonuc = []
    for no, icerik in fikralar:
        if degistiren_fikra_mi(tirnak_sakla("\n".join(icerik))[0]):
            sonuc.append((no, icerik))
    return sonuc


def talimat_mi(yazi):
    return bool(FIIL.search(yazi)) and bool(
        re.search(r"(ibare|olarak|şeklinde|satır|madde|fıkra|bend|bent)", yazi))


def tirnakli_topla(paragraf, i):
    """i. paragrafta açılan tırnağı kapanana kadar toplar."""
    j, parca = i, []
    while j < len(paragraf):
        parca.append(paragraf[j])
        j += 1
        if re.search(r"[”\"»][.,;]?$", parca[-1]) and (
                acik_tirnak("\n".join(parca)) <= 0 or j == len(paragraf)
                or paragraf[j][0] in AC or FIIL.search(tirnak_sakla(paragraf[j])[0])):
            break
    return parca, j


def tirnaksiz_topla(paragraf, i):
    """Tırnaksız verilen tabloyu ya da listeyi, sıradaki talimata kadar toplar."""
    j, parca = i, []
    while j < len(paragraf):
        yazi = tirnak_sakla(paragraf[j])[0]
        if any(f[2] for f in FIIL.finditer(yazi)) and re.search(
                r"(yer alan|Listede|satır|ibare|madde|fıkra)", yazi):
            break
        parca.append(paragraf[j])
        j += 1
    return parca, j


FIILSIZ_SON = re.compile(  # "... “X” ibaresi “Y” şeklinde,", "... ikinci fıkrası,"
    r"(?:⟦\d+⟧\s+(?:olarak|şeklinde|ibare\w*)|(?:maddesi|fıkrası|bendi|cümlesi|maddeleri|fıkraları"
    r"|bentleri))\s*[,;]?\s*(?:ve)?\s*$")


def ortak_fiili_dagit(paragraf):
    """"a) ... “X” ibaresi “Y” şeklinde, ⏎ b) ... şeklinde, ⏎ değiştirilmiştir." yazılışında
    sondaki tek fiili bentlerin her birine ekler."""
    sonuc = list(paragraf)
    for i, p in enumerate(paragraf):
        if len(p) > 60 or not re.match(rf"(?:ve\s+)?{FIIL.pattern}\.?$", p):
            continue
        j = i - 1
        while j >= 0 and re.match(r"\w{1,3}\)\s", sonuc[j]) and not FIIL.search(
                tirnak_sakla(sonuc[j])[0]):
            sonuc[j] = sonuc[j].rstrip(" ,;") + " " + p.removeprefix("ve ")
            j -= 1
        if j < i - 1:
            sonuc[i] = ""
    # Fiil son bendin sonunda da olabilir: "a) ... şeklinde, ⏎ b) ... şeklinde değiştirilmiştir."
    fiil = ""
    for i in range(len(sonuc) - 1, -1, -1):
        cumle = tirnak_sakla(sonuc[i])[0]
        if not re.match(r"\(?\w{1,3}\)\s", cumle):
            fiil = ""
        elif bulunan := list(FIIL.finditer(cumle)):
            fiil = cumle[bulunan[-1].start():].rstrip(" .;:,")
            fiil = fiil if len(fiil) < 60 and "⟦" not in fiil else ""
        elif fiil and FIILSIZ_SON.search(cumle):
            sonuc[i] = re.sub(r"[\s,;]+(?:ve)?\s*$", "", sonuc[i]) + " " + fiil + "."
        else:
            fiil = ""
    return [p for p in sonuc if p]


def bloklar(paragraf, taranmis=False):
    """Maddeyi sırayla ("talimat", yazı) ve ("yeni", yazı) bloklarına ayırır."""
    sonuc, i, paragraf = [], 0, ortak_fiili_dagit(paragraf)
    while i < len(paragraf):
        p = paragraf[i]
        tur, onceki = sonuc[-1] if sonuc else ("", "")
        talimat = talimat_mi(tirnak_sakla(p)[0])
        if tur == "yeni" or re.search(r"(miş|mış)(tir|tır)[.:]?$", onceki):
            if p[0] in AC or (taranmis and p[0] in "*‘"):
                if not (talimat and p.count("”") + p.count('"') >= 2):
                    parca, i = tirnakli_topla(paragraf, i)
                    # yalnız başlığı tırnağa alınmış madde: “Ek süre” ⏎ GEÇİCİ MADDE 36 – (1) ...
                    if (len(parca) == 1 and len(p) < 150 and "MADDE" not in p and p[-2:-1] != "."
                            and i < len(paragraf)
                            and re.match(r"(GEÇİCİ |EK )?MADDE\s*\d", paragraf[i])):
                        devami, i = tirnakli_topla(paragraf, i)
                        parca += devami
                    sonuc.append(("yeni", "\n".join(parca)))
                    continue
            elif (tur == "talimat" and "aşağıda" in onceki and not (
                    talimat and any(f[2] for f in FIIL.finditer(p)))
                    and not re.search("düzenleme", onceki[-60:])):
                parca, i = tirnaksiz_topla(paragraf, i)
                sonuc.append(("yeni", "\n".join(parca)))
                continue
        # Yeni metin talimatla aynı paragrafta: '... aşağıdaki şekilde değiştirilmiştir. "..."'
        m = re.search(r"((?:değiştirilmiş|eklenmiş|düzenlenmiş|ettirilmiş)(?:tir[.:]?|[.:]))"
                      r"\s*([“\"].{25,}[”\"])$", p, re.S)
        if m:
            sonuc += [("talimat", p[:m.end(1)]), ("yeni", m[2])]
        else:
            sonuc.append(("talimat", p))
        i += 1
    return sonuc

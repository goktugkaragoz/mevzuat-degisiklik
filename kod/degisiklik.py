# Ortak: talimat cümlesinden "hangi mevzuatın neresinde ne değişti" bilgisini çıkarır
import re

from madde import (AC, FIIL, KAPA, MADDE, SAYILI, bloklar, icindeki_degisiklikler,
                   kararlara_bol, madde_no, maddeler, paragraflar, tirnak_sakla, yeni_mevzuat_mi)

# ---------- cümlede aranan kalıplar ----------
EK = r"['’]?(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü)"  # 5 inci, 4 üncü, 19'uncu
BIRLER = ["birinci", "ikinci", "üçüncü", "dördüncü", "beşinci",
          "altıncı", "yedinci", "sekizinci", "dokuzuncu"]
ONLAR = {"on": 10, "yirmi": 20, "otuz": 30, "onuncu": 10, "yirminci": 20, "otuzuncu": 30}
BIR = "|".join(BIRLER)
SIRA = rf"(?:(?:on|yirmi|otuz)\s*(?:{BIR})|{BIR}|onuncu|yirminci|otuzuncu|son|ilk|tek)"
AYRAC = r"(?:\s*,\s*(?:ve\s+)?|\s+ve\s+|\s+ile\s+|\s+il[aâ]\s+|\s+veya\s+)"
# (?>…) okunanı geri bırakmaz; yoksa uzun sayı dizilerinde arama katlanarak yavaşlıyor
NO = (r"(?>(?:(?:mülga|geçici|ek|mükerrer)\s+)*"
      rf"(?:(?:[A-Z]\.|\d+/[A-Z]\.)?\d+(?:\.\d+)+[\w.\-]*(?:\s[A-ZÇ](?=\s+numaralı)|\s*{EK})?"
      rf"|(?:[A-Z]\.|\d+/[A-Z]\.)\d+\.?(?:\s*{EK})?|\d+\.[A-Z]\.?(?=\s)"
      rf"|(?:(?:on|yirmi|otuz)\s*(?:{BIR})|{BIR}|onuncu|yirminci|otuzuncu)"
      rf"|\d+(?:/[A-ZÇĞİÖŞÜ]+(?:-\d+)?)?(?:\s*{EK})?)"
      r"(?:\s+(?:numaralı|sayılı))?)")
HARF = r"(?:\(?[a-zçğıöşü]{1,3}\)|\(\d+\)(?:\s+numaralı)?|(?<![\d.])\d{1,3}\s+numaralı)"
SAYI = r"\(?\w{1,4}\)(?:\s+numaralı)?"
FIKRA = (rf"(?:{SIRA}|\(\d+\)(?:\s+numaralı)?|\([a-zçğıöşü]\)"
         rf"|(?<!\d)\d{{1,3}}(?:\.\d+)*\.?(?:\s*{EK}|\s+numaralı))")


def sirali(kalip):
    """"3, 5 ve 7 nci" gibi, aynı kalıbın art arda gelebildiği yerler için."""
    return rf"({kalip}(?:{AYRAC}{kalip})*)"


DUZEYLER = ["madde", "fikra", "bent", "altbent", "paragraf", "cumle"]  # büyükten küçüğe
KISA = {"madde": "m.", "fikra": "f.", "bent": "b.", "altbent": "ab.", "paragraf": "p.",
        "cumle": "c."}
YER = {
    "altbent": re.compile(sirali(SAYI) + r"\s+(alt\s+ben[td]\w*)"),
    "madde": re.compile(r"(?<![\d/.])" + sirali(NO) + r"\s+((?:alt\s+)?madde\w*)", re.I),
    "fikra": re.compile(sirali(FIKRA) + r"\s+(fıkra\w*)", re.I),
    "paragraf": re.compile(sirali(FIKRA) + r"\s+(paragra\w*)", re.I),
    "bent": re.compile(sirali(HARF) + r"\s+(ben[td]\w*)"),
    "cumle": re.compile(sirali(SIRA) + r"\s+(cümle\w*)", re.I),
}
AYNI = re.compile(r"(?:\b(?:aynı|anılan|bu|söz\s+konusu|mezkûr)\s+(madde|fıkra|ben[td])\w*"
                  r"|\b(?<!alt )(madde|fıkra|ben[td])(?:ye|ya|e|nin|nın|in|de|da|te)\b)", re.I)

MUKERRER = (rf"((?:\(?\s*(?:\d+\s*(?:{EK})?\.?|[a-zçğıöşü]+)?\s*[Mm]ükerrer\s*\)?)?)")
# "3/3/2025 tarihli ve 32830 sayılı Resmî Gazete’de yayımlanan"
GAZETE = re.compile(
    rf"(\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{4}})\s+(?:[Tt]arih(?:li)?\s+)?ve\s+(\d{{3,5}})\s*{MUKERRER}"
    rf"\s*(?:[Ss]ayı?lı)?\s*{MUKERRER}\s*(?:[Ss]ayılı\s+)?(?:ve\s+)?Resm[îi]\s+Gazete\s?[’'`]?\s*\w*\s+"
    r"(?:aslına\s+uygun\s+olarak\s+)?"
    r"(?:yay[ıi][mn]lanan|yay[ıi][mn]lanarak\s+yürürlüğe\s+(?:giren|konulan)),?\s+")
TARIH = r"\d{1,2}[/.]\d{1,2}[/.]\d{4}"
# "15/6/2012 tarihli ve 2012/3305 sayılı Bakanlar Kurulu Kararı ile yürürlüğe konulan"
KARARLA = re.compile(
    rf"({TARIH})\s+[Tt]arih(?:li)?\s+ve\s+([\d/]+(?:-\d+)?)\s+sayılı\s+"
    r"((?:[A-ZÇĞİÖŞÜ]\w+\s+){0,5}?Karar)(?:ı\s*ile|ıyla|[’']?\s?ile)\s+"
    r"(?:yürürlüğe\s+(?:konulan|giren|konulmuş\s+olan)|kabul\s+edilen)\s+(?:ekli\s+)?")
DEGISIK = re.compile(  # "8609 sayılı Kurul Kararı ile değişik 19/10/2017 tarihli ve ..."
    rf"(?:{TARIH}\s+tarihli\s+ve\s+)?[\d/-]+\s+sayılı\s+[^,;⟦]{{0,50}}?Karar\w*\s+ile\s+"
    r"(?:değişik|değiştirilen)\s+(?=\d)")
# "193 sayılı Gelir Vergisi Kanununun 94 üncü maddesinde yer alan tevkifat nispetleri hakkındaki
# 12/1/2009 tarihli ve 2009/14592 sayılı Bakanlar Kurulu Kararının ...": Kanun yalnız dayanaktır
DAYANAK = re.compile(
    rf"^[^⟦]*?\d+\s+sayılı\s+(?:[^\s⟦]+\s+){{0,9}}?Kanun\w*\s[^⟦]{{0,60}}?(?:madde|fıkra)[^⟦]*?\s"
    r"(?:ilişkin|ile\s+ilgili|hakkında(?:ki)?|dair|belirleyen|belirlenmesine|tespitine)\s+(?:olarak\s+)?"
    rf"(?={TARIH}\s+tarihli\s+ve\s+[\d/]+\s+sayılı\s+"
    r"(?:Bakanlar\s+Kurulu|Cumhurbaşkanı)\s+Karar[ıi](?:n[ıi]n|nda|na)\s)")
# "6102 Sayılı Türk Ticaret Kanununun 376 ncı Maddesinin Uygulanmasına İlişkin ... Tebliğ":
# buradaki madde, Tebliğin adının parçasıdır, değişen yer değildir
ADDAKI_MADDE = re.compile(
    rf"(?:Kanun|Kararname)\w*(?:[’']\w+)?\s+(?:(?:Geçici|Ek|Mükerrer)\s+)?\d+\s*(?:{EK})\s+"
    r"Madde[^⟦;]{0,300}?(?:Yönetmeli|Tebli|Esas|Usul|Karar)")
GIZLI = "\u2060"  # görünmeyen harf: araya girince "376 ncı Madde" yer olarak okunmaz
MEVZUAT = re.compile(r"(?:Yönetmeli[ğk]|Tebli[ğk]|Kararname|Karar|Kanun|Tüzü[ğk]|Tarife"
                     r"|Yönerge|Talimat|Genelge|Mukavele"
                     r"|[Ee]saslar|[Uu]suller|Statü|Şartname|[Ss]tandard)\w*")
PARANTEZ = r"(?:\((?:[^()]|\([^()]*\))*\)\s*)"
ADEKI = (rf"(?:\s*(?:{PARANTEZ}|Seri\s*:\s*[A-Z]\b"
         r"|(?:(?:Seri|Sıra|Tebliğ)\s*)?(?:No|Numarası|Sayı)\s*[:.]\s*"
         r"[A-Z]?[\d/.\-]*\d))*")
IYELIK = r"[’'`]?\s*(?:n?[iıuü]n|n?[dt][ea]|n?[iıuüea]|s[iıuü]\w*)?[’'`”]?"  # -nin, -de, -e
# Mevzuatın adından hemen sonra gelebilecek kelimeler; adın bittiğini bunlardan anlarız
SONRASI = (r"(?:mülga|geçici|ek|mükerrer|ekli|eki|ve\s+eki|ekinde|ekindeki|adı|ismi|başlığı|tamamı"
           rf"|yürürlükten|⟦|\d+(?:/[A-Z]+)?\s*(?:{EK})|\d+(?:\.\d+)+|\d+\s+numaralı|E[kK]\b"
           rf"|(?i:{SIRA})|\()")


def tirnagi_at(ad):
    """Adı bütünüyle saran tırnağı atar; "“CE” İşareti Taşıması Gereken ..." olduğu gibi kalır."""
    ad = ad.strip(" ,")
    return ad.strip("“”\"") if re.fullmatch(r"[“\"]?[^“”\"]*[”\"]?", ad) else ad


def ac(yazi, tirnak):
    """⟦0⟧ gibi işaretlerin yerine tırnak içini geri koyar."""
    return re.sub(r"⟦(\d+)⟧", lambda m: "“" + tirnak[int(m[1])] + "”"
                  if int(m[1]) < len(tirnak) else "", yazi)


# ---------- hangi mevzuat değişmiş ----------
def mevzuat_bul(cumle, tirnak):
    """Değişen mevzuatı (tarih, sayı, mükerrer, ad) olarak verir; yazmıyorsa None."""
    cumle = DEGISIK.sub("", cumle)
    m = GAZETE.search(cumle)
    if m:
        kalan = cumle[m.end():]
        kunye = (m[1].replace(".", "/"), m[2], "mükerrer" if "ükerrer" in m[0] else "")
    elif m := KARARLA.search(cumle):
        kalan = cumle[m.end():]
        kunye = (m[1].replace(".", "/"), f"{m[2]} sayılı {m[3]}ı", "")
    else:  # "26/9/2004 tarihli ve 5237 sayılı Türk Ceza Kanunu"
        m = re.search(r"(?<![-\w/])(?:(\d{1,2}/\d{1,2}/\d{4})\s+tarihli\s+ve\s+)?(\d+(?:/\d+)?)\s+"
                      r"(?:sayılı|numaralı|no[’']?lu)\s+(?!Resm|madde|fıkra|ben[dt]|alt|liste"
                      r"|satır|cetvel|tablo|bölüm|sıra)", cumle)
        # Cümlenin ortasında geçen sayılı mevzuat değişen değil, anılan mevzuat olabilir
        if not m or (m.start() > 60 and (not m[1] or cumle.startswith("Aynı"))):
            return None
        kalan = cumle[m.start():]
        if not MEVZUAT.search(kalan) and "⟦" not in kalan[:80]:
            return None
        kunye = (m[1] or "", "", "")
    if m and re.match(r"\S+\s+(?:tarihli\s+ve\s+\S+\s+)?sayılı\s+Kanunun,", kalan):
        return kunye + (kalan[:kalan.index(",")],)
    son = None
    for son in MEVZUAT.finditer(kalan):  # ad, ardından gelen kelimeye göre biter
        devam = kalan[son.end():]
        # "Tebliğinin (I/B-4.) bölümü": ek almış addan sonraki ayraç ada değil yere aittir
        parantez = re.match(ADEKI if not re.search(r"n[ıiuü]n$", son[0]) else "", devam)
        if re.match(rf"{ADEKI}{IYELIK}\s*(?={SONRASI})", devam):
            ad = kalan[:son.end()] + parantez[0].rstrip()
            return kunye + (ac(ad, tirnak).strip(" ,“"),)
    if kunye[1] and "sayılı" in kunye[1] and re.match(r"(?:ekli\s+)?(?:Karar|Esas)\w*\s", kalan):
        kalan = f"{kunye[0]} tarihli ve {kunye[1]} eki {kalan}"  # kararın ekinin kendi adı yok
        return kunye + (" ".join(kalan.split()[:kalan.split().index("eki") + 2]),)
    m = re.match(r"((?:\d{1,2}/\d{1,2}/\d{4}\s+tarihli\s+ve\s+)?(?:[\d/]+\s+sayılı\s+)?)"
                 r"⟦(\d+)⟧", kalan)
    if m and MEVZUAT.search(tirnak[int(m[2])]):  # ad tırnak içinde yazılmış
        return kunye + ((m[1] + re.sub(r"[’'][ıiuü]n$", "", tirnak[int(m[2])])).strip(),)
    m = re.search(r"^(.*?(?:Karar|Esaslar|Yönerge|Protokol|Statü)\w*)[’']\s*n[ıiuü]n\s",
                  kalan, re.S)
    ad = m[1] if m else kalan[:son.end()] if son else kalan[:120]
    return kunye + (ac(ad, tirnak).strip(" ,“"),)


def basliktan_bul(paragraf):
    """Maddede ad yoksa: belgenin "... DEĞİŞİKLİK YAPILMASINA DAİR" başlığı."""
    bas = re.sub(r"^.*?(?:ERDOĞAN\s+CUMHURBAŞKANI|GAZETE\w*\s+YAYIMLANAN)\s", "",
                 " ".join(paragraf[:14]), flags=re.S)
    kelimeler = bas.split("DEĞİŞİKLİK YAPILMASINA")
    ad = []
    for kelime in reversed(kelimeler[0].split() if len(kelimeler) > 1 else []):
        if not re.fullmatch(r"[A-ZÇĞİÖŞÜÂÎÛ0-9(),.:/’'‘“”-]+", kelime):
            break
        ad.insert(0, kelime)
    if len(ad) < 2:
        return None
    return ("", "", "", re.sub(r"(?:[’']?N?D[EA]|(?<=YÖNETMELİK)TE)$", "", " ".join(ad)))


def eksiz(ad):
    """Mevzuat adının sonundaki eki atar: "... Yönetmeliğinin" → "... Yönetmeliği"."""
    ad = re.sub(r"(Yönetmeliğ|Tebliğ|Tüzüğ)i(?:nin|ne|nde)$", r"\1i", ad)
    ad = re.sub(r"(Hakkında|Dair|İlişkin|Ait) (Yönetmeli|Tebli|Tüzü)ğ(?:in|e|de)$",
                r"\1 \2k", ad).replace("Teblik", "Tebliğ")
    ad = re.sub(r"(Hakkında|Dair|İlişkin|Ait) (Kanun|Karar)(?:un|a|da|ın)$", r"\1 \2", ad)
    ad = re.sub(r"(Kararname|Tarife)si(?:nin|ne|nde)$", r"\1si", ad)
    ad = re.sub(r"(Esaslar|Usuller)(?:ı(?:n[ıa]?n?|nda)|a|da)$",
                lambda m: m[1] + ("ı" if re.search("ı(?:nın|na|nda)$", m[0]) else ""), ad)
    ad = re.sub(r"(Talimat|Kılavuz)(ı|u)(?:n[ıu]n|na|nda)$", r"\1\2", ad)
    ad = re.sub(r"(Statü|Tüzüğ|Yönerge)(sü|ü|si)(?:nün|nin|ne|nde)$", r"\1\2", ad)
    ad = re.sub(r"(Kararname)(?:nin|ye|de)$", r"\1", ad)
    if not re.search(r"(Hakkında|Dair|İlişkin|Ait) (?:Kanun|Karar)$", ad):
        ad = re.sub(r"(sayılı (?:Kanun|Karar)|[a-zıiuü]\w* (?:Kanun|Karar))[ıu]n$", r"\1", ad)
    return re.sub(r"(Karar|Kanun)([ıu])(?:n[ıu]n|na|nda)$", r"\1\2", ad)


# ---------- neresi değişmiş: madde, fıkra, bent ----------
def rakam(yazi):
    """"beşinci" → 5, "(a)" → a, "geçici 3 üncü" → geçici 3"""
    yazi = re.sub(r"\s+", " ", re.sub(r"(?<!/)İ", "i", yazi.strip()))  # "132/İ" olduğu gibi kalır
    yazi = re.sub(rf"\b(on|yirmi|otuz)({BIR})\b", r"\1 \2", yazi, flags=re.I)  # "onbirinci"
    if m := re.match(rf"(geçici|ek|mükerrer)\s+({SIRA})$", yazi, re.I):
        return f"{m[1].lower()} {rakam(m[2])}"  # "geçici birinci madde"
    toplam = 0
    for kelime in yazi.lower().split():
        if kelime in BIRLER:
            toplam += BIRLER.index(kelime) + 1
        elif kelime in ONLAR:
            toplam += ONLAR[kelime]
        else:  # sayıyla ya da harfle yazılmış
            yazi = re.sub(rf"(?<=[\d.])\s*{EK}$|\s*(?:numaralı|sayılı)$", "", yazi, flags=re.I)
            yazi = re.sub(rf"(?<=[\d.])\s*{EK}$", "", yazi, flags=re.I)
            yazi = re.sub(r"^(Geçici|Ek|Mülga|Mükerrer|GEÇİCİ|GECİCİ|EK|GEÇiCi)\b",
                          lambda m: m[1].replace("İ", "i").lower(), yazi).strip()
            if re.fullmatch(r"\(?\w+\)?", yazi):
                yazi = yazi.strip("()")
            return re.sub(r"^mülga\s+", "", yazi)
    return str(toplam)


def aradakiler(ilk, son):
    """"35 ila 38" için 36 ve 37'yi, "(a) ila (ç)" için b ve c'yi verir."""
    onek = re.match(r"(?:geçici |ek )?", ilk)[0]
    ilk, son = ilk.removeprefix(onek), son.removeprefix(onek)
    if ilk.isdecimal() and son.isdecimal() and int(son) - int(ilk) < 200:
        return [f"{onek}{n}" for n in range(int(ilk) + 1, int(son))]
    if len(ilk) == len(son) == 1 and ilk in ALFABE and son in ALFABE:
        return list(ALFABE[ALFABE.index(ilk) + 1:ALFABE.index(son)])
    return []


def adlari_ayir(yazi):
    """"3, 5 ila 7 nci" → 3, 5, 6, 7"""
    parca, adlar = re.split(f"({AYRAC})", yazi), []
    for ayrac, ad in zip([""] + parca[1::2], parca[::2]):
        if not ad.strip():
            continue
        ad = rakam(ad)
        if adlar and ayrac.strip() in ("ila", "ilâ"):
            adlar += aradakiler(adlar[-1], ad)
        adlar.append(ad)
    return adlar


YENI_BIRIM = re.compile(  # "aşağıdaki fıkra eklenmiş", "(ç) bendi eklenmiş"
    r"(?:aşağıda(?:ki)?\s+((?:[\w(),/.]+\s+){0,6}?)((?:geçici|ek) madde\w*(?: \d+\b)?"
    rf"|(?:geçici|ek)\s+\d+\s*{EK}\s+madde\w*|madde\w*|fıkra\w*"
    r"|alt ben[td]\w*|ben[td]\w*|cümle\w*|paragraf\w*|satır\w*|tanım\w*|ibare\w*|bölüm\w*|ek\b"
    rf"|tablo\w*|sıra\w*)|()({sirali(HARF)[1:-1]}\s+ben[dt]\w*|{sirali(FIKRA)[1:-1]}\s+fıkra\w*)"
    r"\s+(?=eklen))", re.I)


def yerleri_oku(parca, yer):
    """Parçadaki madde, fıkra ve bentleri sırayla okur. Yazılmayan üst düzeyi önceki
    parçadan alır: "aynı maddenin ikinci fıkrası". Yer listesini, konumu ("(b) bendinden
    sonra") ve eklenen birimi verir."""
    bulunan, dolu = [], bytearray(len(parca))  # dolu: hangi harfler bir yere ait
    m = YENI_BIRIM.search(parca)
    birim = ((m[1] or "") + (m[2] or m[4] or "")).strip() if m else ""

    def isaretle(x):
        dolu[x.start():x.end()] = b"\1" * (x.end() - x.start())

    def bos_mu(x):
        return not any(dolu[x.start():x.end()])

    if m:
        isaretle(m)

    for duzey, kalip in YER.items():
        for x in kalip.finditer(parca):
            if bos_mu(x):
                isaretle(x)
                bulunan.append((x.start(), x.end(), duzey, adlari_ayir(x[1]), x[2]))
    for x in AYNI.finditer(parca):
        if bos_mu(x):
            duzey = {"madde": 0, "fıkra": 1}.get((x[1] or x[2]).lower(), 2)
            bulunan.append((x.start(), x.end(), "ayni", duzey, ""))

    yerler, yer, taze, konum = [], dict(yer), False, ""
    for bas, son, duzey, deger, kelime in sorted(bulunan, key=lambda b: b[:2]):
        if duzey == "ayni":
            if taze and any(d in yer for d in DUZEYLER[deger + 1:]):
                yerler.append(dict(yer))
                taze = False
            yer = {d: v for d, v in yer.items() if DUZEYLER.index(d) <= deger}
            continue
        sira = DUZEYLER.index(duzey)
        ust = {d: v for d, v in yer.items() if DUZEYLER.index(d) < sira}
        if (re.match(r"\s*(?:sonra|önce)\b", parca[son:son + 8])
                and re.search(r"[dt][ea]n$", kelime)):
            konum, yer = parca[bas:son] + " " + parca[son:].split()[0], ust
            continue
        if taze and any(d in yer for d in DUZEYLER[sira:]):
            yerler.append(dict(yer))
        yer, taze = ust | {duzey: deger}, True
    return yerler + [yer], konum, birim


def yer_yaz(yer):
    return " ".join(KISA[d] + ",".join(yer[d]) for d in DUZEYLER if yer.get(d))


BOLUM = re.compile(
    r"\b(?:ek(?:i|li|inde|indeki)?\b|EK|Ek|[Ll]iste\w*|[Bb]ölüm\w*|[Tt]ablo\w*|[Kk]ısm\w*|form\w*"
    r"|satır\w*|sıra(?:sı)?\w*|başlı\w*|[Cc]etvel\w*|dipnot\w*|simge\w*)")


def bolum_adi(parca, tirnak):
    """Madde dışındaki yerleri (ek, liste, tablo, bölüm) düz yazıyla verir."""
    m = re.search(r"\bsayılı\s(?:[^⟦]*\s)?Karar\w*\s+(?=eki\s+\(?\w+\)?\s+sayılı)", parca)
    parca = parca[m.end():] if m else parca
    yazi = re.split(r"\s*(?:yer alan|yer verilen|bulunan|aşağıda|ekteki|yürürlükten|olarak"
                    r"|(?:bu\s+\w+\s+)?E[kK][- ]?\d+\w*[’']?\s?\w*[dt][ea]ki\s+şekilde"
                    r"|değiştiril|eklen|⟦\d+⟧\s*(?:ibare|olarak|şeklinde|SUT))",
                    parca, maxsplit=1)[0]
    m = re.search(r"\b(?:Aynı|aynı)\s+(?:İlke\s+)?\w+\s+(.*)$", yazi, re.S) or re.search(
        r"^.*?(?:Yönetmeli[ğk]|Tebli[ğk]|Kararname|Karar|Kanun|Tarife)\w*\s*"
        rf"{ADEKI}\s*[’'`]?\s*(?:n?[iıuü]n|n?[dt]?[ea])?\s+"
        rf"((?:⟦|ek|E[kK]|\(|(?i:{SIRA})|Liste|liste).*)$", yazi, re.S)
    ad = m[1] if m else re.sub(r"^\s*(?:,|;|ve\s|[a-zçğıöşü]\)\s)+", "", yazi)
    ad = ad.strip(" ,;:.")
    ad = ad[m.end():].strip(" ,;") if (m := KARARLA.search(ad)) else ad
    if GAZETE.search(ad) or not BOLUM.search(ad):
        return ""
    return ac(re.sub(r"\s+", " ", ad), tirnak)[:200]


GENEL = ("tamamı", "tamamı ve ekleri", "ekleri", "adı")
TAMAMI = re.compile(  # "Aynı Yönetmelikte yer alan “X” ibareleri": tek bir yer değil, her yer
    r"(?:[Kk]anun|[Kk]arar|[Kk]ararname|[Yy]önetmelik|[Tt]ebliğ|[Ee]saslar|[Uu]suller"
    r"|[Şş]art\w*)\w*(\s+ve(?:ya)?\s+(?:bu\s+\w+\s+)?ek(?:ler)?in\w*)?(?:\s+ekler\s+hariç)?"
    r"\s+(?:yer\s+alan|geçen|bulunan)\s*;?\s*⟦")


def genel_yer(parca, tirnak):
    """Madde, ek ya da bölüm adı bulunamayan talimatın yeri."""
    if m := re.search(r"\bE[Kk][ -]?(?:\d+|[IVXL]+)\w*(?:[/-][A-Z\d]+)*(?=\W[^⟦]*(?:eklen|ilave"
                      r"|değiştir|kaldır))", parca):
        return m[0]  # "Aynı Tebliğe ekteki Ek-1 eklenmiştir"
    if m := re.search(r"\bTablo\s\d+(?:\s+ve\s+Tablo\s+\d+)?|⟦\d+⟧\s+başlıklı\s+madde", parca):
        return ac(m[0], tirnak)
    if m := re.search(r"\b(ek(?:i|leri))\s+(?:ekte|aşağıda|yürürlükten)", parca):
        return m[1]
    if re.search(r"(?:adında|isminde)\s+(?:yer\s+alan|geçen)", parca):
        return "adı"
    if m := TAMAMI.search(parca):
        return "tamamı ve ekleri" if m[1] else "tamamı"
    return "ekleri" if re.search(r"\bekler(?:i|inde)\s+(?:yer\s+alan|geçen|bulunan)", parca) else ""


def ilk_alt_yer(yazi):
    bulunan = [m for m in (YER[d].search(yazi) for d in ("fikra", "bent", "paragraf", "cumle"))
                if m]
    return min(bulunan, key=lambda m: m.start(), default=None)


def onceki_bolum(bolum, parca):
    """Bölüm yeniden yazılmamışsa öncekini kullanır, yalnız fıkrasını değiştirir:
    "… bölümünün altıncı fıkrası … ve dokuzuncu fıkrası …"."""
    eski, yeni = ilk_alt_yer(bolum), ilk_alt_yer(parca)
    if not eski or not yeni:
        return bolum
    return bolum[:eski.start()].strip() + " " + re.sub(r"\s+", " ", yeni[0])


# ---------- yeni metni işlemlere dağıtma ----------
ETIKET = {
    "madde": re.compile(r"^[“\"]?((?:GEÇİCİ |GECİCİ |GECİÇİ |EK |Geçici |Ek |MÜKERRER |Mükerrer )?"
                        r"(?:MADDE|Madde)\s*\d+(?:/(?:[A-ZÇĞİÖŞÜ]+|[a-zçğıöşü]\b))?"
                        r"|\d+(?:/[A-ZÇĞİÖŞÜ])?(?=\s?[-–]\s)"
                        r"|\d+(?:\.\w{1,2})+(?=\.?\s)|\d+(?=\.\s))", re.M),
    "fikra": re.compile(r"^[“\"]?\((\d+)\)\s", re.M),
    "bent": re.compile(r"^[“\"]?\(?([a-zçğıöşü]{1,3})\)\s", re.M),
    "altbent": re.compile(r"^[“\"]?\(?(\d+)\)\s", re.M),
}


def etiket_adi(yazi, duzey):
    if duzey != "madde":
        return yazi
    onek = ("geçici " if re.match("GE[ÇC]", yazi.upper().replace("i̇", "İ"))
            else "ek " if yazi[:2].upper() == "EK"
            else "mükerrer " if yazi[0] == "M" and yazi[1] in "Üü" else "")
    return onek + re.search(r"\d+\S*", yazi)[0]


ALFABE = "abcçdefgğhıijklmnoöprsştuüvyz"


def sirada_mi(onceki, ad):
    """"c"den sonra "ç", 3'ten sonra 4 gelir; araya giren "a)" iç içe yazılmış bir alt bölümdür."""
    if ad.isdecimal() and onceki.isdecimal():
        return int(ad) == int(onceki) + 1
    if set(onceki + ad) <= set(ALFABE):
        fark = ALFABE.index(ad[0]) - ALFABE.index(onceki[0])
        return len(ad) == len(onceki) and 0 < fark <= 2 or onceki[0] == "z" and ad[0] == "a"
    return True


def birimlere_ayir(metin, duzey, bekleyen=()):
    """Yeni metni başındaki etiketlere göre böler: [("a", "a) ..."), ("b", "b) ...")]"""
    if duzey not in ETIKET or (duzey == "bent" and re.search(r"^[“\"]?\(1\)\s", metin)):
        return []
    baslar, adlar = [], []
    for m in ETIKET[duzey].finditer(metin):
        ad = etiket_adi(m[1], duzey)
        if not adlar or ad not in adlar and (ad in bekleyen or sirada_mi(adlar[-1], ad)):
            baslar.append(m)
            adlar.append(ad)
    sonlar = [m.start() for m in baslar[1:]] + [len(metin)]
    return [(etiket_adi(m[1], duzey), metin[m.start():son].strip())
            for m, son in zip(baslar, sonlar)]


def birim_duzeyi(birim):
    """"aşağıdaki fıkra" → fikra"""
    for kelime, duzey in (("madde", "madde"), ("fıkra", "fikra"),
                          ("alt ben", "altbent"), ("ben", "bent")):
        if kelime in birim.replace("I", "ı").lower():
            return duzey
    return None


def beklenen(islem):
    """İşlemin yeni metninde görünmesi gereken etiketler: [("bent", "a"), ("bent", "c")]
    Cümlelerin etiketi olmaz, onlar (None, "") diye yazılır."""
    if islem["ekleme"]:
        duzey = birim_duzeyi(islem["birim"])
        adlar = re.findall(r"\((\w+)\)", islem["birim"]) or [
            rakam(a) for a in re.findall(SIRA, islem["birim"], re.I)]
        return [(duzey, a) for a in adlar] if duzey else []
    sonuc = []
    for yer in islem["yerler"]:
        duzey = next((d for d in reversed(DUZEYLER) if yer.get(d)), None)
        if duzey:
            sonuc += [(duzey, a) if duzey in ETIKET else (None, "") for a in yer[duzey]]
    return sonuc


def birimleri(metin, bekleyen):
    """Yeni metni en dıştaki etiketlerine göre böler: [("fikra", "3", "(3) ..."), ...]"""
    # Maddenin önünde yalnız başlığı olabilir
    m = re.search(r"\n(?=(?:GEÇİCİ |EK |MÜKERRER )?MADDE\s*\d)", metin)
    baslik = metin[:m.end()] if m and "\n" not in metin[:m.start()] else ""
    for duzey, kalip in ETIKET.items():
        if kalip.match(metin[len(baslik):]):
            parcalar = birimlere_ayir(metin[len(baslik):], duzey, bekleyen)
            if parcalar:
                parcalar[0] = (parcalar[0][0], baslik + parcalar[0][1])
                return [(duzey, ad, yazi) for ad, yazi in parcalar]
    return [(None, "", metin)]


def uygunluk(islem, bekleyen, birim):
    """Bir yeni metin parçasının bir işleme ne kadar uyduğunu puanlar; bulduğunu bekleyenlerden
    düşer. Etiketi tutan 3, etiketi yazılmamış 1, yanlış düzeydeki -3 puan alır."""
    duzey, ad, _ = birim
    ayni = [b for b in bekleyen if b[1] == ad and (b[0] == duzey or ad)]
    if ayni:  # "(9) numaralı bent" ile "9) Profesyonel ..." aynı şeydir
        bekleyen.remove(ayni[0])
        return 3 if duzey else 2
    if duzey is None:
        if bekleyen:
            bekleyen.pop(0)
            return 1
        return -1
    if bekleyen:  # "mevcut on altıncı fıkrası": yeni numarası (17) olabilir
        if bekleyen[0][0] == duzey and re.search(r"mevcut|olarak", islem["parca"]):
            bekleyen.pop(0)
            return 1
        return -3
    return -1


def dagit(islemler, yeniler):
    """Bir cümlede birden çok işlem varsa her birine kendi yeni metnini verir. İşlemler de
    metinler de aynı sıradadır; sırayı bozmadan en yüksek puanlı paylaşımı arar (dinamik
    programlama). Bir işlem bile puan alamazsa emin değildir, None döndürür."""
    adlar = {ad for islem in islemler for _, ad in beklenen(islem)}
    # Tablodan sonra tırnakla başlayan dipnot ayrı bir metindir
    ayri = [y for yeni in yeniler for y in re.split(r"(?<=[|\d])\s*\n(?=“\(?\w+\))", yeni)]
    birimler = [b for yeni in ayri for b in birimleri(yeni, adlar)]
    n = len(birimler)
    if n > 150 or n < len(islemler):
        return None
    tirnak_sonu, sayac = set(), 0  # yeni metin tırnağın bittiği yerde bitmeye daha yatkındır
    for yeni in ayri:
        sayac += len(birimleri(yeni, adlar))
        tirnak_sonu.add(sayac)
    en_iyi = {0: (0, [])}  # kaç parça dağıtıldı: (toplam puan, sınırlar)
    for islem in islemler:
        yeni_iyi, ekleme = {}, islem["ekleme"]
        duzey = birim_duzeyi(islem["birim"]) if ekleme else None
        cogul = re.search(r"l[ae]r", islem["birim"])
        acik_uclu = ekleme and not beklenen(islem)  # "aşağıdaki fıkralar": kaç tane, yazmıyor
        for bas, (puan, sinir) in en_iyi.items():
            bekleyen, toplam, etiketli = beklenen(islem), 0, False
            if not ekleme and not bekleyen:
                bekleyen = [(None, "")]
            for son in range(bas + 1, n + 1):
                birim = birimler[son - 1]
                if acik_uclu:
                    uyan = birim[0] == duzey or (duzey, birim[0]) == ("bent", "altbent")
                    ilk = son == bas + 1
                    toplam += (2 if uyan else 1 if birim[0] is None else -3) if ilk or cogul \
                        else -2
                else:
                    toplam += uygunluk(islem, bekleyen, birim)
                etiketli = etiketli or birim[0] is not None
                # Etiketsiz metinde iki fıkra aynı tırnak içinde olabilir; eksik sayı az önemli
                net = toplam - (2 if etiketli else 0.4) * len(bekleyen) * (not acik_uclu)
                aday = puan + net + 0.5 * (son in tirnak_sonu)
                if net > 0 and (son not in yeni_iyi or aday > yeni_iyi[son][0]):
                    yeni_iyi[son] = (aday, sinir + [son])
        en_iyi = yeni_iyi
    if n not in en_iyi:
        return None
    sinir = [0] + en_iyi[n][1]
    return ["\n".join(yazi for _, _, yazi in birimler[a:b]) for a, b in zip(sinir, sinir[1:])]


# ---------- talimatı işlemlere bölme ----------
BIRIMI = r"(?:maddesi|fıkrası|bendi|cümlesi|paragrafı|maddeleri|fıkraları|bentleri|cümleleri)"
SAYIDAN_ONCE = re.compile(  # "ek madde 1’in ikinci fıkrası" → "ek 1 inci maddesinin ..."
    r"\b([Ee]k|[Gg]eçici)\s+[Mm]adde\s+(\d+)\s?[’']"
    r"(?:in|ın|un|ün|nin|nın|nun|nün|de|da|te|ta|e|a|ye|ya)\b")


def parcalara_bol(cumle):
    """Cümleyi her işlem için bir parçaya böler: fiillerden, ayrıca "... şeklinde, ..."
    ve "aşağıdaki fıkra ile aşağıdaki bent" gibi yerlerden."""
    sonuc, bas = [], 0
    for f in FIIL.finditer(cumle):
        parca, bas = cumle[bas:f.end()], f.end()
        fiil = re.sub(r"\s+", " ", f[1].lower())
        if re.search("teselsül|numaralandır", fiil) or (
                re.search(r"buna\s+göre", parca) and "⟦" not in parca
                and "aşağıda" not in parca):
            sonuc.append((parca, "kaydırma"))
            continue
        if re.search("değiştir", fiil):
            parca = re.sub(r"(⟦\d+⟧\s+(?:olarak|şeklinde))\s*(?:,|;|ve\s|ise\s)?\s+"
                           r"(?!(?:yeniden\s+)?(?:değiştir|düzen))", r"\1¦", parca)
            parca = re.sub(r"(ibare\w*\s+(?:ise\s+)?⟦\d+⟧)\s*(?:,|ve\s)\s*(?=[^⟦¦]*"
                           r"(?:yer\s+alan\s*⟦|⟦\d+⟧\s+ibare|aşağıda))", r"\1¦", parca)
            parca = re.sub(r"(aşağıda\w*\s+şekilde)\s*(?:,|ve\s)\s*(?=[^¦]*(?:⟦|aşağıda))",
                           r"\1¦", parca)
        elif re.search("kaldır|çıkar", fiil):
            parca = re.sub(r"(⟦\d+⟧\s+ibare\w*)\s*(?:,|ve\s|ile\s)\s*(?=[^⟦¦]*"
                           r"(?:madde|fıkra|ben[td]|cümle|bölüm)\w*\s[^⟦¦]*⟦)", r"\1¦", parca)
            # "“X” ibaresi ile üçüncü fıkrası yürürlükten kaldırılmış": ibare ayrı, fıkra ayrı
            parca = re.sub(rf"(⟦\d+⟧\s+ibare\w*)\s*(?:,|ve\s|ile\s)\s*(?=[^⟦¦]*{BIRIMI}\s+"
                           r"(?:yürürlükten|(?:madde\s+)?metin|kaldır|çıkar)[^⟦¦]*$)",
                           r"\1¦", parca)
            # Tersi: "(ç) bendi ile aynı fıkrada yer alan “X” ibaresi yürürlükten kaldırılmış"
            parca = re.sub(rf"({BIRIMI})\s*(?:,|ve\s|ile\s)\s*(?=(?:(?!{BIRIMI}\b)[^⟦¦])*"
                           r"(?:yer\s+alan|geçen|bulunan)\s+⟦\d+⟧\s+ibaresi\s[^⟦¦]*$)",
                           r"\1¦", parca)
        elif re.search("eklen|ilave", fiil):
            parca = re.sub(
                r"(aşağıdaki\s+(?:(?!aşağıdaki|eklen)[^¦]){0,40}?(?:ben[td]\w*|fıkra\w*|madde\w*"
                r"|cümle\w*|ibare\w*))\s*(?:\bile|\bve|,)\s+(?=[^¦]{0,120}(?:aşağıdaki|⟦))",
                r"\1¦", parca)
            parca = re.sub(
                r"(⟦\d+⟧(?:\s+ibaresi)?)\s*(?:,|ile\s|ve\s)\s*(?=[^⟦¦]*(?:aşağıdaki"
                r"|⟦\d+⟧\s+ibare\w*[dt][ea]n\s+(?:sonra|önce)))", r"\1¦", parca)
        sonuc += [(p, fiil) for p in parca.split("¦") if p.strip()]
    return sonuc


def kayit(no, mevzuat, yer, islem, eski="", yeni="", konum="", birim="", notu=""):
    mevzuat = tuple(m.replace(GIZLI, "") for m in mevzuat) if mevzuat else mevzuat
    return {"madde": no, "mevzuat": mevzuat, "yer": yer.replace(GIZLI, ""), "islem": islem,
            "eski": eski.replace(GIZLI, ""), "yeni": yeni,
            "konum": konum.replace(GIZLI, ""), "yeni_birim": birim, "not": notu}


ONUNDE_YER = re.compile(  # tırnaktaki yazı ibare değil, bir bölümün adı: ⟦0⟧ başlıklı bölümünde
    r"[’']?\s*(?:n?[dt][ea]\s+(?:yer|bulunan|aşağıda)|(?:n?[ıi]n\s+)?(?:alt\s+)?"
    r"(?:başlık|kısm|bölüm|[Ll]iste|[Tt]ablo|isimli|adlı)"
    rf"|n?[ıiuü]n\s+\S+\s*{EK}\s+(?:sıra|satır|sütun|madde|bölüm))")
ADI = re.compile(r"(?<!maddenin )(?<!satırın )\b(?:adı|ismi)\s*(?:⟦|aşağıda)")  # mevzuatın adı
IBARE = r"(?:ibar[ec]|kelime|sözcü|ifade|tarih|rakam|satır|SUT)"


def ek_adi(parca, tirnak):
    """"Ek-3’ün 15 inci maddesi" → Ek-3, "“EK-C Hastalıklar Listesi”nin 20 nci maddesi" → EK-C"""
    m = YER["madde"].search(parca) or YENI_BIRIM.search(parca)
    if not m:
        return None
    onu = re.sub(r"⟦(\d+)⟧", lambda x: tirnak[int(x[1])] if re.match("E[Kk]", tirnak[int(x[1])])
                 else x[0], parca[:m.start()])
    m = re.search(r"(?:^|\s|\()(E[Kk][- ]?(?:\d+|[IVXL]+\b|[A-ZÇ]\b)(?:[/-][A-ZÇ0-9]+)*)", onu)
    return m[1] if m else None


KANUN_KARAR = (  # "29/6/2001 tarihli ve 4703 sayılı ... Kanun", "8/2/2016 tarihli ... Kararı"
    rf"(?:(?:{TARIH})\s+[Tt]arih(?:li)?\s+ve\s+)?[\d/]+(?:-\d+)?\s+sayılı\s+"
    r"(?!(?:Kanun|Karar|Kararname|Tebliğ|Yönetmelik)\w*\s+(?:\d|ek|geçici|eki))")
KALDIRMA = (r"(?:[’'”]\s*(?:n?[ıiuü]n)?)?\s+(?:değişiklikleri\s+ile\s+birlikte\s+)?"
            r"(?:yürürlükten\s+)?")


def kalkan_mevzuatlar(cumle, tirnak=()):
    """"... X Yönetmeliği ile ... Y Yönetmeliği yürürlükten kaldırılmıştır" cümlesinde bütünüyle
    kalkan mevzuatlar. Yalnız bir maddesi ya da ibaresi kalkıyorsa boş döner."""
    m = re.search(KALDIRMA + r"kaldırıl(?:mış|ması)", cumle)
    yazi = re.sub(r"^\W*(?:\w\)|\(\w+\))\s*", "", cumle[:m.start()] if m else cumle).strip(" .,;:")
    baslar = [x for kalip in (GAZETE, KARARLA) for x in kalip.finditer(yazi)]
    if not baslar:
        hepsi = list(re.finditer(KANUN_KARAR, yazi))
        baslar = [x for x in hepsi if x.start() < 60][:1] or [
            # "... tespitine ilişkin 2/9/2023 tarihli ve 7551 sayılı Cumhurbaşkanı Kararı"
            x for x in hepsi[-1:] if re.fullmatch(r"(?:\w+\s+){0,5}Karar\w*", yazi[x.end():])]
    baslar.sort(key=lambda x: x.start())
    sonuc = []
    for i, x in enumerate(baslar):
        if i and x.start() < baslar[i - 1].end():
            continue
        son = baslar[i + 1].start() if i + 1 < len(baslar) else len(yazi)
        kanun = x.re not in (GAZETE, KARARLA)
        ad = yazi[x.start() if kanun else x.end():son]
        ad = re.sub(r"\s*[,;]?\s*(?:\b(?:ile|ve))?\s*$", "", ad)
        ad = re.sub(r"[.;]\s*[a-zçğıöşü]\)$", "", ad).strip(" .,;“")
        sade = re.sub(rf"(?<=[ğiıkunram]){ADEKI}(?=\s|$|[’'])", "", re.sub(PARANTEZ, "", ad))
        sade = re.sub(r"\s+ve\s+(?:t[âa]dil|değişiklik|ek)leri$", "", sade.strip())
        sonu = re.search(rf"(?:{MEVZUAT.pattern}|Program|Ana\s?Sözleşme|Tip Statü)\w*[’'”]*$|⟧\w*$",
                         sade)
        parca = re.search(  # "... Yönetmeliğinin 5 inci maddesi", "... Tebliğinin ekleri"
            r"yer alan|\b(?:madde|fıkra|ben[dt]|ibare|bölüm|kısm|paragraf|cümle|satır|sıra"
            r"|cetvel|liste|tablo|ek)(?:si|sı|i|ı|ü|leri|ları)$|\bek(?:i|inde)\b|\bE[Kk][- ]?\d",
            re.sub(r"\b[Ee]ki\s+(?=(?:Karar|Esas|Usul))", "", sade))
        if parca or not sonu and (x.re is not GAZETE or any(
                k.search(sade) for k in YER.values())):
            return []
        kunye = ("", "", "") if kanun else (
            x[1].replace(".", "/"), x[2] if x.re is GAZETE else f"{x[2]} sayılı {x[3]}ı",
            "mükerrer" if x.re is GAZETE and "ükerrer" in x[0] else "")
        if kanun:
            t = re.match(TARIH, ad)
            kunye = (t[0] if t else "", "", "")
        if x.re is KARARLA and re.fullmatch(
                r"(?:söz konusu )?(?:Karara )?(?:ekli |eki )?(?:Usul ve )?(?:Karar|Esas)\w*", ad):
            ad = f"{kunye[0]} tarihli ve {kunye[1]} eki {ad.split()[-1]}"
        sonuc.append(kunye + (tirnagi_at(ac(ad, tirnak)),))
    return sonuc


def islemleri_oku(parcalar, tirnak, yer, ust, yeni_var):
    """Her parçanın yerini ve ne istediğini okur; son yer sonraki cümleye kalır."""
    islemler, bolum, ek, genel = [], "", "", ""
    for parca, fiil in parcalar:
        i = {"parca": parca, "kaydirma": fiil == "kaydırma", "mevzuat_kalkti": [],
             "kaldirma": bool(re.search("kaldır|çıkar|iptal", fiil)),
             "ekleme": bool(re.search("eklen|ilave", fiil))}
        islemler.append(i)
        i["yeni_ister"] = not i["kaydirma"] and not i["kaldirma"] and (
            "aşağıda" in parca or yeni_var and (
                "⟦" not in parca or re.search(r"⟦\d+⟧\s+başlıklı\s+[^⟦]{0,30}eklenmiş", parca)))
        if i["kaydirma"]:
            continue
        if i["kaldirma"]:
            i["mevzuat_kalkti"] = kalkan_mevzuatlar(parca, tirnak)
            if i["mevzuat_kalkti"]:
                continue
        sade = re.sub(r"⟦\d+⟧\s+başlıklı\s+(?=\d|madde)", "", parca)
        i["yerler"], i["konum"], i["birim"] = yerleri_oku(sade, yer)
        yer = i["yerler"][-1]
        maddeli = any(y.get("madde") for y in i["yerler"])
        if ADI.search(parca) and not any(i["yerler"]):
            i["yer"] = ""
        elif maddeli:
            i["yer"] = "; ".join(dict.fromkeys(filter(None, map(yer_yaz, i["yerler"]))))
        else:
            bolum = bolum_adi(parca, tirnak) or onceki_bolum(bolum, parca)
            i["yer"] = (" / ".join(dict.fromkeys(filter(None, (ust, bolum))))
                        or "; ".join(filter(None, map(yer_yaz, i["yerler"])))
                        or genel_yer(parca, tirnak) or genel)
            genel = i["yer"] if i["yer"] in GENEL else ""  # sonraki ibare çiftleri için
        if re.search(r"(Yönetmeli|Tebli|Kanun|Karar|Tüzü)\w*[ıiuü]n\s", parca):
            ek = ""
        if maddeli:
            ek = ek_adi(parca, tirnak) or ek
            m = re.search(r"\s(?:ile|ve)\s+(E[Kk](?:[- ]\w+)?)[’'][iıuü]\s+[^⟦]{0,60}?"
                          r"(?:aşağıda|ekte|yürürlükten)", parca)
            if m:  # "10/A maddesi ve Ek-1’i yürürlükten kaldırılmıştır"
                i["yer"] += "; " + m[1]
        m = re.search(r"(\w+\s+(?:[Kk]ısm|[Bb]ölüm)\w*n\s+başlığı)\s+(?:ile|ve)\s", parca)
        if m and maddeli:
            i["yer"] = f"{m[1]}; {i['yer']}"
        if ek and i["yer"].startswith("m."):
            i["yer"] = ek + " " + i["yer"]
        m = re.search(r"(?:yer alan|bulunan)\s+((?:\(\d+\)\s+numaralı\s+)?(?:tablo|formül|cetvel"
                      r"|çizelge|şekil|dipnot|satır(?:lar)?))\s+aşağıda", parca)
        if m:
            i["yer"] = f"{i['yer']} {m[1]}".strip()
        i["tirnaklar"] = [
            (int(m[1]), parca[m.end():m.end() + 60]) for m in re.finditer(r"⟦(\d+)⟧", parca)
            if not ONUNDE_YER.match(parca[m.end():m.end() + 60])]
    return islemler, yer


def eski_dagit(islemler, yeniler):
    """dagit emin olamazsa: her işlem kendi etiketlerini bütün yeni metinde arar."""
    if len(islemler) == 1:
        return [("\n".join(yeniler), "")]
    if len(yeniler) == len(islemler):
        return [(y, "") for y in yeniler]
    sonuc, alinmis = [], set()
    for islem in islemler:
        if not yeniler:
            sonuc.append(("", ""))
            continue
        bekleyen = beklenen(islem)
        duzey = (birim_duzeyi(islem["birim"]) if islem["ekleme"]
                 else next(iter(bekleyen), (None,))[0])
        adlar = {a for d, a in bekleyen if d == duzey}
        parcalar = [p for y in yeniler for p in birimlere_ayir(y, duzey, adlar)]
        secilen = [(a, m) for a, m in parcalar if (a in adlar if adlar else a not in alinmis)]
        if secilen and len(secilen) >= len(bekleyen):
            alinmis |= {a for a, _ in secilen}
            sonuc.append(("\n".join(m for _, m in secilen), ""))
        else:
            sonuc.append(("\n".join(yeniler),
                          "yeni metin ayrılamadı"))
    return sonuc


def yeni_metinli(no, mevzuat, i, tirnak, metin, notu):
    """Yeni metni "aşağıda" verilen işlem."""
    yer, birim, konum = i["yer"], i["birim"], i["konum"]
    if i["ekleme"]:
        duzey = birim_duzeyi(birim)
        parcalar = birimlere_ayir(metin, duzey) or (
            birimlere_ayir(metin, "altbent") if duzey == "bent" and metin[:1].isdecimal() else [])
        adlar = ",".join(ad for ad, _ in parcalar)
        if duzey == "madde" and not adlar:  # numarası yalnız talimatta: "ek 1 inci madde"
            m = re.search(r"((?:geçici|ek)\s+)(?:madde\s+)?(\d+)", birim, re.I)
            adlar = m[1].lower() + m[2] if m else ""
        if not adlar and re.search(r"[Bb]ölüm|[Kk]ısım", birim):  # yeni bölümün içindeki maddeler
            if re.match(r"\W*(?:\w+\s+)?(?:BÖLÜM|KISIM)\b", metin) and re.search(
                    r"^\W*(?:GEÇİCİ |EK )?MADDE\s*\d", metin, re.M):
                adlar = ",".join(ad for ad, _ in birimlere_ayir(metin, "madde"))
        if adlar and (duzey == "madde" or not duzey):
            ust = yer.split(" m.")[0] if " m." in yer else "" if yer.startswith("m.") else yer
            ust = re.sub(rf"\s*{NO}\s+madde\w*\s+(?:sonra|önce)\s+gelmek\s+üzere$", "", ust)
            yer = f"{ust} m.{adlar}".strip()
        elif adlar:
            birim = KISA[duzey] + adlar
        if i["tirnaklar"] and not konum:
            konum = "“" + tirnak[i["tirnaklar"][-1][0]] + "”" + (
                " sonra" if "sonra" in i["parca"] else "")
        ad = "metin ekleme"
    elif re.search(r"başlığı\s+aşağıda", i["parca"]):
        ad = "başlık değiştirme"
    elif ADI.search(i["parca"]):
        ad = "ad değiştirme"
    else:
        ad = "metin değiştirme"
    return [kayit(no, mevzuat, yer, ad, "", metin, konum, birim, notu)]


EKTE = re.compile(r"\bekte(?:ki)?\b|\bE[Kk][- ]?\d+[’'][dt][ea]\s+(?:yer|göster|belirt|sunul)"
                  r"|\bE[Kk][- ]?\w+(?:\s+ve\s+E[Kk][- ]?\w+)?\s+(?:eklen|ilave)"
                  r"|[’']?\w*[dt]eki\s+şekilde|düzenlendiği\s+şekilde"
                  r"|\b[Ee]kli\s+(?:\(?\w+\)?\s+(?:sayılı\s+)?)?(?:liste|cetvel|tablo)")


def tirnaksiz(no, mevzuat, i, tirnak):
    """Ne tırnaklı ibare ne "aşağıda": "üçüncü fıkrası yürürlükten kaldırılmıştır"."""
    parca, m = i["parca"], None
    if i["ekleme"]:
        m = re.search(r"(?:[Ll]istesine|[Tt]ablosuna|[Cc]etveline)\s+(.{3,300}?)\s+eklenmiş",
                      parca, re.S)
    elif i["kaldirma"]:
        m = re.search(r"yer alan\s*;?\s+(.{3,600}?)\s+yürürlükten\s+kaldırılmış", parca, re.S)
    ad = ("hüküm kaldırma" if i["kaldirma"] else "metin ekleme" if i["ekleme"]
          else "metin değiştirme")
    metin = ac(m[1], tirnak) if m else ""
    return [kayit(no, mevzuat, i["yer"], ad, metin if i["kaldirma"] else "",
                  metin if i["ekleme"] else "", i["konum"], i["birim"],
                  "yeni metin ekte" if not i["kaldirma"] and not metin and (
                      i.get("ekte") or EKTE.search(parca)) else "")]


def tirnakli_kaldirma(no, mevzuat, i, tirnak):
    sonuc = []
    for a, devam in i["tirnaklar"]:
        if re.match(rf"\s*{IBARE}\w*[dt][ea]n\s"  # "X" ifadesinden "Y" ibaresi
                    r"|[’'`]?\s?n?[ea]\s+(?:ilişik|ekli|ek)\b", devam):  # "X Kararı"na ekli
            continue
        m = re.match(r"\s*((?:tanım|standard|satır)\w*)", devam)
        yer = f"{i['yer']} “{tirnak[a]}” {m[1]}".strip() if m else i["yer"]
        sonuc.append(kayit(no, mevzuat, yer, "hüküm kaldırma" if m else "ibare kaldırma",
                           tirnak[a], "", i["konum"], i["birim"]))
    return sonuc


def tirnakli_ekleme(no, mevzuat, i, tirnak):
    """"X" ibaresinden sonra gelmek üzere "Y" ibaresi eklenmiştir"""
    parca, sonuc = i["parca"], []
    yon = re.search(r"(sonra|önce|başına|sonuna)", parca)
    yon = yon[1] if yon else ""
    capa = [a for a, devam in i["tirnaklar"] if re.match(
        r"\s*(?:ibare|kelime|sözcü|ifade|cümle|satır|SUT)[^⟦]*?(?:[dt][ea]n\s+(?:sonra|önce)"
        r"|nin\s+(?:başına|sonuna)|nın\s+(?:başına|sonuna))", devam)]
    if len(capa) == len(i["tirnaklar"]):
        return [kayit(no, mevzuat, i["yer"], "metin ekleme", "", "",
                      f"“{tirnak[capa[-1]]}” {yon or 'sonra'}", i["birim"],
                      "yeni metin ekte" if re.search(r"\b[Ee][Kk]", parca) else "")]
    # "5'inci maddesine 2'nci fıkra olarak “...” eklenmiştir": ibare değil, bütün bir fıkra
    olarak = re.search(r"\b((?:alt\s+)?(?:fıkra|ben[dt]|cümle|paragraf|madde))\s+olarak\W*⟦", parca)
    for a, _ in i["tirnaklar"]:
        if olarak:
            sonuc.append(kayit(no, mevzuat, i["yer"], "metin ekleme", "", tirnak[a], "",
                               olarak[1]))
        elif a not in capa:
            sonuc.append(kayit(no, mevzuat, i["yer"], "ibare ekleme",
                               tirnak[capa[0]] if capa else "", tirnak[a],
                               i["konum"] or yon, i["birim"]))
    return sonuc


def tirnakli_degistirme(no, mevzuat, i, tirnak):
    """"X" ibaresi "Y" şeklinde değiştirilmiştir"""
    parca, sira = i["parca"], [a for a, _ in i["tirnaklar"]]
    devam = dict(i["tirnaklar"])
    if re.search(r"\bekteki\s+şekilde|\bE[Kk]\S*\s?[dt]?\w*[dt][ea]ki\s+şekilde", parca):
        yerler = [i["yer"] if tirnak[a] in i["yer"] else f"{i['yer']} “{tirnak[a]}”".strip()
                  for a in sira]  # tırnaktaki yazı, değişen ekin adı
        return [kayit(no, mevzuat, yer, "metin değiştirme", notu="yeni metin ekte")
                for yer in dict.fromkeys(yerler)]
    if ADI.search(parca):
        return [kayit(no, mevzuat, i["yer"], "ad değiştirme", "", tirnak[sira[-1]],
                      i["konum"], i["birim"])]
    if re.search(r"başlığı\s*⟦", parca):
        return [kayit(no, mevzuat, i["yer"], "başlık değiştirme", "", tirnak[sira[-1]],
                      i["konum"], i["birim"])]
    if "ırasıyla" in parca and len(sira) % 2 == 0:  # "A" ve "B" ibareleri sırasıyla "C" ve "D"
        ciftler = list(zip(sira[:len(sira) // 2], sira[len(sira) // 2:]))
    else:
        ciftler = [(a, sira[-1]) for a in sira[:-1]
                   if re.match(r"(?:\s|,|ve|ile|⟦\d+⟧)*(?:olarak\s+(?:yer\s+alan|geçen|belirtilen)"
                               rf"\s+)?{IBARE}", devam[a])]
    return [kayit(no, mevzuat, i["yer"],
                  "metin değiştirme" if a is None else "ibare değiştirme",
                  "" if a is None else tirnak[a], tirnak[b], i["konum"], i["birim"])
            for a, b in ciftler or [(None, sira[-1])]]


# "Ekli (1) sayılı listede yer alan kadrolar iptal edilerek 2 sayılı ... Kararnamesinin eki ..."
KADRO = re.compile(r"^(?:\(\d+\)\s*)?[Ee]kli\s[^.⟦]{0,160}?\b(?:iptal|ihdas)\s+edilerek,?\s+")


def maddeyi_coz(no, icerik, taranmis, mevzuat):
    """Bir maddedeki bütün değişiklikleri çıkarır; son geçen mevzuatı da döndürür,
    çünkü sonraki maddeler ona "Aynı Yönetmeliğin" der."""
    blok, yer, ust, sonuc = bloklar(icerik, taranmis), {}, "", []
    for sira, (tur, yazi) in enumerate(blok):
        if tur != "talimat" or re.search(r"\.{3}/\.{3}/", yazi):  # boş bırakılmış örnek talimat
            continue
        cumle, tirnak = tirnak_sakla(yazi)
        cumle = re.sub(r"\bl/(?=[A-Z]\s+madde)", "1/", cumle)  # "l/A maddesi": 1 yerine l yazılmış
        cumle = re.sub(r"\b([Ee]k|[Gg]eçici)\s+[Mm]adde\s+(\d+)(?=\s+(?:yürürlükten|aşağıda))",
                       r"\1 \2 nci maddesi", cumle)  # "Geçici Madde 2 yürürlükten kaldırılmıştır"
        cumle = ADDAKI_MADDE.sub(
            lambda m: re.sub(rf"(?<=\d)(?=\s*(?:{EK}))|(?<=\b[MFB])(?=adde|ıkra|en[dt])", GIZLI,
                             m[0]), DAYANAK.sub("", cumle))
        cumle, ekli_kadro = KADRO.subn("", SAYIDAN_ONCE.sub(r"\1 \2 inci maddesinin", cumle))
        if " | " in cumle and not any(f[2] for f in FIIL.finditer(cumle)):
            continue  # tablo satırı: "3911.90.19 | ... esterifiye edilmiş ..."
        parcalar = parcalara_bol(cumle)
        bulunan = mevzuat_bul(cumle, tirnak)
        # "(5) 4/12/2004 tarihli ve 5271 sayılı Ceza Muhakemesi Kanununun;" başlık satırıdır
        if bulunan and (parcalar or mevzuat is None or GAZETE.search(cumle)
                        or re.search(r"\w[;:]\s*$", cumle)):
            mevzuat = bulunan
        if not parcalar:  # "... listesinde aşağıdaki düzenlemeler yapılmıştır"
            yer = yerleri_oku(cumle, {})[0][-1] or yer
            ust = bolum_adi(cumle, tirnak) or ust
            if re.search(r"ekli\s+(?:cetvel|liste)\w*\s+yer\s+alan\s+[^.]{0,60}yapılmıştır", cumle):
                sonuc.append(kayit(no, mevzuat, ust or yer_yaz(yer), "metin değiştirme",
                                   notu="yeni metin ekte"))
            if (re.search(r"aşağıdaki\s+değişiklik(?:ler)?\s+yapılmıştır[.:]?$", cumle)
                    and blok[sira + 1:sira + 2] and blok[sira + 1][0] == "yeni"):
                sonuc.append(kayit(no, mevzuat, ust or yer_yaz(yer), "metin değiştirme",
                                   "", blok[sira + 1][1].strip(AC + KAPA + "*‘’ ")))
            continue
        yeniler = []
        for t, y in blok[sira + 1:]:
            if t != "yeni":
                break
            yeniler.append(y.strip(AC + KAPA + "*‘’ "))
        islemler, yer = islemleri_oku(parcalar, tirnak, yer, ust, bool(yeniler))
        isteyen = [i for i in islemler if i["yeni_ister"]]
        dagitim = dagit(isteyen, yeniler) if len(isteyen) > 1 and yeniler else None
        metinler = iter([(m, "") for m in dagitim] if dagitim
                        else eski_dagit(isteyen, yeniler))
        for i in islemler:
            if i["kaydirma"]:
                if sonuc:
                    sonuc[-1]["not"] = (sonuc[-1]["not"] + "; sonraki numaralar kaydı").strip("; ")
            elif i["mevzuat_kalkti"]:
                for mevzuat in i["mevzuat_kalkti"]:
                    sonuc.append(kayit(no, mevzuat, "", "mevzuatı kaldırma"))
            elif i["yeni_ister"]:
                sonuc += yeni_metinli(no, mevzuat, i, tirnak, *next(metinler))
            elif not i["tirnaklar"]:
                i["ekte"] = bool(ekli_kadro)
                sonuc += tirnaksiz(no, mevzuat, i, tirnak)
            elif i["kaldirma"]:
                sonuc += tirnakli_kaldirma(no, mevzuat, i, tirnak)
            elif i["ekleme"]:
                sonuc += tirnakli_ekleme(no, mevzuat, i, tirnak)
            else:
                sonuc += tirnakli_degistirme(no, mevzuat, i, tirnak)
    return sonuc, mevzuat


def kaldirilanlar(paragraf):
    """Yeni mevzuatın sonundaki "... Yönetmeliği yürürlükten kaldırılmıştır" maddeleri."""
    sonuc, no, liste = [], 0, False
    for p in paragraf:
        m = MADDE.match(p)
        no = madde_no(m[1]) if m else no
        if liste and re.match(r"\w{1,3}\)\s", p):  # "Aşağıdaki yönetmelikler ...: a) ... b) ..."
            sonuc += [kayit(no, k, "", "mevzuatı kaldırma") for k in kalkan_mevzuatlar(p)]
            continue
        liste = bool(re.search(r"şağıda[^.;]{0,90}yürürlükten\s+kaldırılmıştır\s*[:.;]?$", p))
        for cumle in re.split(r"(?<=[a-zçğıöşü])\.\s", m[2] if m else p):
            if not re.search(r"yürürlükten\s+kaldırılmış(tır)?\.?$", cumle):
                continue
            kalkan = kalkan_mevzuatlar(re.sub(r"^\(\d+\)\s*", "", cumle))
            sonuc += [kayit(no, k, "", "mevzuatı kaldırma") for k in kalkan]
    return sonuc


# Maddesi olmayan kararlar: "... yürürlükten kaldırılmasına karar verilmiştir"
KARAR_FIILI = re.compile(r"(değiştiril|düzenlen|eklen|ilave\s+edil|düzeltil|kaldırıl|çıkart?ıl)"
                         r"(me|ma)s[iı]n[ea]\b(?!\s+(?:ilişkin|dair|yönelik|ait|karşı|bağlı|göre))")
BASKA_KARAR = re.compile(  # mevzuatı değil; kadro, sınır, yer ya da okul adını değiştiren kararlar
    r"kamulaştır|kadro|sınır|akülte|üksekokul|nstitü|emsilcili|tescil|irtifak|turizm merkez"
    r"|başkonsolos|büyükelçi|öşk|iller[ie]|taşınmaz")


def karar_cumleleri(paragraf):
    """Maddelere bölünmemiş kararı ve düzeltme ilanını, içindeki işlemleri okunur hâle getirip
    tek madde (0) olarak verir: "kaldırılmasına" → "kaldırılmıştır"."""
    yazi = "\n".join(paragraf)
    if re.match(r"\W*DÜZELTME", yazi):
        ilan = [p for p in paragraf if FIIL.search(p)][:1]
        return [] if re.search("Mahkemesinin|Bankasının", " ".join(ilan)[:200]) else [(0, ilan)]
    son = re.search(r"karar\s+(?:verilmiş|vermiş)|kararlaştırılmış", yazi)
    if not son:
        return []
    govde = re.sub(r"^.*?(?:Karar\s+Sayısı\s*:?\s*[\d/-]+|KARARI?)\s", "", yazi[:son.start()],
                   count=1, flags=re.S)
    sonuc = []
    for parca in re.split(r"\s(?=(?:\d{1,2}|[a-zçğıöşü])\s?[-)]\s?[A-ZÇĞİÖŞÜ\d])", " " + govde):
        parca = re.sub(r"^\s*(?:\d{1,2}|[a-zçğıöşü])?\s?[-)]?\s*", "", parca, count=1)
        cumle = tirnak_sakla(parca)[0]
        if not KARAR_FIILI.search(cumle) or BASKA_KARAR.search(cumle):
            continue
        parca = KARAR_FIILI.sub(
            lambda m: m[1] + ("miştir" if m[2] == "me" else "mıştır"), parca)
        # Önünde başka bir iş varsa ("... yürürlüğe konulması ile 3272 sayılı Kararın ...") onu at
        parca = re.sub(r"^.*?(?:konulması|tespit\s+edilmesi|belirlenmesi)(?:na)?\s*(?:ile|ve|,)\s+",
                       "", parca, flags=re.S)
        if SAYILI.match(parca) and (kalkan_mevzuatlar(tirnak_sakla(parca)[0])
                                    or "⟦" in cumle and re.search(IBARE, cumle)):
            sonuc.append((0, [parca]))
    return sonuc


def tam_adlari_yaz(kayitlar):
    """"633 sayılı Kanunun" → belgede daha önce geçen tam adı."""
    adlar = {}
    for k in kayitlar:
        m = re.search(r"(\d+)\s+sayılı\s+(.+)$", k["mevzuat"][3], re.S) if k["mevzuat"] else None
        if not m:
            continue
        if not re.match(r"(Kanun|Kararname|Cumhurbaşkanlığı Kararname)\w*$", m[2]):
            adlar.setdefault(m[1], k["mevzuat"])
        elif m[1] in adlar:
            k["mevzuat"] = adlar[m[1]]


def degisiklikler(metin, taranmis=False):
    """Bir belgedeki bütün değişiklikleri kayıt kayıt verir. "karar", belgede birden çok
    karar varsa kaçıncı kararda olduğudur."""
    sonuc = []
    for sira, paragraf in enumerate(kararlara_bol(paragraflar(metin, taranmis)), 1):
        for k in karari_coz(paragraf, taranmis) if paragraf else []:
            sonuc.append({"karar": sira} | k)
    return sonuc


def kisaltmalar(paragraf):
    """"... Piyasası İşletim Usul ve Esasları (PUE)" diye tanımlanan mevzuat, maddelerde yalnız
    "PUE'nin" diye geçiyor. Kısaltmaların karşılığını verir: {"PUE": "... Usul ve Esasları"}"""
    adlar, bas = {}, " ".join(paragraf[:14])
    for m in re.finditer(r"\(([A-ZÇĞİÖŞÜ]{2,6})\)", bas):
        ad = []
        for kelime in reversed(bas[:m.start()][-300:].split()):  # küçük harfli kelimeye kadar
            if not (kelime[0].isupper() or kelime[0] == "(" or kelime in ("ve", "ile", "için")):
                break
            ad.insert(0, kelime)
        if ad and re.match(r"(?:Esas|Yönetmeli|Tebli|Usul)", ad[-1]):
            adlar.setdefault(m[1], eksiz(" ".join(ad).removeprefix("ve ")))
    return adlar


def karari_coz(paragraf, taranmis):
    """Tek bir kararın (yönetmeliğin, kanunun ...) değişikliklerini verir."""
    ilk = next((i for i, p in enumerate(paragraf) if MADDE.match(p)), len(paragraf))
    if any(re.match(r"ÖRNEK\s+\d", p) for p in paragraf[:ilk]):  # yazım kılavuzundaki örnekler
        return []
    if yeni_mevzuat_mi(paragraf):
        sonuc, icerikler = kaldirilanlar(paragraf), icindeki_degisiklikler(paragraf)
    else:
        sonuc, icerikler = [], maddeler(paragraf) or karar_cumleleri(paragraf)
    mevzuat, adlar = None, kisaltmalar(paragraf)
    for no, icerik in icerikler:
        m = re.match(r"([A-ZÇĞİÖŞÜ]{2,6})\b[’']?(?:n[ıiuü]n)?\s", icerik[0]) if icerik else None
        if m and m[1] in adlar:
            mevzuat = ("", "", "", adlar[m[1]])
            icerik = ["Aynı Esasların " + icerik[0][m.end():]] + icerik[1:]
        yeni, mevzuat = maddeyi_coz(no, icerik, taranmis, mevzuat)
        sonuc += yeni
        if no == 0 and re.match(r"\W*DÜZELTME", paragraf[0]):
            for k in yeni:  # yeni bir değişiklik değil, basım hatasının düzeltilmesi
                k["not"] = (k["not"] + "; düzeltme ilanı").strip("; ")
    tekler = {}  # aynı kaldırma iki yoldan bulunabilir
    for k in sonuc:
        anahtar = (k["madde"], k["mevzuat"]) if k["islem"] == "mevzuatı kaldırma" else id(k)
        tekler.setdefault(anahtar, k)
    sonuc = list(tekler.values())
    tam_adlari_yaz(sonuc)
    baslik = basliktan_bul(paragraf)
    # Ne mevzuatı ne yeri belli: anlaşma ve sözleşmelerdeki "... değiştirilir" gibi cümleler
    sonuc = [k for k in sonuc if k["mevzuat"] or baslik or k["yer"]]
    for k in sonuc:
        notlar = [k["not"]] if k["not"] else []
        k["mevzuat"] = k["mevzuat"] or baslik or ("", "", "", "")
        k["mevzuat"] = k["mevzuat"][:3] + (eksiz(k["mevzuat"][3]),)
        if not k["mevzuat"][3]:
            notlar.append("mevzuat bulunamadı")
        if not k["yer"] and not k["konum"] and k["islem"] not in (
                "ad değiştirme", "mevzuatı kaldırma"):
            notlar.append("yer bulunamadı")
        if not k["yeni"] and "kaldırma" not in k["islem"] and "ekte" not in k["not"]:
            notlar.append("yeni metin bulunamadı")
        k["not"] = "; ".join(notlar)
    return sonuc

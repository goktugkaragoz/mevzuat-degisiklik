# Ortak: mevzuat adlarını tanır, aynı mevzuatın farklı yazılmış adlarını tek kayıtta toplar
import csv
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import cache

from rapidfuzz import fuzz

from ortak import proje

# Gazete'de 2005'ten beri çıkan belgelerin listesi; 3.2'de hazırlanır
fihrist_yolu = proje / "veri" / "fihrist.csv"
SAYILI_TURLER = ("Kanun", "Kanun Hükmünde Kararname", "Cumhurbaşkanlığı Kararnamesi")
AYNI_AD = 82      # iki ad en az bu kadar (100 üzerinden) benziyorsa aynı mevzuattır
ADI_DEGISMIS = 70  # o günün belgeleri içinde açık ara en benzeri buysa adı sonradan değişmiştir
FARK = 8          # "açık ara": ikinci en benzerden en az bu kadar yüksek
# İki adı ayırt etmeye yaramayan kelimelerin ilk beş harfi
ONEMSIZ = {"hakkı", "ilişk", "dair", "tebli", "yönet", "uygul", "üniver", "ünive", "sayıl",
           "usul", "esasl"}
DEGISTIREN = re.compile("değişiklik yapıl|yürürlükten kald")


def kucuk(yazi):
    return " ".join(yazi.replace("İ", "i").replace("I", "ı").lower().split())


def mevzuat_turu(ad):
    """Adın son kelimelerinden: Kanun, Kararname, Yönetmelik, Tebliğ, Karar, Diğer."""
    k = kucuk(ad)
    son = [(k.rfind(kok), tur) for kok, tur in (
        ("cumhurbaşkanlığı kararname", "Cumhurbaşkanlığı Kararnamesi"),
        ("kanun hükmünde", "Kanun Hükmünde Kararname"),
        ("yönetmeli", "Yönetmelik"), ("tebliğ", "Tebliğ"), ("yönerge", "Diğer"),
        ("tarife", "Diğer"), ("esaslar", "Diğer"), ("statü", "Diğer"), ("genel şart", "Diğer"))
        if kok in k]
    if son:
        return max(son)[1]
    if re.search(r"kanunu?\b", k) and not re.search(r"karar", k):
        return "Kanun"
    return "Karar" if "karar" in k else "Diğer"


@cache
def ad_ozeti(ad):
    """Karşılaştırmada kullanılacak parçalar: kelimeler, kelime kökleri, sayılar, öğretim düzeyi"""
    k = kucuk(ad).replace("â", "a").replace("î", "i").replace("û", "u")
    # "05.04.2017 tarihli ve 675/2 sayılı ..." ile "5/4/2017 tarihli ve ..." aynıdır
    k = re.sub(r"\b\d{1,2}[/.]\d{1,2}[/.]\d{4} tarih(?:li)?(?: ve)?", " ", k)
    k = re.sub(r"(?<=\d)[-/](?=\d)", "/", k)
    kelimeler = [s for s in re.findall(r"\d+(?:/\d+)*|[a-zçğıöşü]+", k)
                 if len(s) > 2 or s[0].isdigit()]
    kokler = {s[:5] for s in kelimeler if not s[0].isdigit()}
    sayilar = {s for s in kelimeler if s[0].isdigit()}
    # "lisans" ile "lisansüstü" birbirine benzer ama ayrı yönetmeliklerdir
    duzey = (bool(re.search(r"lisans\s?üstü|yüksek lisans|doktora", k)),
             bool(re.search(r"ön\s?lisans|(?<!yüksek )lisans(?!\s?üstü)", k)))
    return " ".join(kelimeler), re.sub(r"[^a-zçğıöşü0-9]", "", k), kokler, sayilar, duzey


def benzerlik(ad, baslik):
    """İki ad aynı mevzuatın mı? 0-100; ayırt edici bir kelimesi ya da sayısı farklıysa 0."""
    kelime1, harf1, kok1, sayi1, duzey1 = ad_ozeti(ad)
    kelime2, harf2, kok2, sayi2, duzey2 = ad_ozeti(baslik)
    if any(duzey1) and any(duzey2) and duzey1 != duzey2:
        return 0
    if sayi1 - sayi2 and sayi2 - sayi1:
        return 0
    puan = max(fuzz.token_sort_ratio(kelime1, kelime2), fuzz.ratio(harf1, harf2))
    if kok1 - kok2 - ONEMSIZ and kok2 - kok1 - ONEMSIZ and puan < 96:
        return 0  # iki adda da öbüründe olmayan bir kelime var
    return puan


def gun_coz(tarih):
    """"5/4/2017" ya da "05.04.2017" → date(2017, 4, 5); anlaşılmıyorsa None"""
    m = re.search(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})", tarih)
    try:
        return date(int(m[3]), int(m[2]), int(m[1])) if m else None
    except ValueError:
        return None


class Fihrist:
    """Mevzuatın Gazete'de ilk yayımlandığı belgeyi bulur."""

    def __init__(self):
        self.gunler, self.numaralar, self.bulunan = defaultdict(list), {}, {}
        with fihrist_yolu.open(encoding="utf-8-sig", newline="") as f:
            for satir in csv.DictReader(f, delimiter=";"):
                self.gunler[satir["tarih"]].append((satir["dosya"], satir["baslik"]))
                if satir["no"]:
                    self.numaralar.setdefault((satir["tur"], satir["no"]), satir["dosya"])

    def gunun_belgeleri(self, gun, ad):
        """O gün çıkan belgeler; başkasını değiştirenler ancak adı öyleyse sayılır."""
        degistiren = bool(DEGISTIREN.search(kucuk(ad)))
        return [(d, b) for d, b in self.gunler.get(str(gun), [])
                if bool(DEGISTIREN.search(kucuk(b))) == degistiren]

    def belge(self, ad, tarih):
        """Mevzuatın kendi belgesi: "20170330-4.htm"; bulunamazsa None"""
        if (ad, tarih) not in self.bulunan:
            self.bulunan[ad, tarih] = self.ara(ad, tarih)
        return self.bulunan[ad, tarih]

    def ara(self, ad, tarih):
        if m := re.search(r"\b((?:19|20)\d{2}/\d{1,6}) sayılı", ad):  # "2016/9538 sayılı Karar"
            if ("Karar", m[1]) in self.numaralar:
                return self.numaralar["Karar", m[1]]
        gun = gun_coz(tarih)
        if not gun:
            return None
        belgeler = self.gunun_belgeleri(gun, ad)
        puanlar = sorted(((benzerlik(ad, b), d) for d, b in belgeler), reverse=True)
        if puanlar and puanlar[0][0] >= AYNI_AD:
            return puanlar[0][1]
        # Karar tarihi yazılmış olabilir: sonraki iki ayda adı neredeyse aynı olan belge
        yakin = max(((benzerlik(ad, b), d) for n in range(-3, 61)
                     for d, b in self.gunun_belgeleri(gun + timedelta(n), ad)
                     if abs(len(ad) - len(b)) <= 40), default=(0, None))
        if yakin[0] >= 93:
            return yakin[1]
        # Adı sonradan değişmiş: "Ayvansaray Üniversitesi ..." bugün "Topkapı Üniversitesi ..."
        kelimeler, _, _, sayilar, duzey = ad_ozeti(ad)
        puanlar = sorted(((fuzz.token_sort_ratio(kelimeler, ad_ozeti(b)[0]), d)
                          for d, b in belgeler
                          if ad_ozeti(b)[4] == duzey and not ad_ozeti(b)[3] ^ sayilar),
                         reverse=True) + [(0, None)]
        if puanlar[0][0] >= ADI_DEGISMIS and puanlar[0][0] - puanlar[1][0] >= FARK:
            return puanlar[0][1]
        return None


class Mevzuatlar:
    """Farklı yazılmış adları tek mevzuatta toplar ("İş Kanunu" = "4857 sayılı İş Kanunu")."""

    def __init__(self):
        self.liste, self.kimlikler, self.sayilar = [], {}, defaultdict(list)
        self.fihrist = Fihrist()

    def bul(self, ad, tarih, sayi, mukerrer):
        """Mevzuatın listedeki sırası; listede yoksa eklenir. Adı yoksa -1."""
        if not ad:
            return -1
        tur, belge = mevzuat_turu(ad), None
        no = re.search(r"\b(\d{1,4}) sayılı", ad)
        if tur == "Diğer" and re.match(r"\d{1,4} sayılı Kanun(a|un|da|dan)?\b", ad):
            tur, ad = "Kanun", f"{no[1]} sayılı Kanun"  # "657 sayılı Kanuna" da o kanundur
        yeri = (tarih, sayi, mukerrer)
        if tur in SAYILI_TURLER and no:
            kimlik, belge = (tur, no[1]), self.fihrist.numaralar.get((tur, no[1]))
        elif belge := self.fihrist.belge(ad, tarih):
            kimlik = ("belge", belge)
        elif tarih and sayi:  # belgesi elimizde yok: aynı gazetede adı benzeyen var mı?
            puan, sira = max(((benzerlik(ad, self.liste[s]["ad"]), s)
                              for s in self.sayilar[yeri]), default=(0, None))
            if puan >= AYNI_AD:
                self.say(sira, ad)
                return sira
            kimlik = (*yeri, kucuk(ad))
        else:
            kimlik = (tur, tarih, kucuk(ad))
        if kimlik not in self.kimlikler:
            self.kimlikler[kimlik] = len(self.liste)
            if tarih and sayi:
                self.sayilar[yeri].append(len(self.liste))
            self.liste.append({"ad": ad, "adlar": Counter(), "tur": tur, "tarih": tarih,
                               "sayi": sayi, "mukerrer": mukerrer, "belge": belge})
        self.say(self.kimlikler[kimlik], ad)
        return self.kimlikler[kimlik]

    def say(self, sira, ad):
        self.liste[sira]["adlar"][ad] += 1

    def yaz(self):
        """Panelin listesi: [ad, tür, tarih, sayı, mükerrer, kanun numarası]"""
        satirlar = []
        for m in self.liste:
            ad = max(m["adlar"], key=lambda a: (
                not a.endswith(" sayılı Kanun"), m["adlar"][a], -len(a)))
            # "22/5/2003 tarihli ve 4857 sayılı İş Kanunu" -> ad "İş Kanunu", no "4857"
            tam = re.match(r"(?:([\d/]+) tarihli ve )?(\d{1,4}) sayılı (.+)", ad)
            no = ""
            if tam and m["tur"] in SAYILI_TURLER:
                no, ad = tam[2], tam[3]
            satirlar.append([ad, m["tur"], m["tarih"], m["sayi"], m["mukerrer"], no])
        return satirlar

# 1.4: Bir ayın bütün sayılarını ekleri ve resimleriyle indirir, fihristle karşılaştırır
import re
from calendar import monthrange

from bs4 import BeautifulSoup

from belge_indir import belgeleri_indir
from belge_listele import belgeleri_bul
from gun_indir import sayfa_indir
from ortak import indir, klasor, proje, satir_yap, site, sutunlar, tablo, tablo_oku, tablo_yaz

# Hangi ay indirilecek
yil, ay = 2020, 1

rapor_sutunlari = ["gazete", "sayi_no", "sayfadaki", "fihristteki", "indirilen", "ek", "resim",
                   "fihristte_olup_inmeyen", "fihristte_olmayan", "hatali"]


def fihrist_oku(sayi):
    """Fihristteki belgelerin adlarını ve gazetenin sayı numarasını verir."""
    adres = f"https://www.resmigazete.gov.tr/fihrist?tarih={sayi[:4]}-{sayi[4:6]}-{sayi[6:8]}"
    if "M" in sayi:
        adres += "&mukerrer=" + sayi.split("M")[1]
    dosya = klasor(sayi) / f"fihrist-{sayi}.htm"
    if indir(adres, dosya) not in ("yeni", "hazir"):
        return None, ""
    agac = BeautifulSoup(dosya.read_bytes(), "html.parser")
    # İlan sayfalarının adları da benzer; yalnızca mevzuat klasöründekiler sayılır
    kalip = re.compile(re.escape(site(sayi)) + rf"({sayi}-\d+\.(?:htm|pdf))")
    baglantilar = [kalip.fullmatch(a["href"]) for a in agac.find_all("a", href=True)]
    belgeler = {b.group(1) for b in baglantilar if b}
    numara = re.search(r"Tarihli ve (\d+) Sayılı", " ".join(agac.get_text(" ").split()))
    return belgeler, numara.group(1) if numara else ""


def ekleri_bul(sayi, dosya):
    """HTML belgenin içindeki ek dosyaları ve resimleri bulur."""
    metin = (klasor(sayi) / dosya).read_bytes().decode("windows-1254", "replace")
    agac = BeautifulSoup(metin, "html.parser")
    ana = dosya.removesuffix(".htm")
    ekler = {}
    for parca in agac.find_all(["a", "img"]):
        ad = (parca.get("href") or parca.get("src") or "").removeprefix(site(sayi))
        # Ek: 20200102-3-1.pdf, resim: 20200117-14_dosyalar/image002.jpg
        if ad.startswith((ana + "-", ana + "_")):
            ekler[ad] = "ek" if parca.name == "a" else "resim"
    return ekler


def sayi_isle(sayi, satirlar):
    """Tek bir sayının belgelerini ve eklerini indirir, günlük özeti verir."""
    belgeler = belgeleri_bul(sayi)
    sonuc = belgeleri_indir(sayi, belgeler, satirlar)
    inen = {dosya for dosya, durum in sonuc.items() if durum in ("yeni", "hazir")}
    hatali = sorted(set(sonuc) - inen)

    sayac = {"ek": 0, "resim": 0}
    for dosya in sorted(inen):
        if not dosya.endswith(".htm"):
            continue
        for ad, cesit in ekleri_bul(sayi, dosya).items():
            if indir(site(sayi) + ad, klasor(sayi) / ad) in ("yeni", "hazir"):
                satirlar[ad] = satir_yap(sayi, ad, belgeler[dosya], cesit, dosya)
                sayac[cesit] += 1
            else:
                hatali.append(ad)

    fihrist, numara = fihrist_oku(sayi)
    if fihrist is None:
        hatali.append("fihrist")
        fihrist = set()
    return {
        "gazete": sayi,
        "sayi_no": numara,
        "sayfadaki": len(belgeler),
        "fihristteki": len(fihrist),
        "indirilen": len(inen),
        "ek": sayac["ek"],
        "resim": sayac["resim"],
        "fihristte_olup_inmeyen": " ".join(sorted(fihrist - inen)),
        "fihristte_olmayan": " ".join(sorted(inen - fihrist)),
        "hatali": " ".join(hatali),
    }


satirlar = tablo_oku()
gunluk = []
for gun in range(1, monthrange(yil, ay)[1] + 1):
    tarih = f"{yil}{ay:02d}{gun:02d}"
    sayi, mukerrer = tarih, 0
    # Önce günün asıl sayısı, sonra varsa mükerrerleri (M1, M2, ...)
    while (durum := sayfa_indir(sayi)) in ("yeni", "hazir"):
        ozet = sayi_isle(sayi, satirlar)
        gunluk.append(ozet)
        tablo_yaz(tablo, sutunlar, satirlar.values())
        if ozet["sayfadaki"] == ozet["fihristteki"] == 0 and not ozet["hatali"]:
            print(f"{sayi:10} | yayım yok")
        else:
            print(f"{sayi:10} | sayı {ozet['sayi_no']} | fihristte {ozet['fihristteki']:3}"
                  f" | indi {ozet['indirilen']:3} | ek {ozet['ek']:2} | resim {ozet['resim']:2}"
                  f" | hatalı: {ozet['hatali'] or 'yok'}", flush=True)
        mukerrer += 1
        sayi = f"{tarih}M{mukerrer}"
    if durum == "hata" or mukerrer == 0:
        print(f"{sayi:10} | SAYFA AÇILMADI")
        gunluk.append(dict.fromkeys(rapor_sutunlari, "") | {"gazete": sayi, "hatali": "sayfa"})

# Günlük özet GitHub'a gidecek sonuc klasörüne yazılır
rapor = proje / "sonuc" / f"indirme_{yil}-{ay:02d}.csv"
rapor.parent.mkdir(exist_ok=True)
tablo_yaz(rapor, rapor_sutunlari, gunluk)

okunan = [g for g in gunluk if g["hatali"] != "sayfa"]
cikan = [g for g in okunan if g["sayfadaki"] or g["fihristteki"] or g["hatali"]]
numaralar = sorted({int(g["sayi_no"]) for g in cikan if g["sayi_no"]})
fihrist = sum(g["fihristteki"] for g in okunan)
eksik = sum(len(g["fihristte_olup_inmeyen"].split()) for g in okunan)
aylik = [s for s in satirlar.values() if s["tarih"].startswith(f"{yil}-{ay:02d}")]
belge = [s for s in aylik if s["cesit"] == "belge"]
html = sum(s["format"] == "HTML" for s in belge)

print()
print("Çıkan sayı        :", len(cikan), f"({sum('M' in g['gazete'] for g in cikan)} mükerrer)")
print("Yayım olmayan gün :", len(okunan) - len(cikan))
if numaralar:
    tam = numaralar[-1] - numaralar[0] + 1 == len(numaralar)
    print("Sayı numaraları   :", numaralar[0], "-", numaralar[-1],
          "(kesintisiz)" if tam else "(EKSİK VAR)")
print("Belge             :", len(belge), f"({html} HTML, {len(belge) - html} PDF)")
print("Ek / resim        :", sum(g["ek"] for g in okunan), "/", sum(g["resim"] for g in okunan))
print("Toplam boyut      :", f"{sum(int(s['boyut']) for s in aylik) / 1_000_000:.0f} MB")
print("Hatalı            :", sum(len(g["hatali"].split()) for g in gunluk))
print("Fihristte olmayan :", sum(len(g["fihristte_olmayan"].split()) for g in okunan))
if fihrist:
    print(f"Kapsama oranı     : {fihrist - eksik}/{fihrist} (%{100 * (fihrist - eksik) / fihrist:.1f})")

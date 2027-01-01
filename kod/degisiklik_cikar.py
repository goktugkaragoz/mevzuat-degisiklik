# 3.1: Bir ayın metinlerindeki mevzuat değişikliklerini bulur, her birini tabloya yazar
import sys
from collections import Counter

from degisiklik import degisiklikler
from ortak import proje, tablo_oku, tablo_yaz

metinler = proje / "veri" / "metin"
ayrintilar = proje / "veri" / "degisiklik"  # eski ve yeni metinler uzun, depoya girmez
# Bu türler mevzuatı değiştirmez, ama içlerinde "... değiştirilir" gibi cümleler geçer
ATLANAN = ("ANDLAŞMA", "MAHKEMESİ", "YARGITAY")
ISLEMLER = ["metin değiştirme", "metin ekleme", "hüküm kaldırma", "ibare değiştirme",
            "ibare ekleme", "ibare kaldırma", "başlık değiştirme", "ad değiştirme",
            "mevzuatı kaldırma"]
# "karar": bir PDF'te art arda birden çok karar varsa kaçıncısı olduğu
sutunlar = ["dosya", "karar", "madde", "mevzuat", "mevzuat_tarihi", "mevzuat_sayisi", "mukerrer",
            "yer", "islem", "eski", "yeni", "konum", "yeni_birim", "not"]
ozet_sutunlari = ["dosya", "tur", "format", "madde", "kayit", *ISLEMLER, "notlu"]


def okunmus_aylar():
    """Metni hazır olan aylar: ["2020-01", "2020-02", ...]"""
    return sorted(f"{k.parent.name}-{k.name}" for k in metinler.glob("[0-9]*/[0-9]*"))


def satir_yap(dosya, kayit):
    """Değişiklik kaydını tablonun satırına çevirir."""
    tarih, sayi, mukerrer, ad = kayit["mevzuat"]
    return {s: kayit[s] for s in sutunlar if s in kayit} | {
        "dosya": dosya, "mevzuat": ad, "mevzuat_tarihi": tarih, "mevzuat_sayisi": sayi,
        "mukerrer": mukerrer}


def belge_oku(belge):
    """Belgedeki değişiklikleri ve belgenin özet satırını verir."""
    dosya = belge["dosya"]
    yol = metinler / dosya[:4] / dosya[4:6] / f"{dosya}.txt"
    kayitlar = degisiklikler(yol.read_text(encoding="utf-8"), belge["format"] == "PDF")
    satirlar = [satir_yap(dosya, k) for k in kayitlar]
    sayac = Counter(s["islem"] for s in satirlar)
    ozet = {"dosya": dosya, "tur": belge["tur"], "format": belge["format"],
            "madde": len({(s["karar"], s["madde"]) for s in satirlar}), "kayit": len(satirlar),
            **{i: sayac[i] for i in ISLEMLER}, "notlu": sum(bool(s["not"]) for s in satirlar)}
    return satirlar, ozet


def ayi_oku(ay, belgeler):
    """Ayın bütün belgelerini okur, iki tabloyu yazar ve ekrana özet basar."""
    satirlar, ozetler = [], []
    for belge in belgeler:
        yeni, ozet = belge_oku(belge)
        satirlar += yeni
        ozetler += [ozet] if yeni else []
    tablo_yaz(ayrintilar / f"{ay}.csv", sutunlar, satirlar)
    tablo_yaz(proje / "sonuc" / f"degisiklik_{ay}.csv", ozet_sutunlari, ozetler)
    print(f"{ay}: {len(belgeler)} belgeden {len(ozetler)} tanesinde değişiklik var, "
          f"{sum(o['madde'] for o in ozetler)} madde, {len(satirlar)} değişiklik, "
          f"{sum(o['notlu'] for o in ozetler)} tanesi notlu")
    return Counter(s["islem"] for s in satirlar)


if __name__ == "__main__":
    # "degisiklik_cikar.py" metni hazır bütün ayları, "degisiklik_cikar.py 2020-01" o ayı okur
    ayrintilar.mkdir(parents=True, exist_ok=True)
    belgeler, toplam = list(tablo_oku().values()), Counter()
    for ay in sys.argv[1:] or okunmus_aylar():
        toplam += ayi_oku(ay, [b for b in belgeler if b["tarih"].startswith(ay)
                               and b["cesit"] == "belge"
                               and not any(a in b["tur"] for a in ATLANAN)
                               and (metinler / ay[:4] / ay[5:] / f"{b['dosya']}.txt").exists()])
    print()
    for islem, adet in toplam.most_common():
        print(f"{islem}: {adet}")
    print("Ayrıntılı tablolar:", ayrintilar)

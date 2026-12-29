# 1.1: Resmî Gazete'nin tek bir sayısının içindekiler sayfasını indirir
from ortak import indir, klasor, site


def sayfa_indir(sayi):
    return indir(site(sayi) + f"{sayi}.htm", klasor(sayi) / f"{sayi}.htm")


if __name__ == "__main__":
    # Hangi gün indirilecek (yıl, ay, gün)
    sayi = "20200102"
    durum = sayfa_indir(sayi)
    dosya = klasor(sayi) / f"{sayi}.htm"
    print("Adres:", site(sayi) + dosya.name)
    print("Durum:", durum)
    if dosya.exists():
        print("Boyut:", dosya.stat().st_size, "bayt")
        print("Dosya:", dosya)

# 1.3: Listelenen belgeleri indirir ve her birini belgeler.csv'ye kaydeder
from belge_listele import belgeleri_bul, yazdir
from ortak import indir, klasor, satir_yap, site, sutunlar, tablo, tablo_oku, tablo_yaz


def belgeleri_indir(sayi, belgeler, satirlar):
    """Belgeleri indirir, inenleri satirlar'a ekler; her belgenin sonucunu verir."""
    sonuc = {}
    for dosya, bilgi in belgeler.items():
        sonuc[dosya] = indir(site(sayi) + dosya, klasor(sayi) / dosya)
        if sonuc[dosya] in ("yeni", "hazir"):
            satirlar[dosya] = satir_yap(sayi, dosya, bilgi)
    return sonuc


if __name__ == "__main__":
    sayi = "20200102"
    belgeler = belgeleri_bul(sayi)
    yazdir(belgeler)

    satirlar = tablo_oku()
    sonuc = belgeleri_indir(sayi, belgeler, satirlar)
    tablo_yaz(tablo, sutunlar, satirlar.values())

    durumlar = list(sonuc.values())
    hatali = [dosya for dosya, durum in sonuc.items() if durum in ("yok", "hata")]
    tamam = len(sonuc) - len(hatali)
    print()
    print("Yeni indirilen:", durumlar.count("yeni"))
    print("Zaten vardı   :", durumlar.count("hazir"))
    print("Hatalı        :", len(hatali), *hatali)
    print(f"Başarı oranı  : {tamam}/{len(sonuc)} (%{100 * tamam / len(sonuc):.1f})")
    print("Tablo         :", tablo)

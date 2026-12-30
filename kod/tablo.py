# 2.3: Sayfadaki çizgili tabloları bulur, hücrelerine ayırır
import cv2
import numpy as np
from PIL import Image

# Ölçüler 300 dpi'daki piksel sayısıdır (118 piksel = 1 cm)
EN_KISA_CIZGI = 60  # harflerin düz kenarları bundan kısadır
EN_KISA_SILIK = 100  # kısa tutulursa alt alta gelen 1 rakamları çizgi sanılıyor
EN_KISA_NOKTALI = 300
EN_KALIN_CIZGI = 9  # bundan kalın şerit çizgi değil yazıdır
EN_KUCUK_HUCRE = 10
EN_UZUN_KOPUK = 151  # çizginin silikleşen parçası en çok bu kadar olur
PAY = 5  # hücre çizgiye kadar kesilir; yoksa virgülün kuyruğu gidiyor


def yan(uzunluk):
    return np.ones((1, uzunluk), np.uint8)


def dik(uzunluk):
    return np.ones((uzunluk, 1), np.uint8)


def ince_yatay(resim, esik, en_kisa):
    """Noktalı, silik ya da pürüzlü yatay çizgileri işaretler."""
    # Küçük boşlukları kapat; kesintisiz kalan uzun şerit çizgi adayıdır
    dolu = cv2.morphologyEx(cv2.dilate((resim < esik).astype(np.uint8), dik(3)),
                            cv2.MORPH_CLOSE, yan(5))
    aday = cv2.morphologyEx(dolu, cv2.MORPH_OPEN, yan(en_kisa))
    aday &= 1 - cv2.morphologyEx(aday, cv2.MORPH_OPEN, dik(EN_KALIN_CIZGI))
    # Sık dizilmiş harfler de aday olur; ama çizginin altı da üstü de boştur
    siyah = (resim < esik).astype(np.float32)
    bos = np.pad(cv2.blur(siyah, (35, 5)), ((8, 8), (0, 0))) < 0.1
    bos, cizgi = bos[:-16] & bos[16:], np.zeros_like(aday)
    for (x1, y1, x2, y2), alan, yeri in bolgeler(aday):
        ustu, alti = siyah[max(0, y1 - 6):y1, x1:x2], siyah[y2:y2 + 6, x1:x2]
        duz = (x2 - x1 >= EN_KISA_NOKTALI and y2 - y1 <= 12
               and all(not y.size or y.mean() < 0.1 for y in (ustu, alti)))
        # Eğik çizgide kutunun kenarı çizgiden uzaktır; her noktanın çevresine bak
        kutu = np.s_[y1:y2, x1:x2]
        if duz or np.count_nonzero(bos[kutu] & yeri[kutu]) > alan / 2:
            cizgi[kutu] |= yeri[kutu]
    return cizgi


def ince_cizgiler(resim, esik, en_kisa):
    return ince_yatay(resim, esik, en_kisa) | ince_yatay(resim.T.copy(), esik, en_kisa).T


def cizgiler(resim):
    """Uzun yatay ve dikey çizgileri işaretler."""
    siyah = (resim < 150).astype(np.uint8)
    # Tarama hafif eğikse çizgi kopuk görünür: önce bir piksel kalınlaştır
    yatay = cv2.morphologyEx(cv2.dilate(siyah, dik(3)), cv2.MORPH_OPEN, yan(EN_KISA_CIZGI))
    dikey = cv2.morphologyEx(cv2.dilate(siyah, yan(3)), cv2.MORPH_OPEN, dik(EN_KISA_CIZGI))
    return yatay | dikey | ince_cizgiler(resim, 150, EN_KISA_NOKTALI)


def bolgeler(isaret):
    """İşaretli yerlerden birbirine değenleri tek kutu yapar: (kutu, dolu alan)."""
    _, numara, bilgi, _ = cv2.connectedComponentsWithStats(isaret, connectivity=4)
    for no, (x, y, en, boy, alan) in enumerate(bilgi.tolist()):
        if no:  # 0 numara, işaretsiz kalan her yerdir
            yield (x, y, x + en, y + boy), alan, numara == no


def satirlara_ayir(hucreler):
    """Üst kenarı aynı hizada olan hücreleri soldan sağa bir satıra koyar."""
    satirlar = []
    for hucre in sorted(hucreler, key=lambda h: h[1]):
        # Tarama hafif eğik olabilir; üst kenarlar yarım satıra kadar kayabilir
        if satirlar and hucre[1] - satirlar[-1][0][1] < min(20, (hucre[3] - hucre[1]) / 2):
            satirlar[-1].append(hucre)
        else:
            satirlar.append([hucre])
    return [sorted(satir) for satir in satirlar]


def uzat(cizgi):
    """Köşeye varmadan kopan çizgileri, karşısında başka çizgi varsa ona bağlar."""
    yatay = cv2.morphologyEx(cizgi, cv2.MORPH_OPEN, yan(EN_KISA_CIZGI))
    dikey = cv2.morphologyEx(cizgi, cv2.MORPH_OPEN, dik(EN_KISA_CIZGI))
    return (cv2.morphologyEx(cizgi, cv2.MORPH_CLOSE, yan(31)) & cv2.dilate(yatay, yan(61))
            | cv2.morphologyEx(cizgi, cv2.MORPH_CLOSE, dik(19)) & cv2.dilate(dikey, dik(37)))


def kopru_yatay(resim, cizgi):
    """Çizginin ortasında kalan silik parçayı bulur: iki yanı çizgi, arası benek benek."""
    uzun = cv2.dilate(cv2.morphologyEx(cizgi, cv2.MORPH_OPEN, yan(EN_KISA_CIZGI)), dik(3))
    ara = cv2.morphologyEx(uzun, cv2.MORPH_CLOSE, yan(EN_UZUN_KOPUK))
    ara &= 1 - cv2.dilate(cizgi, dik(EN_KALIN_CIZGI))  # çizginin zaten olduğu yere dokunma
    siyah, kopru = (resim < 235).astype(np.uint8), np.zeros_like(cizgi)
    for (x1, y1, x2, y2), _, yeri in bolgeler(ara):
        serit = siyah[max(0, y1 - 1):y2 + 1, x1:x2]
        ustu, alti = siyah[max(0, y1 - 9):max(0, y1 - 3), x1:x2], siyah[y2 + 3:y2 + 9, x1:x2]
        # Arada iz olmalı, altı üstü boş olmalı; yoksa orası yazı ya da gerçek boşluktur
        if (x2 - x1 > 20 and y2 - y1 <= EN_KALIN_CIZGI and serit.any(axis=0).mean() > 0.3
                and all(not y.size or y.mean() < 0.05 for y in (ustu, alti))):
            kopru[y1:y2, x1:x2] |= yeri[y1:y2, x1:x2]
    return kopru


def hucreleri_bul(cizgi):
    """Çizgilerin çevrelediği boş kutuları verir."""
    boy, en = cizgi.shape
    hucreler = []
    bosluk = 1 - cv2.dilate(cizgi, np.ones((9, 9), np.uint8))
    for (x1, y1, x2, y2), alan, _ in bolgeler(bosluk):
        kucuk = min(x2 - x1, y2 - y1)
        # Tablo eğikse kenarıyla kutusu arasında ince bir şerit kalır, o hücre değildir
        serit = kucuk < 40 and (x1 == 0 or y1 == 0 or x2 == en or y2 == boy)
        if kucuk >= EN_KUCUK_HUCRE and not serit and alan >= 0.5 * (x2 - x1) * (y2 - y1):
            hucreler.append((x1, y1, x2, y2))
    return hucreler


def siyah_zemini_cevir(resim):
    """Siyah zemine beyaz yazılmış başlığı, beyaz zemine siyah yazı yapar."""
    siyah = (resim < 150).astype(np.uint8)
    dolu = cv2.morphologyEx(siyah, cv2.MORPH_OPEN, np.ones((20, 20), np.uint8))
    dolu = cv2.morphologyEx(dolu, cv2.MORPH_CLOSE, np.ones((61, 61), np.uint8))
    for (x1, y1, x2, y2), alan, yeri in bolgeler(dolu):
        if x2 - x1 < 100 or alan < 0.85 * (x2 - x1) * (y2 - y1):
            continue  # tarama gölgesi, mühür ya da harita
        cevre = cv2.convexHull(cv2.findNonZero(yeri.astype(np.uint8)))
        yeri = cv2.fillConvexPoly(np.zeros_like(dolu), cevre, 1) > 0
        # Zemini kapkara ve içinde beyaz yazı var; Cumhurbaşkanlığı forsu gridir
        if np.median(resim[yeri]) < 60 and np.mean(resim[yeri] >= 150) > 0.02:
            resim[yeri] = 255 - resim[yeri]
            cv2.polylines(resim, [cevre], True, 0, 1)  # kenarı çizgi olarak kalsın
            # Alttaki sütun çizgilerini, yazıya değmiyorsa başlığın içine uzat
            for x in np.flatnonzero((resim[y2 + 8:y2 + 38, x1:x2] < 150).all(axis=0)) + x1:
                if np.mean(resim[y1 + 8:y2 - 8, max(0, x - 4):x + 5] < 150) < 0.03:
                    resim[y1:y2, x] = 0


def tablolari_bul(sayfa):
    """Tabloları [(kutu, satırlar)] diye, sayfayı da tablo çizgileri silinmiş verir."""
    resim = np.array(sayfa)
    siyah_zemini_cevir(resim)
    cizgi = cizgiler(resim)
    tablolar = []
    for (x1, y1, x2, y2), _, yeri in bolgeler(cv2.dilate(cizgi, np.ones((9, 9), np.uint8))):
        tablo = cizgi[y1:y2, x1:x2] * yeri[y1:y2, x1:x2]
        if len(hucreleri_bul(tablo)) < 2:
            continue
        # Tablo olduğu belli; içinde silik çizgileri de ara (zemini griyse arama)
        kesit = resim[y1:y2, x1:x2]
        gri_zemin = np.mean((kesit >= 150) & (kesit < 200)) > 0.03
        tablo |= ince_cizgiler(kesit, 150 if gri_zemin else 200, EN_KISA_SILIK)
        tablo |= kopru_yatay(kesit, tablo) | kopru_yatay(kesit.T.copy(), tablo.T.copy()).T
        tablo |= uzat(tablo)
        hucreler = [(x1 + a - PAY, y1 + b - PAY, x1 + c + PAY, y1 + d + PAY)
                    for a, b, c, d in hucreleri_bul(tablo)]
        if len(hucreler) < 2:
            continue
        sol, sag = min(h[0] for h in hucreler), max(h[2] for h in hucreler)
        # Bir sütunun çizgisi eksikse tablo yarım bulunur; düz yazı gibi okunsun
        if max(sol - x1, x2 - sag) <= EN_KISA_CIZGI:
            tablolar.append(((x1, y1, x2, y2), satirlara_ayir(hucreler)))
            resim[y1:y2, x1:x2][cv2.dilate(tablo, np.ones((3, 3), np.uint8)) > 0] = 255
    return sorted(tablolar, key=lambda t: t[0][1]), Image.fromarray(resim)

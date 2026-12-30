# 2.3: Rastgele tablolar seçer; hücreleri gözle kontrol etmek için bir sayfa hazırlar
import base64
import csv
import html
import io
import random

from PIL import ImageDraw

import ocr
from ortak import klasor, proje
from tablo import tablolari_bul

yil, ay = 2020, 1
SINAV = 2      # her yeni ölçümde artır, başka sayfalar seçilsin
SAYFA = 6      # her biri başka belgeden
EN_AZ = 20     # daha küçük tablolar (imza çizelgesi gibi) seçilmez
ZOR = 0.20     # pdf_oku.py'deki ile aynı: harita, formül, yabancı dil
gelistirme = proje / "sonuc" / "ocr_gelistirme_sayfalari.csv"
kontrol = proje / "veri" / "kontrol"

SAYFA_BASI = """<!doctype html><html lang=tr><meta charset=utf-8><title>Tablo sayımı</title>
<style>
body{font:16px sans-serif;margin:0 24px 80px;background:#fff;color:#111}
#ust{position:sticky;top:0;background:#fff;padding:12px 0;border-bottom:2px solid #111}
button{font:inherit;padding:6px 14px;margin-left:16px}
.satir{display:flex;flex-wrap:wrap;gap:8px;padding:8px 0;border-bottom:1px solid #ddd}
.hucre{border:1px solid #bbb;padding:4px;max-width:700px}
.hucre img{display:block;zoom:.6;max-width:1150px}
.yazi{padding:4px;min-width:40px;min-height:20px;background:#eef;cursor:text}
.yanlis{border:2px solid #c00}.yanlis .yazi{background:#fdd}
.genel{max-width:900px;border:1px solid #bbb}
</style>
<div id=ust><b>Üstte tarama, altta bizim okuma.</b> Okuma yanlışsa üstüne tıkla, doğrusunu yaz.
<br><span id=sayac></span><button id=indir>Bitti, sonucu indir</button></div>
"""
SAYFA_SONU = """<script>
const ad = "%s", yazilar = [...document.querySelectorAll(".yazi")];
const duz = m => m.replace(/\\s+/g, " ").trim();
const eski = JSON.parse(localStorage.getItem(ad) || "{}");
function say() {
  const degisen = {};
  yazilar.forEach((y, i) => {
    const yanlis = duz(y.textContent) !== y.dataset.okunan;
    y.parentNode.classList.toggle("yanlis", yanlis);
    if (yanlis) degisen[i] = y.textContent;
  });
  localStorage.setItem(ad, JSON.stringify(degisen));
  sayac.textContent = `${yazilar.length} hücre, ${Object.keys(degisen).length} yanlış`;
}
yazilar.forEach((y, i) => {
  if (i in eski) y.textContent = eski[i];
  y.oninput = say;
  y.onkeydown = o => { if (o.key === "Enter") { o.preventDefault(); y.blur(); } };
});
indir.onclick = () => {
  const alan = m => '"' + m.replace(/"/g, '""') + '"';
  const satirlar = yazilar.map(y => [y.dataset.dosya, y.dataset.sayfa, y.dataset.hucre,
    y.dataset.supheli, y.dataset.okunan, duz(y.textContent)].map(alan).join(";"));
  const baslik = "\\ufeffdosya;sayfa;hucre;supheli;okunan;dogru";
  const metin = [baslik, ...satirlar].join("\\r\\n");
  const bag = document.createElement("a");
  bag.href = URL.createObjectURL(new Blob([metin], {type: "text/csv"}));
  bag.download = ad;
  bag.click();
};
say();
</script></html>"""


def resim_kodu(resim, bicim="PNG"):
    """Resmi sayfanın içine gömmek için yazıya çevirir."""
    bellek = io.BytesIO()
    resim.save(bellek, bicim)
    return f"data:image/{bicim.lower()};base64,{base64.b64encode(bellek.getvalue()).decode()}"


def tabloyu_oku(tesseract, resim, belge):
    """Hücreleri okur: [[(kutu, yazı, şüpheli mi, boş mu)]]; sayfa zorsa boş liste."""
    parcalar = ocr.sayfa_oku(tesseract, resim)
    kelimeler, _ = ocr.birlestir(parcalar, belge)
    supheli = [s for parca in kelimeler for _, _, s in parca]
    if sum(supheli) > ZOR * len(supheli):
        return []
    okunan, ust, satirlar = iter(kelimeler), 0, []
    tablolar, temiz = tablolari_bul(resim)
    for (_, y1, _, _), tablo in tablolar:
        if y1 > ust:  # tablonun üstündeki yazı da bir parçadır, onu atla
            next(okunan)
        ust = max(ust, y1)
        for satir in tablo:
            satirlar.append([])
            for kutu in satir:
                parca = next(okunan)
                satirlar[-1].append((kutu, " ".join(k for _, k, _ in parca),
                                     any(s for *_, s in parca),
                                     not parca and ocr.bos_mu(temiz.crop(kutu))))
    return satirlar


def sayfa_yaz(dosya, no, resim, satirlar):
    """Bir tablo sayfasının kontrol görüntüsü: (html, hücre sayısı)."""
    genel = resim.convert("RGB")
    cizim, parcalar, sira = ImageDraw.Draw(genel), [], 0
    for satir in satirlar:
        parcalar.append("<div class=satir>")
        for kutu, yazi, supheli, bos in satir:
            cizim.rectangle(kutu, outline=(220, 0, 0), width=3)
            if bos:
                continue
            sira += 1
            parcalar.append(
                f"<div class=hucre><img src='{resim_kodu(resim.crop(kutu))}'>"
                f"<div class=yazi contenteditable spellcheck=false data-dosya='{dosya}' "
                f"data-sayfa={no} data-hucre={sira} "
                f"data-supheli={'evet' if supheli else 'hayır'} "
                f"data-okunan=\"{html.escape(yazi)}\">{html.escape(yazi)}</div></div>")
        parcalar.append("</div>")
    genel.thumbnail((1400, 1400))
    return (f"<h2>{dosya}, sayfa {no}</h2><p>Kırmızı kutular bulduğumuz hücreler. "
            f"Kutusuz kalan hücre var mı?</p>"
            f"<img class=genel src='{resim_kodu(genel, 'JPEG')}'>"
            + "".join(parcalar), sira)


def adaylar(dosya):
    """Belgenin metninde en az EN_AZ hücreli tablo olan sayfaları."""
    metinler = proje / "veri" / "metin" / f"{yil}" / f"{ay:02d}"
    sayfalar = (metinler / f"{dosya}.txt").read_text("utf-8").split("[sayfa ")[1:]
    return [no for no, sayfa in enumerate(sayfalar, 1)
            if sum(s.count(" | ") + 1 for s in sayfa.split("\n") if " | " in s) >= EN_AZ]


if __name__ == "__main__":
    with gelistirme.open(encoding="utf-8-sig", newline="") as f:
        gorulen = {(s["dosya"], int(s["sayfa"])) for s in csv.DictReader(f, delimiter=";")}
    with (proje / "sonuc" / f"pdf_okuma_{yil}-{ay:02d}.csv").open(
            encoding="utf-8-sig", newline="") as f:
        belgeler = sorted(s["dosya"] for s in csv.DictReader(f, delimiter=";")
                          if int(s["tablo"]) and s["tur"] != "MİLLETLERARASI ANDLAŞMALAR")
    rastgele = random.Random(2019 + SINAV)  # aynı sayı, her çalıştırmada aynı sayfalar
    rastgele.shuffle(belgeler)

    tesseract, veri_seti = ocr.tesseract_ac(), ocr.veri_seti_oku(yil, ay)
    bolumler, toplam = [], 0
    for dosya in belgeler:
        sayfalar = [no for no in adaylar(dosya) if (dosya, no) not in gorulen]
        if not sayfalar:
            continue
        no = rastgele.choice(sayfalar)
        resim = ocr.sayfa_resmi(klasor(dosya) / dosya, no)
        satirlar = tabloyu_oku(tesseract, resim, veri_seti.get(dosya))
        if not satirlar:
            print(f"{dosya} s.{no}: zor sayfa, atlandı")
            continue
        bolum, hucre = sayfa_yaz(dosya, no, resim, satirlar)
        bolumler.append(bolum)
        toplam += hucre
        print(f"{dosya} s.{no}: {hucre} dolu hücre")
        if len(bolumler) == SAYFA:
            break

    kontrol.mkdir(parents=True, exist_ok=True)
    sonu = SAYFA_SONU % f"tablo_olcum{SINAV}_{yil}-{ay:02d}.csv"
    (kontrol / "tablo.html").write_text(SAYFA_BASI + "".join(bolumler) + sonu, "utf-8")
    print(f"\n{len(bolumler)} sayfa, {toplam} hücre")
    print("Kontrol sayfası:", kontrol / "tablo.html")

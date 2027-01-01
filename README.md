# Mevzuat Değişikliklerinin Dava Dosyalarına Etkisi

Resmî Gazete'de yayımlanan mevzuat değişikliklerini bulan, türüne göre
sınıflandıran ve ilgili dava dosyalarıyla eşleştiren bitirme projesi.

Atatürk Üniversitesi, Bilgisayar Mühendisliği

## Durum
Geliştirme aşamasında.

- Ocak 2020 – Kasım 2026 Resmî Gazeteleri (83 ay) indirildi ve metne çevrildi.
- Kurallarla 61.089 mevzuat değişikliği çıkarıldı.
- Madde ve başlık değişikliklerinin %72'sinde maddenin önceki hâli bulundu.
- Sırada: değişiklik türlerinin etiketlenmesi ve sınıflandırma modelinin eğitimi.

## Kullanılan veri seti
PDF belgelerin metni, OCR sonuçlarının karşılaştırılması ve maddelerin önceki
hâllerinin bulunması için Morfagen'in
[Resmî Gazete 2005–2026](https://huggingface.co/datasets/morfagen/ResmiGazete_Jsonl)
veri seti kullanılmaktadır. Lisansı
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.tr): kaynak
gösterilerek, yalnızca ticari olmayan amaçla kullanılabilir. Veri seti bu depoda
yer almaz, kod çalışırken indirilir.

Paneldeki yazı tipleri: Figtree ve Source Serif 4 (SIL Open Font License 1.1).

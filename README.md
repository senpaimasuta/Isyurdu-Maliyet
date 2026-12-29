# İşyurdu Maliyet

Ceza infaz kurumu işyurdu atölyelerinin aylık maliyetini hesaplayan Windows programı. Sürüm 2.6.

- Atölye ve ürün çizelgesi: malzeme, ücret, SGK ve diğer giderler, birim maliyet, KDV'siz satış, kâr ya da zarar
- Atölye giderlerini ürünlere dağıtma ve sıfırlama
- Maliyet pusulası çıktısı (Ek-37 ve Ek-38)
- Excel (.xlsx, .xls) ve LibreOffice (.ods) pusulalarından veri alma; her atölyeyi ayrı Excel'e dökme ve geri alma
- UYAP'tan inen tek ürünlük maliyet pusulalarını atölyeye ürün olarak ekleme
- Ürünleri seçip topluca silme ya da yazdırma, personel listesinden imza seçme
- UYAP depo listesini alma, kullanılanı otomatik düşme, kalanı yeni aya devretme, atölye atölye malzeme dökümü
- Amortisman takibi: demirbaşların aylık ve yıllık payı, atölyelere verilen ve kalan
- Gönderim takibi: istihkak, gömlek ve maket listeleri ile faturaları tek listede, yer ve ürün araması, ürün listesi
- Yeni ay açma, ay silme, yedek alma ve yedekten dönme

## Kullanım

1. `Isyurdu-Maliyet-Kurulum.exe` dosyasını indirin.
2. Çift tıklayıp kurun; masaüstüne kısayol eklenir. Program imzalı olmadığı için Windows uyarı gösterebilir.
3. Yeni sürüm çıkınca program içindeki Güncelle düğmesine basın.

Kayıtlar yalnız sizin bilgisayarınızda, programın yanındaki `Veri` klasöründe durur. Bu depoda hiçbir kayıt yoktur.

## Koddan çalıştırma

Python 3.12, `openpyxl` ve `xlrd` gerekir.

```
python baslat.py
python -B test_maliyet.py
```

Testlerden biri Node.js de ister. Testler uydurma veri kullanır.

# İşyurdu Maliyet

Ceza infaz kurumu işyurdu atölyelerinin aylık maliyetini hesaplayan Windows programı. Sürüm 1.7.

- Atölye ve ürün çizelgesi: malzeme, ücret, SGK ve diğer giderler, birim maliyet, KDV'siz satış, kâr ya da zarar
- Atölye giderlerini ürünlere dağıtma ve sıfırlama
- Maliyet pusulası çıktısı (Ek-37 ve Ek-38)
- Excel (.xlsx) ve LibreOffice (.ods) pusulalarından veri alma; her atölyeyi ayrı Excel'e dökme ve geri alma
- Yeni ay açma, ay silme, yedek alma ve yedekten dönme

## Kullanım

1. `Isyurdu-Maliyet.exe` dosyasını indirin ve kendi klasörüne koyun.
2. Çift tıklayıp açın. Program imzalı olmadığı için Windows uyarı gösterebilir.

Kayıtlar yalnız sizin bilgisayarınızda, programın yanındaki `Veri` klasöründe durur. Bu depoda hiçbir kayıt yoktur.

## Koddan çalıştırma

Python 3.12 ve `openpyxl` gerekir.

```
python baslat.py
python -B test_maliyet.py
```

Testlerden biri Node.js de ister. Testler uydurma veri kullanır.

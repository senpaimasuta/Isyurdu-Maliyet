"""Yeni sürüm denetimi ve güncelleme.

Program GitHub'daki surum.json dosyasını okur; hiçbir kayıt gönderilmez. Kullanıcı "Güncelle"ye basmadan bir şey inmez.
İnen exe doğrulanır ve --guncelle ile açılır: eski program kapanınca kendini onun yerine koyar ve programı başlatır.
"""
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

# Güncelleme notları: en yeni sürüm en üstte. İlk kayıt programın sürümüdür ve güncelleme penceresinde de görünür (en çok 10 satır, 200 harf).
NOTLAR = [
    {"surum": "2.6", "tarih": "29.12.2026", "notlar": [
        "Gönderim takibine Ürün listesi eklendi. Kayıt eklerken ürünler buradan seçilir; listeye ürün ekleyip çıkarabilirsiniz.",
        "Bir kayda birden çok ürün yazılır: “Ürün satırı ekle” ile pantolon, gömlek ve maketi aynı kayda ekleyin.",
        "Pantolon ve gocukta erkek ile bayan adedi ayrı yazılır; listelerde ve toplamlarda tek ürün olarak görünür.",
        "Ürünler ile faturası tek kayıttır; birlikte düzenlenir, birlikte silinir.",
        "Liste dosyası yeniden yüklenirken programda elle eklediğiniz kayıtlar isterseniz durur."]},
    {"surum": "2.5", "tarih": "29.12.2026", "notlar": [
        "Gönderim takibi sadeleşti: tek liste. Giden ürünler ile faturası aynı satırda; yer ya da ürün yazarak arayın. Faturanın tarihine basıp gününü yazabilirsiniz.",
        "Her sayfada sol üstte Geri düğmesi var; bir önceki sayfaya, kaldığınız yere döner.",
        "Amortisman takibine atölye ekleme geldi. Yıllar, süresi en son bitecek demirbaşın son yılına kadar görünür; demirbaşın adına basınca bütün yılları açılır.",
        "Demirbaşlardan kalan tutar eklendi. Kalan artıysa yeşil, eksiyse kırmızı yazar.",
        "Amortismanda Yazdır, aylık ve yıllık çizelgeyi birlikte basar."]},
    {"surum": "2.4", "tarih": "29.12.2026", "notlar": [
        "Amortisman takibi eklendi: demirbaşların aylık payı hesaplanır, atölyelere verilen tutar yazılır, kalanı ay ay görünür. Ayın pusulalarında yazan amortisman tek düğmeyle alınır.",
        "Gönderim takibi eklendi: istihkak, gömlek ve maket listeleri tek sayfada. Yerlere, ürünlere ve aylara göre adetler, faturalar, üretim ve istihkak gönderilmeyen kurumlar.",
        "İki sayfaya da kendi Excel ya da LibreOffice dosyalarınız yüklenir; kayıtlar elle de eklenir, düzeltilir, silinir.",
        "Yazdır düğmesi neyin yazdırılacağını sorar: çizelge, tek ay, tek atölye, tek liste. Hepsi Excel'e de aktarılır."]},
    {"surum": "2.3", "tarih": "28.12.2026", "notlar": [
        "Depo, ürünlerde kullanılan malzemeyi son pusula ayından başlayarak kendiliğinden düşer. Önceden liste tarihi pusulalardan yeniyse hiçbir şey düşmüyordu.",
        "Depo her ay için ayrı görünür: ay sonunda kalan malzeme, yeni ayın deposu olur. Eski ayda düzeltme yapılırsa sonraki aylar da güncellenir."]},
    {"surum": "2.2", "tarih": "28.12.2026", "notlar": [
        "Pusulada sağdaki amortisman bilgisi artık hep görünür: eklenecek tutarı kuruşuyla söyler, fark kalmadıysa bunu da yazar."]},
    {"surum": "2.1", "tarih": "28.12.2026", "notlar": [
        "Depo sayfası eklendi: UYAP depo listesi alınır, elle malzeme ve giriş çıkış yazılır, pusulalarda kullanılanlar kendiliğinden düşer.",
        "Depo dökümü eklendi: seçilen aylarda hangi atölye hangi malzemeden ne kadar ve kaç liralık kullanmış; yazdırılır, Excel'e aktarılır.",
        "Amortisman ve bütün tutarlar kuruşa yuvarlanır; önerilen tutar neyse o eklenir.",
        "“Satışın yüzde kaçı maliyet?” grafiği tek ürünlü hizmet atölyelerinde de görünür.",
        "Pusuladaki müdür unvanı “İşyurdu Müdürü” ya da “İşyurdu Müdür V.” olarak seçilir.",
        "Program tam ekran yerine, ekranı kaplayan normal pencerede açılır."]},
    {"surum": "2.0", "tarih": "28.12.2026", "notlar": [
        "Ürün çizelgesinde kutucukla ürün seçilir; seçilenler topluca silinir ya da pusulaları yazdırılır.",
        "Personel sayfası eklendi. İmza bölümlerindeki adlar bu listeden seçilir, pusula yazdırma ekranında da değiştirilebilir.",
        "Maliyet pusulasında Cilt yerine ayın numarası yazar; cilt, sıra no ve sipariş fişi no başlığın karşısına indi.",
        "Pusuladaki BEYAN satırının üstüne miktar, birim, birim fiyatı ve tutar başlıkları geldi."]},
    {"surum": "1.9", "tarih": "28.12.2026", "notlar": [
        "Atölyelere “Excel'den ürün ekle” geldi: UYAP'tan inen ürün dosyaları (.xls, .ods, .xlsx) tek tek ya da topluca alınır.",
        "Ürün atölyede varsa malzemesi, miktarı ve satış fiyatı yenilenir; ücret, SGK ve öbür giderler yerinde kalır.",
        "Program tam ekran açılır. Sağ üstte Küçült, Tam ekrandan çık ve Kapat düğmeleri var.",
        "Yeni sürüm çıkınca program açılışta haber verir ve indirmeyi önerir.",
        "Güncelleme notları sayfası eklendi."]},
    {"surum": "1.8", "tarih": "28.12.2026", "notlar": [
        "Program bilgisayara kurulur; masaüstüne ve Başlat menüsüne kısayol eklenir.",
        "Yeni sürüm çıkınca sağ üstte Güncelle düğmesi görünür.",
        "Eski Excel biçimindeki (.xls) dosyalar da alınır.",
        "Dosya alınamazsa nedeni, siz kapatana kadar ekranda kalır."]},
    {"surum": "1.7", "tarih": "28.12.2026", "notlar": ["LibreOffice (.ods) dosyaları da alınır."]},
    {"surum": "1.6", "tarih": "25.12.2026", "notlar": [
        "Her atölyeye “Excel'den al” ve “Excel'e dök” eklendi.",
        "Ay, onay sorularak silinebilir; silmeden önce yedek alınır."]},
    {"surum": "1.5", "tarih": "25.12.2026", "notlar": ["Hizmet atölyelerinde her ürünün ayrı kaydı ve ayrı pusulası (Ek-37) var."]},
    {"surum": "1.4", "tarih": "25.12.2026", "notlar": ["Sürüm numarası sol altta görünür."]},
    {"surum": "1.3", "tarih": "25.12.2026", "notlar": ["Hizmet atölyelerine ürün çizelgesi geldi; menüdeki ATÖLYELER yazısı büyüdü."]},
    {"surum": "1.2", "tarih": "25.12.2026", "notlar": ["Gider dağıtımına Sıfırla düğmesi eklendi."]},
    {"surum": "1.1", "tarih": "25.12.2026", "notlar": ["Tutar boş bırakılıp Dağıt'a basılınca o gider ürünlerden silinir."]},
    {"surum": "1.0", "tarih": "25.12.2026", "notlar": ["İlk sürüm: atölye ve ürün maliyetleri, pusula çıktısı, Excel aktarımı ve yedek."]},
]
SURUM, YENILIKLER = NOTLAR[0]["surum"], NOTLAR[0]["notlar"]
KAYNAK = os.environ.get("MALIYET_GUNCELLEME") or "https://raw.githubusercontent.com/senpaimasuta/Isyurdu-Maliyet/main/"  # değişken yalnız testte
EXE = "Isyurdu-Maliyet-Kurulum.exe"  # depodaki ad; eski sürümler de bunu arar, değiştirilmemeli
GECICI = Path(tempfile.gettempdir()) / "isyurdu-maliyet-guncelleme"
EN_BUYUK = 100 * 1024 * 1024
ARALIK = 3600  # saniye; iki denetim arası

ACILIS = str(time.time_ns())  # sayfa, programın yeniden başladığını bundan anlar
DURUM = {"asama": "", "yuzde": 0, "hata": "", "yeni": None}  # asama: "", iniyor, kuruluyor
_kilit = threading.Lock()
_son_denetim = 0.0


def sayi(s):
    return tuple(map(int, s.split(".")))


def bilgi_al():
    """Yayındaki sürümün bilgisi. Biçimi bozuksa ValueError."""
    with urllib.request.urlopen(KAYNAK + "surum.json", timeout=8) as y:
        v = json.loads(y.read(20000))
    if not (isinstance(v, dict) and re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", str(v.get("surum"))) and re.fullmatch(r"[0-9a-f]{64}", str(v.get("sha256")))
            and type(v.get("boyut")) is int and 0 < v["boyut"] <= EN_BUYUK):
        raise ValueError("surum.json okunamadı")
    yenilik = v.get("yenilikler") if isinstance(v.get("yenilikler"), list) else []
    return {"surum": v["surum"], "sha256": v["sha256"], "boyut": v["boyut"], "yenilikler": [str(m)[:200] for m in yenilik[:10]]}


def denetle():
    """Yeni sürüm var mı diye bakar. İnternet yoksa False döner, program eskisi gibi çalışır."""
    try:
        v = bilgi_al()
    except (OSError, ValueError):
        return False
    DURUM["yeni"] = v if sayi(v["surum"]) > sayi(SURUM) else None
    return True


def durum():
    """Beklemeden yanıt verir; zamanı geldiyse arka planda denetim başlatır."""
    global _son_denetim
    with _kilit:
        if time.time() - _son_denetim > ARALIK and not DURUM["asama"]:
            _son_denetim = time.time()
            threading.Thread(target=denetle, daemon=True).start()
    y = DURUM["yeni"]
    return {"surum": SURUM, "acilis": ACILIS, "asama": DURUM["asama"], "yuzde": DURUM["yuzde"], "hata": DURUM["hata"],
            "yeni": y and {"surum": y["surum"], "yenilikler": y["yenilikler"]}}


def indir(v):
    """Yeni exe'yi geçici klasöre indirir, boyutunu ve özetini doğrular."""
    shutil.rmtree(GECICI, ignore_errors=True)
    GECICI.mkdir(parents=True, exist_ok=True)
    hedef, ozet, inen = GECICI / "Isyurdu-Maliyet-Yeni.exe", hashlib.sha256(), 0
    with urllib.request.urlopen(KAYNAK + EXE, timeout=20) as y, open(hedef, "wb") as f:
        while parca := y.read(262144):
            inen += len(parca)
            if inen > v["boyut"]:
                break
            f.write(parca)
            ozet.update(parca)
            DURUM["yuzde"] = inen * 100 // v["boyut"]
    if inen != v["boyut"] or ozet.hexdigest() != v["sha256"]:
        hedef.unlink(missing_ok=True)
        raise ValueError("doğrulanamadı")
    return hedef


def ortam():
    return {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def baslat(yedek_al, kapat):
    """Güncellemeyi arka planda yürütür. False: yeni sürüm yok."""
    with _kilit:
        if DURUM["asama"]:
            return True  # öbür pencereden başlatılmış, bu pencere de ilerlemeyi izler
        if not DURUM["yeni"]:
            return False
        DURUM.update(asama="iniyor", yuzde=0, hata="")

    def is_():
        try:
            v = bilgi_al()  # düğme eskiden göründüyse en son sürüm insin
            exe = indir(v)
            yedek_al()
            DURUM["asama"] = "kuruluyor"
            subprocess.Popen([str(exe), "--guncelle", sys.executable], cwd=GECICI, env=ortam())
            time.sleep(2)  # sayfa "kuruluyor" bilgisini alsın
            kapat()
        except ValueError:
            DURUM.update(asama="", hata="İnen dosya doğrulanamadı, bir şey değişmedi. Birkaç dakika sonra tekrar deneyin.")
        except Exception:
            DURUM.update(asama="", hata="Güncelleme yapılamadı, bir şey değişmedi. İnternet bağlantısını kontrol edip tekrar deneyin.")
    threading.Thread(target=is_, daemon=True).start()
    return True


def yerine_koy(hedef, bekle=60):
    """İnen yeni exe'de çalışır: eski program kapanınca onun yerine geçer ve programı başlatır."""
    hedef = Path(hedef)
    if not hedef.is_file() or hedef.suffix.lower() != ".exe":
        return
    gecici, son = hedef.with_name("Isyurdu-Maliyet.yeni"), time.time() + bekle
    try:
        shutil.copyfile(sys.executable, gecici)
        while True:
            try:
                os.replace(gecici, hedef)  # program açıkken izin verilmez, eski sürüm bozulmaz
                break
            except PermissionError:
                if time.time() > son:
                    raise
                time.sleep(0.5)
    except OSError:
        gecici.unlink(missing_ok=True)
        ctypes.windll.user32.MessageBoxW(0, "Güncelleme tamamlanamadı. Eski sürüm ve kayıtlarınız duruyor.", "İşyurdu Maliyet", 0x10030)
    subprocess.Popen([str(hedef), "--guncellendi"], cwd=hedef.parent, env=ortam())


if __name__ == "__main__":  # derle.ps1 çağırır: guncelle.py <exe> <surum.json>
    ic = Path(sys.argv[1]).read_bytes()
    Path(sys.argv[2]).write_text(json.dumps({"surum": SURUM, "boyut": len(ic), "sha256": hashlib.sha256(ic).hexdigest(), "yenilikler": YENILIKLER},
                                            ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

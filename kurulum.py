"""Kurulum ve kaldırma. Adında "kurulum" geçen exe kendini kullanıcının klasörüne kopyalar; yönetici izni istemez.

Kayıtlar (Veri klasörü) kurulumda, güncellemede ve kaldırmada asla silinmez.
"""
import ctypes
import os
import shutil
import sqlite3
import subprocess
import sys
import winreg
from contextlib import closing
from ctypes import wintypes
from pathlib import Path

AD = "İşyurdu Maliyet"
DENEME = os.environ.get("MALIYET_KURULUM_DENEME")  # yalnız testte: her şey bu klasöre kurulur
KAYIT = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\IsyurduMaliyet" + ("Deneme" if DENEME else "")


def klasor(csidl, ad):
    if DENEME:
        k = Path(DENEME) / ad
        k.mkdir(parents=True, exist_ok=True)
        return k
    yol = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, yol):
        raise OSError(f"{ad} klasörü bulunamadı")
    return Path(yol.value)


def yerler():
    hedef = klasor(0x1C, "Yerel") / "Programs" / AD
    return hedef, hedef / f"{AD}.exe", [klasor(0x10, "Masaustu") / f"{AD}.lnk", klasor(0x02, "Baslat") / f"{AD}.lnk"]


def kisayol(lnk, exe):
    """Windows'un IShellLinkW arayüzüyle kısayol yazar."""
    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    ole = ctypes.OleDLL("ole32")

    def guid(s):
        g = GUID()
        ole.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
        return g

    def cagir(nesne, sira, turler, *degerler):
        tablo = ctypes.cast(nesne, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *turler)(tablo[sira])(nesne, *degerler)

    ole.CoInitialize(None)
    bag, dosya = ctypes.c_void_p(), ctypes.c_void_p()
    ole.CoCreateInstance(ctypes.byref(guid("{00021401-0000-0000-C000-000000000046}")), None, 1,
                         ctypes.byref(guid("{000214F9-0000-0000-C000-000000000046}")), ctypes.byref(bag))
    try:
        cagir(bag, 20, [ctypes.c_wchar_p], str(exe))          # SetPath
        cagir(bag, 9, [ctypes.c_wchar_p], str(exe.parent))    # SetWorkingDirectory
        cagir(bag, 7, [ctypes.c_wchar_p], "İşyurdu atölyelerinin maliyet hesabı")  # SetDescription
        cagir(bag, 0, [ctypes.c_void_p, ctypes.c_void_p], ctypes.byref(guid("{0000010B-0000-0000-C000-000000000046}")), ctypes.byref(dosya))
        try:
            cagir(dosya, 6, [ctypes.c_wchar_p, wintypes.BOOL], str(lnk), True)  # IPersistFile.Save
        finally:
            cagir(dosya, 2, [])
    finally:
        cagir(bag, 2, [])


def eski_veri():
    """Kurulmadan kullanılan programın kayıtları: kurulum dosyasının yanında ya da masaüstündeki klasörde. Kurulu programda kayıt varsa None."""
    hedef = yerler()[0]
    if (hedef / "Veri" / "maliyet.db").exists():
        return None
    adaylar = [k / "Veri" for k in (Path(sys.executable).parent, klasor(0x10, "Masaustu") / AD) if (k / "Veri" / "maliyet.db").is_file()]
    return max(adaylar, key=lambda v: (v / "maliyet.db").stat().st_mtime, default=None)


def veriyi_kopyala(eski):
    """Eski kayıtlar yerinde kalır, kopyası kurulan programa geçer. Yarım kopya kayıt sayılmasın diye adı en son verilir."""
    veri = yerler()[0] / "Veri"
    veri.mkdir(parents=True, exist_ok=True)
    gecici = veri / "maliyet.yeni"
    gecici.unlink(missing_ok=True)
    with closing(sqlite3.connect(eski / "maliyet.db")) as e, closing(sqlite3.connect(gecici)) as y:
        e.backup(y)
    os.replace(gecici, veri / "maliyet.db")


def kur(kaynak, eski=None):
    hedef, exe, baglar = yerler()
    hedef.mkdir(parents=True, exist_ok=True)
    gecici = hedef / "Isyurdu-Maliyet.yeni"
    try:
        shutil.copyfile(kaynak, gecici)
        os.replace(gecici, exe)  # program açıksa burada durur, eski sürüm bozulmaz
    finally:
        gecici.unlink(missing_ok=True)
    if eski:
        veriyi_kopyala(eski)
    eksik = []
    for b in baglar:
        try:
            kisayol(b, exe)
        except OSError:
            eksik.append(b)
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KAYIT) as k:
            for ad, d in (("DisplayName", AD), ("DisplayIcon", str(exe)), ("InstallLocation", str(hedef)),
                          ("Publisher", "İşyurdu Müdürlüğü"), ("UninstallString", f'"{exe}" --kaldir')):
                winreg.SetValueEx(k, ad, 0, winreg.REG_SZ, d)
            for ad in ("NoModify", "NoRepair"):
                winreg.SetValueEx(k, ad, 0, winreg.REG_DWORD, 1)
    except OSError:
        pass  # kayıt defteri kapalıysa program yine çalışır, yalnız "Uygulamalar" listesinde görünmez
    return exe, eksik


def kaldir():
    hedef, exe, baglar = yerler()
    for b in baglar:
        b.unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KAYIT)
    except OSError:
        pass
    # Çalışan exe kendini silemez; kapanınca silinir. rmdir yalnız boş klasörü kaldırır, Veri durur.
    subprocess.Popen(f'cmd /d /c "(for /l %i in (1,1,30) do @if exist "{exe}" (ping -n 2 127.0.0.1 >nul & del /q "{exe}")) & rmdir "{hedef}""',
                     cwd=os.environ.get("SystemRoot"), creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def kutu(metin, tur):
    return ctypes.windll.user32.MessageBoxW(0, metin, f"{AD} Kurulumu", tur | 0x10000)


def calistir(kaldirma, program_acik):
    """program_acik: verilen Veri klasörünün programı çalışıyorsa doğru döndüren işlev"""
    sessiz = "--sessiz" in sys.argv
    hedef, exe, _ = yerler()
    acik = "Program şu an açık. Penceresini kapatın, bir iki dakika bekleyip tekrar deneyin."
    if kaldirma:
        if not sessiz and kutu(f"{AD} kaldırılsın mı?\n\nKayıtlarınız silinmez, şu klasörde kalır:\n{hedef / 'Veri'}", 0x24) != 6:
            return
        if program_acik(hedef / "Veri"):
            return kutu(acik, 0x30) if not sessiz else sys.exit(2)
        kaldir()
        return None if sessiz else kutu("Program kaldırıldı.", 0x40)
    guncelleme, eski = exe.exists(), eski_veri()
    soru = ("Program bu bilgisayarda kurulu. Bu sürümle değiştirilsin mi?\n\nKayıtlarınız olduğu gibi kalır." if guncelleme
            else f"{AD} bu bilgisayara kurulsun mu?\n\nMasaüstüne ve Başlat menüsüne kısayol eklenir. Kurulacağı klasör:\n{hedef}")
    if eski:
        soru += f"\n\nDaha önce kullandığınız programın kayıtları bulundu, kurulan programa kopyalanacak:\n{eski}"
    if not sessiz and kutu(soru, 0x24) != 6:
        return
    if program_acik(hedef / "Veri") or eski and program_acik(eski):
        return kutu(acik, 0x30) if not sessiz else sys.exit(2)
    try:
        exe, eksik = kur(sys.executable, eski)
    except PermissionError:
        if sessiz:
            raise
        return kutu("Program dosyası yazılamadı. Program açıksa kapatıp bir iki dakika sonra tekrar deneyin.", 0x30)
    if sessiz:
        return
    ek = f"\n\nKısayol oluşturulamadı. Programı buradan açabilirsiniz:\n{exe}" if eksik else ""
    ek += "\n\nBundan sonra programı masaüstündeki kısayoldan açın; eski kopyaya yazılanlar buraya gelmez." if eski else ""
    if kutu(("Program güncellendi." if guncelleme else "Kurulum tamamlandı.") + ek + "\n\nProgram şimdi açılsın mı?", 0x44) == 6:
        subprocess.Popen([str(exe)], cwd=exe.parent, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})

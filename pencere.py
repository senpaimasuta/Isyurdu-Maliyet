"""Program penceresi: bulma, tam ekran, küçültme, kapatma. Pencere, tarayıcının uygulama kipindeki penceresidir."""
import ctypes
import time
from ctypes import wintypes

AD = "İşyurdu Maliyet"  # web/index.html başlığı
F11 = 0x7A


class Ekran(ctypes.Structure):
    _fields_ = [("boy", wintypes.DWORD), ("tum", wintypes.RECT), ("calisma", wintypes.RECT), ("bayrak", wintypes.DWORD)]


def pencereler():
    """Açık program pencereleri. Aynı adlı klasör penceresi sayılmasın diye tarayıcı sınıfına da bakılır."""
    u, bulunan = ctypes.windll.user32, set()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def bak(p, _):
        ad, sinif = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(60)
        u.GetWindowTextW(ctypes.c_void_p(p), ad, 200)
        u.GetClassNameW(ctypes.c_void_p(p), sinif, 60)
        if ad.value == AD and sinif.value.startswith("Chrome_WidgetWin") and u.IsWindowVisible(ctypes.c_void_p(p)):
            bulunan.add(p)
        return True
    u.EnumWindows(bak, None)
    return bulunan


def tam_mi(p):
    """Pencere, görev çubuğu dahil bütün ekranı kaplıyor mu?"""
    u, r, e = ctypes.windll.user32, wintypes.RECT(), Ekran(boy=ctypes.sizeof(Ekran))
    u.MonitorFromWindow.restype = ctypes.c_void_p
    u.GetWindowRect(ctypes.c_void_p(p), ctypes.byref(r))
    u.GetMonitorInfoW(ctypes.c_void_p(u.MonitorFromWindow(ctypes.c_void_p(p), 2)), ctypes.byref(e))
    t = e.tum
    return (r.left, r.top, r.right, r.bottom) == (t.left, t.top, t.right, t.bottom)


def f11(p):
    """Tarayıcının kendi tam ekran tuşu; yalnız bu pencereye gönderilir."""
    u = ctypes.windll.user32
    u.PostMessageW(ctypes.c_void_p(p), 0x100, F11, ctypes.c_ssize_t(0x00570001))
    u.PostMessageW(ctypes.c_void_p(p), 0x101, F11, ctypes.c_ssize_t(0xC0570001 - (1 << 32)))


def tam_ekran_ac(eski, bekle=40):
    """Yeni açılan pencereyi tam ekran yapar. F11 aç/kapa çalıştığı için her denemeden önce durum ölçülür."""
    u, son = ctypes.windll.user32, time.time() + bekle
    while time.time() < son:
        yeni = pencereler() - eski
        if yeni:
            break
        time.sleep(0.1)
    else:
        return False
    p = yeni.pop()
    time.sleep(0.5)  # sayfa çizilsin
    for _ in range(3):
        if u.IsIconic(ctypes.c_void_p(p)) or not u.IsWindow(ctypes.c_void_p(p)):
            return False  # kullanıcı küçülttü ya da kapattı
        if tam_mi(p):
            return True
        f11(p)
        for _ in range(20):
            time.sleep(0.1)
            if tam_mi(p):
                return True
    u.ShowWindow(ctypes.c_void_p(p), 3)  # olmadıysa en azından ekranı kaplasın
    return False


def islem(ad):
    """Sayfadaki pencere düğmeleri; düğmeye basılan, yani öndeki pencereye uygulanır."""
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    p = u.GetForegroundWindow()
    if p not in pencereler():
        return False
    if ad == "kucult":
        u.ShowWindow(ctypes.c_void_p(p), 6)
    elif ad == "ekran":
        f11(p)
    elif ad == "kapat":
        u.PostMessageW(ctypes.c_void_p(p), 0x10, 0, 0)
    else:
        return False
    return True
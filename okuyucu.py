"""Maliyet pusulası dosyalarını (Ek-37 / Ek-38; Excel .xlsx ve .xls, LibreOffice .ods) okur. Yalnız eski .xls için xlrd gerekir.

Sayfalardaki satır yerleri ürüne göre değiştiği için hücre adresine değil, satır başlıklarına bakılır.
"""
import io
import re
import struct
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta

import xlrd

A = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
EN_BUYUK_ACILMIS, EN_COK_HUCRE = 200 * 1024 * 1024, 2_000_000

# Hesap satırı -> gider anahtarı. Sıra önemli: "Diğer Hizmet", "Hizmet"ten önce aranır.
GIDER_ESLE = (
    ("hammadde", "malzeme"), ("ilk madde", "malzeme"), ("hukumlu", "ucret"), ("sgk", "sgk"), ("yakacak", "yakacak"),
    ("akaryakit", "akaryakit"), ("elektrik", "elektrik"), ("diger tuketim", "tuketim"), ("musavir", "musavir"),
    ("yuk tasima", "tasima"), ("diger hizmet", "digerhizmet"), ("hizmet alim", "hizmet"), ("amortisman", "amortisman"),
    ("yari mamul", "yarimamul"),
)


class OkumaHatasi(Exception):
    pass


def sade(s):
    """Karşılaştırma için: küçük harf, Türkçe işaretsiz, tek boşluklu."""
    s = str(s or "").replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return " ".join(s.split())


def sayi(v):
    """Sayı ya da "1.633,66" biçimindeki yazı. Okunamazsa None."""
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"\s|₺|TL$", "", str(v or "").strip())
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def sutun_no(s):
    n = 0
    for c in s:
        n = n * 26 + ord(c) - 64
    return n


class Sayfa:
    def __init__(self, ad, hucre, formul):
        self.ad, self.h, self.f = ad, hucre, formul
        self.son = max((r for r, _ in hucre), default=0)

    def al(self, satir, sutun):
        return self.h.get((satir, sutun_no(sutun)))

    def bul(self, sinama, sutun=None):
        for (r, c), v in sorted(self.h.items()):
            if (sutun is None or c == sutun_no(sutun)) and isinstance(v, str) and sinama(sade(v)):
                return r, c
        return None


O = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
Y = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
CALCEXT = "{urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0}"


def ods_yazi(e):
    """Hücrenin yazısı; paragraflar alt alta. Boşluk ve sekme ayrı etikettir, hücreye iliştirilen açıklama yazıya katılmaz."""
    def ic(x):
        s = x.text or ""
        for c in x:
            if c.tag == Y + "s":
                s += " " * min(int(c.get(Y + "c") or 1), 1000)
            elif c.tag in (Y + "tab", Y + "line-break"):
                s += " "
            elif c.tag != O + "annotation":
                s += ic(c)
            s += c.tail or ""
        return s
    return "\n".join(ic(p) for p in e.findall(Y + "p"))


def ods_deger(c):
    """LibreOffice hücresi -> xlsx'teki karşılığı: sayı, yazı ya da None. Tarih, Excel'deki gibi gün sayısı olur."""
    tur = c.get(O + "value-type")
    if c.get(CALCEXT + "value-type") == "error":
        return None
    if tur in ("float", "currency", "percentage"):
        return float(c.get(O + "value"))
    if tur == "date":
        try:
            return (datetime.fromisoformat(c.get(O + "date-value")[:19]) - datetime(1899, 12, 30)) / timedelta(days=1)
        except (TypeError, ValueError):  # bozuk tek bir tarih bütün dosyayı okunamaz yapmasın
            return ods_yazi(c) or None
    if tur == "boolean":
        return float(c.get(O + "boolean-value") == "true")
    y = ods_yazi(c)
    if re.fullmatch(r"#(REF|N/A|DIV/0|VALUE|NAME|NUM|NULL)[!?]?|(Err|Hata):\d+", y):
        return None
    return c.get(O + "string-value") or y or None


def ods_sayfalar(veri):
    kok = ET.fromstring(veri)
    sonuc, toplam = [], 0
    for s in kok.iter(T + "table"):
        if s.find(T + "table-source") is not None:
            continue  # başka dosyaya bağlantının LibreOffice'te saklanan gizli kopyası; kitabın sayfası değil
        h, f, r = {}, {}, 0
        for satir in s.iter(T + "table-row"):
            tekrar, dolu, c = int(satir.get(T + "number-rows-repeated") or 1), [], 0
            for hucre in satir:
                if hucre.tag not in (T + "table-cell", T + "covered-table-cell"):
                    continue
                n = int(hucre.get(T + "number-columns-repeated") or 1)
                v, fo = ods_deger(hucre), hucre.get(T + "formula")
                if v is not None or fo:
                    dolu.append((c, n, v, fo))
                c += n
            if dolu:  # boş satır ve sütunlar binlerce kez tekrarlanır; yalnız dolu olanlar açılır
                toplam += tekrar * sum(n for _, n, _, _ in dolu)
                if toplam > EN_COK_HUCRE:
                    raise OkumaHatasi("Dosyada çok fazla dolu hücre var.")
                for i in range(tekrar):
                    for c0, n, v, fo in dolu:
                        for j in range(n):
                            yer = r + i + 1, c0 + j + 1
                            if v is not None:
                                h[yer] = v
                            if fo:
                                f[yer] = re.sub(r"^(\w+:)?=", "", fo)
            r += tekrar
        sonuc.append(Sayfa(s.get(T + "name").replace("_", " "), h, f))  # Excel .ods kaydederken sayfa adındaki boşluğu "_" yapar
    return sonuc


def xls_formuller(k, no):
    """xlrd formülleri vermez. Yalnız gereken biçim okunur: "… / sayı" ile biten formül (KDV oranı bundan bulunur)."""
    f, yer, bas = {}, k._sh_abs_posn[no], k._sheet_list[no]
    if k.biff_version < 80 or bas is None:
        return f
    while yer + 4 <= len(k.mem):
        tur, boy = struct.unpack_from("<HH", k.mem, yer)
        if tur == 0x0A:  # sayfa sonu
            break
        if tur == 0x06 and boy >= 22:
            r, c = struct.unpack_from("<HH", k.mem, yer + 4)
            n, = struct.unpack_from("<H", k.mem, yer + 24)
            kod = bytes(k.mem[yer + 26:yer + 26 + n])
            f[r + 1, c + 1] = f"/{struct.unpack('<d', kod[-9:-1])[0]:g}" if len(kod) >= 10 and kod[-1] == 6 and kod[-10] == 0x1F else "?"
        yer += 4 + boy
    return f


def xls_sayfalar(veri):
    """Eski Excel biçimi (.xls); LibreOffice de bu biçimde kaydedebilir."""
    try:
        k = xlrd.open_workbook(file_contents=veri, logfile=io.StringIO(), on_demand=True)  # on_demand: formüller için ham veri bellekte kalsın
        sonuc = []
        for no, s in enumerate(k.sheets()):
            h = {}
            for r in range(s.nrows):
                for c, x in enumerate(s.row(r)):
                    if x.ctype == xlrd.XL_CELL_TEXT and x.value or x.ctype in (xlrd.XL_CELL_NUMBER, xlrd.XL_CELL_DATE, xlrd.XL_CELL_BOOLEAN):
                        h[r + 1, c + 1] = x.value if x.ctype == xlrd.XL_CELL_TEXT else float(x.value)
            sonuc.append(Sayfa(s.name, h, xls_formuller(k, no)))
        return sonuc
    except Exception as e:  # xlrd bozuk dosyada çok çeşitli hatalar verir
        if "encrypted" in str(e).lower():
            raise OkumaHatasi("Bu dosya parolalı. Açıp Farklı Kaydet ile parolasız kaydedin.")
        raise OkumaHatasi("Bu .xls dosyası okunamadı. Dosyayı açıp Farklı Kaydet ile .xlsx ya da .ods olarak kaydedin, onu seçin.")


def sayfalar(veri):
    if veri[:4] == b"\xd0\xcf\x11\xe0":
        return xls_sayfalar(veri)
    try:
        if veri[:200].lstrip(b"\xef\xbb\xbf \r\n").startswith(b"<?xml"):
            return ods_sayfalar(veri)  # LibreOffice'in düz XML biçimi (.fods)
        z = zipfile.ZipFile(io.BytesIO(veri))
        if sum(i.file_size for i in z.infolist()) > EN_BUYUK_ACILMIS:
            raise OkumaHatasi("Dosya çok büyük.")
        if "content.xml" in z.namelist():
            if "META-INF/manifest.xml" in z.namelist() and b"encryption-data" in z.read("META-INF/manifest.xml"):
                raise OkumaHatasi("Bu dosya parolalı. LibreOffice'te açıp Farklı Kaydet ile parolasız kaydedin.")
            return ods_sayfalar(z.read("content.xml"))
        ortak = []
        if "xl/sharedStrings.xml" in z.namelist():
            ortak = ["".join(t.text or "" for t in si.iter(A + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(A + "si")]
        yol = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        sonuc = []
        for s in ET.fromstring(z.read("xl/workbook.xml")).find(A + "sheets"):
            y = yol[s.get(R)]
            y = y.lstrip("/") if y.startswith("/") else "xl/" + y
            if "worksheets" not in y:
                continue
            h, f = {}, {}
            for c in ET.fromstring(z.read(y)).iter(A + "c"):
                m = re.match(r"([A-Z]+)(\d+)$", c.get("r") or "")
                if not m:
                    continue
                yer = int(m[2]), sutun_no(m[1])
                v, i, fo, tur = c.find(A + "v"), c.find(A + "is"), c.find(A + "f"), c.get("t")
                if fo is not None and fo.text:
                    f[yer] = fo.text
                if i is not None:
                    h[yer] = "".join(t.text or "" for t in i.iter(A + "t"))
                elif v is not None and v.text is not None and tur != "e":
                    h[yer] = ortak[int(v.text)] if tur == "s" else v.text if tur == "str" else float(v.text)
            sonuc.append(Sayfa(s.get("name"), h, f))
        return sonuc
    except OkumaHatasi:
        raise
    except (zipfile.BadZipFile, KeyError, ET.ParseError, ValueError, IndexError, TypeError, AttributeError):
        raise OkumaHatasi("Bu dosya okunamadı. Parolasız bir Excel (.xlsx, .xls) ya da LibreOffice (.ods) dosyası olmalı.")


def gun(v):
    if isinstance(v, str) and (m := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-](20\d\d)", v.strip())):  # yazı olarak girilmiş tarih
        try:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        except ValueError:
            return ""
    return (date(1899, 12, 30) + timedelta(days=int(v))).isoformat() if isinstance(v, float) and 36526 < v < 73050 else ""


def yazi(v):
    return " ".join(str(v).split()) if isinstance(v, str) else ""


def pusula_oku(s):
    """Bir sayfayı pusulaya çevirir; pusula değilse None."""
    if not s.bul(lambda t: t == "maliyet pusulasi", "B"):
        return None
    hizmet = bool(s.bul(lambda t: t == "(hizmet)", "B"))
    bas = s.bul(lambda t: t.startswith("kullanilan"), "B")
    musteri = s.bul(lambda t: t.startswith("musterinin"), "B")
    if not bas or not musteri:
        return None

    giderler, kodlar, ilk_hesap, excel_toplam = {}, {}, None, None
    for r in range(bas[0] + 1, s.son + 1):
        b = s.al(r, "B")
        if not isinstance(b, str):
            continue
        t = sade(b)
        if t.startswith("maliyet bedeli"):
            excel_toplam = sayi(s.al(r, "AI")) or 0
            break
        if re.match(r"(7\d\d|151)\b", t):
            anahtar = next((a for k, a in GIDER_ESLE if k in t), None)
            if not anahtar:
                raise OkumaHatasi(f"“{s.ad}” sayfasındaki “{yazi(b)}” satırı tanınmadı.")
            ilk_hesap = ilk_hesap or r
            kodlar[anahtar] = re.match(r"[\d.]+", b.strip())[0].rstrip(".")
            if anahtar != "malzeme":
                giderler[anahtar] = giderler.get(anahtar, 0) + (sayi(s.al(r, "AI")) or 0)
    if ilk_hesap is None or excel_toplam is None:
        raise OkumaHatasi(f"“{s.ad}” sayfasında hesap satırları bulunamadı.")

    beyan = s.bul(lambda t: t == "beyan", "B")
    kalemler = []
    for r in range(bas[0] + 1, beyan[0] if beyan else ilk_hesap):
        ad, m, f = yazi(s.al(r, "B")), sayi(s.al(r, "M")), sayi(s.al(r, "Y"))
        if (ad and ad != "aaaa") or (m and f):
            kalemler.append({"ad": ad, "miktar": m or 0, "birim": yazi(s.al(r, "S")), "fiyat": f or 0})

    p = {"sayfa": s.ad, "kalemler": kalemler, "giderler": {k: v for k, v in giderler.items() if v}, "kodlar": kodlar,
         "siparis": "", "satislar": [], "kdv": 0, "excel": {"maliyet": excel_toplam}}
    sip = s.bul(lambda t: t.startswith("siparis fisi"))
    if sip and sayi(s.al(sip[0], "AI")):
        p["siparis"] = f"{sayi(s.al(sip[0], 'AI')):g}"

    # KDV oranı sayfadaki "kdvsiz" satırının formülünden okunur (…/1.01, /1.1, /1.2); satış da aynı yerden doğrulanır.
    for (r, c), v in sorted(s.h.items()):
        if isinstance(v, str) and sade(v).replace(" ", "") in ("kdvsiz", "kdvsiztoplam"):
            for c2 in range(c + 1, c + 5):
                m = re.search(r"/\s*1\.(\d+)\s*$", s.f.get((r, c2), ""))
                if m:
                    p["kdv"] = round(float("0." + m[1]) * 100)
                    p["excel"]["kdvsiz"] = sayi(s.h.get((r, c2))) or 0

    if hizmet:
        for (r, c), v in sorted(s.h.items()):  # "fiyat | ürün | Adet" başlıklı yan tablo
            if not (isinstance(v, str) and sade(v).startswith("fiyat") and sade(s.h.get((r, c + 1))) == "urun"):
                continue
            tablo = {}
            for r2 in range(r + 1, s.son + 1):
                if sade(s.h.get((r2, c))).startswith("toplam"):
                    break
                ad = yazi(s.h.get((r2, c + 1)))
                if ad:
                    fiyat, adet = sayi(s.h.get((r2, c))) or 0, sayi(s.h.get((r2, c + 2))) or 0
                    e = tablo.setdefault(sade(ad), {"ad": ad, "adet": 0, "fiyat": 0})
                    e["adet"], e["fiyat"] = e["adet"] + adet, e["fiyat"] or fiyat
            p["satislar"] = list(tablo.values())
        p["urun"], p["birim"] = s.ad, "Adet"
    else:
        if not beyan:
            raise OkumaHatasi(f"“{s.ad}” sayfasında BEYAN satırı bulunamadı.")
        r = beyan[0] + 1
        miktar = sayi(s.al(r, "M")) or 0
        fiyat = s.bul(lambda t: t == "satis toplami")
        fyt = 0
        for (r2, c), v in sorted(s.h.items()):
            if isinstance(v, str) and sade(v) == "satis toplami":
                fyt = sayi(s.h.get((r2, c + 1))) or fyt
        p["urun"] = yazi(s.al(r, "B")) or s.ad
        p["birim"] = "Adet"
        for r2 in range(r, s.son + 1):  # "… imal olunan 186 Bağ Maydanozun" satırı
            if sayi(s.al(r2, "C")) is not None and yazi(s.al(r2, "H")):
                p["birim"] = yazi(s.al(r2, "H"))
                break
        p["satislar"] = [{"ad": p["urun"], "adet": miktar, "fiyat": fyt if fiyat else 0}]

    p["recete"] = []  # "bir ürün için kullanılan miktar" tablosu (Excel'de simit sayfasında var)
    rec = s.bul(lambda t: t == "kullanilan malzeme")
    if rec and not hizmet and p["satislar"][0]["adet"]:
        for r2 in range(rec[0] + 1, ilk_hesap):
            ad, dusulecek, basi = yazi(s.h.get((r2, rec[1]))), sayi(s.h.get((r2, rec[1] + 2))), sayi(s.h.get((r2, rec[1] + 4)))
            if ad and dusulecek and basi:
                p["recete"].append({"ad": ad, "birim": yazi(s.h.get((r2, rec[1] + 1))), "basi": basi, "paket": round(p["satislar"][0]["adet"] * basi / dusulecek, 4)})

    ref = next((yazi(s.al(r2, "AF")) for r2 in range(ilk_hesap, s.son) if sade(s.al(r2 + 1, "AF")) == "atolye sefi"), "")
    tarih = next((gun(s.al(r2, "AI")) for r2 in range(1, bas[0]) if sade(s.al(r2, "AH")).startswith("cilt")), "")
    sira = s.bul(lambda t: t.startswith("sira no"))
    return {"atolye": yazi(s.al(musteri[0], "C")), "tur": "hizmet" if hizmet else "mal", "sef": ref, "tarih": tarih,
            "grup": int(sayi(s.al(sira[0], "AI")) or 0) if sira else 0, "no": int(sayi(s.al(sira[0], "AK")) or 0) if sira else 0, "pusula": p}


def hedefler(kitap):
    """Atölyeye o ay düşen, ürünlere dağıtılacak giderler: "girilmesi gereken" ve "… Tutarı" kutuları."""
    h = {}
    for s in kitap:
        for (r, c), v in s.h.items():
            if not isinstance(v, str):
                continue
            t = sade(v)
            if t == "girilmesi gereken maas ve sgk":
                h["ucret"], h["sgk"] = sayi(s.h.get((r, c - 2))) or 0, sayi(s.h.get((r, c - 1))) or 0
            elif t.endswith("tutari") and len(t) < 26:
                a = next((a for k, a in GIDER_ESLE if k in t), None)
                if a and sayi(s.h.get((r, c + 1))):
                    h[a] = sayi(s.h.get((r, c + 1)))
            elif t == "yakacak" and sayi(s.h.get((r + 1, c))):
                h["yakacak"] = sayi(s.h.get((r + 1, c)))
    return h


def bol(toplam, agirlik, hane):
    """Toplamı ağırlıklara göre böler; payların toplamı her zaman toplamın kendisidir. Artan son haneler en büyük küsurata gider."""
    kat, top = 10 ** hane, sum(agirlik)
    ham = [toplam * kat * a / top for a in agirlik]
    pay = [int(x + 1e-6) for x in ham]
    for i in sorted(range(len(pay)), key=lambda i: pay[i] - ham[i])[:max(0, int(toplam * kat + 1e-6) - sum(pay))]:
        pay[i] += 1
    pay = [x / kat for x in pay]
    enb = agirlik.index(max(agirlik))
    pay[enb] = round(pay[enb] + toplam - sum(pay), 6)
    return pay


def urunlere_ayir(a, no=1):
    """Hizmet atölyesini (tek ortak pusula) ürün başına pusulaya çevirir.

    Ortak malzeme ve giderler satış tutarına göre bölünür (kullanıcı kararı, 2026-12-25); atölye toplamı değişmez.
    """
    yeni, hedef = [], {}
    for p in a["pusulalar"]:
        satislar = p["satislar"] or [{"ad": p["urun"], "adet": 0, "fiyat": 0}]
        agirlik = [s["adet"] * s["fiyat"] for s in satislar]
        if not sum(agirlik):
            agirlik = [1] * len(satislar)
        malzeme = [bol(k["miktar"], agirlik, 3) for k in p["kalemler"]]
        gider = {g: bol(t, agirlik, 2) for g, t in p["giderler"].items()}
        for g, t in p["giderler"].items():
            hedef[g] = round(hedef.get(g, 0) + t, 6)
        for i, s in enumerate(satislar):
            ad = s["ad"] or p["urun"]
            yeni.append({**{x: y for x, y in p.items() if x not in ("id", "excel")}, "urun": ad, "birim": "Adet", "no": no + len(yeni), "satislar": [{**s, "ad": ad}],
                         "kalemler": [{**k, "miktar": m[i]} for k, m in zip(p["kalemler"], malzeme)],
                         "giderler": {g: x[i] for g, x in gider.items() if x[i]}, "recete": []})
    return {**a, "tur": "mal", "hedef": hedef, "pusulalar": yeni}


DOKUM_GIDER = {"hukumlu ucreti": "ucret", "sgk": "sgk", "yakacak": "yakacak", "akaryakit": "akaryakit", "elektrik": "elektrik", "diger tuketim": "tuketim", "musavir": "musavir",
               "yuk tasima": "tasima", "diger hizmet": "digerhizmet", "hizmet alimi": "hizmet", "amortisman": "amortisman", "yari mamul": "yarimamul"}


def dokum_mu(kitap):
    return {"urunler", "malzemeler"} <= {sade(s.ad) for s in kitap}


def dokum_oku(kitap):
    """Programın "Excel'e dök" dosyasını okur: {ad, ay, urunler}. Okunamayan sayı sessizce sıfır sayılmaz, hata verir."""
    u, m = (next(s for s in kitap if sade(s.ad) == ad) for ad in ("urunler", "malzemeler"))

    def sutunlar(s, satir, gerekli):
        b = {sade(v): c for (r, c), v in s.h.items() if r == satir}
        for g in gerekli:
            if g not in b:
                raise OkumaHatasi(f"“{s.ad}” sayfasının {satir}. satırında “{g}” başlığı bulunamadı.")
        return b

    def ad_al(s, r, c):
        v = s.h.get((r, c))
        return str(int(v)) if isinstance(v, float) and v.is_integer() else " ".join(str(v if v is not None else "").split())

    def sayi_al(s, r, c, baslik):
        v = s.h.get((r, c))
        if v is None and (r, c) not in s.f or isinstance(v, str) and not v.strip():
            return 0
        x = sayi(v)
        if x is None:
            raise OkumaHatasi(f"“{s.ad}” sayfası, {r}. satır: “{baslik}” okunamadı.")
        return x

    b = sutunlar(u, 5, ("urun", "siparis no", "miktar", "birim", "satis fiyati", "kdv %", *DOKUM_GIDER))
    urunler = {}
    for r in range(6, u.son + 1):
        ad = ad_al(u, r, b["urun"])
        if sade(ad) == "toplam":
            continue
        d = {k: sayi_al(u, r, b[k], k) for k in ("miktar", "satis fiyati", "kdv %", *DOKUM_GIDER)}
        if not ad:
            if any(d.values()):
                raise OkumaHatasi(f"“{u.ad}” sayfası, {r}. satır: ürün adı boş.")
            continue
        if sade(ad) in urunler:
            raise OkumaHatasi(f"“{ad}” ürünü iki kez yazılmış. Ürün adları farklı olmalı.")
        urunler[sade(ad)] = {"urun": ad, "birim": ad_al(u, r, b["birim"]), "siparis": ad_al(u, r, b["siparis no"]), "kdv": d["kdv %"],
                             "satislar": [{"ad": ad, "adet": d["miktar"], "fiyat": d["satis fiyati"]}],
                             "giderler": {g: d[k] for k, g in DOKUM_GIDER.items() if d[k]}, "kalemler": []}
    b = sutunlar(m, 1, ("urun", "malzeme", "miktar", "birim", "birim fiyati"))
    for r in range(2, m.son + 1):
        urun, ad, miktar, fiyat = ad_al(m, r, b["urun"]), ad_al(m, r, b["malzeme"]), sayi_al(m, r, b["miktar"], "miktar"), sayi_al(m, r, b["birim fiyati"], "birim fiyati")
        if not (urun or ad or miktar or fiyat):
            continue
        if sade(urun) not in urunler:
            raise OkumaHatasi(f"“{m.ad}” sayfası, {r}. satır: “{urun}” adlı ürün Ürünler sayfasında yok.")
        urunler[sade(urun)]["kalemler"].append({"ad": ad, "miktar": miktar, "birim": ad_al(m, r, b["birim"]), "fiyat": fiyat})
    if not urunler:
        raise OkumaHatasi("Dosyada ürün yok.")
    ay = u.al(2, "B")
    return {"ad": ad_al(u, 1, 1), "ay": gun(ay)[:7] if isinstance(ay, float) else yazi(ay), "urunler": list(urunler.values())}


def uyap_sayi(v):
    """UYAP sayıları "1,633.66" biçiminde yazıyor; Türkçe "1.633,66" da okunur. En sağdaki ayraç ondalıktır."""
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"\s|₺|TL$", "", str(v or "").strip())
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+", s) else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


BIRIMLER = {"ad": "Adet", "adet": "Adet", "kg": "Kg", "gr": "Gr", "lt": "Lt", "mt": "Mt", "m2": "M2", "m3": "M3", "paket": "Paket", "koli": "Koli", "takim": "Takım", "bag": "Bağ"}


def uyap_adi(aciklama, miktar):
    """"407 ADET 500 GR EKLER" -> ("500 GR EKLER", "Adet", 407). Miktar yazılmamışsa ad olduğu gibi kalır."""
    for m in re.finditer(r"(?<![\w.,])(\d[\d.,]*)\s*([^\W\d_]+[23]?)(?!\w)", aciklama):
        b, n = sade(m[2]), float(re.sub(r"\D", "", m[1]))
        if b in BIRIMLER and (n == miktar or b in ("ad", "adet")):
            return " ".join((aciklama[:m.start()] + " " + aciklama[m.end():]).split()).strip(" -,."), BIRIMLER[b], n
    return aciklama, "", None


def uyap_mi(kitap):
    return any(s.bul(lambda t: t.startswith("siparis kodu")) and s.bul(lambda t: t == "maliyet pusulasi") for s in kitap)


def uyap_oku(kitap):
    """UYAP'tan inen tek ürünlük maliyet pusulası. Okunan her satır dosyadaki tutarla, toplam da 790 satırıyla karşılaştırılır."""
    s = next(s for s in kitap if s.bul(lambda t: t.startswith("siparis kodu")))

    def baslik(sinama, *adlar):
        yer = s.bul(sinama)
        if not yer:
            raise OkumaHatasi("Dosyadaki tablo başlıkları bulunamadı.")
        r, sut = yer[0], [yer[1]]
        for ad in adlar:
            c = next((c for (r2, c), v in sorted(s.h.items()) if r2 == r and c > sut[-1] and sade(v).startswith(ad)), None)
            if c is None:
                raise OkumaHatasi(f"Dosyadaki tabloda “{ad}” başlığı bulunamadı.")
            sut.append(c)
        return r, sut

    def hucre(r, sut, i):  # değer, başlığıyla sonraki başlık arasında herhangi bir sütunda olabilir (birleşik hücreler)
        son = sut[i + 1] if i + 1 < len(sut) else sut[i] + 12
        return next((v for c in range(sut[i], son) if (v := s.h.get((r, c))) not in (None, "")), None)

    def yanindaki(ad):
        yer = s.bul(lambda t: t.startswith(ad))
        return next((v for c in range(yer[1] + 1, yer[1] + 12) if (v := s.h.get((yer[0], c))) not in (None, "")), None) if yer else None

    r, sut = baslik(lambda t: t.startswith("kullanilan ham"), "miktar", "olcu", "fiyat", "tutar", "genel toplam")
    kalemler, toplam, dosya_toplam = [], 0, None
    for r in range(r + 1, s.son + 1):
        ad = yazi(hucre(r, sut, 0))
        if re.match(r"790\b", ad):
            dosya_toplam = next((x for c in range(sut[0] + 1, sut[-1] + 12) if (x := uyap_sayi(s.h.get((r, c)))) is not None), None)
            break
        m, f, t = (uyap_sayi(hucre(r, sut, i)) for i in (1, 3, 4))
        if not ad and m is None and f is None:
            continue
        if not ad or m is None or f is None or t is None:
            raise OkumaHatasi(f"{r}. satırdaki malzeme okunamadı: “{ad}”.")
        if abs(m * f - t) > 0.02 + m * 0.0051:  # UYAP fiyatı kuruşa yuvarlıyor
            raise OkumaHatasi(f"{r}. satırda miktar ile fiyatın çarpımı tutarı vermiyor: “{ad}”.")
        kalemler.append({"ad": ad, "miktar": m, "birim": yazi(hucre(r, sut, 2)), "fiyat": f})
        toplam += t
    if dosya_toplam is None:
        raise OkumaHatasi("Dosyada “790 - İlk Madde Malzeme” satırı bulunamadı.")
    if abs(toplam - dosya_toplam) > 0.05:
        raise OkumaHatasi(f"Malzemelerin toplamı ({toplam:.2f}) dosyadaki toplamı ({dosya_toplam:.2f}) tutmuyor.")
    gider = 0
    for r2 in range(r + 1, s.son + 1):
        ad = sade(hucre(r2, sut, 0))
        if ad.startswith("maliyet bedeli"):
            break
        if re.match(r"79[1-7]\b", ad):
            gider += next((x for c in range(sut[0] + 1, sut[-1] + 12) if (x := uyap_sayi(s.h.get((r2, c)))) is not None), 0)

    satis = next((r2 for (r2, _), v in sorted(s.h.items()) if sade(v).startswith("birim satis")), None)
    if satis is None:
        raise OkumaHatasi("Dosyada satış fiyatı tablosu bulunamadı.")
    sut = [c for (r2, c), v in sorted(s.h.items()) if r2 == satis and yazi(v)]
    if len(sut) < 5:
        raise OkumaHatasi("Dosyadaki satış fiyatı tablosu okunamadı.")
    miktar, fiyat = uyap_sayi(hucre(satis + 1, sut, 1)), uyap_sayi(hucre(satis + 1, sut, 3))
    if miktar is None or fiyat is None:
        raise OkumaHatasi("Dosyadaki miktar ya da satış fiyatı okunamadı.")
    if uyap_sayi(hucre(satis + 2, sut, 1)) is not None and hucre(satis + 2, sut, 0):
        raise OkumaHatasi("Bu dosyada birden çok ürün var. Her ürün için ayrı dosya indirin.")
    kod, aciklama = yanindaki("siparis kodu"), yazi(yanindaki("siparis aciklama"))
    ad, birim, yazilan = uyap_adi(aciklama, miktar)
    return {"urun": ad, "aciklama": aciklama, "siparis": f"{kod:g}" if isinstance(kod, float) else yazi(kod), "tarih": gun(next((v for (r2, c), v in sorted(s.h.items()) if gun(v)), None)),
            "birim": birim or BIRIMLER.get(sade(hucre(satis + 1, sut, 2)), "Adet"), "miktar": miktar, "yazilan": yazilan if yazilan not in (None, miktar) else None,
            "fiyat": fiyat, "kalemler": kalemler, "malzeme": round(toplam, 2), "gider": round(gider, 2)}


def tl_sayi(v):
    """UYAP depo listesi: "1.135,83" ve "4.000" (dört bin) Türkçe yazılıdır."""
    s = str(v or "").strip()
    return float(s.replace(".", "")) if isinstance(v, str) and re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+", s) else sayi(v)


def depo_mu(kitap):
    return any(s.bul(lambda t: t.endswith("depo sayim listesi")) and s.bul(lambda t: t == "tasinir kodu") for s in kitap)


def depo_oku(kitap):
    """UYAP'ın depo sayım listesi: {tarih, satirlar, tutar}. Her satırın tutarı, grup toplamları ve genel toplam dosyadakiyle karşılaştırılır."""
    satirlar, grup, dosya_toplam, sut = [], 0, None, None
    s = next(s for s in kitap if s.bul(lambda t: t.endswith("depo sayim listesi")))
    tarih = gun(re.match(r"\S+", s.h[s.bul(lambda t: t.endswith("depo sayim listesi"))].strip())[0])
    hucreler = {}
    for (r, c), v in sorted(s.h.items()):
        if v not in (None, "") and str(v).strip():
            hucreler.setdefault(r, []).append((c, v))
    for r, h in hucreler.items():
        ad = {sade(v): c for c, v in h if isinstance(v, str)}
        if "tasinir kodu" in ad:  # başlık her sayfada yinelenir
            try:
                sut = [ad[x] for x in ("tasinir kodu", "tasinir adi", "olcu birimi", "miktar", "fiyati", "tutar")]
            except KeyError:
                raise OkumaHatasi("Depo listesindeki tablo başlıkları tanınmadı.")
            continue
        if not sut:
            continue
        toplam = next((sade(v) for _, v in h if isinstance(v, str) and re.match(r"(duzey tasinir kodu .*toplami|genel toplam)$", sade(v))), None)
        if toplam:
            t = tl_sayi(h[-1][1])
            if t is None:
                raise OkumaHatasi(f"Depo listesinin {r}. satırındaki toplam okunamadı.")
            if toplam == "genel toplam":
                dosya_toplam = t
            elif abs(grup - t) > 0.05:
                raise OkumaHatasi(f"Depo listesinin {r}. satırındaki grup toplamı ({t:.2f}) satırların toplamını ({grup:.2f}) tutmuyor.")
            else:
                grup = 0
            continue
        deger = [next((v for c, v in h if bas <= c < son), None) for bas, son in zip(sut, [*sut[1:], sut[-1] + 5])]
        kod = re.sub(r"\s", "", str(deger[0] or ""))
        if not re.fullmatch(r"\d{3}(-\d+)+", kod):
            continue
        m, f, t = map(tl_sayi, deger[3:])
        if not yazi(deger[1]) or m is None or f is None or t is None:
            raise OkumaHatasi(f"Depo listesinin {r}. satırı okunamadı: “{yazi(deger[1]) or kod}”.")
        if abs(m * f - t) > 0.02 + m * 0.0051:
            raise OkumaHatasi(f"Depo listesinin {r}. satırında miktar ile fiyatın çarpımı tutarı vermiyor: “{yazi(deger[1])}”.")
        satirlar.append({"kod": kod, "ad": yazi(deger[1]), "birim": yazi(deger[2]), "miktar": m, "fiyat": f})
        grup += t
    toplam = round(sum(x["miktar"] * x["fiyat"] for x in satirlar), 2)
    if not satirlar or dosya_toplam is None:
        raise OkumaHatasi("Depo listesinde malzeme ya da genel toplam bulunamadı.")
    if grup > 0.05 or abs(toplam - dosya_toplam) > 0.05 + sum(x["miktar"] for x in satirlar) * 0.0051:
        raise OkumaHatasi(f"Malzemelerin toplamı ({toplam:.2f}) dosyadaki genel toplamı ({dosya_toplam:.2f}) tutmuyor.")
    return {"tarih": tarih, "satirlar": satirlar, "tutar": dosya_toplam}


def kelimeler(ad):
    return {k for k in re.findall(r"[^\W\d_]+", sade(ad)) if k not in BIRIMLER and k not in ("gram", "kilo", "tane")}


def benzer(ad, adaylar):
    """Adı en çok benzeyen adayın sırası. Kararsız kalınırsa None: yanlış ürüne yazmaktansa kullanıcı seçer."""
    a, puan = kelimeler(ad), []
    if a and all(a != kelimeler(x) for x in adaylar) and sum(a < kelimeler(x) for x in adaylar) > 1:
        return None  # "PİDE" hem karışık hem tırnak pideye uyar
    for i, x in enumerate(adaylar):
        b = kelimeler(x)
        ortak = len(a & b) / len(a | b) if a and b else 0
        puan.append((ortak + 1 if a == b and a else ortak if ortak > 0.5 or ortak and (a <= b or b <= a) else 0, i))
    puan.sort(reverse=True)
    return puan[0][1] if puan and puan[0][0] and (len(puan) < 2 or puan[0][0] > puan[1][0]) else None


def oku(veri):
    """Kitaptaki bütün atölyeler: [{ad, tur, sef, tarih, grup, fiyatKdvli, hedef, pusulalar}], imza sahipleri."""
    kitap = sayfalar(veri)
    if dokum_mu(kitap):
        raise OkumaHatasi("Bu, tek atölyenin dökümü. O atölyenin sayfasındaki “Excel'den al” düğmesiyle alın.")
    if uyap_mi(kitap):
        raise OkumaHatasi("Bu, UYAP'tan inen tek ürünlük dosya. Ürünün atölyesini açıp “Excel'den ürün ekle” düğmesiyle alın.")
    if depo_mu(kitap):
        raise OkumaHatasi("Bu, depo listesi. Soldaki menüden Depo sayfasını açıp “UYAP listesini al” düğmesiyle alın.")
    atolyeler = {}
    for s in kitap:
        p = pusula_oku(s)
        if not p:
            continue
        a = atolyeler.setdefault(sade(p["atolye"]), {"ad": p["atolye"], "tur": p["tur"], "sef": p["sef"], "tarih": p["tarih"], "grup": p["grup"], "pusulalar": []})
        a["pusulalar"].append({**p["pusula"], "no": p["no"]})
    if not atolyeler:
        raise OkumaHatasi("Bu dosyada maliyet pusulası bulunamadı.")
    giris = next((s for s in kitap if sade(s.ad) == "veri girisi"), None)
    haric = bool(giris and giris.bul(lambda t: t == "kdvsiz fiyat"))  # tekstil fiyatları KDV hariç yazılıyor
    imza = {}
    for s in kitap[:1]:
        for (r, c), v in s.h.items():
            for unvan, anahtar in (("isyurdu muduru", "mudur"), ("tasinir kayit yetkilisi", "tasinir")):
                if sade(v) == unvan and yazi(s.h.get((r - 1, c))):
                    imza[anahtar] = yazi(s.h.get((r - 1, c)))
    h = hedefler(kitap)
    for a in atolyeler.values():
        a["fiyatKdvli"], a["hedef"] = not haric, h if len(atolyeler) == 1 else {}
        a["pusulalar"].sort(key=lambda p: p["no"])
        adlar = [sade(p["urun"]) for p in a["pusulalar"]]
        for p in a["pusulalar"]:  # aynı başlığı taşıyan iki sayfa sayfa adıyla ayrılır
            if adlar.count(sade(p["urun"])) > 1:
                p["urun"] = f"{p['urun']} ({p['sayfa']})" if sade(p["sayfa"]) != sade(p["urun"]) else p["urun"]
                if a["tur"] == "mal":
                    p["satislar"][0]["ad"] = p["urun"]
    sonuc, no = [], 1
    for a in atolyeler.values():
        if a["tur"] == "hizmet":
            a = urunlere_ayir(a, no)
            no += len(a["pusulalar"])
        sonuc.append(a)
    return sonuc, imza

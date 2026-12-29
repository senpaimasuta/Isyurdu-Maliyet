"""Uydurma veriyle denemeler. Çalıştırma: python -B test_maliyet.py"""
import io
import json
import os
import re
import subprocess
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

GECICI = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["MALIYET_VERI"] = GECICI.name

import openpyxl

import depo
import guncelle
import kurulum
import okuyucu
import sunucu
import takip


def ornek_excel(haric=False, miktar=100, malzeme2="1.633,66"):
    k = openpyxl.Workbook()
    g = k.active
    g.title = "VERİ GİRİŞİ"
    g["C9"] = "KDVSİZ fiyat" if haric else "fiyat"
    s = k.create_sheet("ÜRÜN A")
    for h, v in {"AH4": "Cilt :", "AI4": datetime(2026, 8, 31), "AH5": "Sıra No :", "AI5": 9, "AK5": 3, "B6": "MALİYET PUSULASI", "B7": "(Mal)", "AG9": "Sipariş Fişi No:", "AI9": 12,
                 "B10": "Müşterinin Adı :", "C10": "DENEME ATÖLYESİ", "B12": "Kullanılan Hammadde ve Yapılan Masraflar",
                 "B13": "UN", "M13": 2, "S13": "KG", "Y13": 10, "B14": "YAĞ", "M14": 1, "S14": "AD", "Y14": malzeme2,
                 "B20": "BEYAN", "B21": "ÜRÜN A", "M21": miktar, "B22": "710- Direkt İlk Madde ve Malzeme Giderleri", "B23": "720.01 (Hükümlü Ücretleri )", "AI23": 300,
                 "B24": "730.07 (Amortisman )", "AI24": 5.5, "B25": "151.11 (Yarı Mamül Kullanımı )", "AI25": 40, "B26": "Maliyet Bedeli (710)", "AI26": 1999.16,
                 "AP22": "Satış Toplamı", "AQ22": 22, "AR25": "kdvsiz", "AS25": "=AS22/1.1", "C28": miktar, "H28": "Bağ", "AF31": "Örnek ŞEF", "AF32": "Atölye Şefi"}.items():
        s[h] = v
    c = io.BytesIO()
    k.save(c)
    return c.getvalue()


def ods_yap(sayfalar):
    """LibreOffice Calc'ın yazdığı biçimde .ods: {ad: {hücre: değer ya da (formül, değer)}}. Boşluklar tekrar sayısıyla yazılır."""
    def hucre(v):
        fo = ""
        if isinstance(v, tuple):
            fo, v = f' table:formula="of:{escape(v[0])}"', v[1]
        if v == "#HATA":
            return f'<table:table-cell{fo} office:value-type="string" office:string-value="" calcext:value-type="error"><text:p>#DIV/0!</text:p></table:table-cell>'
        if isinstance(v, datetime):
            return f'<table:table-cell{fo} office:value-type="date" office:date-value="{v:%Y-%m-%d}" calcext:value-type="date"><text:p>31.08.26</text:p></table:table-cell>'
        if isinstance(v, (int, float)):
            return f'<table:table-cell{fo} office:value-type="float" office:value="{v}" calcext:value-type="float"><text:p>x</text:p></table:table-cell>'
        y = escape(v).replace("  ", ' <text:s/>')
        return f'<table:table-cell{fo} office:value-type="string" calcext:value-type="string"><office:annotation><text:p>açıklama</text:p></office:annotation><text:p><text:span>{y}</text:span></text:p></table:table-cell>'
    x = ""
    for ad, hucreler in sayfalar.items():
        satirlar, son = {}, 0
        for h, v in hucreler.items():
            m = re.match(r"([A-Z]+)(\d+)", h)
            satirlar.setdefault(int(m[2]), {})[okuyucu.sutun_no(m[1])] = v
        x += f'<table:table table:name="{escape(ad)}"><table:table-column table:number-columns-repeated="16384"/>'
        for r in sorted(satirlar):
            if r - son > 1:
                x += f'<table:table-row table:number-rows-repeated="{r - son - 1}"><table:table-cell table:number-columns-repeated="16384"/></table:table-row>'
            x += "<table:table-row>"
            once = 0
            for c in sorted(satirlar[r]):
                if c - once > 1:
                    x += f'<table:covered-table-cell table:number-columns-repeated="{c - once - 1}"/>'
                x += hucre(satirlar[r][c])
                once = c
            x += f'<table:table-cell table:number-columns-repeated="{16384 - once}"/></table:table-row>'
            son = r
        x += f'<table:table-row table:number-rows-repeated="{1048576 - son}"><table:table-cell table:number-columns-repeated="16384"/></table:table-row></table:table>'
    ns = " ".join(f'xmlns:{k}="urn:oasis:names:tc:opendocument:xmlns:{k}:1.0"' for k in ("office", "table", "text"))
    c = io.BytesIO()
    with zipfile.ZipFile(c, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {ns} xmlns:calcext="urn:org:documentfoundation:names:experimental:calc:xmlns:calcext:1.0"><office:body><office:spreadsheet>{x}</office:spreadsheet></office:body></office:document-content>')
    return c.getvalue()


def xlsxten_ods(veri):
    k = openpyxl.load_workbook(io.BytesIO(veri))
    cevir = lambda v: (v.replace("AS22", "[.AS22]"), 1) if isinstance(v, str) and v.startswith("=") else v
    return ods_yap({s.title: {h.coordinate: cevir(h.value) for r in s.iter_rows() for h in r if h.value is not None} for s in k})


def uyap_dosyasi(aciklama="1.250 ADET 90 GR DENEME ÇÖREĞİ", kod=71.0, miktar=1250.0, tutar="3,267.32", ek=None):
    """UYAP'ın ürün dosyası düzeninde uydurma .ods; değerler başlığın sağındaki sütunlarda da olabilir."""
    return ods_yap({"StyleSheet": {"N2": "MALİYET PUSULASI", "AL6": "TARİH :", "AO6": "03/09/2026", "B7": "Yapılan İşin Adı    :", "F7": "DENEME", "B9": "Sipariş Kodu    ", "F9": kod, "B10": "Sipariş Açıklama   ", "F10": aciklama,
        "B12": "Kullanılan Ham Madde ve Yapılan Masraflar", "L12": "Miktar", "S12": "Ölçü", "Y12": "Fiyatı", "AG12": "Tutarı", "AN12": "Genel Toplam",
        "B13": "YAĞ", "M13": 2, "S13": "AD", "Y13": "1,633.66", "AG13": tutar, "B14": "UN", "M14": 0.5, "S14": "KG", "Y14": 20.25, "AG14": 10.13, "B15": "790 - İlk Madde Malzeme", "AP15": "3,277.45",
        "B16": "791 - İşçi Ücret ve Giderleri", "AF16": 15.0, "B17": "792 - Memur Ücret ve Giderleri", "AF17": "0,00", "B18": "Maliyet Bedeli(790+791)", "AQ18": "3,292.45",
        "B20": "Ürünün Adı", "G20": "Miktarı", "R20": "Ölçü", "X20": "Birim Maliyet Fiyatı", "AF20": "Tutarı", "B21": "DENEME", "G21": miktar, "R21": "AD", "X21": 2.62, "AF21": "3,277.45",
        "B23": "Ürünün Adı", "G23": "Miktarı", "R23": "Ölçü", "X23": "Birim Satış  Fiyatı", "AF23": "Tutarı", "B24": "DENEME", "G24": miktar, "R24": "AD", "X24": 12.5, "AF24": "15,625.00", "X25": "NET  KÂR", "AF25": "1.00", **(ek or {})}})


def depo_dosyasi(tutar="1.135,83", grup="1.235,83", genel="5.235,83", ad="YAĞ"):
    """UYAP'ın depo sayım listesi düzeninde uydurma .ods; başlık ikinci sayfada yinelenir."""
    bas = lambda r: {f"B{r}": "SIRA\nNO", f"D{r}": "TAŞINIR KODU", f"H{r}": "TAŞINIR ADI", f"L{r}": "ÖLÇÜ\nBİRİMİ", f"O{r}": "MİKTAR", f"P{r}": "FİYATI", f"S{r}": "TUTAR"}
    satir = lambda r, no, kod, ad, birim, m, f, t: {f"B{r}": no, f"D{r}": kod, f"H{r}": ad, f"L{r}": birim, f"O{r}": m, f"P{r}": f, f"S{r}": t}
    return ods_yap({"StyleSheet": {"E3": "28/12/2026 TARİHİ İTİBARİYLE DEPO SAYIM LİSTESİ", **bas(5), **satir(6, 1.0, "150-01-01", ad, "Adet", 1.0, "1.135,83", tutar), **satir(7, 2.0, "150-01-02-0\n01", " UN ", "Kilogram", 10.0, "10,00", "100,00"),
        "B8": "DÜZEY TAŞINIR KODU   150-01   TOPLAMI", "S8": grup, "E10": "28/12/2026 TARİHİ İTİBARİYLE DEPO SAYIM LİSTESİ", **bas(11), **satir(12, 3.0, "150-02-01", "UN", "Kilogram", "4.000", "1,00", "4.000,00"),
        "B13": "DÜZEY TAŞINIR KODU   150-02   TOPLAMI", "S13": "4.000,00", "B14": "GENEL TOPLAM ", "S14": genel, "C16": "Adı Soyadı"}})


class Okuma(unittest.TestCase):
    def test_depo(self):
        oku = lambda **k: okuyucu.depo_oku(okuyucu.sayfalar(depo_dosyasi(**k)))
        d = oku()
        self.assertEqual((d["tarih"], d["tutar"], [(s["kod"], s["ad"], s["miktar"], s["fiyat"]) for s in d["satirlar"]]), ("2026-12-28", 5235.83, [("150-01-01", "YAĞ", 1, 1135.83), ("150-01-02-001", "UN", 10, 10), ("150-02-01", "UN", 4000, 1)]))
        for ek, h in (({"tutar": "1.100,00"}, "tutarı vermiyor"), ({"grup": "1,00"}, "grup toplamı"), ({"genel": "99.999,00"}, "genel toplam"), ({"ad": " "}, "okunamadı")):
            with self.assertRaisesRegex(okuyucu.OkumaHatasi, h):
                oku(**ek)
        with self.assertRaisesRegex(okuyucu.OkumaHatasi, "Depo sayfasını"):
            okuyucu.oku(depo_dosyasi())

    def test_depo_dusum(self):
        s = lambda i, ad, m, f, birim="Adet", h=(): {"id": i, "kod": "", "ad": ad, "birim": birim, "miktar": m, "fiyat": f, "hareketler": [{"miktar": x} for x in h]}
        k = lambda ad, m, f, at="A", birim="AD": {"ay": "2026-12", "atolye": at, "ad": ad, "birim": birim, "miktar": m, "fiyat": f}
        kul = [k("yağ", 4, 12), k("YAĞ", 6, 10, "B"), k("ÇAY", 1, 5, birim="KG"), k("YOK", 2, 3), k("Yok", 1, 3, "B"), k("TUZ", 9, 1), k("TUZ", 0.1, 1), k("TUZ", 0.2, 1)]
        l, yok = depo.hesapla([s(1, "YAĞ", 5, 10, h=(3, -1)), s(2, "YAĞ", 2, 20), s(3, "ÇAY", 5, 5, "Paket"), s(4, "TUZ", 5, 1)], kul)
        self.assertEqual([(x["giren"], x["kullanilan"], x["kalan"]) for x in l], [(7, 8, -1), (2, 2, 0), (5, 1, 4), (5, 9.3, -4.3)])  # önce fiyatı tutan, sonra yakın fiyat, artan eksi
        self.assertEqual((l[0]["yerler"], l[2]["birimFarki"], l[3]["birimFarki"]), ({"B": 6, "A": 2}, "KG", ""))
        self.assertAlmostEqual(sum(x["kullanilan"] for x in l) + sum(x["miktar"] for x in yok), sum(x["miktar"] for x in kul))
        self.assertEqual([(x["ad"], x["miktar"], x["tutar"], x["yerler"]) for x in yok], [("YOK", 3, 9, {"A": 2, "B": 1})])
        # ay sonunda kalan sonraki ayın başıdır; arada kaydı olmayan ay atlanmaz, elle eklenen kendi ayında başlar
        h = lambda t, m: {"tarih": t, "miktar": m}
        u = lambda ay, m, ad="UN": {**k(ad, m, 10), "ay": ay}
        l = [{**s(1, "UN", 10, 10), "hareketler": [h("2026-07-01", 1), h("2026-10-05", 4)]}, {**s(2, "TUZ", 3, 1), "ay": "2026-09"}, s(3, "ÇAY", 2, 5)]
        kul2 = [u("2026-08", 4), u("2026-08", 2, "ÇAY"), u("2026-09", 9), u("2026-11", 1), u("2026-11", 1, "YOK")]
        bak = lambda ay: [(x["ad"], x["acilis"], x["giren"], x["kullanilan"], x["kalan"], x["biten"]) for x in depo.aylik(l, kul2, "2026-08", ay)[0]]
        self.assertEqual(bak("2026-08"), [("UN", 10, 11, 4, 7, False), ("ÇAY", 2, 2, 2, 0, False)])
        self.assertEqual(bak("2026-09"), [("UN", 7, 7, 9, -2, False), ("TUZ", 3, 3, 0, 3, False), ("ÇAY", 0, 0, 0, 0, True)])
        self.assertEqual((bak("2026-10")[0], bak("2026-11")[0], bak("2027-02")[0]), (("UN", -2, 2, 0, 2, False), ("UN", 2, 2, 1, 1, False), ("UN", 1, 1, 0, 1, False)))
        self.assertEqual([len(depo.aylik(l, kul2, "2026-08", ay)[1]) for ay in ("2026-10", "2026-11")], [0, 1])
        self.assertEqual([len(x["hareketler"]) for x in depo.aylik(l, kul2, "2026-08", "2026-11")[0]], [2, 0, 0])
        d = depo.dokum(kul)
        self.assertEqual([(a["ad"], a["tutar"], len(a["malzemeler"])) for a in d["atolyeler"]], [("A", 68.3, 4), ("B", 63, 2)])
        self.assertAlmostEqual(sum(x["tutar"] for x in d["malzemeler"]), d["tutar"])

    def test_uyap(self):
        oku = lambda **k: okuyucu.uyap_oku(okuyucu.sayfalar(uyap_dosyasi(**k)))
        u = oku()
        self.assertEqual([u[k] for k in ("urun", "siparis", "tarih", "birim", "miktar", "yazilan", "fiyat", "malzeme", "gider")], ["90 GR DENEME ÇÖREĞİ", "71", "2026-09-03", "Adet", 1250, None, 12.5, 3277.45, 15])
        self.assertEqual(u["kalemler"], [{"ad": "YAĞ", "miktar": 2, "birim": "AD", "fiyat": 1633.66}, {"ad": "UN", "miktar": 0.5, "birim": "KG", "fiyat": 20.25}])
        self.assertEqual(oku(miktar=1251.0)["yazilan"], 1250)
        for ek, h in (({"tutar": "3,267.00"}, "tutarı vermiyor"), ({"ek": {"AP15": "9,277.45"}}, "tutmuyor"), ({"ek": {"Y13": "x"}}, "okunamadı"), ({"ek": {"B25": "İKİNCİ", "G25": 4}}, "birden çok")):
            with self.assertRaisesRegex(okuyucu.OkumaHatasi, h):
                oku(**ek)
        with self.assertRaisesRegex(okuyucu.OkumaHatasi, "Excel'den ürün ekle"):
            okuyucu.oku(uyap_dosyasi())
        self.assertEqual([okuyucu.uyap_adi(a, 108)[:2] for a in ("108 KG KURU PASTA", "TIRNAK PİDE 3523 ADET", "1,435 ADET PİDE ", "PASTA 250 GR")],
                         [("KURU PASTA", "Kg"), ("TIRNAK PİDE", "Adet"), ("PİDE", "Adet"), ("PASTA 250 GR", "")])
        self.assertEqual([okuyucu.uyap_sayi(x) for x in ("1,633.66", "1.633,66", "1,435", "0,00", "79.75", "x")], [1633.66, 1633.66, 1435, 0, 79.75, None])
        self.assertEqual([okuyucu.benzer(a, ["LAVAŞ (TIRNAK PİDE)", "KARIŞIK PİDE", "EKLER ( 500 GRAM )", "SADE KEK", "MEYVELİ KEK"]) for a in ("TIRNAK PİDE", "KARIŞIK PİDE", "500 GR EKLER", "KEK", "PİDE", "SİMİT")], [0, 1, 2, None, None, None])

    def test_ods(self):
        x, o = okuyucu.oku(ornek_excel()), okuyucu.oku(xlsxten_ods(ornek_excel()))
        for a in (*x[0], *o[0]):
            for p in a["pusulalar"]:
                p.pop("excel")  # xlsx örneğinde formülün sonucu yazılı değil
        self.assertEqual(o, x)
        s, = okuyucu.sayfalar(ods_yap({"S": {"B2": "a  b", "D5": "#HATA", "E5": ("=1+1", 2), "C9": datetime(2026, 8, 31)}}))
        self.assertEqual((s.h, s.f, okuyucu.gun(s.al(9, "C"))), ({(2, 2): "a  b", (5, 5): 2.0, (9, 3): 46265.0}, {(5, 5): "1+1"}, "2026-08-31"))
        c = io.BytesIO()
        with zipfile.ZipFile(c, "w") as z:
            z.writestr("content.xml", "bozuk")
        with self.assertRaisesRegex(okuyucu.OkumaHatasi, "ods"):
            okuyucu.oku(c.getvalue())

    def test_ods_ozel(self):
        """Başka dosyaya bağlantının gizli kopyası, düz XML, parola, yazı olarak tarih, bozuk tarih, eski .xls"""
        def icerik(veri, *ciftler, ek=None):
            t = zipfile.ZipFile(io.BytesIO(veri)).read("content.xml").decode()
            for e, n in ciftler:
                self.assertIn(e, t)
                t = t.replace(e, n)
            c = io.BytesIO()
            with zipfile.ZipFile(c, "w") as z:
                z.writestr("content.xml", t)
                for ad, v in (ek or {}).items():
                    z.writestr(ad, v)
            return t.encode(), c.getvalue()
        veri = xlsxten_ods(ornek_excel())
        beklenen = okuyucu.oku(veri)
        self.assertFalse(okuyucu.oku(xlsxten_ods(ornek_excel(haric=True)))[0][0]["fiyatKdvli"])
        gizli = '<table:table table:name="\'file:///C:/x.xlsx\'#$A"><table:table-source/><table:table-row><table:table-cell office:value-type="string"><text:p>x</text:p></table:table-cell></table:table-row></table:table>'
        duz, bagli = icerik(veri, ("</office:spreadsheet>", gizli + "</office:spreadsheet>"))
        self.assertEqual(len(okuyucu.sayfalar(bagli)), 2)
        self.assertEqual((okuyucu.oku(bagli), okuyucu.oku(duz)), (beklenen, beklenen))
        tarih = 'office:value-type="date" office:date-value="2026-08-31" calcext:value-type="date"><text:p>31.08.26<'
        self.assertEqual(okuyucu.oku(icerik(veri, (tarih, 'office:value-type="string"><text:p>31.08.2026<'))[1]), beklenen)
        self.assertEqual(okuyucu.oku(icerik(veri, ("2026-08-31", "bozuk"))[1])[0][0]["tarih"], "")
        with self.assertRaisesRegex(okuyucu.OkumaHatasi, "parolalı"):
            okuyucu.oku(icerik(veri, ek={"META-INF/manifest.xml": "<manifest:encryption-data/>"})[1])
        with self.assertRaisesRegex(okuyucu.OkumaHatasi, "Farklı Kaydet"):
            okuyucu.oku(b"\xd0\xcf\x11\xe0\xa1\xb1")
        self.assertEqual([okuyucu.sayi(x) for x in ("1.633,66 TL", "₺ 5", "TL")], [1633.66, 5, None])

    def test_xls(self):
        """ornek.xls: ornek_excel(haric=True) dosyasının Excel'de .xls olarak kaydedilmiş hâli"""
        (a,), _ = okuyucu.oku((Path(__file__).parent / "ornek.xls").read_bytes())
        (b,), _ = okuyucu.oku(ornek_excel(haric=True))
        a["pusulalar"][0].pop("excel"), b["pusulalar"][0].pop("excel")
        self.assertEqual(a, b)
        self.assertEqual((a["pusulalar"][0]["kdv"], a["fiyatKdvli"]), (10, False))  # KDV oranı formülden okunur

    def test_pusula(self):
        (a,), _ = okuyucu.oku(ornek_excel())
        p = a["pusulalar"][0]
        self.assertEqual((a["ad"], a["tur"], a["sef"], a["tarih"], a["fiyatKdvli"], a["grup"]), ("DENEME ATÖLYESİ", "mal", "Örnek ŞEF", "2026-08-31", True, 9))
        self.assertEqual([k["fiyat"] for k in p["kalemler"]], [10, 1633.66])  # yazı olarak girilmiş fiyat da okunur
        self.assertEqual(p["giderler"], {"ucret": 300, "amortisman": 5.5, "yarimamul": 40})
        self.assertEqual((p["kdv"], p["birim"], p["siparis"], p["satislar"]), (10, "Bağ", "12", [{"ad": "ÜRÜN A", "adet": 100, "fiyat": 22}]))
        self.assertFalse(okuyucu.oku(ornek_excel(haric=True))[0][0]["fiyatKdvli"])

    def test_urunlere_ayir(self):
        p = {"urun": "ORTAK", "birim": "Adet", "no": 1, "kdv": 10, "siparis": "5", "kodlar": {"malzeme": "740"}, "giderler": {"ucret": 100.01, "amortisman": 0.05},
             "kalemler": [{"ad": "UN", "miktar": 0.6, "birim": "KG", "fiyat": 7}, {"ad": "TUZ", "miktar": 1, "birim": "AD", "fiyat": 3}, {"ad": "YAĞ", "miktar": 0, "birim": "LT", "fiyat": 9}],
             "satislar": [{"ad": "A", "adet": 1, "fiyat": 10}, {"ad": "B", "adet": 2, "fiyat": 10}, {"ad": "C", "adet": 0, "fiyat": 10}, {"ad": "D", "adet": 4, "fiyat": 10}]}
        a = okuyucu.urunlere_ayir({"ad": "X", "tur": "hizmet", "pusulalar": [p]}, 4)
        self.assertEqual((a["tur"], [(q["urun"], q["no"], q["kdv"]) for q in a["pusulalar"]], a["hedef"]), ("mal", [("A", 4, 10), ("B", 5, 10), ("C", 6, 10), ("D", 7, 10)], p["giderler"]))
        for g, t in p["giderler"].items():
            self.assertAlmostEqual(sum(q["giderler"].get(g, 0) for q in a["pusulalar"]), t, 9)
        for i, k in enumerate(p["kalemler"]):
            self.assertAlmostEqual(sum(q["kalemler"][i]["miktar"] for q in a["pusulalar"]), k["miktar"], 9)
        self.assertEqual((a["pusulalar"][2]["giderler"], a["pusulalar"][2]["kalemler"][0]["miktar"]), ({}, 0))  # satılmayan ürün maliyet almaz
        tek = okuyucu.urunlere_ayir({"ad": "X", "tur": "hizmet", "pusulalar": [{**p, "satislar": p["satislar"][2:3]}]})["pusulalar"]
        self.assertEqual((len(tek), tek[0]["giderler"], [k["miktar"] for k in tek[0]["kalemler"]]), (1, p["giderler"], [0.6, 1, 0]))

    def test_bozuk(self):
        for v in (b"", b"abc", b"PK\x03\x04bozuk"):
            with self.assertRaises(okuyucu.OkumaHatasi):
                okuyucu.oku(v)


HARF = [openpyxl.utils.get_column_letter(i) for i in range(1, 60)]
AY = ["OCAK", "ŞUBAT ", "MART", "NİSAN", "MAYIS", "HAZİRAN", "TEMMUZ", "AĞUSTOS", "EYLÜL", "EKİM", "KASIM", "ARALIK"]


def satir(r, *degerler, ilk="A"):
    i = HARF.index(ilk)
    return {f"{HARF[i + n]}{r}": v for n, v in enumerate(degerler) if v is not None}


def xlsx_yap(sayfalar):
    k = openpyxl.Workbook()
    k.remove(k.active)
    for ad, hucreler in sayfalar.items():
        s = k.create_sheet(ad)
        for h, v in hucreler.items():
            s[h] = v[1] if isinstance(v, tuple) else v
    c = io.BytesIO()
    k.save(c)
    return c.getvalue()


CETVEL = {"AYLIK": {**satir(3, "Hangi Yıl Alındığı", "Kaç Yıllık Amortisman", None, "Atölye Adı", "Demirbaş Adı", "Toplam Miktar", "Yıllık Amortisman Tutarı", "Aylık Amortisman Tutarı"),
    **satir(4, 2025, 5, None, "Fırın Atölyesi", "TEZGAH", 6000, 1200, 100), **satir(4, "Verilen Amortisman", *AY, ilk="K"),
    **satir(5, 2026, 1, None, None, "DOLAP", 600, 600, 100), **satir(5, "Verilen 1", *[50] * 6, 150, ilk="K"), **satir(6, "Verilen 2", None, 25, ilk="K"),
    **satir(7, "Toplam Verilen Amortisman", 50, 75, 50, 50, 50, 50, 999, ilk="K"), **satir(8, "Fırın Atölyesi Toplam Tutarı", 6600, 1800, 200, ilk="E"),
    **satir(9, None, None, None, "Çay Ocağı Atölyesi", "EKSİK"), **satir(10, "Genel Toplam", 6600, ilk="E"), **satir(11, "NOT", 5, ilk="E")}}
GOMLEK = {"2026": {"A2": "2026 YILI %55 / %45 GÖMLEK GİDEN YERLER", **satir(3, *AY, ilk="B"), **satir(4, "ÖRNEK AÇIK", 10, None, 5), **satir(5, "BAŞKA AÇIK", None, 7), **satir(6, "TOPLAM", 10, 7, 6),
    **satir(8, "ÜRETİLEN GÖMLEK", 40, None, 30, None, None, "İSKONTOLU", 454.55), **satir(9, "KRAVAT", 3), "A12": "KRAVAT SATIŞ", **satir(13, *AY, ilk="B"), **satir(14, "ÖRNEK AÇIK", *[None] * 11, 2), **satir(15, "TOPLAM", *[0] * 11, 2),
    **satir(3, "OCAK", "ÖRNEK AÇIK (İŞYURDU)", None, 1500.5, None, "GÖMLEK", ilk="O"), **satir(4, 1500.5, "BAŞKA AÇIK", None, 200, None, "GÖMLEK", "İADE ", ilk="O"), **satir(5, "MART", "X AÇIK", None, 10, None, "03.04.2026", ilk="O")}}
MAKET = {"2026": {**satir(1, "ADI SOYADI", "OCAK", None, "ŞUBAT"), **satir(2, "BÜYÜK ", "ORTA ", "TABURE", None, ilk="B"), **satir(3, "GEMİ", "GEMİ", ilk="B"), **satir(4, "KİŞİ BİR", 2, 1, 3), **satir(5, "KİŞİ İKİ", 1, None, None, 4),
    **satir(6, 3, 1, 3, ilk="B"), **satir(8, "ÖRNEK KURUM", 900, ilk="B"), "D9": 50, **satir(20, 20, 833.33, ilk="C"),
    **satir(30, "ADI SOYADI", "TEMMUZ"), **satir(31, "KUŞ", ilk="B"), **satir(32, "YUVASI", ilk="B"), **satir(33, "KİŞİ BİR", 9), **satir(35, 9, ilk="B")}}
ISTIHKAK = {"ADET": {"A1": "2026 YILI CEZAEVLERİNE GÖNDERİLEN İSTİHKAK", **satir(4, "PANTOLON", None, None, "KEP", "GOCUK", ilk="C"), **satir(5, "KURUM ADI", None, "ERKEK", "BAYAN", "TOPLAM", None, "ERKEK", "BAYAN", "TOPLAM"),
    **satir(6, "BİR KAPALI", None, 30, 6, 36, 12, 8, 0, 8), **satir(7, "İKİ KAPALI", None, 0, 0, 0, 0, 0, 0, 0), **satir(8, "ÜÇ KAPALI", None, None, None, None, 5), **satir(9, "ADET TOPLAMI", None, 30, 6, 36, 17, 8, 0, 8)},
    "FATURA": {**satir(3, *AY, ilk="B"), "A4": "FATURA KESİLEN KURUMLAR", **satir(5, "BİR KAPALI", *[None] * 10, 1000), **satir(6, "İKİ KAPALI"), "L7": 77, **satir(8, "TOPLAM TUTAR", *[0] * 10, 1077)}}


class Takip(unittest.TestCase):
    def test_plan(self):
        d = {"yil": 2026, "omur": 2, "ay": 7, "yillik": 600}
        self.assertEqual([takip.plan(d, y) for y in (2025, 2026, 2027, 2028)], [[0] * 12, [0] * 6 + [100] * 6, [50] * 12, [0] * 12])
        k = {"yil": 2024, "omur": 3, "tutar": 100, "yillik": 33.33}
        self.assertEqual([takip.kalan(k, y) for y in (2023, 2024, 2025, 2026, 2030)], [100, 66.67, 33.34, 0, 0])
        self.assertEqual([takip.tarih_mi(v, 2026) for v in ("5.8.2026", 46239.0, 46239.5, 37000.0, "GÖMLEK", None)], ["2026-08-05", "2026-08-05", "", "", "", ""])
        adlar = ["AÇIK CİK ÇAYOCAĞI ATÖLYESİ", "ADLİYE ÇAYOCAĞI ATÖLYESİ", "SERA VE ÇİÇEK ATÖLYESİ", "TEKSTİL ATÖLYESİ", "AÇIK FIRIN ATÖLYESİ"]
        self.assertEqual([takip.atolye_esle(a, adlar) for a in ("Açık Çay Ocağı Atölyesi", "Sera Atölyesi", "Konfeksiyon Atölyesi", "Açık", "Kapalı Fırın")], [adlar[0], adlar[2], adlar[3], "Açık", "Kapalı Fırın"])

    def test_cetvel(self):
        for yap in (xlsx_yap, ods_yap):
            d = takip.amortisman_oku(okuyucu.sayfalar(yap(CETVEL)), 2026)
            self.assertEqual([(x["ad"], x["atolye"], x["yil"], x["ay"], x["yillik"]) for x in d["demirbaslar"]], [("TEZGAH", "Fırın Atölyesi", 2025, 1, 1200), ("DOLAP", "Fırın Atölyesi", 2026, 7, 600)])
            self.assertEqual([(x["ay"], x["tutar"]) for x in d["verilen"]], [(1, 50), (2, 75), (3, 50), (4, 50), (5, 50), (6, 50), (7, 150)])
            self.assertEqual(len(d["uyarilar"]), 2)  # 7. ayın toplamı tutmuyor, EKSİK adlı demirbaşın bilgisi yok
        with self.assertRaises(okuyucu.OkumaHatasi):
            takip.amortisman_oku(okuyucu.sayfalar(xlsx_yap(GOMLEK)), 2026)

    def test_listeler(self):
        kisa = lambda d, *t: [(k["ay"], k["yer"], k["urun"], k["tutar"] if k["tur"] == "fatura" else k["adet"]) for k in d["kayitlar"] if k["tur"] in t]
        for yap in (xlsx_yap, ods_yap):
            g, m, i = (takip.gonderim_oku(okuyucu.sayfalar(yap(x)))[0] for x in (GOMLEK, MAKET, ISTIHKAK))
            self.assertEqual([(x["liste"], x["yil"]) for x in (g, m, i)], [("Gömlek", 2026), ("Maket", 2026), ("İstihkak", 2026)])
            self.assertEqual(kisa(g, "gonderim"), [(1, "ÖRNEK AÇIK", "GÖMLEK", 10), (3, "ÖRNEK AÇIK", "GÖMLEK", 5), (2, "BAŞKA AÇIK", "GÖMLEK", 7), (12, "ÖRNEK AÇIK", "KRAVAT", 2)])
            self.assertEqual(kisa(g, "uretim"), [(1, "", "GÖMLEK", 40), (3, "", "GÖMLEK", 30), (1, "", "KRAVAT", 3)])  # yandaki fiyat hesabı adet sayılmaz
            self.assertEqual(kisa(g, "fatura"), [(1, "ÖRNEK AÇIK (İŞYURDU)", "GÖMLEK", 1500.5), (1, "BAŞKA AÇIK", "GÖMLEK", 200), (3, "X AÇIK", "", 10)])
            self.assertEqual(([(k["iade"], k["tarih"]) for k in g["kayitlar"] if k["tur"] == "fatura"], len(g["uyarilar"])), ([(False, ""), (True, ""), (False, "2026-04-03")], 1))
            self.assertEqual(kisa(m, "gonderim"), [(1, "KİŞİ BİR", "BÜYÜK GEMİ", 2), (1, "KİŞİ BİR", "ORTA BOY GEMİ", 1), (2, "KİŞİ BİR", "TABURE", 3), (1, "KİŞİ İKİ", "BÜYÜK GEMİ", 1), (7, "KİŞİ BİR", "KUŞ YUVASI", 9)])
            self.assertEqual(kisa(m, "fatura"), [(1, "ÖRNEK KURUM", "MAKET", 900), (2, takip.YERSIZ, "MAKET", 50)])
            self.assertEqual(len(m["uyarilar"]), 2)  # ürünü yazılmamış adet, yeri yazılmamış fatura
            self.assertEqual(kisa(i, "gonderim"), [(11, "BİR KAPALI", "PANTOLON (ERKEK)", 30), (11, "BİR KAPALI", "PANTOLON (BAYAN)", 6), (11, "BİR KAPALI", "KEP", 12), (11, "BİR KAPALI", "GOCUK (ERKEK)", 8), (0, "ÜÇ KAPALI", "KEP", 5)])
            self.assertEqual((kisa(i, "fatura"), i["kurumlar"], len(i["uyarilar"])), ([(11, "BİR KAPALI", "İSTİHKAK", 1000)], ["BİR KAPALI", "İKİ KAPALI", "ÜÇ KAPALI"], 2))
        for x in (CETVEL, {"S": {"A1": "boş"}}):
            with self.assertRaises(okuyucu.OkumaHatasi):
                takip.gonderim_oku(okuyucu.sayfalar(xlsx_yap(x)))


class Hesap(unittest.TestCase):
    def test_js(self):
        js = """
        const H=require('./web/hesap.js'),e=require('assert'),y=(a,b)=>e(Math.abs(a-b)<1e-6,a+' '+b);
        const p={kdv:10,kalemler:[{ad:'x',birim:'KG',miktar:3,fiyat:10}],giderler:{ucret:20,sgk:2,amortisman:1},satislar:[{ad:'u',adet:7,fiyat:11}]};
        let h=H.pusula(p,{tur:'mal',fiyatKdvli:true}); y(h.maliyet,53); y(h.kdvsiz,70); y(h.kar,17); y(h.yuvarlak,7.58); y(h.amortismanFarki,.06);
        y(H.pusula(p,{tur:'mal',fiyatKdvli:false}).kdvsiz,77);
        y(H.yukari(9.49),9.49); y(H.yukari(29.35),29.35); y(H.yukari(29.3501),29.36);
        const q={...p,giderler:{...p.giderler,amortisman:h.amortismanYeni}}; y(h.amortismanYeni,1.06); let g=H.pusula(q,{tur:'mal'}); y(g.birim,7.58); y(g.amortismanFarki,0);
        for(let i=1;i<4000;i++){ const r={kdv:1,kalemler:[{miktar:i/7,fiyat:3.33}],giderler:{amortisman:i%5/100},satislar:[{adet:1+i%977,fiyat:1}]},a={tur:'mal'},b=H.pusula(r,a); y(b.amortismanYeni*100,Math.round(b.amortismanYeni*100)); y(b.amortismanFarki*100,Math.round(b.amortismanFarki*100));
          r.giderler.amortisman=b.amortismanYeni; const c=H.pusula(r,a); y(c.amortismanFarki,0); y(c.yuvarlak,b.yuvarlak); y(Math.round(c.birim*100)/100,b.yuvarlak); }
        const bos={...p,kalemler:[],giderler:{}}; const o=H.atolye({tur:'mal',fiyatKdvli:true,pusulalar:[p,bos]}).o; y(o.kar,17); e(o.eksik===1); y(o.eksikSatis,70);
        for(const [t,a] of [[100,[1,1,1]],[10008.09,[3,7,11,0.1]],[0.02,[1,1,1]]]) y(H.dagit(t,a).reduce((x,z)=>x+z,0),t);
        e.deepEqual(H.dagit(5,[0,0]),[0,0]); e.deepEqual(H.dagit(100,[1,0]),[100,0]);
        const m=H.malzemeler([{ad:'A',pusulalar:[p]},{ad:'B',pusulalar:[{...p,kalemler:[{ad:'x',birim:'kg',miktar:1,fiyat:20}]}]}]); e(m.length===1&&m[0].miktar===4&&m[0].enaz===10&&m[0].encok===20&&m[0].yerler.length===2);
        """
        s = subprocess.run(["node", "-e", js], cwd=Path(__file__).parent, capture_output=True, encoding="utf-8")
        self.assertEqual(s.returncode, 0, s.stderr)


class Sunucu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sunucu.hazirla()
        cls.s = sunucu.sunucu_ac(47750)
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()
        cls.kok = f"http://127.0.0.1:{cls.s.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def iste(self, yol, govde=None, basliklar=None, ham=False):
        if govde is not None and not isinstance(govde, bytes):
            govde = json.dumps(govde).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.kok + yol, govde, basliklar or {})) as y:
                v = y.read()
                return v if ham else json.loads(v)
        except urllib.error.HTTPError as e:
            return {"kod": e.code, **json.loads(e.read())}

    def test_akis(self):
        self.assertFalse(self.iste("/api/excelbak", ornek_excel())[0]["var"])
        r = self.iste("/api/excelal", ornek_excel())
        self.assertEqual((r["atolye"], r["urun"]), (1, 1))
        self.assertTrue(self.iste("/api/excelbak", ornek_excel())[0]["var"])
        self.iste("/api/excelal", ornek_excel(miktar=50))  # aynı atölye ikinci kez eklenmez, yerine geçer
        d = self.iste(f"/api/donem?id={r['donem']}")
        self.assertEqual((d["ad"], len(d["atolyeler"])), ("Ağustos 2026", 1))
        a = d["atolyeler"][0]
        p = a["pusulalar"][0]
        self.assertEqual(p["satislar"][0]["adet"], 50)

        self.assertIn("eksi olamaz", self.iste("/api/pusula", {**p, "giderler": {"ucret": -1}})["hata"])
        self.assertIn("sayı olmalı", self.iste("/api/pusula", {**p, "kdv": "x"})["hata"])
        self.iste("/api/dagitim", {"atolye_id": a["id"], "hedef": {"ucret": 500}, "giderler": {p["id"]: {"ucret": 500}}})
        a = self.iste(f"/api/donem?id={r['donem']}")["atolyeler"][0]
        self.assertEqual((a["hedef"], a["pusulalar"][0]["giderler"]), ({"ucret": 500}, {"ucret": 500}))

        # atölye dökümü: dökülen dosya aynen geri alınır; düzeltme, ekleme ve silme yansır
        kid, once = a["id"], self.iste(f"/api/donem?id={r['donem']}")
        ham = self.iste(f"/api/atolyedisa?id={kid}", ham=True)
        self.assertEqual(self.iste(f"/api/atolyebak?id={kid}", ham), {"ad": a["ad"], "ay": "Ağustos 2026", "urun": 1, "eklenecek": [], "silinecek": []})
        self.iste(f"/api/atolyeal?id={kid}", ham)
        sade = lambda d: [{**x, "pusulalar": [{**p, "id": 0} for p in x["pusulalar"]]} for x in d["atolyeler"]]
        self.assertEqual(sade(self.iste(f"/api/donem?id={r['donem']}")), sade(once))

        def degis(f):
            k = openpyxl.load_workbook(io.BytesIO(ham))
            f(k["Ürünler"], k["Malzemeler"])
            c = io.BytesIO()
            k.save(c)
            return c.getvalue()

        def ekle(u, m):
            u.insert_rows(7)
            u["A7"], u["C7"], u["E7"], u["F7"], u["G7"] = "YENİ", 5, "1.250,50", 20, 7
            m.append(["YENİ", "TUZ", 2, "KG", 3])
        self.assertEqual(self.iste(f"/api/atolyebak?id={kid}", degis(ekle))["eklenecek"], ["YENİ"])
        self.iste(f"/api/atolyeal?id={kid}", degis(ekle))
        n = self.iste(f"/api/donem?id={r['donem']}")["atolyeler"][0]["pusulalar"][1]
        self.assertEqual((n["no"], n["satislar"], n["giderler"], n["kalemler"]), (4, [{"ad": "YENİ", "adet": 5, "fiyat": 1250.5}], {"ucret": 7}, [{"ad": "TUZ", "miktar": 2, "birim": "KG", "fiyat": 3}]))
        self.assertEqual(self.iste(f"/api/atolyebak?id={kid}", ham)["silinecek"], ["YENİ"])
        for f, h in ((lambda u, m: u.__setitem__("B2", "2026-09"), "açık olan ay"), (lambda u, m: u.__setitem__("A1", "BAŞKA"), "Bu dosyada DENEME"), (lambda u, m: u.__setitem__("C6", "beş"), "okunamadı"),
                     (lambda u, m: u.__setitem__("G6", -3), "eksi olamaz"), (lambda u, m: m.__setitem__("A2", "YOK"), "sayfasında yok"), (lambda u, m: u.__setitem__("G6", "=1+1"), "okunamadı")):
            self.assertIn(h, self.iste(f"/api/atolyeal?id={kid}", degis(f))["hata"])
        self.assertIn("tek atölyenin dökümü", self.iste("/api/excelbak", ham)["hata"])
        self.iste(f"/api/atolyeal?id={kid}", xlsxten_ods(degis(ekle)))  # LibreOffice'te kaydedilen döküm de geri alınır
        self.assertEqual(self.iste(f"/api/donem?id={r['donem']}")["atolyeler"][0]["pusulalar"][1]["satislar"], n["satislar"])
        self.iste(f"/api/atolyeal?id={kid}", ornek_excel())  # kurumun pusula Excel'i de aynı düğmeden alınır
        self.assertEqual(self.iste(f"/api/donem?id={r['donem']}")["atolyeler"][0]["pusulalar"][0]["satislar"][0]["adet"], 100)

        yeni = self.iste("/api/donem", {"ay": "2026-12", "kaynak": r["donem"]})["id"]
        n = self.iste(f"/api/donem?id={yeni}")
        q = n["atolyeler"][0]["pusulalar"][0]
        self.assertEqual((n["tarih"], q["giderler"], q["satislar"][0]["adet"], q["satislar"][0]["fiyat"]), ("2026-12-31", {}, 0, 22))
        self.assertEqual([(k["miktar"], k["fiyat"]) for k in q["kalemler"]], [(0, 10), (0, 1633.66)])
        self.assertIn("zaten var", self.iste("/api/donem", {"ay": "2026-12"})["hata"])
        self.assertIn("zaten var", self.iste("/api/atolye", {"donem_id": yeni, "ad": "deneme atölyesi", "tur": "mal"})["hata"])

        k = openpyxl.load_workbook(io.BytesIO(self.iste(f"/api/disa?id={r['donem']}", ham=True)))
        self.assertEqual(k.sheetnames, ["Çizelge", "DENEME", "Malzemeler"])

        yedek = self.iste("/api/yedek", ham=True)
        self.iste("/api/sil", {"tur": "donem", "id": yeni})
        self.assertEqual(len(self.iste("/api/durum")["donemler"]), 1)
        self.assertIn("yedeği değil", self.iste("/api/yedektendon", b"bozuk")["hata"])
        self.assertEqual(len(self.iste("/api/durum")["donemler"]), 1)
        self.iste("/api/yedektendon", yedek)
        self.assertEqual(len(self.iste("/api/durum")["donemler"]), 2)

    def test_urun_al(self):
        d = self.iste("/api/donem", {"ay": "2027-03"})["id"]
        a = self.iste("/api/atolye", {"donem_id": d, "ad": "ÇÖREK", "tur": "mal"})["id"]
        bak = lambda **k: self.iste(f"/api/urunbak?id={a}&ad=%C3%87%C3%96REK.ods", uyap_dosyasi(**k))
        al = lambda *u: self.iste("/api/urunal", {"atolye_id": a, "kdv": 1, "urunler": u})
        ps = lambda: next(x for x in self.iste(f"/api/donem?id={d}")["atolyeler"] if x["id"] == a)["pusulalar"]
        u = bak()
        self.assertIsNone(u["id"])
        al(u)
        p, = ps()
        self.assertEqual((p["urun"], p["no"], p["kdv"], p["siparis"], p["satislar"]), ("90 GR DENEME ÇÖREĞİ", 1, 1, "71", [{"ad": "90 GR DENEME ÇÖREĞİ", "adet": 1250, "fiyat": 12.5}]))
        self.iste("/api/pusula", {**p, "urun": "ÇÖREK (90 GRAM)", "giderler": {"ucret": 40}, "kdv": 10})
        v = bak(miktar=1300.0)
        self.assertEqual((v["id"], v["dolu"]), (p["id"], [p["id"]]))  # adı değişse de sipariş numarasından tanınır
        al(v)
        q, = ps()
        self.assertEqual((q["urun"], q["giderler"], q["kdv"], q["satislar"][0]["adet"], len(q["kalemler"])), ("ÇÖREK (90 GRAM)", {"ucret": 40}, 10, 1300, 2))
        self.assertIsNone(bak(kod=72.0)["id"])  # başka sipariş, dolu ürünün üstüne kendiliğinden yazılmaz
        self.iste("/api/pusula", {**q, "siparis": "", "kalemler": []})
        self.assertEqual(bak(kod=72.0, aciklama="5 ADET ÇÖREK")["id"], p["id"])  # yeni ayda boş ürün adından bulunur
        self.assertIn("aynı ürüne", al(v, v)["hata"])
        self.assertIn("zaten var", al({**v, "id": None, "urun": "çörek (90 gram)"})["hata"])
        self.assertIn("zaten var", al({**v, "id": None, "urun": "YENİ"}, {**v, "id": None, "urun": "yeni"})["hata"])
        self.assertEqual(len(ps()), 1)  # hatada yarım kayıt kalmaz
        self.assertIn("Excel'den al", self.iste(f"/api/urunbak?id={a}", ornek_excel())["hata"])
        self.iste("/api/sil", {"tur": "donem", "id": d})

    def test_toplu_silme_ve_personel(self):
        d = self.iste("/api/donem", {"ay": "2027-04"})["id"]
        a = self.iste("/api/atolye", {"donem_id": d, "ad": "TOPLU", "tur": "mal", "sef": "Örnek KİŞİ"})["id"]
        ids = [self.iste("/api/pusula", {"atolye_id": a, "urun": u, "kdv": 1})["id"] for u in "ABC"]
        kalan = lambda: [p["urun"] for x in self.iste(f"/api/donem?id={d}")["atolyeler"] for p in x["pusulalar"]]
        self.assertIn("bulunamadı", self.iste("/api/sil", {"tur": "pusula", "idler": [ids[0], 99999]})["hata"])
        self.assertEqual(kalan(), ["A", "B", "C"])
        self.iste("/api/sil", {"tur": "pusula", "idler": [ids[0], ids[2]]})
        self.assertEqual(kalan(), ["B"])
        durum = lambda: self.iste("/api/durum")
        self.iste("/api/ayar", {"mudur": "Deneme MÜDÜR", "tasinir": "Deneme TAŞINIR"})
        ilk = durum()["personel"]  # liste yazılmadan önce kayıtlardaki imza sahipleri gelir
        self.assertEqual((ilk[0], {"ad": "Örnek KİŞİ", "gorev": "Atölye Şefi"} in ilk), ({"ad": "Deneme MÜDÜR", "gorev": "İşyurdu Müdürü"}, True))
        self.iste("/api/personel", {"liste": [{"ad": " Yeni  KİŞİ ", "gorev": "Memur"}]})
        self.assertEqual(durum()["personel"], [{"ad": "Yeni KİŞİ", "gorev": "Memur"}])
        self.assertIn("zaten var", self.iste("/api/personel", {"liste": [{"ad": "ali"}, {"ad": "ALİ"}]})["hata"])
        self.assertIn("boş olamaz", self.iste("/api/personel", {"liste": [{"ad": " "}]})["hata"])
        self.iste("/api/ayar", {"mudur": "Başka MÜDÜR"})  # yalnız gönderilen imza değişir
        self.assertEqual((durum()["ayar"]["mudur"], durum()["ayar"]["tasinir"], "personel" in durum()["ayar"]), ("Başka MÜDÜR", "Deneme TAŞINIR", False))
        self.iste("/api/personel", {"liste": []})
        self.assertEqual(durum()["personel"], [])
        self.iste("/api/sil", {"tur": "donem", "id": d})

    def test_depo(self):
        d = self.iste("/api/donem", {"ay": "2026-11"})["id"]
        e = self.iste("/api/donem", {"ay": "2027-01"})["id"]
        for ay, m in ((d, 1), (e, 3)):
            a = self.iste("/api/atolye", {"donem_id": ay, "ad": "DEPOLU", "tur": "mal"})["id"]
            p = self.iste("/api/pusula", {"atolye_id": a, "urun": "A", "kdv": 1, "giderler": {"amortisman": 5.196}, "kalemler": [{"ad": "UN", "miktar": m, "birim": "KG", "fiyat": 10.004}]})["id"]
        q = self.iste(f"/api/donem?id={e}")["atolyeler"][0]["pusulalar"][0]
        self.assertEqual((q["giderler"], q["kalemler"][0]["fiyat"]), ({"amortisman": 5.2}, 10))  # tutarlar kuruşa yuvarlanır
        self.assertEqual({k: v for k, v in self.iste("/api/depobak", depo_dosyasi()).items()}, {"tarih": "2026-12-28", "kalem": 3, "tutar": 5235.83, "eski": 0, "elle": 0, "hareket": 0})
        self.assertIn("Ay seçilmeli", self.iste("/api/depoal", depo_dosyasi())["hata"])
        self.iste("/api/depoal?baslangic=2026-12", depo_dosyasi())
        oku = lambda: self.iste("/api/depo")
        un = lambda: oku()["satirlar"][1]
        self.assertEqual((un()["kullanilan"], un()["kalan"], un()["birimFarki"]), (3, 7, ""))  # listeden önceki ay düşülmez
        self.iste("/api/depoayar", {"baslangic": "2026-11"})
        self.assertEqual((un()["kalan"], oku()["tarih"]), (6, "2026-12-28"))
        ayda = lambda ay: (lambda x: (x["ay"], x["satirlar"][1]["acilis"], x["satirlar"][1]["kullanilan"], x["satirlar"][1]["kalan"]))(self.iste("/api/depo?ay=" + ay))
        self.assertEqual([ayda(a) for a in ("2026-10", "2026-11", "2026-12", "2027-01")], [("2026-11", 10, 1, 9)] * 2 + [("2026-12", 9, 0, 9), ("2027-01", 9, 3, 6)])
        self.assertEqual((oku()["ayAdi"], oku()["oncekiAdi"]), ("Ocak 2027", "Aralık 2026"))
        self.assertIn("Ay seçilmeli", self.iste("/api/depo?ay=x")["hata"])
        self.iste("/api/depohareket", {"id": un()["id"], "miktar": 5, "tarih": "2027-01-02"})
        self.assertEqual(un()["kalan"], 11)
        self.assertIn("bu kadar", self.iste("/api/depohareket", {"id": un()["id"], "miktar": -16, "tarih": "2027-01-02"})["hata"])
        self.assertEqual(self.iste("/api/depobak", depo_dosyasi())["hareket"], 1)
        self.iste("/api/depohareket", {"id": un()["id"], "sil": 0})
        self.assertEqual(un()["kalan"], 6)
        y = self.iste("/api/depo", {"ad": "YENİ", "birim": "Paket", "miktar": 2, "fiyat": 1.5, "ay": "2027-01"})["id"]
        self.assertEqual(len(self.iste("/api/depo?ay=2026-12")["satirlar"]), 3)  # o ay henüz yoktu
        self.assertEqual((oku()["satirlar"][-1]["ad"], oku()["satirlar"][-1]["el"]), ("YENİ", True))
        k = openpyxl.load_workbook(io.BytesIO(self.iste("/api/depodisa", ham=True)))
        self.assertEqual([k["Depo"].cell(6, c).value for c in (1, 4, 6, 7)], ["UN", 9, 3, "=D6+E6-F6"])
        self.iste("/api/sil", {"tur": "depo", "id": y})
        self.assertEqual(len(oku()["satirlar"]), 3)
        x = self.iste("/api/dokum?ilk=2026-11&son=2027-01&atolye=DEPOLU")
        self.assertEqual((x["tutar"], x["atolyeler"][0]["malzemeler"][0]["miktar"], x["aralik"]), (40, 4, "Kasım 2026 - Ocak 2027"))
        k = openpyxl.load_workbook(io.BytesIO(self.iste("/api/dokumdisa?ilk=2027-01&son=2027-01&atolye=", ham=True)))
        self.assertEqual((k.sheetnames, k["Atölye özeti"]["C4"].value), (["Atölye özeti", "Atölye dökümü", "Malzeme toplamı"], 30))
        self.iste("/api/sil", {"tur": "pusula", "id": p})
        self.assertEqual(un()["kalan"], 9)  # silinen ürünün malzemesi depoya döner
        self.iste("/api/ayar", {"mudurUnvan": "İşyurdu Müdür V."})
        self.assertEqual(self.iste("/api/durum")["ayar"]["mudurUnvan"], "İşyurdu Müdür V.")
        self.assertIn("listeden", self.iste("/api/ayar", {"mudurUnvan": "x"})["hata"])
        b = sqlite3.connect(":memory:")  # deposu olmayan eski yedekten dönülebilir
        b.executescript(sunucu.SEMA + "DROP TABLE depo; PRAGMA user_version=1;")
        self.iste("/api/yedektendon", b.serialize())
        self.assertEqual(oku()["satirlar"], [])
        # 2.2'de düşüm pusulalardan sonra başlıyorsa bir kez son pusula ayına çekilir; sonradan seçilen ay korunur
        b.executescript("""INSERT INTO donem (ay, tarih) VALUES ('2026-08', '2026-08-31'); INSERT INTO ayar VALUES ('depo', '{"tarih": "2026-12-28", "baslangic": "2026-12"}');""")
        self.iste("/api/yedektendon", b.serialize())
        b.close()
        self.assertEqual((oku()["baslangic"], oku()["tarih"]), ("2026-08", "2026-12-28"))
        self.iste("/api/depoayar", {"baslangic": "2026-10"})
        sunucu.yukselt()
        self.assertEqual(oku()["baslangic"], "2026-10")

    def test_takip(self):
        b = self.iste("/api/amortismanbak?ad=CETVEL%202026.xlsx", xlsx_yap(CETVEL))
        self.assertEqual((b["yil"], b["demirbas"], b["yillik"], b["verilen"], b["eski"]), (2026, 2, 1800, 475, 0))
        self.iste("/api/amortismanal?ad=CETVEL%202026.ods", ods_yap(CETVEL))
        a = self.iste("/api/amortisman?yil=2026")
        self.assertEqual(([x["plan"] for x in a["atolyeler"]], a["atolyeler"][0]["verilen"][:7]), ([[100] * 6 + [200] * 6], [50, 75, 50, 50, 50, 50, 150]))
        self.assertEqual(self.iste("/api/amortisman?yil=2027")["atolyeler"][0]["plan"], [100] * 12)
        firin = a["atolyeler"][0]["ad"]
        self.iste("/api/verilen", {"yil": 2026, "ay": 8, "tutarlar": {firin: 199.996}})
        self.iste("/api/verilen", {"yil": 2026, "ay": 1, "tutarlar": {firin: 0}})
        self.iste("/api/demirbas", {"atolye": firin, "ad": "YENİ", "yil": 2026, "ay": 12, "omur": 4, "tutar": 1000})
        self.assertIn("süresi", self.iste("/api/demirbas", {"atolye": firin, "ad": "Y", "yil": 2026, "omur": 0, "tutar": 5})["hata"])
        self.assertIn("çok olamaz", self.iste("/api/demirbas", {"atolye": firin, "ad": "Y", "yil": 2026, "omur": 1, "tutar": 5, "yillik": 6})["hata"])
        a = self.iste("/api/amortisman?yil=2026")
        self.assertEqual((a["atolyeler"][0]["verilen"][0], a["atolyeler"][0]["verilen"][7], a["atolyeler"][0]["plan"][11], a["demirbaslar"][2]["yillik"]), (0, 200, 450, 250))
        self.assertEqual((a["yillar"][0], a["yillar"][-1], a["yillikVerilen"]["2026"][firin]), (2025, max(2029, date.today().year + 1), 625))
        self.iste("/api/amortismanatolye", {"ad": "YENİ ATÖLYE"})
        for bozuk in ({"ad": "yeni atölyesi"}, {"ad": firin}, {"ad": ""}, {"ad": firin, "sil": True}):
            self.assertEqual(self.iste("/api/amortismanatolye", bozuk)["kod"], 400)
        a = self.iste("/api/amortisman?yil=2026")
        self.assertEqual((a["atolyeler"][1]["ad"], sum(a["atolyeler"][1]["plan"])), ("YENİ ATÖLYE", 0))
        cikti = self.iste("/api/amortismandisa?yil=2026", ham=True)  # döküm geri alınınca aynı kayıt oluşur
        self.iste("/api/amortismanal?yil=2026", cikti)
        y, at = self.iste("/api/amortisman?yil=2026"), lambda d: [{**x, "id": 0} for x in d["demirbaslar"]]
        self.assertEqual((at(y), y["atolyeler"]), (at(a), a["atolyeler"]))
        self.iste("/api/amortismanatolye", {"ad": "YENİ ATÖLYE", "sil": True})
        self.assertEqual(len(self.iste("/api/amortisman?yil=2026")["atolyeler"]), 1)
        self.iste("/api/sil", {"tur": "demirbas", "id": y["demirbaslar"][2]["id"]})
        self.assertEqual(len(self.iste("/api/amortisman?yil=2026")["demirbaslar"]), 2)

        for x in (GOMLEK, MAKET, ISTIHKAK):
            self.assertEqual(self.iste("/api/gonderimbak", ods_yap(x))[0]["eski"], 0)
            self.iste("/api/gonderimal", ods_yap(x))
        g = self.iste("/api/gonderim")
        self.assertEqual((g["yil"], len(g["kayitlar"]), len(g["kurumlar"])), (2026, 10 + 7 + 6, 3))
        f = next(x for x in g["kayitlar"] if x["tur"] == "fatura" and x["tutar"] == 1500.5)
        self.assertEqual(self.iste("/api/gonderim", {**f, "yil": 2026, "tarih": "2026-13-01"})["kod"], 400)
        self.iste("/api/gonderim", {**f, "yil": 2026, "tarih": "2026-01-15"})
        self.assertEqual(self.iste("/api/gonderimbak", ods_yap(GOMLEK))[0]["yeni"], 0)
        self.iste("/api/gonderimal", ods_yap(GOMLEK))  # dosya yeniden yüklenince elle yazılmış fatura tarihi durur
        self.assertEqual({x["tutar"]: x["tarih"] for x in self.iste("/api/gonderim")["kayitlar"] if x["tur"] == "fatura" and x["tarih"]}, {1500.5: "2026-01-15", 10: "2026-04-03"})
        yeni = {"yil": 2026, "liste": "Maket", "tur": "gonderim", "ay": 5, "yer": "=ELLE", "urun": "TABURE", "adet": 4}
        kid = self.iste("/api/gonderim", yeni)["id"]
        self.iste("/api/gonderim", {**yeni, "id": kid, "adet": 6})
        for bozuk in ({"adet": 0}, {"yer": ""}, {"liste": "Yok"}, {"ay": 13}, {"tur": "fatura"}):
            self.assertEqual(self.iste("/api/gonderim", {**yeni, **bozuk})["kod"], 400)
        self.assertEqual([(x["eski"], x["elle"]) for x in self.iste("/api/gonderimbak", ods_yap(MAKET))], [(8, 1)])
        g, oz = self.iste("/api/gonderim"), lambda d: sorted((x["liste"], x["tur"], x["ay"], x["yer"].strip(), x["urun"], x["adet"], x["tutar"], x["iade"], x["tarih"], x["grup"], x["yeni"]) for x in d["kayitlar"])
        cikti = self.iste("/api/gonderimdisa?yil=2026", ham=True)
        self.iste("/api/gonderimal", cikti)
        self.assertEqual(oz(self.iste("/api/gonderim")), oz(g))
        self.iste("/api/sil", {"tur": "gonderim", "id": self.iste("/api/gonderim")["kayitlar"][0]["id"]})
        self.assertEqual(len(self.iste("/api/gonderim")["kayitlar"]), 23)
        self.assertIn("Amortisman takibi", self.iste("/api/gonderimbak", xlsx_yap(CETVEL))["hata"])
        # tek kayıtta üç listeden ürün ve fatura; düzenlenince ve silinince birlikte
        satir = lambda liste, urun, adet, **e: {"tur": "gonderim", "liste": liste, "yer": "ÖRNEK KİŞİ", "urun": urun, "adet": adet, **e}
        fatura = {"tur": "fatura", "liste": "İstihkak", "yer": "ÖRNEK KİŞİ", "urun": "PANTOLON, GÖMLEK, TABURE", "tutar": 750, "tarih": "2026-06-03"}
        l = [satir("İstihkak", "PANTOLON (ERKEK)", 3), satir("İstihkak", "PANTOLON (BAYAN)", 2), satir("Gömlek", "GÖMLEK", 4), satir("Maket", "TABURE", 1), fatura]
        kisi = lambda: [x for x in self.iste("/api/gonderim")["kayitlar"] if x["yer"] == "ÖRNEK KİŞİ"]
        for bozuk in ([], [{**l[0], "adet": 0}], [*l, {**fatura, "tutar": 0}], [{**l[0], "liste": "Yok"}], [{**l[0], "tur": "uretim"}], [{**l[0], "id": 1}]):
            self.assertEqual(self.iste("/api/gonderimkayit", {"yil": 2026, "ay": 6, "satirlar": bozuk})["kod"], 400)
        self.assertEqual(kisi(), [])  # yarım kayıt kalmaz
        self.iste("/api/gonderimkayit", {"yil": 2026, "ay": 6, "satirlar": l})
        k = kisi()
        self.assertEqual((len(k), len({x["grup"] for x in k}), {x["ay"] for x in k}, all(x["yeni"] for x in k)), (5, 1, {6}, True))
        self.iste("/api/gonderimkayit", {"yil": 2026, "ay": 7, "idler": [x["id"] for x in k], "satirlar": [{**k[0], "adet": 9}, k[2], k[4], satir("İstihkak", "KEP", 5)]})
        k = kisi()
        self.assertEqual((sorted((x["urun"], x["adet"], x["ay"]) for x in k), len({x["grup"] for x in k})), ([("GÖMLEK", 4, 7), ("KEP", 5, 7), ("PANTOLON (ERKEK)", 9, 7), ("PANTOLON, GÖMLEK, TABURE", 0, 7)], 1))
        self.assertEqual(self.iste("/api/gonderimbak", ods_yap(GOMLEK))[0]["yeni"], 1)
        self.iste("/api/gonderimal?koru=1", ods_yap(GOMLEK))
        self.assertEqual(len(kisi()), 4)
        kitap = openpyxl.load_workbook(io.BytesIO(cikti := self.iste("/api/gonderimdisa?yil=2026", ham=True)))
        self.assertIn("PANTOLON", [x.value for x in kitap["Ürünler"]["A"]])
        self.assertNotIn("PANTOLON (ERKEK)", [x.value for x in kitap["Ürünler"]["A"]])
        g = self.iste("/api/gonderim")
        self.iste("/api/gonderimal?koru=1", cikti)
        self.assertEqual(oz(self.iste("/api/gonderim")), oz(g))
        self.iste("/api/sil", {"tur": "gonderim", "idler": [x["id"] for x in kisi()]})
        self.assertEqual(kisi(), [])
        # ürün listesi
        ad = lambda: {(x["liste"], x["ad"]): x["cins"] for x in self.iste("/api/gonderim")["urunler"]}
        self.assertEqual((ad()["İstihkak", "PANTOLON"], ad()["İstihkak", "GOCUK"], ad()["Gömlek", "GÖMLEK"]), (True, True, False))
        self.iste("/api/gonderimurun", {"liste": "Maket", "ad": "YENİ MONT", "cins": True})
        self.assertTrue(ad()["Maket", "YENİ MONT"])
        self.assertEqual(self.iste("/api/gonderimurun", {"liste": "Maket", "ad": "yeni mont"})["kod"], 400)
        self.iste("/api/gonderimurun", {"liste": "Gömlek", "ad": "GÖMLEK", "sil": True})
        self.assertNotIn(("Gömlek", "GÖMLEK"), ad())
        self.iste("/api/gonderimurun", {"liste": "Gömlek", "ad": "GÖMLEK"})
        self.assertIn(("Gömlek", "GÖMLEK"), ad())
        self.assertFalse({"kurumlar", "amortismanatolye", "gonderimurun"} & set(self.iste("/api/durum")["ayar"]))

    def test_guncelleme(self):
        yer, inen, ic, olay = Path(GECICI.name) / "Yayin", Path(GECICI.name) / "inen", b"MZ yeni surum" * 1000, []
        yer.mkdir()

        def yaz(**ek):
            v = {"surum": "9.10", "boyut": len(ic), "sha256": guncelle.hashlib.sha256(ic).hexdigest(), "yenilikler": ["<b>x</b>"], **ek}
            (yer / "surum.json").write_text(json.dumps(v), encoding="utf-8")

        def bekle(kosul):
            son = time.time() + 10
            while not kosul() and time.time() < son:
                time.sleep(0.05)
            self.assertTrue(kosul())
        baslat = lambda: guncelle.baslat(lambda: olay.append("yedek"), lambda: olay.append("kapat"))
        (yer / guncelle.EXE).write_bytes(ic)
        yaz()
        with mock.patch.multiple(guncelle, KAYNAK=yer.as_uri() + "/", GECICI=inen, SURUM="9.9", _son_denetim=time.time()), \
                mock.patch.object(guncelle.subprocess, "Popen", lambda a, **k: olay.append(a)):
            self.assertIsNone(self.iste("/api/surum")["yeni"])
            self.assertEqual(self.iste("/api/surumbak", {})["yeni"], {"surum": "9.10", "yenilikler": ["<b>x</b>"]})
            self.assertIn("yalnız derlenmiş", self.iste("/api/guncelle", {})["hata"])
            yaz(sha256="0" * 64)
            self.assertTrue(baslat())
            bekle(lambda: guncelle.DURUM["hata"])
            self.assertIn("doğrulanamadı", guncelle.DURUM["hata"])
            self.assertEqual((olay, list(inen.iterdir())), ([], []))
            for bozuk in ({"surum": "x"}, {"boyut": -1}, {"sha256": "../"}):
                yaz(**bozuk)
                self.assertRaises(ValueError, guncelle.bilgi_al)
            (yer / "surum.json").unlink()
            self.assertIn("bakılamadı", self.iste("/api/surumbak", {})["hata"])
            yaz(surum="9.9")
            self.assertIsNone(self.iste("/api/surumbak", {})["yeni"])
            self.assertFalse(baslat())
            yaz()
            guncelle.denetle()
            self.assertTrue(baslat())
            bekle(lambda: "kapat" in olay)
            self.assertEqual((olay[0], olay[1][1], olay[2]), ("yedek", "--guncelle", "kapat"))
            self.assertEqual(Path(olay[1][0]).read_bytes(), ic)
        guncelle.DURUM.update(asama="", yeni=None, hata="")

    def test_kurulum_kayitlari_tasir(self):
        yer = Path(GECICI.name) / "Kurulum"
        eski = yer / "Masaustu" / kurulum.AD / "Veri"
        eski.mkdir(parents=True)
        with closing(sqlite3.connect(eski / "maliyet.db")) as b, b:
            b.execute("CREATE TABLE x AS SELECT 7 AS n")
        with mock.patch.object(kurulum, "DENEME", str(yer)):
            self.assertEqual(kurulum.eski_veri(), eski)
            kurulum.veriyi_kopyala(eski)
            self.assertIsNone(kurulum.eski_veri())  # kurulu programın kayıtlarının üstüne yazılmaz
            with closing(sqlite3.connect(kurulum.yerler()[0] / "Veri" / "maliyet.db")) as b:
                self.assertEqual(b.execute("SELECT n FROM x").fetchone()[0], 7)
        self.assertTrue((eski / "maliyet.db").exists())

    def test_disaridan_istek(self):
        self.assertEqual(self.iste("/api/durum", basliklar={"Origin": "http://kotu.example"})["kod"], 403)


if __name__ == "__main__":
    unittest.main()

"""Bir ayın çizelgesini formüllü Excel'e yazar: özet, her atölye için bir sayfa, malzeme dökümü."""
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as harf

import takip

ADLAR = {"ucret": "Hükümlü Ücreti", "sgk": "SGK", "yakacak": "Yakacak", "akaryakit": "Akaryakıt", "elektrik": "Elektrik", "tuketim": "Diğer Tüketim",
         "musavir": "Müşavir", "tasima": "Yük Taşıma", "digerhizmet": "Diğer Hizmet", "hizmet": "Hizmet Alımı", "amortisman": "Amortisman", "yarimamul": "Yarı Mamul"}
PARA, BAS = "#,##0.00", PatternFill("solid", fgColor="DCE6F1")


def metin(v):
    """= ile başlayan yazı formül sanılmasın."""
    return " " + v if v.startswith("=") else v


def basliklar(s, satir, adlar):
    for i, ad in enumerate(adlar, 1):
        h = s.cell(satir, i, ad)
        h.font, h.fill, h.alignment = Font(bold=True), BAS, Alignment(wrap_text=True, vertical="center")
        s.column_dimensions[harf(i)].width = 38 if i == 1 else 15
    s.freeze_panes = f"B{satir + 1}"  # hücreye dokunmadan; dokunulursa boş satır oluşur


def kaydet(k):
    for s in k:
        s.page_setup.orientation, s.page_setup.fitToWidth, s.page_setup.fitToHeight = "landscape", 1, 0
        s.sheet_properties.pageSetUpPr.fitToPage = True
    cikti = io.BytesIO()
    k.save(cikti)
    return cikti.getvalue()


def atolye_excel(a, ay):
    """Tek atölyenin dökümü. Excel'de düzeltilip geri alınabilir; okuyucu.dokum_oku bu başlıkları arar."""
    k = Workbook()
    s, m = k.active, k.create_sheet("Malzemeler")
    s.title = "Ürünler"
    s["A1"], s["A2"], s["B2"] = metin(a["ad"]), "Ay", ay
    s["A1"].font = Font(bold=True, size=14)
    s["A3"] = f"Satış fiyatları KDV {'dahil' if a['fiyatKdvli'] else 'hariç'}. Malzemeyi Malzemeler sayfasından değiştirin. Mavi başlıklı sütunlar programa geri alınır, gri olanlar hesaplanır."
    giris = ["Ürün", "Sipariş No", "Miktar", "Birim", "Satış Fiyatı", "KDV %", *ADLAR.values()]
    basliklar(s, 5, [*giris, "Malzeme", "Toplam Maliyet", "Birim Maliyet", "KDV'siz Satış", "Kâr / Zarar"])
    basliklar(m, 1, ["Ürün", "Malzeme", "Miktar", "Birim", "Birim Fiyatı", "Tutar"])
    m.column_dimensions["B"].width = 38
    gri = PatternFill("solid", fgColor="E5E7EB")
    for h in (*s[5][len(giris):], m["F1"]):
        h.fill = gri
    r = 5
    for p in a["pusulalar"]:
        r += 1
        adet = sum(x["adet"] for x in p["satislar"])
        fiyat = p["satislar"][0]["fiyat"] if len(p["satislar"]) == 1 else sum(x["adet"] * x["fiyat"] for x in p["satislar"]) / adet if adet else 0
        satir = [metin(p["urun"]), metin(p["siparis"]), adet, metin(p["birim"]), fiyat, p["kdv"], *(p["giderler"].get(g, 0) for g in ADLAR),
                 f"=SUMIF(Malzemeler!A:A,A{r},Malzemeler!F:F)", f"=SUM(G{r}:S{r})", f'=IF(C{r}>0,T{r}/C{r},"")',
                 f"=C{r}*E{r}/(1+F{r}/100)" if a["fiyatKdvli"] else f"=C{r}*E{r}", f'=IF(T{r}=0,"",V{r}-T{r})']
        for c, v in enumerate(satir, 1):
            s.cell(r, c, v)
        for x in p["kalemler"]:
            n = m.max_row + 1
            for c, v in enumerate((metin(p["urun"]), metin(x["ad"]), x["miktar"], metin(x["birim"]), x["fiyat"], f"=C{n}*E{n}"), 1):
                m.cell(n, c, v)
    s.cell(r + 1, 1, "TOPLAM")
    for c in (*range(7, 21), 22, 23):
        s.cell(r + 1, c, f"=SUM({harf(c)}6:{harf(c)}{max(r, 6)})")
    for h in s[r + 1]:
        h.font = Font(bold=True)
    for sayfa, ilk, para in ((s, 6, (5, *range(7, 24))), (m, 2, (5, 6))):
        for satir in sayfa.iter_rows(min_row=ilk):
            for h in satir:
                h.number_format = PARA if h.column in para else "General"
    return kaydet(k)


def tablo(s, bas, satirlar, para, genislik=()):
    """Başlıklı düz tablo; satırlardaki yazılar formül sanılmaz, "=" ile başlayan formüller (tuple) ayrı verilir."""
    r = s.max_row + 2 if s["A1"].value else 1
    basliklar(s, r, bas)
    for i, satir in enumerate(satirlar, r + 1):
        for c, v in enumerate(satir, 1):
            h = s.cell(i, c, v[0].format(r=i) if isinstance(v, tuple) else metin(v) if isinstance(v, str) else v)
            h.number_format = PARA if c in para else "#,##0.###" if isinstance(v, (int, float, tuple)) else "General"
    for c, g in genislik:
        s.column_dimensions[harf(c)].width = g
    return r + 1, r + len(satirlar)


def alt_toplam(s, ilk, son, sutunlar):
    s.cell(son + 1, 1, "TOPLAM")
    for c in sutunlar:
        s.cell(son + 1, c, f"=SUM({harf(c)}{ilk}:{harf(c)}{max(son, ilk)})").number_format = PARA
    for h in s[son + 1]:
        h.font = Font(bold=True)


def depo_excel(d):
    k = Workbook()
    s = k.active
    s.title = "Depo"
    s["A1"] = f"Depo listesi - {d['ayAdi']}"
    s["A1"].font = Font(bold=True, size=14)
    s["A2"] = f"{'UYAP listesinin tarihi ' + '.'.join(reversed(d['tarih'].split('-'))) + '. ' if d['tarih'] else ''}{'Ay başındaki miktar ' + d['oncekiAdi'] + ' sonunda kalandır. ' if d['oncekiAdi'] else ''}{d['ayAdi']} pusulalarında kullanılanlar düşüldü."
    ilk, son = tablo(s, ["Malzeme", "Taşınır Kodu", "Birim", "Ay Başında", "Eklenen / Çıkarılan", "Kullanılan", "Kalan", "Birim Fiyatı", "Kalan Tutar", "Kullanan Atölyeler"],
                     [[x["ad"], x["kod"], x["birim"], x["acilis"], x["giren"] - x["acilis"], x["kullanilan"], ("=D{r}+E{r}-F{r}",), x["fiyat"], ("=G{r}*H{r}",), ", ".join(f"{a}: {m:g}" for a, m in x["yerler"].items())] for x in d["satirlar"] if not x["biten"]],
                     (8, 9), ((2, 26), (10, 50)))
    alt_toplam(s, ilk, son, (9,))
    if d["olmayan"]:
        tablo(k.create_sheet("Depoda bulunmayan"), ["Malzeme", "Birim", "Kullanılan", "Tutar", "Kullanan Atölyeler"],
              [[x["ad"], x["birim"], x["miktar"], x["tutar"], ", ".join(x["yerler"])] for x in d["olmayan"]], (4,), ((5, 50),))
    return kaydet(k)


def dokum_excel(d):
    k = Workbook()
    s = k.active
    s.title = "Atölye özeti"
    s["A1"] = f"Atölyelerin malzeme kullanımı - {d['aralik']}"
    s["A1"].font = Font(bold=True, size=14)
    alt_toplam(s, *tablo(s, ["Atölye", "Malzeme Çeşidi", "Tutar"], [[a["ad"], len(a["malzemeler"]), a["tutar"]] for a in d["atolyeler"]], (3,)), (3,))
    s = k.create_sheet("Atölye dökümü")
    alt_toplam(s, *tablo(s, ["Atölye", "Malzeme", "Miktar", "Birim", "Ortalama Fiyat", "Tutar"], [[a["ad"], x["ad"], x["miktar"], x["birim"], x["tutar"] / x["miktar"], x["tutar"]] for a in d["atolyeler"] for x in a["malzemeler"]], (5, 6), ((2, 42),)), (6,))
    s = k.create_sheet("Malzeme toplamı")
    alt_toplam(s, *tablo(s, ["Malzeme", "Miktar", "Birim", "Ortalama Fiyat", "Tutar", "Kullanan Atölyeler"], [[x["ad"], x["miktar"], x["birim"], x["tutar"] / x["miktar"], x["tutar"], ", ".join(f"{a}: {m:g}" for a, m in x["yerler"].items())] for x in d["malzemeler"]], (4, 5), ((6, 60),)), (5,))
    return kaydet(k)


AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


def amortisman_excel(d):
    """İlk sayfa okumak için; “Demirbaşlar” ve “Verilen” düzeltilip programa geri alınabilir (takip.kendi_amortisman)."""
    k = Workbook()
    s = k.active
    s.title = "Aylık çizelge"
    s["A1"] = f"Aylık amortisman takibi - {d['yil']}"
    s["A1"].font = Font(bold=True, size=14)
    s["A2"] = "Kalan artıysa daha verilecek, eksiyse fazla verilmiştir."
    satirlar = []
    for a in d["atolyeler"]:
        for ad, l in (("Ayrılacak", a["plan"]), ("Verilen", a["verilen"]), ("Kalan", [p - v for p, v in zip(a["plan"], a["verilen"])])):
            satirlar.append([a["ad"], ad, *(round(x, 2) for x in l), ("=SUM(C{r}:N{r})",)])
    para = tuple(range(3, 16))
    ilk, son = tablo(s, ["Atölye", "Satır", *AYLAR, "Toplam"], satirlar, para)
    for i, ad in enumerate(("Ayrılacak", "Verilen", "Kalan"), 1):
        s.cell(son + i, 1, "TOPLAM")
        s.cell(son + i, 2, ad)
        for c in para:
            s.cell(son + i, c, f'=SUMIF($B{ilk}:$B{max(son, ilk)},"{ad}",{harf(c)}{ilk}:{harf(c)}{max(son, ilk)})').number_format = PARA
        for h in s[son + i]:
            h.font = Font(bold=True)
    s = k.create_sheet("Yıllara göre")
    adlar, satirlar = [a["ad"] for a in d["atolyeler"]], []
    for y in d["yillar"]:
        pay = [round(sum(sum(takip.plan(x, y)) for x in d["demirbaslar"] if x["atolye"] == a), 2) for a in adlar]
        v = sum(d["yillikVerilen"].get(y, {}).values())
        satirlar.append([y, *pay, round(sum(pay), 2), v or None, round(sum(pay) - v, 2) if v or y >= d["yil"] else None, round(sum(takip.kalan(x, y) for x in d["demirbaslar"] if y >= x["yil"]), 2)])
    tablo(s, ["Yıl", *adlar, "Ayrılacak", "Verilen", "Kalan", "Demirbaşların Kalan Tutarı"], satirlar, tuple(range(2, len(adlar) + 6)))
    for satir in s.iter_rows(min_row=2, max_col=1):
        satir[0].number_format = "0"
    s = k.create_sheet("Demirbaşlar")
    tablo(s, ["Atölye", "Demirbaş", "Alındığı Yıl", "Başladığı Ay", "Kaç Yıllık", "Tutar", "Yıllık Amortisman", f"{d['yil']} Payı", f"{d['yil']} Sonunda Kalan"],
          [[x["atolye"], x["ad"], x["yil"], AYLAR[x["ay"] - 1], x["omur"], x["tutar"], x["yillik"], round(sum(x["plan"]), 2), takip.kalan(x, d["yil"])] for x in d["demirbaslar"]], (6, 7, 8, 9), ((2, 42),))
    for satir in s.iter_rows(min_row=2, min_col=3, max_col=3):
        satir[0].number_format = "0"
    tablo(k.create_sheet("Verilen"), ["Verilen", *AYLAR], [[a["ad"], *(x or None for x in a["verilen"])] for a in d["atolyeler"]], tuple(range(2, 14)))
    return kaydet(k)


def gonderim_excel(d):
    """Her listenin yer çizelgesi, ürün toplamları, faturalar; “Kayıtlar” düzeltilip programa geri alınabilir (takip.kendi_gonderim)."""
    k = Workbook()
    s = k.active
    s.title = "Ürünler"
    s["A1"] = f"Gönderim takibi - {d['yil']}"
    s["A1"].font = Font(bold=True, size=14)
    ay = lambda x: AYLAR[x["ay"] - 1] if x["ay"] else ""
    gunyaz = lambda x: ".".join(reversed(x["tarih"].split("-"))) or None
    gonderim = [{**x, "urun": takip.urun_adi(x["urun"])} for x in d["kayitlar"] if x["tur"] == "gonderim"]  # erkek ve bayan ayrımı yalnız “Kayıtlar”da durur
    urunler = {}
    for x in gonderim:
        l = urunler.setdefault((x["liste"], x["urun"]), [0] * 13)
        l[x["ay"]] += x["adet"]
    tablo(s, ["Ürün", "Liste", *AYLAR, "Ayı yazılmayan", "Toplam"], [[u, liste, *(m or None for m in l[1:]), l[0] or None, ("=SUM(C{r}:O{r})",)] for (liste, u), l in urunler.items()], ())
    for liste in d["listeler"]:
        kayitlar = [x for x in gonderim if x["liste"] == liste]
        if not kayitlar:
            continue
        adlar, yerler = list(dict.fromkeys(x["urun"] for x in kayitlar)), {}
        for x in kayitlar:
            y = yerler.setdefault(takip.sade(x["yer"]), (x["yer"], {}))[1]
            y[x["urun"]] = y.get(x["urun"], 0) + x["adet"]
        s = k.create_sheet(liste)
        ilk, son = tablo(s, ["Yer", *adlar, "Toplam"], [[ad, *(y.get(u) for u in adlar), (f"=SUM(B{{r}}:{harf(len(adlar) + 1)}{{r}})",)] for ad, y in yerler.values()], (), ((1, 48),))
        alt_toplam(s, ilk, son, range(2, len(adlar) + 3))
        for h in s[son + 1]:
            h.number_format = "#,##0.###"
    faturalar = [x for x in d["kayitlar"] if x["tur"] == "fatura"]
    if faturalar:
        tablo(k.create_sheet("Faturalar"), ["Yer", "Liste", "Ay", "Ürün", "Tutar", "İade", "Tarih"], [[x["yer"], x["liste"], ay(x), x["urun"], x["tutar"], "İade" if x["iade"] else None, gunyaz(x)] for x in faturalar], (5,), ((1, 48), (4, 28)))
    s = k.create_sheet(f"Kayıtlar {d['yil']}")
    tablo(s, ["Liste", "Kayıt", "Ay", "Yer", "Ürün", "Adet", "Tutar", "İade", "Tarih", "Kayıt No", "Elle"],
          [[x["liste"], takip.TURLER[x["tur"]], ay(x), x["yer"], x["urun"], x["adet"] or None, x["tutar"] or None, "İade" if x["iade"] else None, gunyaz(x), x["grup"] or None, "Elle" if x["yeni"] else None] for x in d["kayitlar"]], (7,), ((1, 14), (4, 48), (5, 28)))
    s.auto_filter.ref = s.dimensions
    return kaydet(k)


def excel(d):
    k = Workbook()
    oz, adlar = k.active, {"Çizelge", "Malzemeler"}
    oz.title = "Çizelge"
    oz["A1"] = f"İşyurdu atölyeleri maliyet çizelgesi - {d['ad']}"
    oz["A1"].font = Font(bold=True, size=14)
    oz["A2"] = "Maliyeti yazılmamış ürünlerin satışı toplamlara ve kâra katılmaz; ayrı sütunda gösterilir."
    basliklar(oz, 4, ["Atölye", "Malzeme", *ADLAR.values(), "Toplam Maliyet", "KDV'siz Satış", "Kâr / Zarar", "Maliyetsiz Satış"])
    for a in d["atolyeler"]:
        ad = temel = re.sub(r"[\[\]:*?/\\']", " ", a["ad"].replace(" ATÖLYESİ", "")).strip()[:28] or "Atölye"
        n = 2
        while ad in adlar:
            ad, n = f"{temel[:25]} {n}", n + 1
        adlar.add(ad)
        s = k.create_sheet(ad)
        s["A1"] = metin(a["ad"])
        s["A1"].font = Font(bold=True, size=14)
        s["A2"] = "Satış fiyatları KDV " + ("dahil" if a["fiyatKdvli"] else "hariç")
        basliklar(s, 4, ["Ürün / Hizmet", "Malzeme", *ADLAR.values(), "Toplam Maliyet", "Miktar", "Birim", "Birim Maliyet", "Satış Tutarı", "KDV %", "KDV'siz Satış", "Kâr / Zarar"])
        r = 4
        for p in a["pusulalar"]:
            r += 1
            s.cell(r, 1, metin(p["urun"]))
            s.cell(r, 2, sum(x["miktar"] * x["fiyat"] for x in p["kalemler"]))
            for i, g in enumerate(ADLAR, 3):
                s.cell(r, i, p["giderler"].get(g, 0))
            s.cell(r, 15, f"=SUM(B{r}:N{r})")
            s.cell(r, 16, sum(x["adet"] for x in p["satislar"]))
            s.cell(r, 17, metin(p["birim"]))
            s.cell(r, 18, f'=IF(P{r}>0,O{r}/P{r},"")' if a["tur"] == "mal" else "")
            s.cell(r, 19, sum(x["adet"] * x["fiyat"] for x in p["satislar"]))
            s.cell(r, 20, p["kdv"])
            s.cell(r, 21, f"=S{r}/(1+T{r}/100)" if a["fiyatKdvli"] else f"=S{r}")
            s.cell(r, 22, f'=IF(O{r}=0,"",U{r}-O{r})')
        son = max(r, 5)
        s.cell(son + 1, 1, "TOPLAM")
        for c in (*range(2, 16), 21, 22):
            s.cell(son + 1, c, f"=SUM({harf(c)}5:{harf(c)}{son})")
        for h in s[son + 1]:
            h.font = Font(bold=True)
        ref = "'" + ad + "'!"
        o = oz.max_row + 1
        oz.cell(o, 1, metin(a["ad"]))
        for c in range(2, 16):
            oz.cell(o, c, f"={ref}{harf(c)}{son + 1}")
        oz.cell(o, 16, f'=SUMIF({ref}O5:O{son},">0",{ref}U5:U{son})')
        oz.cell(o, 17, f"=P{o}-O{o}")
        oz.cell(o, 18, f"={ref}U{son + 1}-P{o}")
    son = oz.max_row
    if son > 4:
        oz.cell(son + 1, 1, "TOPLAM")
        for c in range(2, 19):
            oz.cell(son + 1, c, f"=SUM({harf(c)}5:{harf(c)}{son})")
        for h in oz[son + 1]:
            h.font = Font(bold=True)
    m = k.create_sheet("Malzemeler")
    basliklar(m, 1, ["Malzeme", "Atölye", "Ürün / Hizmet", "Miktar", "Birim", "Birim Fiyatı", "Tutar"])
    m.column_dimensions["B"].width = m.column_dimensions["C"].width = 34
    for a in d["atolyeler"]:
        for p in a["pusulalar"]:
            for x in p["kalemler"]:
                r = m.max_row + 1
                for c, v in enumerate((metin(x["ad"]), metin(a["ad"]), metin(p["urun"]), x["miktar"], metin(x["birim"]), x["fiyat"], f"=D{r}*F{r}"), 1):
                    m.cell(r, c, v)
    m.auto_filter.ref = m.dimensions
    for s in k:
        for satir in s.iter_rows(min_row=2, min_col=2):
            for h in satir:
                h.number_format = PARA
    return kaydet(k)

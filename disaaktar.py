"""Bir ayın çizelgesini formüllü Excel'e yazar: özet, her atölye için bir sayfa, malzeme dökümü."""
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as harf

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

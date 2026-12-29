"""Amortisman ve gönderim takibi: kurumun kendi cetvellerini okur, aylık amortismanı hesaplar. Kayıt değiştirmez.

Cetveller elle tutulduğu için satır ve sütun yerleri başlıklardan bulunur; dosyadaki toplamı tutmayan bölüm uyarı olarak döner.
"""
import re

from okuyucu import OkumaHatasi, gun, sade, sayi, yazi

AYLAR = ("ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim", "kasim", "aralik")
LISTELER = ("İstihkak", "Gömlek", "Maket")
MAKET_ADI = {"orta gemi": "ORTA BOY GEMİ", "6 kisilik masa": "6 KİŞİLİK PİKNİK MASASI"}  # aynı ürün aydan aya kısa yazılmış
YERSIZ = "YER YAZILMAMIŞ"
TEMEL_URUN = (("İstihkak", "PANTOLON", True), ("İstihkak", "GOCUK", True), ("İstihkak", "KEP", False))  # liste, ürün, erkek ve bayan ayrı mı


def urun_adi(u):
    """"PANTOLON (ERKEK)" ile "PANTOLON (BAYAN)" ayrı girilir, ürün olarak ikisi de PANTOLON'dur."""
    return re.sub(r"\s*\((ERKEK|BAYAN)\)$", "", u)


def tl(x):
    return f"{x:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def ay_sutunlari(s, r, ilk=1, son=10 ** 6):
    """Satırdaki ay adları: {sütun: ay}."""
    return {c: AYLAR.index(sade(v)) + 1 for (r2, c), v in s.h.items() if r2 == r and ilk <= c <= son and isinstance(v, str) and sade(v) in AYLAR}


def say(s, r, c):
    v = s.h.get((r, c))
    return v if isinstance(v, float) else sayi(v) if yazi(v) else None


def yil_bul(*yazilar):
    return next((int(m[0]) for y in yazilar if (m := re.search(r"20\d\d", f"{y:g}" if isinstance(y, float) else str(y or "")))), None)


# ---------- amortisman ----------

def anahtar(ad):
    """"Açık Çay Ocağı Atölyesi" ile "AÇIK CİK ÇAYOCAĞI ATÖLYESİ" aynı atölyedir."""
    k = "".join(x for x in re.findall(r"\w+", sade(ad)) if x not in ("atolyesi", "atolye", "cik"))
    return k.replace("konfeksiyon", "tekstil")


def atolye_esle(ad, adlar):
    """Cetveldeki atölyenin programdaki adı; tek bir aday yoksa cetveldeki ad kalır."""
    k = anahtar(ad)
    tam = [x for x in adlar if anahtar(x) == k]
    yakin = tam or [x for x in adlar if k and (anahtar(x).startswith(k) or k.startswith(anahtar(x)))]
    return yakin[0] if len(yakin) == 1 or tam else ad


def plan(d, yil):
    """Demirbaşın o yıl her ay ayrılacak amortismanı. Alındığı yılın payı, başladığı aydan aralığa bölünür."""
    if not d["yil"] <= yil < d["yil"] + d["omur"]:
        return [0] * 12
    ilk = d["ay"] if yil == d["yil"] else 1
    return [d["yillik"] / (13 - ilk) if a >= ilk else 0 for a in range(1, 13)]


def kalan(d, yil):
    """Demirbaşın yıl sonunda amortismana ayrılmamış tutarı."""
    x = round(d["tutar"] - d["yillik"] * min(max(yil - d["yil"] + 1, 0), d["omur"]), 2)
    return 0 if abs(x) < 1 and yil >= d["yil"] + d["omur"] - 1 else x  # son yılda kuruş yuvarlaması artmasın


def amortisman(demirbaslar, verilen, pusula, yil, ek=()):
    """Yılın çizelgesi. verilen: {(atölye, ay): tutar}; pusula: aynı biçimde, pusulalarda yazan amortisman; ek: demirbaşı olmayan atölyeler."""
    adlar = list(dict.fromkeys([d["atolye"] for d in demirbaslar] + [a for a, _ in verilen] + list(ek)))
    satirlar = [{**d, "plan": plan(d, yil)} for d in demirbaslar]
    yazan = {}
    for (a, ay), t in pusula.items():
        k = atolye_esle(a, adlar), ay
        yazan[k] = yazan.get(k, 0) + t
    return {"demirbaslar": satirlar, "atolyeler": [
        {"ad": a, "plan": [sum(d["plan"][m] for d in satirlar if d["atolye"] == a) for m in range(12)], "verilen": [verilen.get((a, m), 0) for m in range(1, 13)],
         "pusula": [yazan.get((a, m)) for m in range(1, 13)]} for a in adlar]}


def duz_tablo(kitap, *basliklar):
    """Programın kendi Excel'e aktardığı düz tablo: başlıkları tutan sayfa ve satırları."""
    for s in kitap:
        for r in range(1, min(s.son, 10) + 1):
            c = {sade(v): c for (r2, c), v in s.h.items() if r2 == r and isinstance(v, str)}
            if all(b in c for b in basliklar):
                return s, [{b: s.h.get((q, c[b])) for b in c} for q in range(r + 1, s.son + 1)]
    return None


DEMIRBAS_BASLIK = ("atolye", "demirbas", "alindigi yil", "basladigi ay", "kac yillik", "tutar", "yillik amortisman")


def kendi_amortisman(kitap):
    satirlar, demirbaslar, uyarilar = duz_tablo(kitap, *DEMIRBAS_BASLIK)[1], [], []
    for i, x in enumerate(satirlar, 1):
        d = [x[b] for b in DEMIRBAS_BASLIK]
        if not yazi(d[1]):
            continue
        alis, omur, tutar, yillik = (sayi(d[k]) for k in (2, 4, 5, 6))
        if not yazi(d[0]) or not alis or not omur or not tutar:
            uyarilar.append(f"“{yazi(d[1])}” alınamadı: atölyesi, alındığı yıl, kaç yıllık olduğu ve tutarı yazılmalı.")
            continue
        ay = AYLAR.index(sade(d[3])) + 1 if sade(d[3]) in AYLAR else 1
        demirbaslar.append({"atolye": yazi(d[0]), "ad": yazi(d[1]), "yil": int(alis), "omur": max(1, int(omur)), "tutar": round(tutar, 2), "yillik": round(tutar / omur if yillik is None else yillik, 2), "ay": ay})
    v = duz_tablo(kitap, "verilen", *AYLAR)
    verilen = [{"atolye": yazi(x["verilen"]), "ay": m, "tutar": round(t, 2)} for x in (v[1] if v else ()) if yazi(x["verilen"]) and sade(x["verilen"]) != "toplam" for m, ay in enumerate(AYLAR, 1) if (t := sayi(x[ay]))]
    if not demirbaslar:
        raise OkumaHatasi("Amortisman dosyasında demirbaş bulunamadı.")
    return {"demirbaslar": demirbaslar, "verilen": verilen, "uyarilar": uyarilar}


def amortisman_mu(kitap):
    return bool(duz_tablo(kitap, *DEMIRBAS_BASLIK)) or cetvel_mu(kitap)


def cetvel_mu(kitap):
    return any(s.bul(lambda t: t == "demirbas adi") and s.bul(lambda t: t == "aylik amortisman tutari") for s in kitap)


def amortisman_oku(kitap, yil):
    """Demirbaş amortisman cetveli: {demirbaslar, verilen: [{atolye, ay, tutar}], uyarilar}."""
    if not amortisman_mu(kitap):
        raise OkumaHatasi("Bu dosya amortisman takip cetveli değil. İçinde “Demirbaş Adı” ve “Aylık Amortisman Tutarı” başlıkları olmalı.")
    if not cetvel_mu(kitap):
        return kendi_amortisman(kitap)
    s = next(s for s in kitap if cetvel_mu([s]))
    yer = {}
    for k, ad in (("atolye", "atolye adi"), ("ad", "demirbas adi"), ("tutar", "toplam miktar"), ("yillik", "yillik amortisman tutari"), ("aylik", "aylik amortisman tutari"),
                  ("yil", "hangi yil alindigi"), ("omur", "kac yillik amortisman"), ("etiket", "verilen amortisman")):
        b = s.bul(lambda t: t == ad)
        if not b:
            raise OkumaHatasi(f"Amortisman cetvelinde “{ad}” başlığı bulunamadı.")
        yer[k] = b
    c = {k: b[1] for k, b in yer.items()}
    demirbaslar, verilen, uyarilar, atolye, aylar, kisim, bas = [], {}, [], None, {}, {}, 0
    for r in range(yer["ad"][0] + 1, s.son + 1):
        if a := yazi(s.h.get((r, c["atolye"]))):
            atolye, bas = a, len(demirbaslar)
        ad, etiket = yazi(s.h.get((r, c["ad"]))), sade(yazi(s.h.get((r, c["etiket"]))))
        if sade(ad) == "genel toplam":
            break
        if etiket == "verilen amortisman":
            aylar, kisim = ay_sutunlari(s, r, c["etiket"] + 1), {}
        elif re.match(r"verilen \d", etiket):
            for sut, ay in aylar.items():
                kisim[ay] = kisim.get(ay, 0) + (say(s, r, sut) or 0)
        elif etiket == "toplam verilen amortisman":
            for sut, ay in aylar.items():
                t = round(kisim.get(ay, 0), 2)
                if t:
                    verilen[atolye, ay] = t
                if (x := say(s, r, sut)) is not None and abs(x - t) > 0.011:
                    uyarilar.append(f"{atolye}, {ay}. ay: verilenlerin toplamı {tl(t)}, dosyada yazan {tl(x)}. Satırların toplamı alınır.")
        if sade(ad).endswith("toplam tutari"):
            t = sum(d["tutar"] for d in demirbaslar[bas:])
            if (x := say(s, r, c["tutar"])) is not None and abs(x - t) > 0.011:
                uyarilar.append(f"{atolye}: demirbaşların toplamı {tl(t)}, dosyada yazan {tl(x)}.")
        elif ad:
            tutar, yillik, aylik, alis, omur = (say(s, r, c[k]) for k in ("tutar", "yillik", "aylik", "yil", "omur"))
            if not atolye or not tutar or not alis or not 1990 <= alis <= 2100 or not omur or omur < 1:
                uyarilar.append(f"{r}. satır alınamadı: “{ad}”. Tutarı, alındığı yıl ve kaç yıllık olduğu yazılmalı.")
                continue
            yillik, ay = tutar / omur if yillik is None else yillik, 1
            if alis == yil and yillik and aylik:  # yıllık tutar kaça bölündüyse yıl sonuna o kadar ay kalmıştır
                n = yillik / aylik
                if abs(n - round(n)) < 0.02 and 1 <= round(n) <= 12:
                    ay = 13 - round(n)
                else:
                    uyarilar.append(f"{ad}: yıllık tutarın kaç aya bölündüğü anlaşılamadı, ocaktan başlatılır.")
            demirbaslar.append({"atolye": atolye, "ad": ad, "yil": int(alis), "omur": int(omur), "tutar": round(tutar, 2), "yillik": round(yillik, 2), "ay": ay})
    if not demirbaslar:
        raise OkumaHatasi("Amortisman cetvelinde demirbaş bulunamadı.")
    return {"demirbaslar": demirbaslar, "verilen": [{"atolye": a, "ay": m, "tutar": t} for (a, m), t in verilen.items()], "uyarilar": uyarilar}


# ---------- gönderim ----------

def kayit(tur, ay, yer, urun, adet=0, tutar=0, iade=False, tarih="", grup="", yeni=False):
    """tarih: faturanın günü (yıl-ay-gün); kurumun dosyalarında çoğu zaman yalnız ay vardır.
    grup: birlikte girilen ürünlerin ve faturanın ortak numarası; yeni: dosyadan gelmedi, elle eklendi."""
    return {"tur": tur, "ay": ay, "yer": yer, "urun": urun, "adet": adet, "tutar": round(tutar, 2), "iade": iade, "tarih": tarih, "grup": grup, "yeni": yeni}


def tarih_mi(v, yil):
    """Tutarla karışmasın: sayı olarak gelen tarih tam gün ve listenin yılında ya da ertesi yılda olmalı."""
    t = gun(v)
    return t if t and (isinstance(v, str) or v == int(v) and yil and int(t[:4]) in (yil, yil + 1)) else ""


def toplam_denetle(uyarilar, ad, bizim, dosya):
    if dosya is not None and abs(bizim - dosya) > 0.011:
        uyarilar.append(f"{ad}: satırların toplamı {tl(bizim)}, dosyada yazan {tl(dosya)}. Satırların toplamı alınır.")


def gomlek_mu(s):
    return bool(s.bul(lambda t: "gomlek giden yerler" in t, "A"))


def gomlek_oku(s):
    """Gömlek, şapka, keten gömlek, kravat bölümleri: yer x ay adetleri; sağda aylara göre faturalar, altta üretilen adetler."""
    l, uyarilar, yil = [], [], yil_bul(s.h.get((1, 1)), s.ad)
    for r in range(2, s.son + 1):
        aylar, baslik = ay_sutunlari(s, r, 2, 13), yazi(s.h.get((r - 1, 1)))
        if len(aylar) < 12 or not baslik or sade(baslik) == "toplam":
            continue
        urun = " ".join(re.sub(r"20\d\d|%\s*\d+|/|\b(YILI|GİDEN|YERLER|SATIŞ)\b", " ", baslik).split()) or "ÜRÜN"
        toplam, bitti, uretim = {}, False, False
        for q in range(r + 1, s.son + 1):
            ad = yazi(s.h.get((q, 1)))
            if len(ay_sutunlari(s, q + 1, 2, 13)) == 12 and sade(ad) != "toplam":
                break
            uretim = bitti and bool(ad) and (uretim or sade(ad).startswith("uretilen"))
            if sade(ad) == "toplam" and not bitti:
                for c, ay in aylar.items():
                    toplam_denetle(uyarilar, f"{urun}, {ay}. ay", toplam.get(ay, 0), say(s, q, c))
                bitti = True
            elif not bitti or uretim:
                for c, ay in sorted(aylar.items()):
                    m = say(s, q, c)
                    if uretim and yazi(s.h.get((q, c))):  # yanındaki fiyat hesabı başlıyor; sonrası adet değil
                        break
                    if m and uretim:
                        l.append(kayit("uretim", ay, "", re.sub(r"(?i)^üretilen\s+", "", ad), m))
                    elif m:
                        l.append(kayit("gonderim", ay, ad or YERSIZ, urun, m))
                        toplam[ay] = toplam.get(ay, 0) + m
    fatura = min((c for (r, c), v in s.h.items() if c > 13 and isinstance(v, str) and sade(v) in AYLAR and yazi(s.h.get((r, c + 1)))), default=None)
    ay = 0
    for r in range(1, s.son + 1) if fatura else ():
        if sade(yazi(s.h.get((r, fatura)))) in AYLAR:
            ay = AYLAR.index(sade(s.h[r, fatura])) + 1
        yer, t = yazi(s.h.get((r, fatura + 1))), next(((c, s.h[r, c]) for c in range(fatura + 2, fatura + 5) if isinstance(s.h.get((r, c)), float)), None)
        if ay and yer and t:
            ham = [s.h.get((r, c)) for c in range(t[0] + 1, t[0] + 6)]
            tarih = next((g for v in ham if (g := tarih_mi(v, yil))), "")
            ek = [yazi(v) for v in ham[:4] if not tarih_mi(v, yil)]
            l.append(kayit("fatura", ay, yer, next((x for x in ek if x and sade(x) != "iade"), ""), tutar=t[1], iade=any(sade(x) == "iade" for x in ek), tarih=tarih))
    return l, uyarilar


def maket_mu(s):
    return bool(s.bul(lambda t: t == "adi soyadi", "A") and s.bul(lambda t: "gemi" in t.split()))


def maket_oku(s):
    """Yarım yıllık iki bölüm: üstte aylar, altında iki satıra bölünmüş ürün adları; toplamın altında faturalar."""
    l, uyarilar, baslar = [], [], [r for r in range(1, s.son + 1) if sade(yazi(s.h.get((r, 1)))) == "adi soyadi"]
    for r, son in zip(baslar, [*baslar[1:], s.son + 1]):
        ayler, urunler, ay = {}, {}, 0
        bas = ay_sutunlari(s, r, 2)
        for c in range(2, max((c for q, c in s.h if r <= q <= r + 2), default=1) + 1):
            ay = bas.get(c, ay)
            ayler[c] = ay
            if ad := " ".join(x for q in (r + 1, r + 2) if (x := yazi(s.h.get((q, c))))):
                urunler[c] = MAKET_ADI.get(sade(ad), ad)
        toplam, bitti, dolu = {}, 0, r + 2
        for q in range(r + 3, son):
            satir = {c: v for (q2, c), v in s.h.items() if q2 == q and (isinstance(v, float) or yazi(v))}
            if not satir:
                continue
            if bitti and q - dolu > 3:  # arada büyük boşluk varsa altındakiler liste değil, ayrı hesaplardır
                break
            dolu, ad = q, yazi(satir.get(1))
            if not bitti and not ad:
                bitti = q
                for c, u in urunler.items():
                    toplam_denetle(uyarilar, f"{u}, {ayler[c]}. ay", toplam.get(c, 0), say(s, q, c))
            elif not bitti:
                for c, m in satir.items():
                    if c == 1 or not isinstance(m, float) or not m:
                        continue
                    if c not in urunler or not ayler[c]:
                        uyarilar.append(f"{ad}: {m:g} adedin ürünü yazılmamış, alınmadı.")
                        continue
                    l.append(kayit("gonderim", ayler[c], ad, urunler[c], m))
                    toplam[c] = toplam.get(c, 0) + m
            else:
                yer = None
                for c, v in sorted(satir.items()):
                    if isinstance(v, str):
                        yer = c, yazi(v)
                    elif v:
                        a = ayler.get(yer[0] if yer and c - yer[0] <= 4 else c, 0)
                        if not yer or c - yer[0] > 4:
                            uyarilar.append(f"{tl(v)} TL'lik faturanın yeri yazılmamış; “{YERSIZ}” olarak alınır.")
                        l.append(kayit("fatura", a, yer[1] if yer and c - yer[0] <= 4 else YERSIZ, "MAKET", tutar=v))
                        yer = None
    return l, uyarilar


def istihkak_mu(kitap):
    return any(s.bul(lambda t: "cezaevlerine gonderilen istihkak" in t) for s in kitap)


def istihkak_oku(kitap):
    """Kurumlara giden pantolon, kep, gocuk. Adetler yıllıktır; ay, kurumun faturasından bulunur."""
    s = next(s for s in kitap if istihkak_mu([s]))
    b = s.bul(lambda t: t == "kurum adi", "A")
    kep = next((c for c in range(2, 12) if b and sade(yazi(s.h.get((b[0] - 1, c)))) == "kep"), None)
    cins = [c for c in range(2, 12) if b and sade(yazi(s.h.get((b[0], c)))) in ("erkek", "bayan", "kadin")]
    if not kep or len(cins) != 4:
        raise OkumaHatasi("İstihkak listesinin başlıkları tanınmadı (pantolon, kep, gocuk).")
    urunler = dict(zip([*cins[:2], kep, *cins[2:]], ("PANTOLON (ERKEK)", "PANTOLON (BAYAN)", "KEP", "GOCUK (ERKEK)", "GOCUK (BAYAN)")))
    uyarilar, l, kurumlar, aylar = [], [], [], {}
    f = next((x for x in kitap if x.bul(lambda t: t == "fatura kesilen kurumlar", "A")), None)
    if f:
        r0 = f.bul(lambda t: t == "fatura kesilen kurumlar", "A")[0]
        sut, toplam = ay_sutunlari(f, r0 - 1, 2, 13), 0
        for r in range(r0 + 1, f.son + 1):
            ad = yazi(f.h.get((r, 1)))
            if sade(ad) == "toplam tutar":
                toplam_denetle(uyarilar, "İstihkak faturaları", toplam, sum(say(f, r, c) or 0 for c in sut))
                break
            for c, ay in sut.items() if ad else ():
                if t := say(f, r, c):
                    l.append(kayit("fatura", ay, ad, "İSTİHKAK", tutar=t))
                    aylar.setdefault(sade(ad), set()).add(ay)
                    toplam += t
    toplam = {}
    for r in range(b[0] + 1, s.son + 1):
        ad = yazi(s.h.get((r, 1)))
        if sade(ad) == "adet toplami":
            for c, u in urunler.items():
                toplam_denetle(uyarilar, u, toplam.get(c, 0), say(s, r, c))
            break
        if not ad:
            continue
        kurumlar.append(ad)
        ay = aylar.get(sade(ad), ())
        for c, u in urunler.items():
            if m := say(s, r, c):
                l.append(kayit("gonderim", next(iter(ay)) if len(ay) == 1 else 0, ad, u, m))
                toplam[c] = toplam.get(c, 0) + m
    if aysiz := len({x["yer"] for x in l if not x["ay"]}):
        uyarilar.append(f"{aysiz} kurumun adetlerinin ayı faturasından bulunamadı; ay boş kalır, sonradan yazabilirsiniz.")
    return l, uyarilar, kurumlar


KAYIT_BASLIK = ("liste", "kayit", "ay", "yer", "urun", "adet", "tutar")
TURLER = {"gonderim": "Gönderim", "fatura": "Fatura", "uretim": "Üretim"}


def kendi_gonderim(kitap, yil):
    s, satirlar = duz_tablo(kitap, *KAYIT_BASLIK)
    gruplar, uyarilar = {}, []
    for x in satirlar:
        liste, tur = next((l for l in LISTELER if sade(l) == sade(x["liste"])), None), next((k for k, ad in TURLER.items() if sade(ad) == sade(x["kayit"])), None)
        if not liste or not tur:
            if yazi(x["yer"]):
                uyarilar.append(f"{yazi(x['yer'])}: liste ya da kayıt türü tanınmadı, alınmadı.")
            continue
        ay = AYLAR.index(sade(x["ay"])) + 1 if sade(x["ay"]) in AYLAR else 0
        gruplar.setdefault(liste, []).append(kayit(tur, ay, yazi(x["yer"]), yazi(x["urun"]), sayi(x["adet"]) or 0, sayi(x["tutar"]) or 0, bool(yazi(x.get("iade"))), gun(x.get("tarih")), yazi(x.get("kayit no")), bool(yazi(x.get("elle")))))
    if not gruplar:
        raise OkumaHatasi("Dosyada gönderim bulunamadı.")
    return [{"liste": l, "yil": yil_bul(s.ad) or yil, "kayitlar": k, "kurumlar": [], "uyarilar": uyarilar, "kendi": True} for l, k in gruplar.items()]


def gonderim_oku(kitap, yil=None):
    """Üç gönderim listesinden hangisiyse onu okur: [{liste, yil, kayitlar, kurumlar, uyarilar}]."""
    kurumlar = []
    if duz_tablo(kitap, *KAYIT_BASLIK):
        return kendi_gonderim(kitap, yil)
    if istihkak_mu(kitap):
        s = next(s for s in kitap if istihkak_mu([s]))
        liste, (l, uyarilar, kurumlar) = "İstihkak", istihkak_oku(kitap)
    elif s := next((s for s in kitap if gomlek_mu(s)), None):
        liste, (l, uyarilar) = "Gömlek", gomlek_oku(s)
    elif s := next((s for s in kitap if maket_mu(s)), None):
        liste, (l, uyarilar) = "Maket", maket_oku(s)
    elif amortisman_mu(kitap):
        raise OkumaHatasi("Bu, amortisman cetveli. Amortisman takibi sayfasından yükleyin.")
    else:
        raise OkumaHatasi("Bu dosya istihkak, gömlek ya da maket gönderim listesi değil.")
    yil = yil_bul(s.h.get((1, 1)), s.ad) or yil
    if not l:
        raise OkumaHatasi("Dosyada gönderim bulunamadı.")
    return [{"liste": liste, "yil": yil, "kayitlar": l, "kurumlar": kurumlar, "uyarilar": uyarilar}]

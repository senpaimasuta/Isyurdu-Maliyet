"""İşyurdu Maliyet: yerel sunucu ve kayıtlar. Yalnız 127.0.0.1 üzerinde çalışır; kayıtlar yandaki Veri klasöründedir."""
import json
import math
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import traceback
from contextlib import closing
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import depo
import disaaktar
import guncelle
import okuyucu
import pencere
import takip

UYGULAMA, SURUM = "isyurdu-maliyet", guncelle.SURUM
KAYNAK = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "web"
KOK = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
VERI = Path(os.environ.get("MALIYET_VERI") or KOK / "Veri")
YEDEKLER = VERI / "Yedekler"
EN_BUYUK = 50 * 1024 * 1024
GIDERLER = tuple(a for _, a in okuyucu.GIDER_ESLE if a != "malzeme")
GIDERLER = tuple(dict.fromkeys(GIDERLER))
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
SEMA = """
CREATE TABLE IF NOT EXISTS donem (id INTEGER PRIMARY KEY AUTOINCREMENT, ay TEXT NOT NULL UNIQUE, tarih TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS atolye (id INTEGER PRIMARY KEY AUTOINCREMENT, donem_id INTEGER NOT NULL REFERENCES donem(id) ON DELETE CASCADE,
  sira INTEGER NOT NULL DEFAULT 0, veri TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pusula (id INTEGER PRIMARY KEY AUTOINCREMENT, atolye_id INTEGER NOT NULL REFERENCES atolye(id) ON DELETE CASCADE,
  sira INTEGER NOT NULL DEFAULT 0, veri TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ayar (anahtar TEXT PRIMARY KEY, deger TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS depo (id INTEGER PRIMARY KEY AUTOINCREMENT, sira INTEGER NOT NULL DEFAULT 0, veri TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS demirbas (id INTEGER PRIMARY KEY AUTOINCREMENT, sira INTEGER NOT NULL DEFAULT 0, veri TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS verilen (yil INTEGER NOT NULL, atolye TEXT NOT NULL, ay INTEGER NOT NULL, tutar REAL NOT NULL, PRIMARY KEY (yil, atolye, ay));
CREATE TABLE IF NOT EXISTS gonderim (id INTEGER PRIMARY KEY AUTOINCREMENT, yil INTEGER NOT NULL, liste TEXT NOT NULL, veri TEXT NOT NULL);
"""
UNVANLAR = ("İşyurdu Müdürü", "İşyurdu Müdür V.")
KILIT = threading.RLock()


class Hata(Exception):
    """Kullanıcıya olduğu gibi gösterilecek hata."""


def baglan(yol=None):
    b = sqlite3.connect(yol or VERI / "maliyet.db", timeout=10)
    b.row_factory = sqlite3.Row
    b.execute("PRAGMA foreign_keys = ON")
    return b


def yedekle(ad):
    hedef = YEDEKLER / f"{ad}.db"
    with closing(baglan()) as b, closing(sqlite3.connect(hedef)) as h:
        b.backup(h)
    return hedef


def an():
    return f"{datetime.now():%Y-%m-%d-%H%M%S-%f}"[:-3]


def yukselt():
    """Eksik tabloları açar. Eski kayıtlardaki hizmet atölyelerini bir kez ürün düzenine çevirir; önce yedek alır."""
    with closing(baglan()) as b, b:
        b.executescript(SEMA)
        surum = b.execute("PRAGMA user_version").fetchone()[0]
        if surum < 2:  # 2.2 ve öncesi düşümü listenin ayından başlatıyordu; pusulalar daha eskiyse hiçbir şey düşmüyordu
            bilgi, son = depo_bilgi(b), son_ay(b)
            if son and bilgi["baslangic"] > son and b.execute("SELECT 1 FROM ayar WHERE anahtar='depo'").fetchone():
                depo_bilgi_yaz(b, {**bilgi, "baslangic": son})
            b.execute("PRAGMA user_version=2")
        if surum >= 1:
            return
        hizmet = [(x, v) for x in b.execute("SELECT * FROM atolye ORDER BY donem_id, sira, id").fetchall() if (v := json.loads(x["veri"]))["tur"] == "hizmet"]
        if hizmet:
            yedekle(f"urun-duzeni-oncesi-{an()}")
        sirada = {}
        for x, v in hizmet:
            ps = [json.loads(p["veri"]) for p in b.execute("SELECT * FROM pusula WHERE atolye_id=? ORDER BY sira, id", (x["id"],))]
            a = okuyucu.urunlere_ayir({**v, "pusulalar": ps}, sirada.get(x["donem_id"], 1))
            ps = a.pop("pusulalar")
            sirada[x["donem_id"]] = sirada.get(x["donem_id"], 1) + len(ps)
            b.execute("UPDATE atolye SET veri=? WHERE id=?", (yaz(a), x["id"]))
            b.execute("DELETE FROM pusula WHERE atolye_id=?", (x["id"],))
            b.executemany("INSERT INTO pusula (atolye_id, sira, veri) VALUES (?,?,?)", [(x["id"], i, yaz(p)) for i, p in enumerate(ps)])


def hazirla():
    YEDEKLER.mkdir(parents=True, exist_ok=True)
    yukselt()
    if not (YEDEKLER / f"gunluk-{date.today()}.db").exists():
        yedekle(f"gunluk-{date.today()}")
        for eski in sorted(YEDEKLER.glob("gunluk-*.db"))[:-14]:
            eski.unlink()


# ---------- doğrulama ----------

def metin(v, en_cok=200):
    return " ".join(str(v or "").split())[:en_cok]


def sayi(v, etiket, eksi=False):
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        raise Hata(f"{etiket} sayı olmalı.")
    if not math.isfinite(x) or abs(x) > 1e12:
        raise Hata(f"{etiket} geçerli değil.")
    if x < 0 and not eksi:
        raise Hata(f"{etiket} eksi olamaz.")
    return x


def para(v, etiket):
    """Türk lirası her yerde kuruşa yuvarlanır."""
    return round(sayi(v, etiket) + 1e-9, 2)


def giderleri_al(v):
    return {k: x for k in GIDERLER if (x := para((v or {}).get(k), "Gider tutarı"))}


def pusula_al(v):
    p = {"urun": metin(v.get("urun")), "birim": metin(v.get("birim"), 30) or "Adet", "siparis": metin(v.get("siparis"), 30),
         "no": int(sayi(v.get("no"), "Sıra no")), "sayfa": metin(v.get("sayfa")), "kdv": sayi(v.get("kdv"), "KDV oranı"),
         "kalemler": [{"ad": metin(k.get("ad")), "miktar": sayi(k.get("miktar"), "Miktar"), "birim": metin(k.get("birim"), 20), "fiyat": para(k.get("fiyat"), "Birim fiyatı")}
                      for k in v.get("kalemler") or []],
         "giderler": giderleri_al(v.get("giderler")), "kodlar": {metin(k, 20): metin(d, 40) for k, d in (v.get("kodlar") or {}).items()},
         "satislar": [{"ad": metin(s.get("ad")), "adet": sayi(s.get("adet"), "Adet"), "fiyat": para(s.get("fiyat"), "Satış fiyatı")} for s in v.get("satislar") or []]}
    p["recete"] = [x for r in v.get("recete") or [] if (x := {"ad": metin(r.get("ad")), "birim": metin(r.get("birim"), 20), "basi": sayi(r.get("basi"), "Reçete miktarı"), "paket": sayi(r.get("paket"), "Paket miktarı")})["ad"]]
    p["kalemler"] = [k for k in p["kalemler"] if k["ad"] or k["miktar"] or k["fiyat"]]
    if not p["urun"]:
        raise Hata("Ürün ya da hizmet adı boş olamaz.")
    if any(not k["ad"] for k in p["kalemler"]):
        raise Hata("Miktarı ya da fiyatı yazılan malzemenin adı boş olamaz.")
    if p["kdv"] > 100:
        raise Hata("KDV oranı 100'den büyük olamaz.")
    return p


def atolye_al(v):
    a = {"ad": metin(v.get("ad")), "tur": v.get("tur"), "sef": metin(v.get("sef")), "grup": int(sayi(v.get("grup"), "Sıra no")),
         "fiyatKdvli": bool(v.get("fiyatKdvli", True)), "hedef": giderleri_al(v.get("hedef"))}
    if not a["ad"]:
        raise Hata("Atölye adı boş olamaz.")
    if a["tur"] not in ("mal", "hizmet"):
        raise Hata("Atölye türü seçilmeli.")
    return a


# ---------- kayıtlar ----------

def tek(b, tablo, kid):
    s = b.execute(f"SELECT * FROM {tablo} WHERE id=?", (int(kid or 0),)).fetchone()
    if not s:
        raise Hata("Kayıt bulunamadı; silinmiş olabilir.")
    return s


def ay_adi(ay):
    return f"{AYLAR[int(ay[5:]) - 1]} {ay[:4]}"


def ilk_personel(b, ayar):
    """Personel listesi henüz yazılmadıysa kayıtlardaki imza sahipleriyle başlar."""
    liste, gorulen = [], set()
    for ad, gorev in [(ayar.get("mudur"), ayar.get("mudurUnvan") or UNVANLAR[0]), (ayar.get("tasinir"), "Taşınır Kayıt Yetkilisi"),
                      *((json.loads(x["veri"])["sef"], "Atölye Şefi") for x in b.execute("SELECT a.veri FROM atolye a JOIN donem d ON d.id=a.donem_id ORDER BY d.ay DESC, a.sira, a.id"))]:
        if ad and okuyucu.sade(ad) not in gorulen:
            gorulen.add(okuyucu.sade(ad))
            liste.append({"ad": ad, "gorev": gorev})
    return liste


def personel_kaydet(b, v):
    liste, gorulen = [], set()
    for k in v.get("liste") or []:
        ad = metin(k.get("ad"), 100)
        if not ad:
            raise Hata("Ad soyad boş olamaz.")
        if okuyucu.sade(ad) in gorulen:
            raise Hata(f"{ad} listede zaten var.")
        gorulen.add(okuyucu.sade(ad))
        liste.append({"ad": ad, "gorev": metin(k.get("gorev"), 100)})
    b.execute("INSERT INTO ayar VALUES ('personel',?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (yaz(liste),))
    return 0


def durum():
    with closing(baglan()) as b:
        ayar = {r["anahtar"]: r["deger"] for r in b.execute("SELECT * FROM ayar")}
        kisiler = ayar.pop("personel", None)
        ayar.pop("depo", None)
        ayar.pop("kurumlar", None)
        ayar.pop("amortismanatolye", None)
        ayar.pop("gonderimurun", None)
        return {"surum": SURUM, "personel": json.loads(kisiler) if kisiler else ilk_personel(b, ayar), "notlar": guncelle.NOTLAR, "donemler": [{**dict(d), "ad": ay_adi(d["ay"])} for d in b.execute("SELECT * FROM donem ORDER BY ay DESC")],
                "ayar": ayar, "depo": [{k: v[k] for k in ("ad", "birim", "fiyat")} for x in b.execute("SELECT veri FROM depo ORDER BY sira, id") if (v := json.loads(x["veri"]))]}


def donem_oku(b, kid):
    d = {**dict(tek(b, "donem", kid)), "atolyeler": []}
    d["ad"] = ay_adi(d["ay"])
    for a in b.execute("SELECT * FROM atolye WHERE donem_id=? ORDER BY sira, id", (d["id"],)).fetchall():
        p = [{**(v := json.loads(x["veri"])), "giderler": giderleri_al(v["giderler"]), "id": x["id"]} for x in b.execute("SELECT * FROM pusula WHERE atolye_id=? ORDER BY sira, id", (a["id"],))]
        d["atolyeler"].append({**json.loads(a["veri"]), "id": a["id"], "pusulalar": p})
    return d


def yaz(v):
    return json.dumps(v, ensure_ascii=False)


def atolye_ekle(b, donem, a, pusulalar):
    sira = b.execute("SELECT COALESCE(MAX(sira),0)+1 FROM atolye WHERE donem_id=?", (donem,)).fetchone()[0]
    kid = b.execute("INSERT INTO atolye (donem_id, sira, veri) VALUES (?,?,?)", (donem, sira, yaz(a))).lastrowid
    b.executemany("INSERT INTO pusula (atolye_id, sira, veri) VALUES (?,?,?)", [(kid, i, yaz(p)) for i, p in enumerate(pusulalar)])
    return kid


def donem_ac(b, ay):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", ay or ""):
        raise Hata("Ay seçilmeli.")
    y, a = map(int, ay.split("-"))
    son = (date(y + a // 12, a % 12 + 1, 1).toordinal()) - 1
    return b.execute("INSERT INTO donem (ay, tarih) VALUES (?,?)", (ay, date.fromordinal(son).isoformat())).lastrowid


def yeni_donem(b, v):
    ay = v.get("ay")
    if b.execute("SELECT 1 FROM donem WHERE ay=?", (ay,)).fetchone():
        raise Hata("Bu ay zaten var.")
    kid = donem_ac(b, ay)
    if v.get("kaynak"):  # ürünler, malzeme adları ve fiyatlar gelir; miktar, adet ve gider sıfırlanır
        for a in donem_oku(b, v["kaynak"])["atolyeler"]:
            ps = []
            for p in a.pop("pusulalar"):
                p.pop("id")
                gorulen, kalemler = set(), []
                for k in p["kalemler"]:
                    if (k["ad"], k["birim"], k["fiyat"]) not in gorulen:
                        gorulen.add((k["ad"], k["birim"], k["fiyat"]))
                        kalemler.append({**k, "miktar": 0})
                ps.append({**p, "kalemler": kalemler, "giderler": {}, "siparis": "", "satislar": [{**s, "adet": 0} for s in p["satislar"]]})
            a.pop("id")
            atolye_ekle(b, kid, {**a, "hedef": {}}, ps)
    return kid


def donem_tarih(b, v):
    d = tek(b, "donem", v.get("id"))
    try:
        t = date.fromisoformat(v.get("tarih") or "")
    except ValueError:
        raise Hata("Geçerli bir tarih girin.")
    b.execute("UPDATE donem SET tarih=? WHERE id=?", (t.isoformat(), d["id"]))
    return d["id"]


def atolye_kaydet(b, v):
    a = atolye_al(v)
    if v.get("id"):
        eski = tek(b, "atolye", v["id"])
        if json.loads(eski["veri"])["tur"] != a["tur"] and b.execute("SELECT 1 FROM pusula WHERE atolye_id=?", (eski["id"],)).fetchone():
            raise Hata("Pusulası olan atölyenin türü değiştirilemez.")
        donem = eski["donem_id"]
    else:
        donem = tek(b, "donem", v.get("donem_id"))["id"]
    for x in b.execute("SELECT * FROM atolye WHERE donem_id=?", (donem,)):
        if x["id"] != v.get("id") and okuyucu.sade(json.loads(x["veri"])["ad"]) == okuyucu.sade(a["ad"]):
            raise Hata("Bu adda bir atölye bu ayda zaten var.")
    if v.get("id"):
        b.execute("UPDATE atolye SET veri=? WHERE id=?", (yaz(a), v["id"]))
        return v["id"]
    return atolye_ekle(b, donem, a, [])


def pusula_kaydet(b, v):
    p = pusula_al(v)
    if v.get("id"):
        tek(b, "pusula", v["id"])
        b.execute("UPDATE pusula SET veri=? WHERE id=?", (yaz(p), v["id"]))
        return v["id"]
    a = tek(b, "atolye", v.get("atolye_id"))
    sira = b.execute("SELECT COALESCE(MAX(sira),0)+1 FROM pusula WHERE atolye_id=?", (a["id"],)).fetchone()[0]
    return b.execute("INSERT INTO pusula (atolye_id, sira, veri) VALUES (?,?,?)", (a["id"], sira, yaz(p))).lastrowid


def dagitim_kaydet(b, v):
    """Atölyenin toplam giderini ve ürünlere düşen payları birlikte yazar."""
    a = tek(b, "atolye", v.get("atolye_id"))
    veri = json.loads(a["veri"])
    veri["hedef"] = giderleri_al(v.get("hedef"))
    b.execute("UPDATE atolye SET veri=? WHERE id=?", (yaz(veri), a["id"]))
    for kid, g in (v.get("giderler") or {}).items():
        p = tek(b, "pusula", kid)
        if p["atolye_id"] != a["id"]:
            raise Hata("Ürün bu atölyeye ait değil.")
        b.execute("UPDATE pusula SET veri=? WHERE id=?", (yaz({**json.loads(p["veri"]), "giderler": giderleri_al(g)}), p["id"]))
    return a["id"]


def ayar_kaydet(b, v):
    if v.get("mudurUnvan", UNVANLAR[0]) not in UNVANLAR:
        raise Hata("Müdür unvanı listeden seçilmeli.")
    for k in {"mudur", "mudurUnvan", "tasinir"} & v.keys():
        b.execute("INSERT INTO ayar VALUES (?,?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (k, metin(v.get(k))))
    return 0


def sil(b, v):
    if v.get("tur") not in ("donem", "atolye", "pusula", "depo", "demirbas", "gonderim"):
        raise Hata("Silinecek kayıt belli değil.")
    idler = [tek(b, v["tur"], i)["id"] for i in v.get("idler") or [v.get("id")]]  # biri bile yoksa hiçbiri silinmez
    yedekle(f"silme-oncesi-{an()}")
    b.executemany(f"DELETE FROM {v['tur']} WHERE id=?", [(i,) for i in idler])
    return idler[0]


def excel_oku(govde):
    try:
        return okuyucu.oku(govde)
    except okuyucu.OkumaHatasi as e:
        raise Hata(str(e))


def tarih_gerek(atolyeler):
    if any(not a["tarih"] for a in atolyeler):
        raise Hata("Dosyada pusula tarihi bulunamadı. “Cilt” yazısının sağındaki kutuda tarih olmalı (örneğin 31.08.2026).")


def excel_bak(govde):
    """Kaydetmeden önce ne geleceğini gösterir."""
    atolyeler, _ = excel_oku(govde)
    tarih_gerek(atolyeler)
    sonuc = []
    with closing(baglan()) as b:
        for a in atolyeler:
            var = [json.loads(x["veri"])["ad"] for x in b.execute("SELECT a.veri FROM atolye a JOIN donem d ON d.id=a.donem_id WHERE d.ay=?", (a["tarih"][:7],))]
            sonuc.append({"ad": a["ad"], "ay": a["tarih"] and ay_adi(a["tarih"][:7]), "urun": len(a["pusulalar"]),
                          "var": okuyucu.sade(a["ad"]) in map(okuyucu.sade, var)})
    return sonuc


def excel_al(govde):
    """Dosyadaki atölyeleri kendi tarihindeki aya yazar. Aynı atölye o ayda varsa yerine geçer; önce yedek alınır."""
    atolyeler, imza = excel_oku(govde)
    tarih_gerek(atolyeler)
    yedekle(f"aktarma-oncesi-{an()}")
    with closing(baglan()) as b, b:
        for a in atolyeler:
            ay = a["tarih"][:7]
            d = b.execute("SELECT id FROM donem WHERE ay=?", (ay,)).fetchone()
            kid = d["id"] if d else donem_ac(b, ay)
            b.execute("UPDATE donem SET tarih=? WHERE id=?", (a["tarih"], kid))
            veri, ps = atolye_al(a), [pusula_al(p) for p in a["pusulalar"]]
            eski = next((x for x in b.execute("SELECT * FROM atolye WHERE donem_id=?", (kid,)).fetchall()
                         if okuyucu.sade(json.loads(x["veri"])["ad"]) == okuyucu.sade(a["ad"])), None)
            yeni = atolye_ekle(b, kid, veri, ps)
            if eski:
                b.execute("DELETE FROM atolye WHERE id=?", (eski["id"],))
                b.execute("UPDATE atolye SET sira=? WHERE id=?", (eski["sira"], yeni))
        for k, d in imza.items():
            b.execute("INSERT INTO ayar VALUES (?,?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (k, metin(d)))
    return {"donem": kid, "atolye": len(atolyeler), "urun": sum(len(a["pusulalar"]) for a in atolyeler)}


def atolye_dosyasi(b, kid, govde):
    """Dosyadan yalnız açık olan atölyeyi çıkarır: kurumun pusula Excel'i ya da programın kendi dökümü."""
    x = tek(b, "atolye", kid)
    eski, ay = json.loads(x["veri"]), tek(b, "donem", x["donem_id"])["ay"]
    ps = [json.loads(p["veri"]) for p in b.execute("SELECT veri FROM pusula WHERE atolye_id=? ORDER BY sira, id", (x["id"],))]
    try:
        kitap = okuyucu.sayfalar(govde)
        dokum = okuyucu.dokum_oku(kitap) if okuyucu.dokum_mu(kitap) else None
    except okuyucu.OkumaHatasi as e:
        raise Hata(str(e))
    liste = [{"ad": dokum["ad"], "ay": dokum["ay"]}] if dokum else [{**a, "ay": a["tarih"][:7]} for a in excel_oku(govde)[0]]
    a = next((a for a in liste if okuyucu.sade(a["ad"]) == okuyucu.sade(eski["ad"])), None)
    if not a:
        raise Hata(f"Bu dosyada {eski['ad']} yok. Dosyadaki: {', '.join(a['ad'] for a in liste)}.")
    if a["ay"] != ay:
        dosya_ayi = ay_adi(a["ay"]) if re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", a["ay"]) else a["ay"] or "yazılmamış"
        raise Hata(f"Dosyadaki ay {dosya_ayi}, açık olan ay {ay_adi(ay)}. Doğru aya geçin ya da dosyadaki ayı düzeltin.")
    if not dokum:
        return x, eski, ps, atolye_al(a), [pusula_al(p) for p in a["pusulalar"]]
    if eski["tur"] != "mal":
        raise Hata("Hizmet (Ek-38) türündeki atölye bu dökümden geri alınamaz.")
    # Dökümde olmayan bilgiler (sıra no, hesap kodları, reçete, sayfa) eldeki üründen gelir.
    bilinen, yeni, no = {okuyucu.sade(p["urun"]): p for p in ps}, [], max((p["no"] for p in ps), default=0)
    for p in dokum["urunler"]:
        e = bilinen.get(okuyucu.sade(p["urun"]))
        if not e:
            no += 1
            e = {"no": no, "kodlar": ps[0]["kodlar"] if ps else {}}
        yeni.append(pusula_al({**e, **p}))
    return x, eski, ps, eski, yeni


def atolye_bak(kid, govde):
    with closing(baglan()) as b:
        x, eski, ps, _, yeni = atolye_dosyasi(b, kid, govde)
        once, sonra = ({okuyucu.sade(p["urun"]): p["urun"] for p in l} for l in (ps, yeni))
        return {"ad": eski["ad"], "ay": ay_adi(tek(b, "donem", x["donem_id"])["ay"]), "urun": len(yeni),
                "eklenecek": [d for k, d in sonra.items() if k not in once], "silinecek": [d for k, d in once.items() if k not in sonra]}


def atolye_al_excel(kid, govde):
    """Yalnız bu atölyenin ürünlerini dosyadakilerle değiştirir; öbür atölyelere, tarihe ve imzalara dokunmaz."""
    with closing(baglan()) as b, b:
        x, _, _, veri, yeni = atolye_dosyasi(b, kid, govde)
        yedekle(f"aktarma-oncesi-{an()}")
        b.execute("UPDATE atolye SET veri=? WHERE id=?", (yaz(veri), x["id"]))
        b.execute("DELETE FROM pusula WHERE atolye_id=?", (x["id"],))
        b.executemany("INSERT INTO pusula (atolye_id, sira, veri) VALUES (?,?,?)", [(x["id"], i, yaz(p)) for i, p in enumerate(yeni)])
    return {"id": x["id"], "urun": len(yeni)}


def urun_bak(kid, ad, govde):
    """UYAP'tan inen tek ürünlük dosyayı okur ve açık atölyedeki hangi ürüne ait olduğunu bulur; kayıt değiştirmez."""
    try:
        kitap = okuyucu.sayfalar(govde)
        if not okuyucu.uyap_mi(kitap):
            raise Hata("Bu, UYAP'tan inen tek ürünlük maliyet pusulası değil. Bütün atölyenin dosyasını “Excel'den al” düğmesiyle alın.")
        u = okuyucu.uyap_oku(kitap)
    except okuyucu.OkumaHatasi as e:
        raise Hata(str(e))
    ad = metin(re.sub(r"\.\w+$", "", ad))
    u["urun"] = u["urun"] or ad or "Ürün"
    with closing(baglan()) as b:
        x = tek(b, "atolye", kid)
        ps = [{**json.loads(p["veri"]), "id": p["id"]} for p in b.execute("SELECT * FROM pusula WHERE atolye_id=? ORDER BY sira, id", (x["id"],))]
    dolu = lambda p: any(k["miktar"] for k in p["kalemler"])
    eslesen = [p for p in ps if u["siparis"] and p["siparis"] == u["siparis"]]
    if len(eslesen) != 1:  # sipariş no tutmazsa ada bakılır; başka siparişle dolu ürünün üstüne kendiliğinden yazılmaz
        bos = [p for p in ps if not dolu(p)]
        i = next((i for a in (u["urun"], ad) if (i := okuyucu.benzer(a, [p["urun"] for p in bos])) is not None), None)
        eslesen = [] if i is None else [bos[i]]
    if not eslesen and okuyucu.sade(u["urun"]) in {okuyucu.sade(p["urun"]) for p in ps}:
        u["urun"] += f" (sipariş {u['siparis']})"
    return {**u, "id": eslesen[0]["id"] if eslesen else None, "dolu": [p["id"] for p in ps if dolu(p)]}


def urun_al(b, v):
    """Seçilen ürünleri tek seferde yazar. Var olan üründe adı, giderleri, KDV'si, hesap kodları ve reçetesi durur."""
    a = tek(b, "atolye", v.get("atolye_id"))
    if json.loads(a["veri"])["tur"] != "mal":
        raise Hata("Hizmet (Ek-38) türündeki atölyeye ürün dosyası alınamaz.")
    satirlar = b.execute("SELECT * FROM pusula WHERE atolye_id=? ORDER BY sira, id", (a["id"],)).fetchall()
    ps = {x["id"]: json.loads(x["veri"]) for x in satirlar}
    ornek, gelen = next(iter(ps.values()), {}), v.get("urunler") or []
    if not gelen:
        raise Hata("Alınacak ürün seçilmedi.")
    idler = [u["id"] for u in gelen if u.get("id")]
    if len(set(idler)) != len(idler):
        raise Hata("İki dosya aynı ürüne yazılamaz. Birini “Yeni ürün” yapın.")
    if any(i not in ps for i in idler):
        raise Hata("Ürün bu atölyede bulunamadı; silinmiş olabilir.")
    adlar = {okuyucu.sade(p["urun"]) for p in ps.values()}
    yedekle(f"aktarma-oncesi-{an()}")
    no, sira = max((p["no"] for p in ps.values()), default=0), max((x["sira"] for x in satirlar), default=-1)
    for u in gelen:
        e = ps.get(u.get("id"))
        ad = e["urun"] if e else metin(u.get("urun"))
        if not e:
            if okuyucu.sade(ad) in adlar:
                raise Hata(f"“{ad}” adında bir ürün zaten var. Başka bir ad yazın ya da listeden o ürünü seçin.")
            adlar.add(okuyucu.sade(ad))
            no, sira = no + 1, sira + 1
            e = {"birim": u.get("birim"), "no": no, "kdv": sayi(v.get("kdv"), "KDV oranı"), "kodlar": ornek.get("kodlar", {}), "giderler": {}}
        p = pusula_al({**e, "urun": ad, "siparis": u.get("siparis"), "kalemler": u.get("kalemler"), "satislar": [{"ad": ad, "adet": u.get("miktar"), "fiyat": u.get("fiyat")}]})
        if u.get("id"):
            b.execute("UPDATE pusula SET veri=? WHERE id=?", (yaz(p), u["id"]))
        else:
            b.execute("INSERT INTO pusula (atolye_id, sira, veri) VALUES (?,?,?)", (a["id"], sira, yaz(p)))
    return a["id"]


# ---------- depo ----------

def ay_al(v):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", v or ""):
        raise Hata("Ay seçilmeli.")
    return v


def kullanim(b, ilk="", son="9999", atolye=""):
    """Pusulalarda kullanılan malzemeler, eskiden yeniye."""
    return [{"ay": x["ay"], "atolye": a["ad"], "ad": k["ad"], "birim": k["birim"], "miktar": k["miktar"], "fiyat": k["fiyat"]}
            for x in b.execute("SELECT d.ay, a.veri AS a, p.veri AS p FROM pusula p JOIN atolye a ON a.id=p.atolye_id JOIN donem d ON d.id=a.donem_id WHERE d.ay BETWEEN ? AND ? ORDER BY d.ay, a.sira, a.id, p.sira, p.id", (ilk, son))
            if (a := json.loads(x["a"])) and (not atolye or okuyucu.sade(a["ad"]) == okuyucu.sade(atolye)) for k in json.loads(x["p"])["kalemler"] if k["miktar"]]


def son_ay(b):
    return b.execute("SELECT MAX(ay) FROM donem").fetchone()[0]


def depo_bilgi(b):
    """UYAP listesinin tarihi ve düşümün başladığı ay."""
    s = b.execute("SELECT deger FROM ayar WHERE anahtar='depo'").fetchone()
    return json.loads(s["deger"]) if s else {"tarih": "", "baslangic": son_ay(b) or f"{date.today():%Y-%m}"}


def depo_bilgi_yaz(b, bilgi):
    b.execute("INSERT INTO ayar VALUES ('depo',?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (yaz(bilgi),))


def depo_oku(b, ay=""):
    """Deponun o aydaki hâli; ay verilmezse son ayınki. Başlangıçtan önceki ay istenirse başlangıç ayı gelir."""
    bilgi = depo_bilgi(b)
    ay = max(ay_al(ay) if ay else son_ay(b) or "", bilgi["baslangic"])
    satirlar, olmayan = depo.aylik([{**json.loads(x["veri"]), "id": x["id"]} for x in b.execute("SELECT * FROM depo ORDER BY sira, id")], kullanim(b, bilgi["baslangic"], ay), bilgi["baslangic"], ay)
    y, a = map(int, ay.split("-"))
    return {**bilgi, "baslangicAdi": ay_adi(bilgi["baslangic"]), "ay": ay, "ayAdi": ay_adi(ay), "oncekiAdi": ay_adi(f"{y - (a == 1)}-{(a - 2) % 12 + 1:02}") if ay > bilgi["baslangic"] else "",
            "satirlar": satirlar, "olmayan": olmayan,
            "atolyeler": atolye_adlari(b)}


def depo_ayar(b, v):
    depo_bilgi_yaz(b, {"tarih": v.get("tarih", depo_bilgi(b)["tarih"]), "baslangic": ay_al(v.get("baslangic"))})
    return 0


def depo_satiri(v, eski=None):
    s = {"kod": metin(v.get("kod"), 60), "ad": metin(v.get("ad")), "birim": metin(v.get("birim"), 30) or "Adet", "miktar": sayi(v.get("miktar"), "Miktar"), "fiyat": para(v.get("fiyat"), "Birim fiyatı"),
         "hareketler": (eski or {}).get("hareketler", []), "el": (eski or {}).get("el", bool(v.get("el"))),
         "ay": (eski or {}).get("ay", "") if eski else v.get("ay") and ay_al(v["ay"]) or ""}  # elle eklenen malzemenin depoya girdiği ay
    if not s["ad"]:
        raise Hata("Malzeme adı boş olamaz.")
    if depo.giren(s) < -1e-6:
        raise Hata("Bu miktarla, yazılmış çıkışlar depodakini aşıyor.")
    return s


def depo_kaydet(b, v):
    if v.get("id"):
        b.execute("UPDATE depo SET veri=? WHERE id=?", (yaz(depo_satiri(v, json.loads(tek(b, "depo", v["id"])["veri"]))), v["id"]))
        return v["id"]
    depo_bilgi_yaz(b, depo_bilgi(b))  # başlangıç ayı ilk malzemeyle sabitlenir, yeni ay açılınca kaymaz
    sira = b.execute("SELECT COALESCE(MAX(sira),0)+1 FROM depo").fetchone()[0]
    return b.execute("INSERT INTO depo (sira, veri) VALUES (?,?)", (sira, yaz(depo_satiri({**v, "el": True})))).lastrowid


def depo_hareket(b, v):
    """Elle giriş (artı) ya da çıkış (eksi) yazar; "sil" verilirse o sıradaki hareketi geri alır."""
    s = json.loads(tek(b, "depo", v.get("id"))["veri"])
    if v.get("sil") is not None:
        if not 0 <= int(v["sil"]) < len(s["hareketler"]):
            raise Hata("Hareket bulunamadı.")
        s["hareketler"].pop(int(v["sil"]))
    else:
        m = sayi(v.get("miktar"), "Miktar", eksi=True)
        if not m:
            raise Hata("Miktar yazılmalı.")
        try:
            t = date.fromisoformat(v.get("tarih") or "").isoformat()
        except ValueError:
            raise Hata("Geçerli bir tarih girin.")
        s["hareketler"].append({"tarih": t, "miktar": m, "aciklama": metin(v.get("aciklama"))})
    if depo.giren(s) < -1e-6:
        raise Hata("Depoda bu kadar malzeme yok.")
    b.execute("UPDATE depo SET veri=? WHERE id=?", (yaz(s), v["id"]))
    return v["id"]


def depo_dosyasi(govde):
    try:
        kitap = okuyucu.sayfalar(govde)
        if not okuyucu.depo_mu(kitap):
            raise Hata("Bu dosya UYAP'ın depo sayım listesi değil. Üzerinde “DEPO SAYIM LİSTESİ” yazan dosyayı seçin.")
        return okuyucu.depo_oku(kitap)
    except okuyucu.OkumaHatasi as e:
        raise Hata(str(e))


def depo_bak(govde):
    d = depo_dosyasi(govde)
    with closing(baglan()) as b:
        eski = [json.loads(x["veri"]) for x in b.execute("SELECT veri FROM depo")]
    return {"tarih": d["tarih"], "kalem": len(d["satirlar"]), "tutar": d["tutar"], "eski": len(eski), "elle": sum(s["el"] for s in eski), "hareket": sum(len(s["hareketler"]) for s in eski)}


def depo_al(baslangic, govde):
    """Listeyi yeni UYAP listesiyle değiştirir; elle eklenenler ve hareketler de yenilenir, önce yedek alınır."""
    d = depo_dosyasi(govde)
    yedekle(f"depo-oncesi-{an()}")
    with closing(baglan()) as b, b:
        depo_ayar(b, {"tarih": d["tarih"], "baslangic": baslangic})
        b.execute("DELETE FROM depo")
        b.executemany("INSERT INTO depo (sira, veri) VALUES (?,?)", [(i, yaz(depo_satiri(s))) for i, s in enumerate(d["satirlar"])])
    return {"kalem": len(d["satirlar"])}


def dokum_oku(b, s):
    ilk, son = ay_al(s.get("ilk")), ay_al(s.get("son"))
    if ilk > son:
        raise Hata("Başlangıç ayı bitiş ayından sonra olamaz.")
    aralik = ay_adi(ilk) if ilk == son else f"{ay_adi(ilk)} - {ay_adi(son)}"
    return {**depo.dokum(kullanim(b, ilk, son, s.get("atolye", ""))), "ilk": ilk, "son": son, "atolye": s.get("atolye", ""), "aralik": aralik}


# ---------- amortisman ve gönderim takibi ----------

def yil_al(v):
    y = int(sayi(v, "Yıl"))
    if not 2000 <= y <= 2100:
        raise Hata("Yıl geçerli değil.")
    return y


def tamsayi(v, etiket, enaz, encok):
    x = sayi(v, etiket)
    if x != int(x) or not enaz <= x <= encok:
        raise Hata(f"{etiket} {enaz} ile {encok} arasında olmalı.")
    return int(x)


def demirbas_al(v):
    d = {"atolye": metin(v.get("atolye")), "ad": metin(v.get("ad")), "yil": tamsayi(v.get("yil"), "Alındığı yıl", 1990, 2100), "ay": tamsayi(v.get("ay") or 1, "Başladığı ay", 1, 12),
         "omur": tamsayi(v.get("omur"), "Amortisman süresi", 1, 100), "tutar": para(v.get("tutar"), "Tutar"), "yillik": para(v.get("yillik"), "Yıllık amortisman")}
    if not d["atolye"] or not d["ad"]:
        raise Hata("Atölye ve demirbaş adı boş olamaz.")
    if not d["tutar"]:
        raise Hata("Tutar yazılmalı.")
    d["yillik"] = d["yillik"] or round(d["tutar"] / d["omur"], 2)
    if d["yillik"] > d["tutar"] + 0.005:
        raise Hata("Yıllık amortisman, demirbaşın tutarından çok olamaz.")
    return d


def demirbas_kaydet(b, v):
    d = demirbas_al(v)
    if v.get("id"):
        b.execute("UPDATE demirbas SET veri=? WHERE id=?", (yaz(d), tek(b, "demirbas", v["id"])["id"]))
        return v["id"]
    return b.execute("INSERT INTO demirbas (sira, veri) VALUES ((SELECT COALESCE(MAX(sira),0)+1 FROM demirbas),?)", (yaz(d),)).lastrowid


def verilen_kaydet(b, v):
    """Bir ayda atölyelere verilen amortisman; boş ya da sıfır tutar kaydı siler."""
    yil, ay = yil_al(v.get("yil")), tamsayi(v.get("ay"), "Ay", 1, 12)
    for atolye, tutar in (v.get("tutarlar") or {}).items():
        b.execute("DELETE FROM verilen WHERE yil=? AND atolye=? AND ay=?", (yil, metin(atolye), ay))
        if t := para(tutar, "Verilen amortisman"):
            b.execute("INSERT INTO verilen VALUES (?,?,?,?)", (yil, metin(atolye), ay, t))
    return 0


def atolye_adlari(b):
    return list({okuyucu.sade(ad): ad for x in b.execute("SELECT veri FROM atolye ORDER BY donem_id, sira, id") if (ad := json.loads(x["veri"])["ad"])}.values())


def amortisman_oku(b, yil):
    pusula = {}
    for x in b.execute("SELECT d.ay, a.veri AS a, p.veri AS p FROM pusula p JOIN atolye a ON a.id=p.atolye_id JOIN donem d ON d.id=a.donem_id WHERE d.ay LIKE ?", (f"{yil}-%",)):
        k = json.loads(x["a"])["ad"], int(x["ay"][5:])
        pusula[k] = pusula.get(k, 0) + json.loads(x["p"])["giderler"].get("amortisman", 0)
    demirbaslar = [{**json.loads(x["veri"]), "id": x["id"]} for x in b.execute("SELECT * FROM demirbas ORDER BY sira, id")]
    verilen = {(x["atolye"], x["ay"]): x["tutar"] for x in b.execute("SELECT * FROM verilen WHERE yil=? ORDER BY rowid", (yil,))}
    yillik = {}  # yılda verilen toplamlar: {yıl: {atölye: tutar}}
    for x in b.execute("SELECT yil, atolye, SUM(tutar) AS t FROM verilen GROUP BY yil, atolye"):
        yillik.setdefault(x["yil"], {})[x["atolye"]] = round(x["t"], 2)
    # ilk demirbaşın alındığı yıldan, süresi en son bitecek demirbaşın son yılına kadar
    yillar = [yil, date.today().year, date.today().year + 1, *yillik, *(x["yil"] for x in demirbaslar), *(x["yil"] + x["omur"] - 1 for x in demirbaslar)]
    return {"yil": yil, "yillar": list(range(max(2000, min(yillar)), min(2100, max(yillar)) + 1)), "adlar": atolye_adlari(b), "yillikVerilen": yillik,
            **takip.amortisman(demirbaslar, verilen, pusula, yil, ek_atolyeler(b))}


def ek_atolyeler(b):
    """Amortisman sayfasında elle açılan atölyeler; demirbaşı olmasa da görünür."""
    s = b.execute("SELECT deger FROM ayar WHERE anahtar='amortismanatolye'").fetchone()
    return json.loads(s["deger"]) if s else []


def amortisman_atolye(b, v):
    ad, l = metin(v.get("ad")), ek_atolyeler(b)
    if not ad:
        raise Hata("Atölyenin adını yazın.")
    kullanilan = {json.loads(x["veri"])["atolye"] for x in b.execute("SELECT veri FROM demirbas")} | {x["atolye"] for x in b.execute("SELECT DISTINCT atolye FROM verilen")}
    if v.get("sil"):
        if ad in kullanilan:
            raise Hata("Bu atölyede demirbaş ya da verilen tutar var. Önce onları silin.")
        l = [x for x in l if x != ad]
    elif takip.anahtar(ad) in {takip.anahtar(x) for x in {*l, *kullanilan}}:
        raise Hata("Bu atölye zaten var.")
    else:
        l.append(ad)
    b.execute("INSERT INTO ayar VALUES ('amortismanatolye',?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (yaz(l),))
    return 0


def takip_dosyasi(oku, govde, *ek):
    try:
        return oku(okuyucu.sayfalar(govde), *ek)
    except okuyucu.OkumaHatasi as e:
        raise Hata(str(e))


def amortisman_dosyasi(b, s, govde):
    """Atölye adları programdakiyle eşlenir; iki ad aynı atölyeye düşerse cetveldeki adlar kalır."""
    yil = yil_al(s["yil"]) if s.get("yil") else takip.yil_bul(s.get("ad")) or date.today().year
    d, adlar = takip_dosyasi(takip.amortisman_oku, govde, yil), list(dict.fromkeys(atolye_adlari(b) + ek_atolyeler(b)))
    dosyada = list(dict.fromkeys([x["atolye"] for x in d["demirbaslar"] + d["verilen"]]))
    es = {a: takip.atolye_esle(a, adlar) for a in dosyada}
    es = {a: y if list(es.values()).count(y) == 1 else a for a, y in es.items()}
    for x in d["demirbaslar"] + d["verilen"]:
        x["atolye"] = es[x["atolye"]]
    return yil, d


def amortisman_bak(s, govde):
    with closing(baglan()) as b:
        yil, d = amortisman_dosyasi(b, s, govde)
        return {"yil": yil, "demirbas": len(d["demirbaslar"]), "atolye": len({x["atolye"] for x in d["demirbaslar"]}), "yillik": sum(sum(takip.plan(x, yil)) for x in d["demirbaslar"]),
                "verilen": sum(x["tutar"] for x in d["verilen"]), "uyarilar": d["uyarilar"], "eski": b.execute("SELECT COUNT(*) FROM demirbas").fetchone()[0],
                "eskiVerilen": b.execute("SELECT COALESCE(SUM(tutar),0) FROM verilen WHERE yil=?", (yil,)).fetchone()[0]}


def amortisman_al(s, govde):
    """Demirbaş listesini ve yalnız o yılın verilenlerini dosyadakiyle değiştirir; önce yedek alınır."""
    with closing(baglan()) as b, b:
        yil, d = amortisman_dosyasi(b, s, govde)
        yeni = [demirbas_al(x) for x in d["demirbaslar"]]
        yedekle(f"amortisman-oncesi-{an()}")
        b.execute("DELETE FROM demirbas")
        b.execute("DELETE FROM verilen WHERE yil=?", (yil,))
        b.executemany("INSERT INTO demirbas (sira, veri) VALUES (?,?)", [(i, yaz(x)) for i, x in enumerate(yeni)])
        b.executemany("INSERT INTO verilen VALUES (?,?,?,?)", [(yil, metin(x["atolye"]), x["ay"], para(x["tutar"], "Verilen amortisman")) for x in d["verilen"]])
    return {"yil": yil}


def gonderim_al(v):
    k = {"tur": v.get("tur"), "ay": tamsayi(v.get("ay"), "Ay", 0, 12), "yer": metin(v.get("yer")), "urun": metin(v.get("urun")), "adet": sayi(v.get("adet"), "Adet", eksi=True),
         "tutar": sayi(v.get("tutar"), "Tutar", eksi=True), "iade": bool(v.get("iade")), "el": bool(v.get("el")), "tarih": "",
         "grup": metin(v.get("grup"), 20), "yeni": bool(v.get("yeni"))}
    k["tutar"] = round(k["tutar"], 2)
    if k["tur"] == "fatura" and v.get("tarih"):
        try:
            k["tarih"] = date.fromisoformat(str(v["tarih"])).isoformat()
        except ValueError:
            raise Hata("Fatura tarihi okunamadı.")
        if not 2000 <= int(k["tarih"][:4]) <= 2100:
            raise Hata("Fatura tarihi geçerli değil.")
    if k["tur"] not in takip.TURLER:
        raise Hata("Kayıt türü seçilmeli.")
    if k["tur"] != "uretim" and not k["yer"]:
        raise Hata("Gönderilen yer yazılmalı.")
    if k["tur"] != "fatura" and not k["urun"]:
        raise Hata("Ürün yazılmalı.")
    if not (k["tutar"] if k["tur"] == "fatura" else k["adet"]):
        raise Hata("Tutar yazılmalı." if k["tur"] == "fatura" else "Adet yazılmalı.")
    return k


def gonderim_kaydet(b, v):
    """Kaydın tek satırı: bir ürünün adedi, bir fatura ya da üretilen adet."""
    yil, eski = yil_al(v.get("yil")), json.loads(tek(b, "gonderim", v["id"])["veri"]) if v.get("id") else {"yeni": True}
    k = gonderim_al({**v, "el": True, "grup": v.get("grup") or eski.get("grup"), "yeni": eski.get("yeni")})
    if v.get("liste") not in takip.LISTELER:
        raise Hata("Liste seçilmeli.")
    if v.get("id"):
        b.execute("UPDATE gonderim SET yil=?, liste=?, veri=? WHERE id=?", (yil, v["liste"], yaz(k), v["id"]))
        return v["id"]
    return b.execute("INSERT INTO gonderim (yil, liste, veri) VALUES (?,?,?)", (yil, v["liste"], yaz(k))).lastrowid


def gonderim_kayit(b, v):
    """Bir yere giden bütün ürünler ile faturası tek kayıttır. idler: kaydın eski satırları; gelen satırlarda olmayanı silinir."""
    idler = [tek(b, "gonderim", i)["id"] for i in v.get("idler") or []]
    satirlar = v.get("satirlar") or []
    if not satirlar:
        raise Hata("Ürün ve adet ya da fatura tutarı yazılmalı.")
    kalan = {x["id"] for x in satirlar if x.get("id")}
    if not kalan <= set(idler):
        raise Hata("Kayıt başka bir yerde değişmiş. Sayfayı yenileyip yeniden deneyin.")
    if silinen := [i for i in idler if i not in kalan]:
        yedekle(f"silme-oncesi-{an()}")
        b.executemany("DELETE FROM gonderim WHERE id=?", [(i,) for i in silinen])
    grup = "K" + secrets.token_hex(4)
    for x in satirlar:
        if x.get("tur") not in ("gonderim", "fatura"):
            raise Hata("Kayıt türü seçilmeli.")
        gonderim_kaydet(b, {**x, "yil": v.get("yil"), "ay": v.get("ay"), "grup": grup})
    return 0


def urun_ayar(b):
    s = b.execute("SELECT deger FROM ayar WHERE anahtar='gonderimurun'").fetchone()
    return json.loads(s["deger"]) if s else {"ekle": [], "gizli": []}


def urun_anahtar(liste, ad):
    return f"{liste}|{okuyucu.sade(takip.urun_adi(ad))}"


def urun_listesi(b):
    """Kayıt eklerken seçilecek ürünler: hazır olanlar, kayıtlarda geçenler ve elle eklenenler; listeden çıkarılanlar hariç."""
    a, l = urun_ayar(b), {}
    gecen = [(x["liste"], x["urun"], x["urun"] != takip.urun_adi(x["urun"])) for x in b.execute("SELECT DISTINCT liste, json_extract(veri,'$.urun') AS urun FROM gonderim WHERE json_extract(veri,'$.tur')<>'fatura'")]
    for liste, ad, cins in [*takip.TEMEL_URUN, *gecen, *((x["liste"], x["ad"], x["cins"]) for x in a["ekle"])]:
        u = l.setdefault(urun_anahtar(liste, ad), {"liste": liste, "ad": takip.urun_adi(ad), "cins": False})
        u["cins"] = u["cins"] or cins
    return [u for k, u in l.items() if k not in a["gizli"]]


def gonderim_urun(b, v):
    """Ürün listesine ekler ya da listeden çıkarır; kayıtlar değişmez."""
    ad, liste = takip.urun_adi(metin(v.get("ad"))), v.get("liste")
    if not ad:
        raise Hata("Ürünün adını yazın.")
    if liste not in takip.LISTELER:
        raise Hata("Liste seçilmeli.")
    a, k = urun_ayar(b), urun_anahtar(liste, ad)
    if not v.get("sil") and any(urun_anahtar(u["liste"], u["ad"]) == k for u in urun_listesi(b)):
        raise Hata(f"{ad} listede zaten var.")
    a["ekle"] = [x for x in a["ekle"] if urun_anahtar(x["liste"], x["ad"]) != k]
    a["gizli"] = [x for x in a["gizli"] if x != k]
    if v.get("sil"):
        a["gizli"].append(k)
    else:
        a["ekle"].append({"liste": liste, "ad": ad, "cins": bool(v.get("cins"))})
    b.execute("INSERT INTO ayar VALUES ('gonderimurun',?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (yaz(a),))
    return 0


def kurum_oku(b):
    s = b.execute("SELECT deger FROM ayar WHERE anahtar='kurumlar'").fetchone()
    return json.loads(s["deger"]) if s else []


def gonderim_oku(b, yil=None):
    yillar = [x["yil"] for x in b.execute("SELECT DISTINCT yil FROM gonderim ORDER BY yil DESC")]
    yil = yil or (yillar[0] if yillar else date.today().year)
    return {"yil": yil, "yillar": sorted({yil, date.today().year, *yillar}, reverse=True), "listeler": takip.LISTELER, "kurumlar": kurum_oku(b), "urunler": urun_listesi(b),
            "kayitlar": [{"tarih": "", "grup": "", "yeni": False, **json.loads(x["veri"]), "id": x["id"], "liste": x["liste"]} for x in b.execute("SELECT * FROM gonderim WHERE yil=? ORDER BY id", (yil,))]}


def gonderim_dosyasi(s, govde):
    return takip_dosyasi(takip.gonderim_oku, govde, takip.yil_bul(s.get("ad")) or date.today().year)


def gonderim_bak(s, govde):
    sonuc = []
    with closing(baglan()) as b:
        for d in gonderim_dosyasi(s, govde):
            eski = [json.loads(x["veri"]) for x in b.execute("SELECT veri FROM gonderim WHERE yil=? AND liste=?", (d["yil"], d["liste"]))]
            say = lambda tur, alan: sum(k[alan] for k in d["kayitlar"] if k["tur"] == tur)
            sonuc.append({"liste": d["liste"], "yil": d["yil"], "yer": len({okuyucu.sade(k["yer"]) for k in d["kayitlar"] if k["yer"]}), "adet": say("gonderim", "adet"), "fatura": say("fatura", "tutar"),
                          "uyarilar": d["uyarilar"], "eski": len(eski), "elle": sum(k["el"] for k in eski),
                          "yeni": 0 if d.get("kendi") else sum(bool(k.get("yeni")) for k in eski)})
    return sonuc


def gonderim_dosya_al(s, govde):
    """Dosyadaki listenin o yılki kayıtlarını değiştirir; öbür listelere ve yıllara dokunmaz, önce yedek alınır.
    koru=1: kurumun dosyası yüklenirken programda elle eklenmiş satırlar silinmez."""
    okunan = gonderim_dosyasi(s, govde)
    yedekle(f"gonderim-oncesi-{an()}")
    with closing(baglan()) as b, b:
        for d in okunan:
            # dosyada günü yazmayan faturaya, programda elle yazılmış tarih geri konur
            koru = s.get("koru") == "1" and not d.get("kendi")
            tarihler, silinen, anahtar = {}, [], lambda k: (okuyucu.sade(k["yer"]), round(k["tutar"], 2), okuyucu.sade(k["urun"]))
            for x in b.execute("SELECT id, veri FROM gonderim WHERE yil=? AND liste=? ORDER BY id", (d["yil"], d["liste"])).fetchall():
                k = json.loads(x["veri"])
                if koru and k.get("yeni"):
                    continue
                silinen.append((x["id"],))
                if k.get("tarih"):
                    tarihler.setdefault(anahtar(k), []).append(k["tarih"])
            for k in d["kayitlar"]:
                if k["tur"] == "fatura" and not k["tarih"] and tarihler.get(anahtar(k)):
                    k["tarih"] = tarihler[anahtar(k)].pop(0)
            b.executemany("DELETE FROM gonderim WHERE id=?", silinen)
            b.executemany("INSERT INTO gonderim (yil, liste, veri) VALUES (?,?,?)", [(yil_al(d["yil"]), d["liste"], yaz(gonderim_al(k))) for k in d["kayitlar"]])
            if d["kurumlar"]:
                b.execute("INSERT INTO ayar VALUES ('kurumlar',?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger", (yaz([metin(x) for x in d["kurumlar"]]),))
    return {"yil": okunan[0]["yil"]}


def yedekten_don(govde):
    gecici = VERI / "gelen-yedek.db"
    gecici.write_bytes(govde)
    try:
        with closing(baglan(gecici)) as g:
            if g.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Hata("Yedek dosyası bozuk.")
            for t, alan in (("donem", "tarih"), ("atolye", "veri"), ("pusula", "veri"), ("ayar", "deger")):
                g.execute(f"SELECT {alan} FROM {t} LIMIT 1")
            yedekle(f"geri-donus-oncesi-{an()}")
            with closing(baglan()) as b:
                g.backup(b)
        yukselt()
    except sqlite3.Error:
        raise Hata("Bu dosya İşyurdu Maliyet yedeği değil.")
    finally:
        gecici.unlink(missing_ok=True)


KAYDET = {"donem": yeni_donem, "donemtarih": donem_tarih, "atolye": atolye_kaydet, "pusula": pusula_kaydet, "dagitim": dagitim_kaydet, "urunal": urun_al, "ayar": ayar_kaydet, "personel": personel_kaydet, "sil": sil,
          "depo": depo_kaydet, "depohareket": depo_hareket, "depoayar": depo_ayar,
          "demirbas": demirbas_kaydet, "verilen": verilen_kaydet, "amortismanatolye": amortisman_atolye, "gonderim": gonderim_kaydet, "gonderimkayit": gonderim_kayit, "gonderimurun": gonderim_urun}
SABIT = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/hesap.js": ("hesap.js", "text/javascript"), "/takip.js": ("takip.js", "text/javascript"),
         "/stil.css": ("stil.css", "text/css"), "/logo.png": ("logo.png", "image/png"), "/bayrak.svg": ("bayrak.svg", "image/svg+xml")}


class Istek(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    son_ses, kapanis = time.time(), None
    cik = False  # güncelleme için program hemen kapansın

    @classmethod
    def kapat(cls):
        with KILIT:  # yarım kalan kayıt olmasın
            cls.cik = True

    def log_message(self, *a):
        pass

    def yanit(self, govde, tur="application/json; charset=utf-8", kod=200, ek=None):
        if not isinstance(govde, bytes):
            govde = json.dumps(govde, ensure_ascii=False).encode()
        self.send_response(kod)
        for k, d in {"Content-Type": tur, "Content-Length": str(len(govde)), "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Cache-Control": "no-store", **(ek or {})}.items():
            self.send_header(k, d)
        self.end_headers()
        self.wfile.write(govde)

    def indir(self, govde, ad, tur):
        self.yanit(govde, tur, ek={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(ad)}"})

    def calistir(self, isle):
        # Başka bir web sitesinin bu adrese istek göndermesini engeller.
        yerel, kaynak = f"127.0.0.1:{self.server.server_port}", self.headers.get("Origin")
        if self.headers.get("Host") != yerel or (kaynak and kaynak != f"http://{yerel}"):
            self.close_connection = True
            return self.yanit({"hata": "İzin yok"}, kod=403)
        try:
            with KILIT:
                isle()
        except Hata as e:
            self.yanit({"hata": str(e)}, kod=400)
        except (ConnectionError, TimeoutError):
            pass
        except Exception:
            with open(VERI / "hata.log", "a", encoding="utf-8") as f:
                f.write(f"{datetime.now()}\n{traceback.format_exc()}\n")
            self.yanit({"hata": "Beklenmeyen bir hata oldu. Ayrıntı Veri\\hata.log dosyasında."}, kod=500)

    def do_GET(self):
        self.calistir(self.oku)

    def do_POST(self):
        self.govde, boy = None, int(self.headers.get("Content-Length") or 0)
        if boy <= EN_BUYUK:
            self.govde = self.rfile.read(boy)
        else:
            self.close_connection = True
        self.calistir(self.isle)

    def oku(self):
        u = urlparse(self.path)
        s = {k: d[0] for k, d in parse_qs(u.query).items()}
        if u.path in SABIT:
            ad, tur = SABIT[u.path]
            return self.yanit((KAYNAK / ad).read_bytes(), tur if tur == "image/png" else tur + "; charset=utf-8")
        if u.path == "/api/kimlik":
            return self.yanit({"uygulama": UYGULAMA, "konum": str(VERI)})
        if u.path == "/api/surum":
            return self.yanit(guncelle.durum())
        if u.path == "/api/durum":
            return self.yanit(durum())
        if u.path in ("/api/donem", "/api/disa"):
            with closing(baglan()) as b:
                d = donem_oku(b, s.get("id"))
            if u.path == "/api/donem":
                return self.yanit(d)
            return self.indir(disaaktar.excel(d), f"İşyurdu Maliyet {d['ad']}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if u.path == "/api/atolyedisa":
            with closing(baglan()) as b:
                x = tek(b, "atolye", s.get("id"))
                d = donem_oku(b, x["donem_id"])
            a = next(a for a in d["atolyeler"] if a["id"] == x["id"])
            ad = re.sub(r'[\\/:*?"<>|]', " ", a["ad"].replace(" ATÖLYESİ", "")).strip()
            return self.indir(disaaktar.atolye_excel(a, d["ay"]), f"{ad} {d['ad']}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if u.path in ("/api/depo", "/api/depodisa", "/api/dokum", "/api/dokumdisa"):
            with closing(baglan()) as b:
                d = depo_oku(b, s.get("ay", "")) if "depo" in u.path else dokum_oku(b, s)
            if not u.path.endswith("disa"):
                return self.yanit(d)
            govde, ad = (disaaktar.depo_excel(d), f"Depo {d['ayAdi']}") if "depo" in u.path else (disaaktar.dokum_excel(d), f"Malzeme dökümü {d['aralik']}")
            return self.indir(govde, ad + ".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if u.path in ("/api/amortisman", "/api/amortismandisa", "/api/gonderim", "/api/gonderimdisa"):
            amortisman, yil = "amortisman" in u.path, yil_al(s["yil"]) if s.get("yil") else None
            with closing(baglan()) as b:
                d = amortisman_oku(b, yil or date.today().year) if amortisman else gonderim_oku(b, yil)
            if not u.path.endswith("disa"):
                return self.yanit(d)
            govde, ad = (disaaktar.amortisman_excel(d), "Amortisman takibi") if amortisman else (disaaktar.gonderim_excel(d), "Gönderim takibi")
            return self.indir(govde, f"{ad} {d['yil']}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if u.path == "/api/yedek":
            y = yedekle(f"elle-{an()}")
            return self.indir(y.read_bytes(), f"İşyurdu Maliyet Yedek {datetime.now():%Y-%m-%d %H%M}.db", "application/octet-stream")
        self.yanit({"hata": "Sayfa bulunamadı"}, kod=404)

    def isle(self):
        u = urlparse(self.path)
        s = {k: d[0] for k, d in parse_qs(u.query).items()}
        yol, kid = u.path, s.get("id", 0)
        if self.govde is None:
            raise Hata("Dosya 50 MB'den büyük olamaz.")
        if yol == "/api/ses":
            Istek.son_ses, Istek.kapanis = time.time(), None
            return self.yanit({})
        if yol == "/api/kapandi":
            Istek.kapanis = time.time()
            return self.yanit({})
        if yol == "/api/surumbak":
            if not guncelle.denetle():
                raise Hata("Yeni sürüme bakılamadı. İnternet bağlantısını kontrol edin.")
            return self.yanit(guncelle.durum())
        if yol == "/api/guncelle":
            if not getattr(sys, "frozen", False):
                raise Hata("Güncelleme yalnız derlenmiş programda çalışır.")
            if not guncelle.baslat(lambda: yedekle(f"guncelleme-oncesi-{an()}"), Istek.kapat):
                raise Hata("Yeni sürüm bulunamadı.")
            return self.yanit({})
        if yol == "/api/excelbak":
            return self.yanit(excel_bak(self.govde))
        if yol == "/api/excelal":
            return self.yanit(excel_al(self.govde))
        if yol == "/api/atolyebak":
            return self.yanit(atolye_bak(kid, self.govde))
        if yol == "/api/atolyeal":
            return self.yanit(atolye_al_excel(kid, self.govde))
        if yol == "/api/urunbak":
            return self.yanit(urun_bak(kid, s.get("ad", ""), self.govde))
        if yol == "/api/depobak":
            return self.yanit(depo_bak(self.govde))
        if yol == "/api/depoal":
            return self.yanit(depo_al(s.get("baslangic"), self.govde))
        for ad, isle in {"amortismanbak": amortisman_bak, "amortismanal": amortisman_al, "gonderimbak": gonderim_bak, "gonderimal": gonderim_dosya_al}.items():
            if yol == "/api/" + ad:
                return self.yanit(isle(s, self.govde))
        if yol == "/api/pencere":
            return self.yanit({"oldu": pencere.islem(s.get("is"))})
        if yol == "/api/yedektendon":
            yedekten_don(self.govde)
            return self.yanit({})
        kaydet = KAYDET.get(yol.removeprefix("/api/"))
        if not kaydet:
            return self.yanit({"hata": "Sayfa bulunamadı"}, kod=404)
        v = json.loads(self.govde or b"{}")
        with closing(baglan()) as b, b:
            kid = kaydet(b, v)
        self.yanit({"id": kid})


class Sunucu(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # Windows'ta ikinci kopyanın aynı kapıyı almasını önler


def sunucu_ac(ilk=47653):
    for kapi in range(ilk, ilk + 10):
        try:
            return Sunucu(("127.0.0.1", kapi), Istek)
        except OSError:
            continue
    raise RuntimeError("Boş bağlantı noktası bulunamadı.")

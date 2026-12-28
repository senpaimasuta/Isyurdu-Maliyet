"""Depo hesabı: listedeki miktardan pusulalarda kullanılanı düşer, atölye atölye kullanım dökümünü çıkarır. Kayıt değiştirmez."""
from okuyucu import sade

BIRIM = {"ad": "adet", "kg": "kilogram", "mt": "metre", "m": "metre", "pk": "paket", "ru": "rulo", "lt": "litre", "tk": "takim", "cf": "cift", "gr": "gram"}


def birim_es(b):
    """"KG" ile "Kilogram" aynı birimdir."""
    b = sade(b).rstrip(".")
    return BIRIM.get(b, b)


def yuvar(x):
    return round(x, 6) + 0.0  # -0.0 görünmesin


def giren(s):
    return s["miktar"] + sum(h["miktar"] for h in s["hareketler"])


def hesapla(satirlar, kullanim):
    """Malzeme adıyla eşleşir. Aynı ad birden çok fiyatla duruyorsa önce fiyatı tutan satırdan, sonra fiyatı en yakın olandan düşülür.

    Hiçbirinde kalmadıysa eksik miktar, fiyatı en yakın satırda eksi görünür; hiçbir kullanım kaybolmaz.
    """
    sonuc = [{**s, "giren": yuvar(giren(s)), "kullanilan": 0, "yerler": {}, "birimFarki": ""} for s in satirlar]
    adlar, olmayan = {}, {}
    for s in sonuc:
        adlar.setdefault(sade(s["ad"]), []).append(s)

    def dus(s, k, m):
        s["kullanilan"] = yuvar(s["kullanilan"] + m)
        s["yerler"][k["atolye"]] = yuvar(s["yerler"].get(k["atolye"], 0) + m)
        if birim_es(k["birim"]) != birim_es(s["birim"]):
            s["birimFarki"] = k["birim"]

    kalan_is = []
    for k in kullanim:  # önce fiyatı tutanlar: başka fiyatlı kullanım onların malını almasın
        uygun = adlar.get(sade(k["ad"]))
        if not uygun:
            e = olmayan.setdefault((sade(k["ad"]), birim_es(k["birim"])), {"ad": k["ad"], "birim": k["birim"], "miktar": 0, "tutar": 0, "yerler": {}})
            e["miktar"] += k["miktar"]
            e["tutar"] += k["miktar"] * k["fiyat"]
            e["yerler"][k["atolye"]] = yuvar(e["yerler"].get(k["atolye"], 0) + k["miktar"])
            continue
        m = k["miktar"]
        for s in uygun:
            if abs(s["fiyat"] - k["fiyat"]) < 0.005 and (al := min(m, max(0, s["giren"] - s["kullanilan"]))) > 0:
                dus(s, k, al)
                m = yuvar(m - al)
        if m > 0:
            kalan_is.append((uygun, k, m))
    for uygun, k, m in kalan_is:
        sirali = sorted(uygun, key=lambda s: abs(s["fiyat"] - k["fiyat"]))
        for s in sirali:
            if m > 0 and (al := min(m, max(0, s["giren"] - s["kullanilan"]))) > 0:
                dus(s, k, al)
                m = yuvar(m - al)
        if m > 0:
            dus(sirali[0], k, m)
    for s in sonuc:
        s["kalan"] = yuvar(s["giren"] - s["kullanilan"])
    return sonuc, sorted(({**e, "miktar": yuvar(e["miktar"]), "tutar": yuvar(e["tutar"])} for e in olmayan.values()), key=lambda e: -e["tutar"])


def dokum(kullanim):
    """Hangi atölye hangi malzemeden ne kadar, kaç liralık kullanmış; tutar pusuladaki fiyatla hesaplanır."""
    atolyeler, hepsi = {}, {}
    for k in kullanim:
        a = atolyeler.setdefault(sade(k["atolye"]), {"ad": k["atolye"], "m": {}})
        for yer in (a["m"], hepsi):
            e = yer.setdefault((sade(k["ad"]), birim_es(k["birim"])), {"ad": k["ad"], "birim": k["birim"], "miktar": 0, "tutar": 0, "yerler": {}})
            e["miktar"] += k["miktar"]
            e["tutar"] += k["miktar"] * k["fiyat"]
            e["yerler"][k["atolye"]] = yuvar(e["yerler"].get(k["atolye"], 0) + k["miktar"])

    def sirala(m):
        return sorted(({**e, "miktar": yuvar(e["miktar"]), "tutar": yuvar(e["tutar"])} for e in m.values()), key=lambda e: -e["tutar"])
    l = [{"ad": a["ad"], "malzemeler": sirala(a["m"]), "tutar": yuvar(sum(e["tutar"] for e in a["m"].values()))} for a in atolyeler.values()]
    return {"atolyeler": sorted(l, key=lambda a: -a["tutar"]), "malzemeler": sirala(hepsi), "tutar": yuvar(sum(a["tutar"] for a in l))}

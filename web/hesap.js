// Bütün maliyet hesabı tek yerde: ekran, çıktı ve deneme aynı işlevleri kullanır.
(function (kok) {
  const GIDERLER = [
    ["ucret", "Hükümlü Ücretleri", "Ücret"], ["sgk", "SGK Primi", "SGK"], ["yakacak", "Yakacak Alımları", "Yakacak"],
    ["akaryakit", "Akaryakıt ve Yağ Alımları", "Akaryakıt"], ["elektrik", "Elektrik Alımları", "Elektrik"],
    ["tuketim", "Diğer Tüketim Mal ve Malzeme Alımları", "Diğer tüketim"], ["musavir", "Diğer Müşavir Firma ve Kişilere Ödemeler", "Müşavir"],
    ["tasima", "Yük Taşıma Giderleri", "Yük taşıma"], ["digerhizmet", "Diğer Hizmet Alımları", "Diğer hizmet"],
    ["hizmet", "Hizmet Alımları", "Hizmet alımı"], ["amortisman", "Amortisman", "Amortisman"], ["yarimamul", "Yarı Mamul Kullanımı", "Yarı mamul"],
  ];
  const topla = (d, f) => d.reduce((t, x) => t + (f(x) || 0), 0);
  // Kuruşa yukarı yuvarlar; 9,49 gibi tam değerler kayan nokta yüzünden 9,50 olmasın.
  const yukari = x => Math.ceil(x * 100 - 1e-6) / 100;

  const kurus = x => Math.round(x * 100 + 1e-6) / 100;

  function pusula(p, a) {
    const malzeme = topla(p.kalemler, k => k.miktar * k.fiyat);
    const gider = topla(GIDERLER, ([k]) => p.giderler[k]);
    const maliyet = malzeme + gider;
    const satis = topla(p.satislar, s => s.adet * s.fiyat);
    const kdvsiz = a.fiyatKdvli ? satis / (1 + p.kdv / 100) : satis;
    const miktar = a.tur === "mal" ? (p.satislar[0]?.adet || 0) : topla(p.satislar, s => s.adet);
    const s = { malzeme, gider, maliyet, satis, kdvsiz, miktar, kar: kdvsiz - maliyet,
      isci: (p.giderler.ucret || 0) + (p.giderler.sgk || 0), birim: null, yuvarlak: null, amortismanFarki: 0, amortismanYeni: p.giderler.amortisman || 0 };
    if (a.tur === "mal" && miktar > 0) {
      s.birim = maliyet / miktar;
      s.yuvarlak = Math.round(s.birim * 100) / 100;
      if (Math.abs(s.yuvarlak * miktar - maliyet) > 0.0051) { // amortisman kuruşla yazıldığı için yarım kuruşa kadar fark tamam sayılır
        s.yuvarlak = yukari(s.birim);
        const fark = s.yuvarlak * miktar - maliyet;
        s.amortismanFarki = kurus(fark); s.amortismanYeni = kurus(s.amortismanYeni + fark);
      }
    }
    s.bos = !maliyet && !satis;
    s.eksik = !maliyet && satis > 0;       // satış var, maliyet yazılmamış: kârı yanıltır
    s.miktarsiz = maliyet > 0 && !miktar;
    s.oran = kdvsiz > 0 && !s.eksik ? s.kar / kdvsiz : null;
    return s;
  }

  // Toplamda maliyeti yazılmamış ürünlerin satışı kâra katılmaz; ayrıca gösterilir.
  function ozet(liste) {
    const t = { malzeme: 0, maliyet: 0, kdvsiz: 0, isci: 0, eksikSatis: 0, eksik: 0, zarar: 0, calisan: 0, giderler: {} };
    for (const { p, h } of liste) {
      if (h.bos) continue;
      t.calisan++;
      if (h.eksik) { t.eksik++; t.eksikSatis += h.kdvsiz; continue; }
      t.malzeme += h.malzeme; t.maliyet += h.maliyet; t.kdvsiz += h.kdvsiz; t.isci += h.isci;
      if (h.kar < -0.005) t.zarar++;
      for (const [k] of GIDERLER) t.giderler[k] = (t.giderler[k] || 0) + (p.giderler[k] || 0);
    }
    t.kar = t.kdvsiz - t.maliyet;
    t.oran = t.kdvsiz > 0 ? t.kar / t.kdvsiz : null;
    return t;
  }

  const atolye = a => { const satirlar = a.pusulalar.map(p => ({ p, h: pusula(p, a) })); return { a, satirlar, o: ozet(satirlar) }; };

  // Tutarı ağırlıklara göre kuruşu kuruşuna böler; artan kuruşlar en büyük küsurata gider.
  function dagit(tutar, agirlik) {
    const top = topla(agirlik, x => x), kurus = Math.round(tutar * 100);
    if (!top || kurus <= 0) return agirlik.map(() => 0);
    const ham = agirlik.map(x => kurus * x / top), pay = ham.map(Math.floor);
    let kalan = kurus - topla(pay, x => x);
    ham.map((x, i) => [x - pay[i], i]).sort((x, y) => y[0] - x[0]).forEach(([, i]) => { if (kalan > 0) { pay[i]++; kalan--; } });
    return pay.map(x => x / 100);
  }

  // Bütün atölyelerde kullanılan malzemeler: toplam miktar, tutar, en düşük ve en yüksek birim fiyat.
  function malzemeler(atolyeler) {
    const m = new Map();
    for (const a of atolyeler) for (const p of a.pusulalar) for (const k of p.kalemler) {
      if (!k.miktar) continue;
      const anahtar = k.ad.toLocaleUpperCase("tr") + "|" + k.birim.toLocaleUpperCase("tr");
      const e = m.get(anahtar) || { ad: k.ad, birim: k.birim, miktar: 0, tutar: 0, enaz: Infinity, encok: 0, yerler: new Set() };
      e.miktar += k.miktar; e.tutar += k.miktar * k.fiyat; e.enaz = Math.min(e.enaz, k.fiyat); e.encok = Math.max(e.encok, k.fiyat); e.yerler.add(a.ad);
      m.set(anahtar, e);
    }
    return [...m.values()].map(e => ({ ...e, yerler: [...e.yerler] })).sort((x, y) => y.tutar - x.tutar);
  }

  const H = { GIDERLER, pusula, ozet, atolye, dagit, malzemeler, yukari, kurus, topla };
  if (typeof module !== "undefined") module.exports = H; else kok.Hesap = H;
})(typeof window === "undefined" ? globalThis : window);

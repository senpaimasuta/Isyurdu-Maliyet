// Amortisman ve gönderim takibi sayfaları. Ortak parçalar app.js'tedir; oradan önce yüklenir.
const AY_AD = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
let AM = null, AS = { gorunum: "yil", atolye: "" }, GM = null, GS = { gorunum: "urun", liste: "", urun: "", ay: "", yer: "" }; // AM, GM: sunucudan gelen; AS, GS: ekranda seçilen
const topla = l => l.reduce((x, y) => x + y, 0);
const secenek = (l, secili) => l.map(([d, ad]) => `<option value="${kac(d)}"${String(d) === String(secili ?? "") ? " selected" : ""}>${kac(ad)}</option>`).join("");
const secim = (ad, etiket, l, secili, ek = "") => `<label class="alan"${ek}>${etiket}<select name="${ad}" data-takip="${ad}">${secenek(l, secili)}</select></label>`;
// Aylık payın kuruş yuvarlamasından doğan fark renklenmez
const kalanHucre = x => `<td class="r ${Math.abs(x) < 0.05 ? "soluk" : x < 0 ? "eks" : "art"}">${tl(x)}</td>`;
const aylar = () => AY_AD.map((a, i) => [i + 1, a]);
const sonraYazdir = () => setTimeout(() => print(), 50); // önce pencere kapansın, sayfa yeni seçimle çizilsin

// ---------- amortisman ----------
const AM_GORUNUM = [["yil", "Yıllık çizelge"], ["ay", "Tek ay"], ["demirbas", "Demirbaş listesi"]];
async function amGetir() {
  if (AS.ayi !== ay?.ay) { AS.ayi = ay?.ay; if (ay) { AS.yil = ay.ay.slice(0, 4); AS.ay = Number(ay.ay.slice(5)); } } // yukarıdan ay değişince buradaki seçim de değişir
  AS.ay ||= new Date().getMonth() + 1;
  AM ||= await api("amortisman" + (AS.yil ? "?yil=" + AS.yil : ""));
}
function amortismanSayfa() {
  if (!AM) return bekleyen("Amortisman takibi", amGetir);
  const dugmeler = `<button data-is="am-ekle">Demirbaş ekle</button><button${AM.demirbaslar.length ? "" : ' class="birincil"'} data-is="am-al">Dosyadan yükle</button>`;
  if (!AM.atolyeler.length) return ["Amortisman takibi", "", `<section class="kart bos"><h2>Henüz demirbaş yok</h2><p>Aylık amortisman takibi cetvelinizi yükleyin (Excel ya da LibreOffice) ya da demirbaşları elle ekleyin.</p><div class="dugmeler">${dugmeler}</div></section>`];
  if (!AM.atolyeler.some(a => a.ad === AS.atolye)) AS.atolye = "";
  const l = AM.atolyeler.filter(a => !AS.atolye || a.ad === AS.atolye), m = AS.ay, d = AM.demirbaslar.filter(x => !AS.atolye || x.atolye === AS.atolye), top = (k, n = 12) => topla(l.map(a => topla(a[k].slice(0, n))));
  const govde = { yil: amYil, ay: amAy, demirbas: amDemirbas }[AS.gorunum](l, d, m), yerAd = AS.atolye ? `, ${kac(kisaAd(AS.atolye))}` : "";
  return ["Amortisman takibi", `${AM.yil}${yerAd}`, `
    <h2 class="sadece-cikti">${{ yil: `Aylık amortisman takibi, ${AM.yil}`, ay: `Amortisman takibi, ${AY_AD[m - 1]} ${AM.yil}`, demirbas: `Demirbaş amortisman listesi, ${AM.yil}` }[AS.gorunum]}${yerAd}</h2>
    <section class="kart sonuclar"><div><span>${AM.yil} yılında ayrılacak</span><b>${tl(top("plan"))}</b><small>${d.length} demirbaş, tutarı ${tl(topla(d.map(x => x.tutar)))}</small></div>
      <div><span>Verilen</span><b>${tl(top("verilen"))}</b></div><div><span>${top("plan") - top("verilen") < -0.005 ? "Fazla verilen" : "Yıl sonuna kalan"}</span><b>${tl(Math.abs(top("plan") - top("verilen")))}</b></div>
      <div><span>${AY_AD[m - 1]} sonuna kadar kalan</span><b class="${top("plan", m) - top("verilen", m) < -0.005 ? "eks" : ""}">${tl(top("plan", m) - top("verilen", m))}</b><small>Ayrılacak ${tl(top("plan", m))}, verilen ${tl(top("verilen", m))}</small></div></section>
    <section class="kart ekran"><div class="alanlar" style="align-items:end">${secim("am-gorunum", "Görünüm", AM_GORUNUM, AS.gorunum)}${secim("am-yil", "Yıl", AM.yillar.map(y => [y, y]), AM.yil)}${secim("am-ay", "Ay", aylar(), m)}${secim("am-atolye", "Atölye", [["", "Bütün atölyeler"], ...AM.atolyeler.map(a => [a.ad, kisaAd(a.ad)])], AS.atolye)}</div>
      <div class="dugmeler" style="margin-top:14px">${dugmeler}<a class="dugme" href="/api/amortismandisa?yil=${AM.yil}">Excel'e aktar</a><button data-is="am-yazdir">Yazdır</button></div></section>${govde}`];
}
function amYil(l) {
  const sat = (ad, k, f, c = "") => `<tr${c}><td>${ad}</td>${k.map(f).join("")}${f(topla(k))}</tr>`, para = x => `<td class="r">${Math.abs(x) < 0.005 ? '<span class="soluk">0,00</span>' : tl(x)}</td>`;
  const uc = (p, v) => sat("Ayrılacak", p, para) + sat("Verilen", v, para) + sat("Kalan", p.map((x, i) => x - v[i]), kalanHucre, ' class="kalan"'), dik = k => AY_AD.map((_, i) => topla(l.map(a => a[k][i])));
  const grup = (ad, p, v) => `<tbody class="grup"><tr><th colspan="14" scope="rowgroup">${ad}</th></tr>${uc(p, v)}</tbody>`;
  return `<section class="kart"><h2>Aylık çizelge</h2><p class="ekran">Yeşil: daha verilecek. Kırmızı: fazla verilmiş. Verileni yazmak için ayın adına basın.</p><div class="kaydir"><table class="sik"><thead><tr><th></th>${AY_AD.map((a, i) => `<th class="r"><a href="#/amortisman" data-is="am-aya" data-ay="${i + 1}">${a}</a></th>`).join("")}<th class="r">Toplam</th></tr></thead>
    ${l.map(a => grup(kac(kisaAd(a.ad)), a.plan, a.verilen)).join("")}${l.length > 1 ? grup("BÜTÜN ATÖLYELER", dik("plan"), dik("verilen")) : ""}</table></div></section>`;
}
function amAy(l, _, m) {
  const say = (a, k, n) => topla(a[k].slice(0, n)), pusula = l.some(a => a.pusula[m - 1] != null), hucre = x => `<td class="r">${tl(x)}</td>`;
  const sat = (ad, p, v, pt, vt, y, giris) => `<tr><td>${ad}</td>${hucre(p)}<td class="r" style="width:150px">${giris ?? tl(v)}</td>${kalanHucre(p - v)}${hucre(pt)}${hucre(vt)}${kalanHucre(pt - vt)}${pusula ? `<td class="r">${y == null ? "" : tl(y)}${y != null && Math.abs(y - v) > 0.005 ? '<small class="ekran">verilenden farklı</small>' : ""}</td>` : ""}</tr>`;
  const deg = a => [a.plan[m - 1], a.verilen[m - 1], say(a, "plan", m), say(a, "verilen", m)], top = i => topla(l.map(a => deg(a)[i]));
  return `<section class="kart"><div class="ust"><h2>${AY_AD[m - 1]} ${AM.yil}</h2>${pusula ? '<button class="ekran" data-is="am-pusula">Pusulalardaki amortismanı yaz</button>' : ""}</div><p class="ekran">Verilen tutarı yazıp kutudan çıkınca kaydedilir.</p>
    <div class="kaydir"><table class="giris"><thead><tr><th>Atölye</th><th class="r">Bu ay ayrılacak</th><th class="r">Verilen</th><th class="r">Kalan</th><th class="r">Yıl başından ayrılacak</th><th class="r">Yıl başından verilen</th><th class="r">Kalan</th>${pusula ? '<th class="r">Pusulalarda yazan</th>' : ""}</tr></thead><tbody>
    ${l.map(a => sat(`<b>${kac(kisaAd(a.ad))}</b>`, ...deg(a), a.pusula[m - 1], `<input class="r" inputmode="decimal" data-verilen="${kac(a.ad)}" value="${paraYaz(a.verilen[m - 1])}" aria-label="${kac(kisaAd(a.ad))} atölyesine verilen">`)).join("")}</tbody>
    <tfoot>${sat("Toplam", top(0), top(1), top(2), top(3), pusula ? topla(l.map(a => a.pusula[m - 1] || 0)) : null)}</tfoot></table></div></section>`;
}
function amDemirbas(l, d) {
  const alt = (ad, x) => `<tr class="ara"><td colspan="4">${ad}</td><td class="r">${tl(topla(x.map(y => y.tutar)))}</td><td class="r">${tl(topla(x.map(y => y.yillik)))}</td><td class="r">${tl(topla(x.map(y => topla(y.plan))))}</td><td class="r">${tl(topla(x.map(y => Math.max(...y.plan))))}</td><td class="ekran"></td></tr>`;
  return `<section class="kart"><h2>Demirbaşlar</h2><p>Aylık pay, demirbaşın başladığı aydan yıl sonuna kadar eşit bölünür; sonraki yıllarda on ikiye bölünür.</p><div class="kaydir"><table><thead><tr><th>Demirbaş</th><th>Alındığı</th><th class="r">Kaç yıllık</th><th class="r">Son yılı</th><th class="r">Tutarı</th><th class="r">Yıllık amortisman</th><th class="r">${AM.yil} payı</th><th class="r">Aylık</th><th class="ekran"></th></tr></thead>
    ${l.map(a => [a, d.filter(x => x.atolye === a.ad)]).filter(([, x]) => x.length).map(([a, x]) => `<tbody class="grup"><tr><th colspan="9" scope="rowgroup">${kac(kisaAd(a.ad))}</th></tr>${x.map(y => `<tr${topla(y.plan) ? "" : ' class="sessiz"'}><td>${kac(y.ad)}${topla(y.plan) ? "" : `<small>${y.yil > AM.yil ? "Henüz başlamadı" : "Amortismanı bitti"}</small>`}</td><td>${y.ay > 1 ? AY_AD[y.ay - 1] + " " : ""}${y.yil}</td><td class="r">${y.omur}</td><td class="r">${y.yil + y.omur - 1}</td><td class="r">${tl(y.tutar)}</td><td class="r">${tl(y.yillik)}</td><td class="r">${tl(topla(y.plan))}</td><td class="r">${tl(Math.max(...y.plan))}</td><td class="r ekran"><button class="kucuk" data-is="am-duzenle" data-id="${y.id}" aria-label="${kac(y.ad)} demirbaşını düzenle">Düzenle</button></td></tr>`).join("")}${alt("Atölye toplamı", x)}</tbody>`).join("")}
    ${l.length > 1 ? `<tbody>${alt("Genel toplam", d)}</tbody>` : ""}</table></div></section>`;
}
function amPenceresi(x) {
  const adlar = [...new Set([...AM.atolyeler.map(a => a.ad), ...AM.adlar])];
  pencere(x ? "Demirbaşı düzenle" : "Demirbaş ekle", `${alan("ad", "Demirbaş adı", x?.ad, 'required maxlength="200"')}${alan("atolye", "Atölye", x?.atolye || AS.atolye, 'required list="am-atolyeler"')}<datalist id="am-atolyeler">${adlar.map(a => `<option value="${kac(a)}">`).join("")}</datalist>
    <div class="alanlar">${alan("yil", "Alındığı yıl", x?.yil || AM.yil, 'type="number" min="1990" max="2100" required')}<label class="alan">Başladığı ay<select name="ay">${secenek(aylar(), x?.ay || 1)}</select></label>${alan("omur", "Kaç yıllık", x?.omur || 5, 'type="number" min="1" max="100" required')}</div>
    <div class="alanlar">${alan("tutar", "Tutarı", paraYaz(x?.tutar || 0), 'inputmode="decimal" required')}${alan("yillik", "Yıllık amortisman", paraYaz(x?.yillik || 0), 'inputmode="decimal" placeholder="Boşsa hesaplanır"')}</div>
    <p class="soluk">Yıllık amortisman boş bırakılırsa tutar, yıl sayısına bölünür.</p>${x ? `<p><button type="button" class="kucuk tehlike" data-is="am-sil" data-id="${x.id}">Bu demirbaşı sil</button></p>` : ""}`, x ? "Kaydet" : "Ekle", async f => {
      const tutar = sayiOku(f.tutar), yillik = sayiOku(f.yillik);
      if (Number.isNaN(tutar + yillik)) throw Error("Tutar okunamadı.");
      await api("demirbas", { ...f, id: x?.id, tutar, yillik, ay: Number(f.ay) }); await yenile(); bildir(x ? "Kaydedildi." : "Demirbaş eklendi."); });
}
async function verilenYaz(tutarlar) {
  await api("verilen", { yil: AM.yil, ay: AS.ay, tutarlar });
  for (const [ad, x] of Object.entries(tutarlar)) AM.atolyeler.find(a => a.ad === ad).verilen[AS.ay - 1] = x;
  const odak = document.activeElement?.dataset.verilen; ciz();
  if (odak) { const g = [...document.querySelectorAll("[data-verilen]")].find(e => e.dataset.verilen === odak); g?.focus(); g?.select(); }
}

// ---------- gönderim ----------
const GM_GORUNUM = [["urun", "Yerler ve ürünler"], ["ay", "Yerler ve aylar"], ["ozet", "Ürün toplamları"], ["fatura", "Faturalar"], ["kurum", "İstihkak gönderilmeyen kurumlar"], ["kayit", "Kayıtlar (düzenle, sil)"]];
const TUR_AD = { gonderim: "Gönderim", fatura: "Fatura", uretim: "Üretim" };
const yerAnahtar = s => s.toLocaleLowerCase("tr").replace(/\(işyurdu\)/g, "").replace(/\s+/g, " ").trim(); // "X AÇIK (İŞYURDU)" faturası, "X AÇIK" gönderimiyle aynı satıra gelir
const adetYaz = x => x ? sayiYaz(x) : "";
const gmGetir = async () => { GM ||= await api("gonderim" + (GS.yil ? "?yil=" + GS.yil : "")); };
const tr = (a, b) => a.localeCompare(b, "tr");
// Seçilen süzgeçlerden geçen kayıtlar. Fatura yazılırken ürün adları birleşik olduğu için ürün süzgeci faturaya uygulanmaz.
const gmSuz = tur => GM.kayitlar.filter(k => k.tur === tur && (!GS.liste || k.liste === GS.liste) && (!GS.ay || k.ay === Number(GS.ay)) && (!GS.urun || tur === "fatura" || k.urun === GS.urun) && (!GS.yer || yerAnahtar(k.yer) === GS.yer));
function yerler(kayitlar, anahtar) {
  const s = new Map();
  for (const k of kayitlar) { const a = yerAnahtar(k.yer); if (!s.has(a)) s.set(a, { ad: k.yer, d: {}, t: 0 }); const y = s.get(a), n = anahtar(k); y.d[n] = (y.d[n] || 0) + k.adet; y.t += k.adet; }
  return s;
}
const faturaTop = l => topla(l.filter(k => !k.iade).map(k => k.tutar));
function gonderimSayfa() {
  if (!GM) return bekleyen("Gönderim takibi", gmGetir);
  const dugmeler = `<button data-is="gm-ekle">Kayıt ekle</button><button${GM.kayitlar.length ? "" : ' class="birincil"'} data-is="gm-al">Dosyadan yükle</button>`, yil = secim("gm-yil", "Yıl", GM.yillar.map(y => [y, y]), GM.yil);
  if (!GM.kayitlar.length) return ["Gönderim takibi", String(GM.yil), `${GM.yillar.length > 1 ? `<section class="kart"><div class="alanlar">${yil}</div></section>` : ""}<section class="kart bos"><h2>${GM.yil} yılında kayıt yok</h2><p>İstihkak, gömlek ve maket listelerinizi yükleyin; üçünü birlikte seçebilirsiniz (Excel ya da LibreOffice). Kayıtları elle de ekleyebilirsiniz.</p><div class="dugmeler">${dugmeler}</div></section>`];
  const urunler = [...new Set(GM.kayitlar.filter(k => k.tur === "gonderim" && (!GS.liste || k.liste === GS.liste)).map(k => k.urun))].sort(tr);
  if (!urunler.includes(GS.urun)) GS.urun = "";
  if (GS.yer && !GM.kayitlar.some(k => yerAnahtar(k.yer) === GS.yer)) GS.yer = "";
  const g = gmSuz("gonderim"), f = gmSuz("fatura"), iade = topla(f.filter(k => k.iade).map(k => k.tutar)), yerAd = GS.yer && GM.kayitlar.find(k => yerAnahtar(k.yer) === GS.yer).yer;
  const suz = [GS.liste, GS.urun, GS.ay && (GS.ay === "0" ? "ayı yazılmayanlar" : AY_AD[GS.ay - 1]), yerAd].filter(Boolean).map(kac).join(", "), ad = GM_GORUNUM.find(x => x[0] === GS.gorunum)[1];
  const ozet = GM.listeler.map(l => [l, g.filter(k => k.liste === l), f.filter(k => k.liste === l)]).filter(x => x[1].length || x[2].length);
  return ["Gönderim takibi", `${GM.yil}${suz ? ", " + suz : ""}`, `
    <h2 class="sadece-cikti">Gönderim takibi, ${GM.yil}: ${GS.gorunum === "kayit" ? "Kayıtlar" : ad}${suz && GS.gorunum !== "kurum" ? ` (${suz})` : ""}</h2>
    <section class="kart sonuclar${GS.gorunum === "kurum" ? " ekran" : ""}">${ozet.map(([l, x, y]) => `<div><span>${l}</span><b>${sayiYaz(topla(x.map(k => k.adet))) || 0} adet</b><small>${new Set([...x, ...y].map(k => yerAnahtar(k.yer))).size} yer${y.length && !GS.urun ? `, fatura ${tl(faturaTop(y))} TL` : ""}</small></div>`).join("")}${GS.urun ? "" : `<div><span>Fatura toplamı</span><b>${tl(faturaTop(f))}</b><small>${iade ? `Ayrıca ${tl(iade)} TL iade var, toplama katılmadı` : `${f.length} fatura`}</small></div>`}</section>
    <section class="kart ekran"><div class="alanlar" style="align-items:end">${secim("gm-gorunum", "Görünüm", GM_GORUNUM, GS.gorunum)}${yil}${secim("gm-liste", "Liste", [["", "Bütün listeler"], ...GM.listeler.map(l => [l, l])], GS.liste)}${secim("gm-urun", "Ürün", [["", "Bütün ürünler"], ...urunler.map(u => [u, u])], GS.urun)}${secim("gm-ay", "Ay", [["", "Bütün yıl"], ...aylar(), [0, "Ayı yazılmayanlar"]], GS.ay)}</div>
      <div class="dugmeler" style="margin-top:14px">${dugmeler}<a class="dugme" href="/api/gonderimdisa?yil=${GM.yil}">Excel'e aktar</a><button data-is="gm-yazdir">Yazdır</button>${yerAd ? `<button data-is="gm-yer-birak">${kac(yerAd)} seçimini kaldır</button>` : ""}</div></section>
    ${{ urun: gmUrun, ay: gmAy, ozet: gmOzet, fatura: gmFatura, kurum: gmKurum, kayit: gmKayit }[GS.gorunum](g, f)}`];
}
const gmKart = (baslik, tablo, bos) => `<section class="kart"><div class="ust"><h2>${baslik}</h2><input class="ekran" type="search" data-tablo="gm-tablo" placeholder="Listede ara" aria-label="Listede ara" style="width:220px"></div>${bos ? '<p>Bu seçimde kayıt yok.</p>' : `<div class="kaydir">${tablo}</div>`}</section>`;
const yerBag = (a, ad) => `<td><a href="#/gonderim" data-is="gm-yer" data-yer="${kac(a)}" title="Bu yerin kayıtlarını aç">${kac(ad)}</a></td>`;
// Yer satırları, sütunlarda ürün, liste ya da ay. Son sütunda o yerin faturası.
function yerTablo(baslik, g, f, sutunlar, anahtar) {
  const s = yerler(g, anahtar), fa = new Map();
  for (const k of f) if (!GS.urun) { const a = yerAnahtar(k.yer); if (!s.has(a)) s.set(a, { ad: k.yer, d: {}, t: 0 }); if (!k.iade) fa.set(a, (fa.get(a) || 0) + k.tutar); }
  const l = [...s].sort((x, y) => tr(x[1].ad, y[1].ad)), fat = !GS.urun && f.length;
  return gmKart(baslik, `<table id="gm-tablo" class="sik"><thead><tr><th>Yer</th>${sutunlar.map(([, ad]) => `<th class="r">${kac(ad)}</th>`).join("")}<th class="r">Toplam adet</th>${fat ? '<th class="r">Fatura (TL)</th>' : ""}</tr></thead><tbody>
    ${l.map(([a, y]) => `<tr>${yerBag(a, y.ad)}${sutunlar.map(([k]) => `<td class="r">${adetYaz(y.d[k])}</td>`).join("")}<td class="r"><b>${adetYaz(y.t)}</b></td>${fat ? `<td class="r">${paraYaz(fa.get(a))}</td>` : ""}</tr>`).join("")}</tbody>
    <tfoot><tr><td>Toplam, ${l.length} yer</td>${sutunlar.map(([k]) => `<td class="r">${adetYaz(topla(l.map(x => x[1].d[k] || 0)))}</td>`).join("")}<td class="r">${adetYaz(topla(l.map(x => x[1].t)))}</td>${fat ? `<td class="r">${tl(faturaTop(f))}</td>` : ""}</tr></tfoot></table>`, !l.length);
}
const gmUrun = (g, f) => GS.liste || GS.urun ? yerTablo("Yerlere giden ürünler", g, f, [...new Set(g.map(k => k.urun))].sort(tr).map(u => [u, u]), k => k.urun) : yerTablo("Yerlere giden adetler", g, f, GM.listeler.map(l => [l, l]), k => k.liste);
const gmAy = (g, f) => yerTablo("Yerlere aylara göre giden adetler", g, f, [...aylar(), ...(g.some(k => !k.ay) ? [[0, "Ayı yok"]] : [])].filter(([a]) => !GS.ay || a === Number(GS.ay)), k => k.ay);
function gmOzet(g) {
  const s = new Map(), bos = g.some(k => !k.ay), cek = (k, alan) => { const a = k.liste + "|" + k.urun; if (!s.has(a)) s.set(a, { ...k, gonderim: Array(13).fill(0), uretim: Array(13).fill(0) }); s.get(a)[alan][k.ay] += k.adet; };
  g.forEach(k => cek(k, "gonderim")); if (!GS.yer) gmSuz("uretim").forEach(k => cek(k, "uretim"));
  const l = [...s.values()].sort((x, y) => GM.listeler.indexOf(x.liste) - GM.listeler.indexOf(y.liste) || tr(x.urun, y.urun)), sat = (x, alan, ad) => `<tr><td>${ad}</td>${x[alan].slice(1).map(m => `<td class="r">${adetYaz(m)}</td>`).join("")}${bos ? `<td class="r">${adetYaz(x[alan][0])}</td>` : ""}<td class="r"><b>${adetYaz(topla(x[alan]))}</b></td></tr>`;
  return gmKart("Ürün toplamları", `<table id="gm-tablo" class="sik"><thead><tr><th>Ürün</th>${AY_AD.map(a => `<th class="r">${a}</th>`).join("")}${bos ? '<th class="r">Ayı yok</th>' : ""}<th class="r">Toplam</th></tr></thead><tbody>
    ${l.map(x => { const u = topla(x.uretim), n = topla(x.gonderim); return (n ? sat(x, "gonderim", `<b>${kac(x.urun)}</b><small>${x.liste}, gönderilen</small>`) : "") + (u ? sat(x, "uretim", `<b>${kac(x.urun)}</b><small>${x.liste}, üretilen</small>`) : ""); }).join("")}</tbody></table>`, !l.length);
}
function gmFatura(_, f) {
  const l = [...f].sort((x, y) => x.ay - y.ay || tr(x.yer, y.yer)), aylik = [...new Set(l.map(k => k.ay))];
  return `${aylik.length > 1 ? `<section class="kart"><h2>Aylara göre fatura</h2><div class="kaydir"><table><thead><tr><th>Ay</th><th class="r">Fatura sayısı</th><th class="r">Tutar</th></tr></thead><tbody>${aylik.map(a => { const x = l.filter(k => k.ay === a && !k.iade); return `<tr><td>${a ? AY_AD[a - 1] : "Ayı yok"}</td><td class="r">${x.length}</td><td class="r">${tl(faturaTop(x))}</td></tr>`; }).join("")}</tbody></table></div></section>` : ""}
    ${gmKart("Faturalar", `<table id="gm-tablo"><thead><tr><th>Yer</th><th>Liste</th><th>Ay</th><th>Ürün</th><th class="r">Tutar</th></tr></thead><tbody>${l.map(k => `<tr>${yerBag(yerAnahtar(k.yer), k.yer)}<td>${k.liste}</td><td>${k.ay ? AY_AD[k.ay - 1] : ""}</td><td>${kac(k.urun)}${k.iade ? ' <span class="etiket k">İade</span>' : ""}</td><td class="r${k.iade ? " eks" : ""}">${tl(k.tutar)}</td></tr>`).join("")}</tbody><tfoot><tr><td colspan="4">Toplam${l.some(k => k.iade) ? ", iadeler hariç" : ""}</td><td class="r">${tl(faturaTop(l))}</td></tr></tfoot></table>`, !l.length)}`;
}
function gmKurum() {
  const giden = new Set(GM.kayitlar.filter(k => k.liste === "İstihkak" && k.tur === "gonderim").map(k => yerAnahtar(k.yer))), l = [...new Set(GM.kurumlar)].filter(k => !giden.has(yerAnahtar(k)));
  return gmKart(`${GM.yil} yılında istihkak gönderilmeyen ${l.length} kurum`, `<table id="gm-tablo"><thead><tr><th style="width:60px">Sıra</th><th>Kurum</th></tr></thead><tbody>${l.map((k, i) => `<tr><td>${i + 1}</td><td>${kac(k)}</td></tr>`).join("")}</tbody></table>`, !l.length).replace("Bu seçimde kayıt yok.", GM.kurumlar.length ? "Listedeki bütün kurumlara gönderilmiş." : "Kurum adları istihkak dosyasından gelir. Önce o dosyayı yükleyin.").replace('class="kaydir"', 'class="kaydir sutunlu"');
}
function gmKayit(g, f) {
  const l = [...g, ...f, ...(GS.yer ? [] : gmSuz("uretim"))].sort((x, y) => y.id - x.id);
  return gmKart(`${l.length} kayıt`, `<table id="gm-tablo"><thead><tr><th>Yer</th><th>Liste</th><th>Kayıt</th><th>Ay</th><th>Ürün</th><th class="r">Adet</th><th class="r">Tutar</th><th class="ekran"></th></tr></thead><tbody>
    ${l.map(k => `<tr><td>${kac(k.yer)}</td><td>${k.liste}</td><td>${TUR_AD[k.tur]}</td><td>${k.ay ? AY_AD[k.ay - 1] : ""}</td><td>${kac(k.urun)}${k.iade ? ' <span class="etiket k">İade</span>' : ""}</td><td class="r">${adetYaz(k.adet)}</td><td class="r">${paraYaz(k.tutar)}</td><td class="r ekran"><button class="kucuk" data-is="gm-duzenle" data-id="${k.id}" aria-label="${kac(k.yer || k.urun)} kaydını düzenle">Düzenle</button></td></tr>`).join("")}</tbody></table>`, !l.length);
}
function gmPenceresi(x) {
  const liste = x?.liste || GS.liste || GM.listeler[0], tek = a => [...new Set(GM.kayitlar.map(k => k[a]).filter(Boolean))].sort(tr), yerAd = GS.yer && GM.kayitlar.find(k => yerAnahtar(k.yer) === GS.yer)?.yer;
  pencere(x ? "Kaydı düzenle" : "Kayıt ekle", `<div class="alanlar"><label class="alan">Kayıt<select name="tur">${secenek(Object.entries(TUR_AD), x?.tur || "gonderim")}</select></label><label class="alan">Liste<select name="liste">${secenek(GM.listeler.map(l => [l, l]), liste)}</select></label><label class="alan">Ay<select name="ay">${secenek([...aylar(), [0, "Yazılmadı"]], x ? x.ay : GS.ay || (ay ? Number(ay.ay.slice(5)) : new Date().getMonth() + 1))}</select></label></div>
    ${alan("yer", "Gönderilen yer", x?.yer ?? (yerAd || ""), 'list="gm-yerler" maxlength="200"')}${alan("urun", "Ürün", x?.urun ?? GS.urun, 'list="gm-urunler" maxlength="200"')}<datalist id="gm-yerler">${[...new Set([...tek("yer"), ...GM.kurumlar])].map(a => `<option value="${kac(a)}">`).join("")}</datalist><datalist id="gm-urunler">${tek("urun").map(a => `<option value="${kac(a)}">`).join("")}</datalist>
    <div class="alanlar">${alan("adet", "Adet", sayiYaz(x?.adet), 'inputmode="decimal"')}${alan("tutar", "Fatura tutarı (TL)", paraYaz(x?.tutar), 'inputmode="decimal"')}</div><label id="gm-iade"><input type="checkbox" name="iade"${x?.iade ? " checked" : ""}> Bu fatura iade edildi</label>
    ${x ? `<p><button type="button" class="kucuk tehlike" data-is="gm-sil" data-id="${x.id}">Bu kaydı sil</button></p>` : ""}`, x ? "Kaydet" : "Ekle", async f => {
      const fatura = f.tur === "fatura", adet = fatura ? 0 : sayiOku(f.adet), tutar = fatura ? sayiOku(f.tutar) : 0;
      if (Number.isNaN(adet + tutar)) throw Error("Adet ya da tutar okunamadı.");
      await api("gonderim", { id: x?.id, yil: GM.yil, tur: f.tur, liste: f.liste, ay: Number(f.ay), yer: f.tur === "uretim" ? "" : f.yer, urun: f.urun, adet, tutar, iade: fatura && !!f.iade }); await yenile(); bildir(x ? "Kaydedildi." : "Kayıt eklendi."); });
  const p = $("#pencere"), s = p.querySelector("[name=tur]"), kutu = ad => p.querySelector(`[name=${ad}]`).closest("label");
  s.onchange = () => { kutu("adet").hidden = s.value === "fatura"; kutu("tutar").hidden = $("#gm-iade").hidden = s.value !== "fatura"; kutu("yer").hidden = s.value === "uretim"; }; s.onchange();
}
const uyariListe = u => u.length ? `<div class="uyari secim"><b>Dosyada dikkat edilecekler:</b><ul class="notlar">${u.map(m => `<li>${kac(m)}</li>`).join("")}</ul></div>` : "";

const TAKIP_ISLER = {
  "am-ekle": () => amPenceresi(),
  "am-duzenle": e => amPenceresi(AM.demirbaslar.find(x => x.id === Number(e.dataset.id))),
  "am-sil": e => { const x = AM.demirbaslar.find(x => x.id === Number(e.dataset.id)); $("#pencere").close();
    pencere("Silinsin mi?", `<p><b>${kac(x.ad)}</b>, ${kac(kisaAd(x.atolye))} atölyesinden ve bütün yılların hesabından silinecek. Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur: "demirbas", id: x.id }); await yenile(); bildir("Silindi."); }, true); },
  "am-aya": e => { AS.ay = Number(e.dataset.ay); AS.gorunum = "ay"; ciz(); },
  "am-pusula": () => { const i = AS.ay - 1, l = AM.atolyeler.filter(a => (!AS.atolye || a.ad === AS.atolye) && a.pusula[i] && Math.abs(a.pusula[i] - a.verilen[i]) > 0.005);
    if (!l.length) return bildir("Verilen tutarlar pusulalardakiyle zaten aynı.");
    pencere("Pusulalardaki amortismanı yaz", `<p>${AY_AD[i]} ${AM.yil} için pusulalarda yazan toplamlar, verilen tutarların yerine geçecek:</p><div class="secim"><table><thead><tr><th>Atölye</th><th class="r">Şimdi</th><th class="r">Yazılacak</th></tr></thead><tbody>${l.map(a => `<tr><td>${kac(kisaAd(a.ad))}</td><td class="r">${tl(a.verilen[i])}</td><td class="r"><b>${tl(a.pusula[i])}</b></td></tr>`).join("")}</tbody></table></div>`, "Yaz", async () => { await verilenYaz(Object.fromEntries(l.map(a => [a.ad, a.pusula[i]]))); bildir("Yazıldı."); }); },
  "am-yazdir": () => pencere("Yazdır", `<label class="alan">Ne yazdırılsın?<select name="gorunum">${secenek(AM_GORUNUM, AS.gorunum)}</select></label><label class="alan">Atölye<select name="atolye">${secenek([["", "Bütün atölyeler"], ...AM.atolyeler.map(a => [a.ad, kisaAd(a.ad)])], AS.atolye)}</select></label><label class="alan">Ay (“Tek ay” için)<select name="ay">${secenek(aylar(), AS.ay)}</select></label>`, "Yazdır", async f => { Object.assign(AS, f, { ay: Number(f.ay) }); ciz(); sonraYazdir(); }),
  "am-al": () => dosyaSec(TABLO, false, async ([d]) => {
    const yol = is => `${is}?ad=${encodeURIComponent(d.name)}`, x = await api(yol("amortismanbak"), d);
    pencere("Amortisman cetvelini yükle", `<p><b>${x.yil}</b> yılı: ${x.atolye} atölyede <b>${x.demirbas} demirbaş</b>. Yılda ayrılacak ${tl(x.yillik)} TL, verilen ${tl(x.verilen)} TL.</p>${uyariListe(x.uyarilar)}${x.eski || x.eskiVerilen ? `<p class="uyari">Şimdiki ${x.eski} demirbaşın${x.eskiVerilen ? ` ve ${x.yil} yılında verilen ${tl(x.eskiVerilen)} TL'nin` : ""} yerine geçer. Önce yedek alınır.</p>` : ""}`, "Yükle", async () => { AS.yil = (await api(yol("amortismanal"), d)).yil; await yenile(); bildir("Amortisman cetveli yüklendi."); }); }),
  "gm-ekle": () => gmPenceresi(),
  "gm-duzenle": e => gmPenceresi(GM.kayitlar.find(x => x.id === Number(e.dataset.id))),
  "gm-sil": e => { const x = GM.kayitlar.find(x => x.id === Number(e.dataset.id)); $("#pencere").close();
    pencere("Silinsin mi?", `<p><b>${kac(x.yer || x.urun)}</b>, ${x.ay ? AY_AD[x.ay - 1] + " " : ""}${GM.yil}: ${x.tur === "fatura" ? `${tl(x.tutar)} TL fatura` : `${sayiYaz(x.adet)} ${kac(x.urun)}`} silinecek. Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur: "gonderim", id: x.id }); await yenile(); bildir("Silindi."); }, true); },
  "gm-yer": e => { GS.yer = e.dataset.yer; GS.gorunum = "kayit"; ciz(); scrollTo(0, 0); },
  "gm-yer-birak": () => { GS.yer = ""; ciz(); },
  "gm-yazdir": () => pencere("Yazdır", `<label class="alan">Ne yazdırılsın?<select name="gorunum">${secenek(GM_GORUNUM.map(([k, a]) => [k, k === "kayit" ? "Kayıtlar" : a]), GS.gorunum)}</select></label><label class="alan">Liste<select name="liste">${secenek([["", "Bütün listeler"], ...GM.listeler.map(l => [l, l])], GS.liste)}</select></label><label class="alan">Ay<select name="ay">${secenek([["", "Bütün yıl"], ...aylar()], GS.ay)}</select></label>${GS.urun || GS.yer ? '<p class="soluk">Sayfada seçili ürün ya da yer varsa yalnız o yazdırılır.</p>' : ""}`, "Yazdır", async f => { Object.assign(GS, f); ciz(); sonraYazdir(); }),
  "gm-al": () => dosyaSec(TABLO, true, async dosyalar => {
    const liste = [], yol = (is, d) => `${is}?ad=${encodeURIComponent(d.name)}`;
    for (const d of dosyalar) { try { liste.push({ d, x: await api(yol("gonderimbak", d), d) }); } catch (e) { liste.push({ d, hata: e.message }); } }
    const iyi = liste.filter(l => l.x), hepsi = iyi.flatMap(l => l.x), eski = hepsi.filter(x => x.eski);
    if (!iyi.length) throw Error(liste.map(l => `${l.d.name}: ${l.hata}`).join(" "));
    const cift = hepsi.map(x => x.liste + x.yil); if (new Set(cift).size < cift.length) throw Error("Aynı listeden ve aynı yıldan iki dosya seçildi. Birini seçin.");
    pencere("Gönderim listelerini yükle", `<ul>${liste.map(l => l.hata ? `<li class="eks">${kac(l.d.name)}: ${kac(l.hata)}</li>` : l.x.map(x => `<li><b>${x.liste} ${x.yil}</b>: ${x.yer} yer, ${sayiYaz(x.adet) || 0} adet${x.fatura ? `, fatura ${tl(x.fatura)} TL` : ""}</li>`).join("")).join("")}</ul>${uyariListe(hepsi.flatMap(x => x.uyarilar))}${eski.length ? `<p class="uyari">Yerine geçilecek: ${eski.map(x => `${x.liste} ${x.yil}, ${x.eski} kayıt${x.elle ? ` (${x.elle} tanesi elle yazılmış)` : ""}`).join("; ")}. Öbür listelere dokunulmaz, önce yedek alınır.</p>` : ""}`, "Yükle", async () => {
      for (const l of iyi) GS.yil = (await api(yol("gonderimal", l.d), l.d)).yil;
      GS.yer = GS.urun = ""; await yenile(); bildir("Gönderim listeleri yüklendi."); }); }),
};
function takipDegis(e) { // sayfadaki seçimler
  const v = e.target.value;
  ({ "am-gorunum": () => AS.gorunum = v, "am-atolye": () => AS.atolye = v, "am-ay": () => AS.ay = Number(v), "am-yil": () => { AS.yil = v; AM = null; },
    "gm-gorunum": () => GS.gorunum = v, "gm-liste": () => GS.liste = v, "gm-urun": () => GS.urun = v, "gm-ay": () => GS.ay = v, "gm-yil": () => { GS.yil = v; GM = null; } })[e.target.dataset.takip]();
  ciz();
}

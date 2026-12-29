// Amortisman ve gönderim takibi sayfaları. Ortak parçalar app.js'tedir; oradan önce yüklenir.
const AY_AD = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
let AM = null, AS = { atolye: "" }, GM = null, GS = { q: "", sec: "", ay: "" }; // AM, GM: sunucudan gelen; AS, GS: ekranda seçilen. bas: yalnız yazdırılırken gösterilecek bölüm
const topla = l => l.reduce((x, y) => x + y, 0);
const secenek = (l, secili) => l.map(([d, ad]) => `<option value="${kac(d)}"${String(d) === String(secili ?? "") ? " selected" : ""}>${kac(ad)}</option>`).join("");
const secim = (ad, etiket, l, secili) => `<label class="alan">${etiket}<select name="${ad}" data-takip="${ad}">${secenek(l, secili)}</select></label>`;
const kalanRenk = x => Math.abs(x) < 0.005 ? "soluk" : x < 0 ? "eks" : "art"; // artı yeşil, eksi kırmızı
const kalanHucre = x => `<td class="r ${kalanRenk(x)}">${tl(x)}</td>`;
const paraHucre = x => `<td class="r${Math.abs(x) < 0.005 ? " soluk" : ""}">${tl(x)}</td>`;
const aylar = () => AY_AD.map((a, i) => [i + 1, a]);
const takipYol = () => decodeURIComponent((location.hash || "").split("/")[2] || "");
function bas(s, deger) { // önce pencere kapansın, sayfa yalnız istenen bölümle çizilsin; yazdırınca eski hâline döner
  s.bas = deger; ciz();
  addEventListener("afterprint", () => { s.bas = null; ciz(); }, { once: true });
  setTimeout(() => print(), 50);
}

// ---------- amortisman ----------
const AM_GORUNUM = [["", "Aylara göre"], ["yillar", "Yıllara göre"], ["ay", "Tek ay"], ["demirbas", "Demirbaş listesi"]];
const yilPay = (x, y) => y >= x.yil && y < x.yil + x.omur ? x.yillik : 0;
function yilKalan(x, y) { // demirbaşın yıl sonunda amortismana ayrılmamış tutarı (takip.py'deki kalan ile aynı)
  if (y < x.yil) return 0;
  const k = x.tutar - x.yillik * Math.min(y - x.yil + 1, x.omur);
  return Math.abs(k) < 1 && y >= x.yil + x.omur - 1 ? 0 : k;
}
async function amGetir() {
  if (AS.ayi !== ay?.ay) { AS.ayi = ay?.ay; if (ay) { AS.yil = ay.ay.slice(0, 4); AS.ay = Number(ay.ay.slice(5)); } } // yukarıdan ay değişince buradaki seçim de değişir
  AS.ay ||= new Date().getMonth() + 1;
  AM ||= await api("amortisman" + (AS.yil ? "?yil=" + AS.yil : ""));
}
function amortismanSayfa() {
  if (!AM) return bekleyen("Amortisman takibi", amGetir);
  const yol = takipYol(), tek = /^d\d+$/.test(yol) && AM.demirbaslar.find(x => x.id === Number(yol.slice(1)));
  if (tek) return amTek(tek);
  const dugmeler = `<button data-is="am-atolye">Atölye ekle</button><button data-is="am-ekle">Demirbaş ekle</button><button${AM.demirbaslar.length ? "" : ' class="birincil"'} data-is="am-al">Dosyadan yükle</button>`;
  if (!AM.atolyeler.length) return ["Amortisman takibi", "", `<section class="kart bos"><h2>Henüz demirbaş yok</h2><p>Aylık amortisman takibi cetvelinizi yükleyin (Excel ya da LibreOffice) ya da atölye ve demirbaşları elle ekleyin.</p><div class="dugmeler">${dugmeler}</div></section>`];
  if (!AM.atolyeler.some(a => a.ad === AS.atolye)) AS.atolye = "";
  const gorunum = AM_GORUNUM.some(x => x[0] === yol) ? yol : "", cizim = { "": amYil, yillar: amYillar, ay: amAy, demirbas: amDemirbas };
  const l = AM.atolyeler.filter(a => !AS.atolye || a.ad === AS.atolye), m = AS.ay, d = AM.demirbaslar.filter(x => !AS.atolye || x.atolye === AS.atolye), top = (k, n = 12) => topla(l.map(a => topla(a[k].slice(0, n))));
  const yerAd = AS.atolye ? `, ${kac(kisaAd(AS.atolye))}` : "", kalan = n => top("plan", n) - top("verilen", n), defter = topla(d.map(x => yilKalan(x, AM.yil)));
  return ["Amortisman takibi", `${AM.yil}${yerAd}`, `
    <h2 class="sadece-cikti">Amortisman takibi, ${AM.yil}${yerAd}</h2>
    <section class="kart sonuclar"><div><span>${AM.yil} yılında ayrılacak</span><b>${tl(top("plan"))}</b><small>${d.length} demirbaş, tutarı ${tl(topla(d.map(x => x.tutar)))}</small></div>
      <div><span>${AM.yil} yılında verilen</span><b>${tl(top("verilen"))}</b></div>
      <div><span>${AY_AD[m - 1]} sonuna kadar kalan</span><b class="${kalanRenk(kalan(m))}">${tl(kalan(m))}</b><small>Ayrılacak ${tl(top("plan", m))}, verilen ${tl(top("verilen", m))}</small></div>
      <div><span>Yıl sonuna kalan</span><b class="${kalanRenk(kalan())}">${tl(kalan())}</b><small>${kalan() < -0.005 ? "Fazla verilmiş" : "Daha verilecek"}</small></div>
      <div><span>Demirbaşlardan kalan tutar</span><b class="${kalanRenk(defter)}">${tl(defter)}</b><small>${AM.yil} sonunda, sonraki yıllara</small></div></section>
    <section class="kart ekran"><div class="alanlar" style="align-items:end">${secim("am-gorunum", "Görünüm", AM_GORUNUM, gorunum)}${secim("am-yil", "Yıl", AM.yillar.map(y => [y, y]), AM.yil)}${secim("am-ay", "Ay", aylar(), m)}${secim("am-atolye", "Atölye", [["", "Bütün atölyeler"], ...AM.atolyeler.map(a => [a.ad, kisaAd(a.ad)])], AS.atolye)}</div>
      <div class="dugmeler" style="margin-top:14px">${dugmeler}<a class="dugme" href="/api/amortismandisa?yil=${AM.yil}">Excel'e aktar</a><button data-is="am-yazdir">Yazdır</button></div></section>
    ${(AS.bas || [gorunum]).map(g => cizim[g](l, d, m)).join("")}`];
}
function amYil(l) {
  const sat = (ad, k, f, c = "") => `<tr${c}><td>${ad}</td>${k.map(f).join("")}${f(topla(k))}</tr>`;
  const uc = (p, v) => sat("Ayrılacak", p, paraHucre) + sat("Verilen", v, paraHucre) + sat("Kalan", p.map((x, i) => x - v[i]), kalanHucre, ' class="kalan"'), dik = k => AY_AD.map((_, i) => topla(l.map(a => a[k][i])));
  const grup = (ad, p, v) => `<tbody class="grup"><tr><th colspan="14" scope="rowgroup">${ad}</th></tr>${uc(p, v)}</tbody>`;
  return `<section class="kart"><h2>${AM.yil} yılı, aylara göre</h2><p class="ekran">Yeşil: daha verilecek. Kırmızı: fazla verilmiş. Verileni yazmak için ayın adına basın.</p><div class="kaydir"><table class="sik"><thead><tr><th></th>${AY_AD.map((a, i) => `<th class="r"><a href="#/amortisman/ay" data-is="am-aya" data-ay="${i + 1}">${a}</a></th>`).join("")}<th class="r">Toplam</th></tr></thead>
    ${l.map(a => grup(kac(kisaAd(a.ad)), a.plan, a.verilen)).join("")}${l.length > 1 ? grup("BÜTÜN ATÖLYELER", dik("plan"), dik("verilen")) : ""}</table></div></section>`;
}
// Her yıl bir satır: ilk demirbaşın alındığı yıldan, süresi en son bitecek demirbaşın son yılına kadar
function amYillar(l, d) {
  const buYil = new Date().getFullYear(), verilen = y => topla(l.map(a => AM.yillikVerilen[y]?.[a.ad] || 0)), pay = (x, y) => topla(x.map(z => yilPay(z, y)));
  const ilk = Math.min(AM.yil, ...d.map(x => x.yil)), son = Math.max(AM.yil, ...d.map(x => x.yil + x.omur - 1)), yillar = AM.yillar.filter(y => y >= ilk && y <= son || verilen(y)), eksik = yillar.some(y => y < buYil && !verilen(y));
  const satir = y => { const p = pay(d, y), v = verilen(y); return `<tr${y === AM.yil ? ' class="ara"' : ""}><td><a href="#/amortisman" data-is="am-yila" data-yil="${y}" title="${y} yılını aylara göre aç">${y}</a></td>${l.length > 1 ? l.map(a => paraHucre(pay(d.filter(x => x.atolye === a.ad), y))).join("") : ""}<td class="r"><b>${tl(p)}</b></td><td class="r">${paraYaz(v)}</td>${v || y >= buYil ? kalanHucre(p - v) : "<td></td>"}${kalanHucre(topla(d.map(x => yilKalan(x, y))))}</tr>`; };
  return `<section class="kart"><h2>Yıllara göre, ${yillar[0]}-${yillar.at(-1)}</h2><p>${eksik ? "Verilen tutarı hiç girilmemiş eski yılların kalanı boş bırakılır. " : ""}“Demirbaşlardan kalan tutar”, yıl sonunda henüz amortismana ayrılmamış tutardır.</p><div class="kaydir"><table class="sik"><thead><tr><th>Yıl</th>${l.length > 1 ? l.map(a => `<th class="r">${kac(kisaAd(a.ad))}</th>`).join("") : ""}<th class="r">Ayrılacak</th><th class="r">Verilen</th><th class="r">Kalan</th><th class="r">Demirbaşlardan kalan tutar</th></tr></thead><tbody>${yillar.map(satir).join("")}</tbody></table></div></section>`;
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
  const alt = (ad, x) => `<tr class="ara"><td colspan="4">${ad}</td><td class="r">${tl(topla(x.map(y => y.tutar)))}</td><td class="r">${tl(topla(x.map(y => y.yillik)))}</td><td class="r">${tl(topla(x.map(y => topla(y.plan))))}</td><td class="r">${tl(topla(x.map(y => Math.max(...y.plan))))}</td>${kalanHucre(topla(x.map(y => yilKalan(y, AM.yil))))}<td class="ekran"></td></tr>`;
  const satir = y => `<tr${topla(y.plan) ? "" : ' class="sessiz"'}><td><a href="#/amortisman/d${y.id}" title="Bütün yıllarını aç">${kac(y.ad)}</a>${topla(y.plan) ? "" : `<small>${y.yil > AM.yil ? "Henüz başlamadı" : "Amortismanı bitti"}</small>`}</td><td>${y.ay > 1 ? AY_AD[y.ay - 1] + " " : ""}${y.yil}</td><td class="r">${y.omur}</td><td class="r">${y.yil + y.omur - 1}</td><td class="r">${tl(y.tutar)}</td><td class="r">${tl(y.yillik)}</td><td class="r">${tl(topla(y.plan))}</td><td class="r">${tl(Math.max(...y.plan))}</td>${kalanHucre(yilKalan(y, AM.yil))}<td class="r ekran"><button class="kucuk" data-is="am-duzenle" data-id="${y.id}" aria-label="${kac(y.ad)} demirbaşını düzenle">Düzenle</button></td></tr>`;
  return `<section class="kart"><h2>Demirbaşlar</h2><p class="ekran">Bir demirbaşın bütün yıllarını görmek için adına basın.</p><div class="kaydir"><table class="sik"><thead><tr><th>Demirbaş</th><th>Alındığı</th><th class="r">Kaç yıllık</th><th class="r">Son yılı</th><th class="r">Tutarı</th><th class="r">Yıllık amortisman</th><th class="r">${AM.yil} payı</th><th class="r">Aylık</th><th class="r">${AM.yil} sonunda kalan</th><th class="ekran"></th></tr></thead>
    ${l.map(a => { const x = d.filter(y => y.atolye === a.ad), ad = kac(kisaAd(a.ad)); return `<tbody class="${x.length ? "" : "ekran"}"><tr class="grup"><th colspan="9" scope="rowgroup">${ad}</th><th class="r ekran"><button class="kucuk" data-is="am-ekle" data-atolye="${kac(a.ad)}" aria-label="${ad} atölyesine demirbaş ekle">Demirbaş ekle</button></th></tr>${x.map(satir).join("")}${x.length ? alt("Atölye toplamı", x) : `<tr><td colspan="9" class="soluk">Bu atölyede demirbaş yok.</td><td class="r"><button class="kucuk tehlike" data-is="am-atolye-sil" data-atolye="${kac(a.ad)}">Atölyeyi kaldır</button></td></tr>`}</tbody>`; }).join("")}
    ${l.length > 1 ? `<tbody>${alt("Genel toplam", d)}</tbody>` : ""}</table></div></section>`;
}
function amTek(x) { // bir demirbaşın bütün yılları
  const yillar = Array.from({ length: x.omur }, (_, i) => x.yil + i), buYil = new Date().getFullYear(), kalan = yilKalan(x, buYil);
  return [kac(x.ad), kac(kisaAd(x.atolye)), `<h2 class="sadece-cikti">${kac(x.ad)}, ${kac(kisaAd(x.atolye))}</h2>
    <section class="kart sonuclar"><div><span>Tutarı</span><b>${tl(x.tutar)}</b></div><div><span>Yıllık amortisman</span><b>${tl(x.yillik)}</b></div><div><span>Süresi</span><b>${x.yil}-${x.yil + x.omur - 1}</b><small>${x.omur} yıl</small></div><div><span>${buYil} sonunda kalan</span><b class="${kalanRenk(kalan)}">${tl(kalan)}</b></div></section>
    <section class="kart"><div class="ust"><h2>Yıllara göre</h2><div class="dugmeler ekran"><button data-is="am-duzenle" data-id="${x.id}">Düzenle</button><button data-is="yazdir">Yazdır</button></div></div><div class="kaydir"><table class="sik"><thead><tr><th>Yıl</th><th class="r">Aylık</th><th class="r">Yılın payı</th><th class="r">Ayrılan toplam</th><th class="r">Yıl sonunda kalan</th></tr></thead><tbody>${yillar.map((y, i) => `<tr${y === buYil ? ' class="ara"' : ""}><td>${y}</td><td class="r">${tl(x.yillik / (i ? 12 : 13 - x.ay))}</td><td class="r">${tl(x.yillik)}</td><td class="r">${tl(x.tutar - yilKalan(x, y))}</td>${kalanHucre(yilKalan(x, y))}</tr>`).join("")}</tbody></table></div></section>`];
}
function amPenceresi(x, atolye) {
  const adlar = [...new Set([...AM.atolyeler.map(a => a.ad), ...AM.adlar])];
  pencere(x ? "Demirbaşı düzenle" : "Demirbaş ekle", `${alan("ad", "Demirbaş adı", x?.ad, 'required maxlength="200"')}${alan("atolye", "Atölye", x?.atolye || atolye || AS.atolye, 'required list="am-atolyeler"')}<datalist id="am-atolyeler">${adlar.map(a => `<option value="${kac(a)}">`).join("")}</datalist>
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
// Tek liste: bir yere bir ayda giden ürünler ile o ayın faturası aynı satırdadır.
const URETIM = "=uretim"; // bu yer adı yerine üretilen adetler açılır
const kucukHarf = s => s.toLocaleLowerCase("tr").replace(/\s+/g, " ").trim(), tr = (a, b) => a.localeCompare(b, "tr");
const yerAnahtar = s => kucukHarf(kucukHarf(s).replace("(işyurdu)", "")); // "X AÇIK (İŞYURDU)" faturası, "X AÇIK" gönderimiyle aynı satıra gelir
const aramaHali = s => kucukHarf(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i"); // "gomlek" yazınca GÖMLEK de bulunur
const adetYaz = x => x ? sayiYaz(x) : "";
const gmGetir = async () => { GM ||= await api("gonderim" + (GS.yil ? "?yil=" + GS.yil : "")); };
const faturaTop = l => topla(l.filter(k => !k.iade).map(k => k.tutar));
const ayAd = m => m ? AY_AD[m - 1] : "Ayı yazılmamış";
const faturaGun = k => k.tarih ? tarihYaz(k.tarih) : k.ay ? `${AY_AD[k.ay - 1]} ${GM.yil}` : "Tarih yok";
const urunler = liste => [...new Set(GM.kayitlar.filter(k => k.tur === "gonderim" && k.liste === liste).map(k => k.urun))].sort(tr);
function faturadaki(k, adlar) { // "GÖMLEK, KETEN GÖMLEK.KRAVAT" gibi birleşik yazılmış ürünler
  let s = k.urun; const l = new Set();
  for (const u of [...adlar].sort((a, b) => b.length - a.length)) if (s.includes(u)) { l.add(u); s = s.replaceAll(u, " "); }
  return l;
}
function gmSatirlar() {
  const [, liste, urun] = GS.sec.split("|"), q = aramaHali(GS.q), s = new Map(), adlar = urun ? urunler(liste) : [], anahtar = k => [yerAnahtar(k.yer), k.liste, k.ay].join("|"), uyar = k => !q || aramaHali(k.yer).includes(q) || aramaHali(k.urun).includes(q);
  const yer = k => { const a = anahtar(k); if (!s.has(a)) s.set(a, { yer: k.yer, ay: k.ay, liste: k.liste, u: {}, adet: 0, f: [] }); return s.get(a); };
  const acik = GM.kayitlar.filter(k => (!liste || k.liste === liste) && (!GS.ay || k.ay === Number(GS.ay)));
  for (const k of acik) if (k.tur === "gonderim" && (!urun || k.urun === urun) && uyar(k)) { const y = yer(k); y.u[k.urun] = (y.u[k.urun] || 0) + k.adet; y.adet += k.adet; }
  for (const k of acik) if (k.tur === "fatura" && (s.has(anahtar(k)) || (!urun || faturadaki(k, adlar).has(urun)) && uyar(k))) yer(k).f.push(k);
  return [...s.values()].sort((x, y) => tr(yerAnahtar(x.yer), yerAnahtar(y.yer)) || (x.ay || 13) - (y.ay || 13));
}
const yerBag = ad => `<a href="#/gonderim/${encodeURIComponent(yerAnahtar(ad))}" title="Bu yerin bütün kayıtlarını aç">${kac(ad)}</a>`;
const iadeEtiket = k => k.iade ? ' <span class="etiket k">İade</span>' : "";
function gmSonuc() {
  const l = gmSatirlar(), f = l.flatMap(y => y.f), iade = topla(f.filter(k => k.iade).map(k => k.tutar)), urun = GS.sec.split("|")[2];
  return `<section class="kart sonuclar"><div><span>Gönderilen</span><b>${sayiYaz(topla(l.map(y => y.adet))) || 0} adet</b><small>${new Set(l.map(y => yerAnahtar(y.yer))).size} yer</small></div>
      <div><span>Fatura toplamı</span><b>${tl(faturaTop(f))} TL</b><small>${f.length} fatura${iade ? `, ${tl(iade)} TL iade toplama katılmadı` : ""}${urun ? ". Faturada başka ürün de olabilir." : ""}</small></div></section>
    <section class="kart">${l.length ? `<div class="kaydir"><table class="sik"><thead><tr><th>Yer</th><th>Ay</th><th>Gönderilen ürünler</th><th class="r">Adet</th><th>Fatura tarihi</th><th class="r">Fatura (TL)</th></tr></thead><tbody>
      ${l.map(y => `<tr><td>${yerBag(y.yer)}</td><td>${ayAd(y.ay)}</td><td>${y.adet ? Object.entries(y.u).map(([u, n]) => `${sayiYaz(n)} ${kac(u)}`).join(", ") : `<span class="soluk">Yalnız fatura: ${kac([...new Set(y.f.map(k => k.urun).filter(Boolean))].join(", ")) || "ürünü yazılmamış"}</span>`}</td><td class="r"><b>${adetYaz(y.adet)}</b></td>
        <td>${y.f.map(k => `<div><button class="baglanti" data-is="gm-duzenle" data-id="${k.id}" title="Faturanın tarihini ya da tutarını düzeltin">${faturaGun(k)}</button>${iadeEtiket(k)}</div>`).join("") || '<span class="soluk">Fatura yok</span>'}</td><td class="r">${y.f.map(k => `<div${k.iade ? ' class="eks"' : ""}>${tl(k.tutar)}</div>`).join("")}</td></tr>`).join("")}</tbody>
      <tfoot><tr><td colspan="3">Toplam</td><td class="r">${adetYaz(topla(l.map(y => y.adet)))}</td><td></td><td class="r">${tl(faturaTop(f))}</td></tr></tfoot></table></div>` : "<p>Bu aramada kayıt yok.</p>"}</section>`;
}
const gmTazele = () => { $("#gm-sonuc").innerHTML = gmSonuc(); }; // yazarken yalnız sonuç değişsin, arama kutusu yerinde kalsın
function gonderimSayfa() {
  if (!GM) return bekleyen("Gönderim takibi", gmGetir);
  const yol = takipYol();
  if (yol) return gmYer(yol);
  const dugmeler = `<button${GM.kayitlar.length ? "" : ' class="birincil"'} data-is="gm-al">Dosyadan yükle</button><button data-is="gm-ekle">Kayıt ekle</button>`, yil = secim("gm-yil", "Yıl", GM.yillar.map(y => [y, y]), GM.yil);
  if (!GM.kayitlar.length) return ["Gönderim takibi", String(GM.yil), `${GM.yillar.length > 1 ? `<section class="kart"><div class="alanlar">${yil}</div></section>` : ""}<section class="kart bos"><h2>${GM.yil} yılında kayıt yok</h2><p>İstihkak, gömlek ve maket listelerinizi yükleyin; üçünü birlikte seçebilirsiniz (Excel ya da LibreOffice). Kayıtları elle de ekleyebilirsiniz.</p><div class="dugmeler">${dugmeler}</div></section>`];
  const [, liste, urun] = GS.sec.split("|");
  if (liste && !(urun ? urunler(liste).includes(urun) : GM.kayitlar.some(k => k.liste === liste))) GS.sec = "";
  const urunSec = `<option value="">Bütün ürünler</option>` + GM.listeler.map(l => [l, urunler(l)]).filter(x => x[1].length).map(([l, u]) => `<optgroup label="${l}">${secenek([["L|" + l, `${l}, hepsi`], ...u.map(x => [`U|${l}|${x}`, x])], GS.sec)}</optgroup>`).join("");
  const suz = [GS.sec.split("|").slice(1).at(-1), GS.ay && AY_AD[GS.ay - 1], GS.q && `“${GS.q}” araması`].filter(Boolean).map(kac).join(", "), gizle = k => (GS.bas || "liste") === k ? "" : " basma", ac = k => GS.bas === k || GS[k] ? " open" : "";
  const giden = new Set(GM.kayitlar.filter(k => k.liste === "İstihkak" && k.tur === "gonderim").map(k => yerAnahtar(k.yer))), kurum = [...new Set(GM.kurumlar)].filter(k => !giden.has(yerAnahtar(k)));
  return ["Gönderim takibi", String(GM.yil), `
    <h2 class="sadece-cikti">${{ urun: `Ürün toplamları, ${GM.yil}`, kurum: `${GM.yil} yılında istihkak gönderilmeyen ${kurum.length} kurum` }[GS.bas] || `Gönderim takibi, ${GM.yil}${suz ? ` (${suz})` : ""}`}</h2>
    <section class="kart ekran"><div class="suz"><label class="alan">Yer ya da ürün ara<input id="gm-ara" type="search" value="${kac(GS.q)}" placeholder="Örneğin: açık, kravat"></label><label class="alan">Ürün<select data-takip="gm-sec">${urunSec}</select></label>${secim("gm-ay", "Ay", [["", "Bütün yıl"], ...aylar()], GS.ay)}${yil}</div>
      <div class="dugmeler">${dugmeler}<a class="dugme" href="/api/gonderimdisa?yil=${GM.yil}">Excel'e aktar</a><button data-is="gm-yazdir">Yazdır</button></div></section>
    <div id="gm-sonuc" class="${gizle("liste")}" style="display:grid;gap:18px">${gmSonuc()}</div>
    <details class="kart${gizle("urun")}"${ac("urun")} ontoggle="if (!GS.bas) GS.urun = this.open"><summary>Ürün toplamları</summary>${gmUrunler()}</details>
    ${GM.kurumlar.length ? `<details class="kart${gizle("kurum")}"${ac("kurum")} ontoggle="if (!GS.bas) GS.kurum = this.open"><summary>İstihkak gönderilmeyen ${kurum.length} kurum</summary><div class="sutunlu"><table class="sik"><tbody>${kurum.map((k, i) => `<tr><td style="width:46px">${i + 1}</td><td>${kac(k)}</td></tr>`).join("")}</tbody></table></div></details>` : ""}`];
}
function gmUrunler() { // seçili aya uyar; üretilen yalnız gömlek listesinde yazılır
  const top = (tur, liste, u) => topla(GM.kayitlar.filter(k => k.tur === tur && k.liste === liste && k.urun === u && (!GS.ay || k.ay === Number(GS.ay))).map(k => k.adet));
  const l = GM.listeler.flatMap(x => [...new Set(GM.kayitlar.filter(k => k.liste === x && k.tur !== "fatura").map(k => k.urun))].sort(tr).map(u => [u, x, top("gonderim", x, u), top("uretim", x, u)])).filter(x => x[2] || x[3]);
  return `<div class="kaydir"><table class="sik"><thead><tr><th>Ürün</th><th>Liste</th><th class="r">Gönderilen</th><th class="r">Üretilen</th></tr></thead><tbody>${l.map(([u, x, g, r]) => `<tr><td><b>${kac(u)}</b></td><td>${x}</td><td class="r">${adetYaz(g)}</td><td class="r">${adetYaz(r)}</td></tr>`).join("")}</tbody></table></div><p class="ekran" style="margin-top:10px"><a href="#/gonderim/${encodeURIComponent(URETIM)}">Üretilen adetleri ay ay aç, düzelt</a></p>`;
}
function gmYer(yol) { // bir yerin (ya da üretimin) bütün kayıtları
  const uretim = yol === URETIM, l = GM.kayitlar.filter(k => uretim ? k.tur === "uretim" : k.tur !== "uretim" && yerAnahtar(k.yer) === yol).sort((x, y) => (x.ay || 13) - (y.ay || 13) || tr(y.tur, x.tur)), ad = uretim ? "Üretilen adetler" : l.find(k => k.tur === "gonderim")?.yer || l[0]?.yer || yol, f = l.filter(k => k.tur === "fatura");
  return [kac(ad), `Gönderim takibi, ${GM.yil}`, `<h2 class="sadece-cikti">${kac(ad)}, ${GM.yil}</h2>
    <section class="kart sonuclar"><div><span>${uretim ? "Üretilen" : "Gönderilen"}</span><b>${sayiYaz(topla(l.map(k => k.adet))) || 0} adet</b></div>${uretim ? "" : `<div><span>Fatura toplamı</span><b>${tl(faturaTop(f))} TL</b><small>${f.length} fatura</small></div>`}</section>
    <section class="kart"><div class="ust"><h2>${l.length} kayıt</h2><div class="dugmeler ekran"><button data-is="gm-ekle" data-yer="${uretim ? "" : kac(ad)}" data-tur="${uretim ? "uretim" : ""}">Kayıt ekle</button><button data-is="yazdir">Yazdır</button></div></div>
      ${l.length ? `<div class="kaydir"><table><thead><tr><th>Tarih</th>${uretim ? "" : "<th>Kayıt</th>"}<th>Ürün</th><th class="r">Adet</th>${uretim ? "" : '<th class="r">Fatura (TL)</th>'}<th class="ekran"></th></tr></thead><tbody>${l.map(k => `<tr><td>${k.tur === "fatura" ? faturaGun(k) : ayAd(k.ay)}</td>${uretim ? "" : `<td>${k.tur === "fatura" ? "Fatura" : "Gönderim"}${iadeEtiket(k)}</td>`}<td>${kac(k.urun)}</td><td class="r">${adetYaz(k.adet)}</td>${uretim ? "" : `<td class="r${k.iade ? " eks" : ""}">${paraYaz(k.tutar)}</td>`}<td class="r ekran"><button class="kucuk" data-is="gm-duzenle" data-id="${k.id}">Düzenle</button></td></tr>`).join("")}</tbody></table></div>` : "<p>Kayıt yok.</p>"}</section>`];
}
// Yeni kayıtta ürün ve faturası birlikte yazılır; düzeltirken yalnız o kaydın alanları görünür.
function gmPenceresi(x, yer = "", uretim = x?.tur === "uretim") {
  const tek = a => [...new Set(GM.kayitlar.map(k => k[a]).filter(Boolean))].sort(tr), [, secLi, secUr = ""] = GS.sec.split("|"), mal = !x || x.tur !== "fatura", fatura = !uretim && (!x || x.tur === "fatura");
  const liste = x?.liste || GM.kayitlar.find(k => yer && k.yer === yer)?.liste || secLi || (uretim ? "Gömlek" : GM.listeler[0]);
  pencere(x ? "Kaydı düzenle" : uretim ? "Üretilen adet ekle" : "Kayıt ekle", `${uretim ? "" : alan("yer", "Gönderilen yer", x?.yer ?? yer, 'required list="gm-yerler" maxlength="200"')}
    <div class="alanlar"><label class="alan">Liste<select name="liste">${secenek(GM.listeler.map(l => [l, l]), liste)}</select></label><label class="alan">Ay<select name="ay">${secenek([...aylar(), [0, "Yazılmadı"]], x ? x.ay : GS.ay || (ay ? Number(ay.ay.slice(5)) : new Date().getMonth() + 1))}</select></label></div>
    <div class="alanlar">${alan("urun", "Ürün", x?.urun ?? secUr, 'list="gm-urunler" maxlength="200"')}${mal ? alan("adet", "Adet", sayiYaz(x?.adet), 'inputmode="decimal"') : ""}</div>
    ${fatura ? `<div class="alanlar">${alan("tutar", "Fatura tutarı (TL)", paraYaz(x?.tutar), `inputmode="decimal"${x ? "" : ' placeholder="Fatura yoksa boş"'}`)}${alan("tarih", "Fatura tarihi", x?.tarih, 'type="date" min="2000-01-01" max="2100-12-31"')}</div>${x ? `<label><input type="checkbox" name="iade"${x.iade ? " checked" : ""}> Bu fatura iade edildi</label>` : ""}` : ""}
    <datalist id="gm-yerler">${[...new Set([...tek("yer"), ...GM.kurumlar])].map(a => `<option value="${kac(a)}">`).join("")}</datalist><datalist id="gm-urunler">${tek("urun").map(a => `<option value="${kac(a)}">`).join("")}</datalist>
    ${x ? `<p><button type="button" class="kucuk tehlike" data-is="gm-sil" data-id="${x.id}">Bu kaydı sil</button></p>` : ""}`, x ? "Kaydet" : "Ekle", async f => {
      const adet = sayiOku(f.adet || ""), tutar = sayiOku(f.tutar || ""), ortak = { yil: GM.yil, liste: f.liste, ay: Number(f.ay), yer: f.yer || "", urun: f.urun };
      if (Number.isNaN(adet + tutar)) throw Error("Adet ya da tutar okunamadı.");
      if (!x && !adet && !tutar) throw Error(uretim ? "Adet yazılmalı." : "Adet ya da fatura tutarı yazılmalı.");
      if (adet && !f.urun.trim()) throw Error("Ürün yazılmalı.");
      if (!x && f.tarih && !tutar) throw Error("Fatura tarihi yazıldı, tutarı da yazın.");
      if (x ? mal : adet) await api("gonderim", { ...ortak, id: x?.id, tur: uretim ? "uretim" : "gonderim", adet, tutar: 0 });
      if (x ? !mal : tutar) await api("gonderim", { ...ortak, id: x?.id, tur: "fatura", adet: 0, tutar, tarih: f.tarih, iade: !!f.iade });
      await yenile(); bildir(x ? "Kaydedildi." : "Kayıt eklendi."); });
}
const uyariListe = u => u.length ? `<div class="uyari secim"><b>Dosyada dikkat edilecekler:</b><ul class="notlar">${u.map(m => `<li>${kac(m)}</li>`).join("")}</ul></div>` : "";

const TAKIP_ISLER = {
  "am-ekle": e => amPenceresi(null, e.dataset.atolye),
  "am-atolye": () => pencere("Atölye ekle", `${alan("ad", "Atölyenin adı", "", 'required maxlength="200" list="am-adlar"')}<datalist id="am-adlar">${AM.adlar.filter(a => !AM.atolyeler.some(x => x.ad === a)).map(a => `<option value="${kac(a)}">`).join("")}</datalist><p class="soluk">Eklenince demirbaşları bu atölyeye yazabilirsiniz.</p>`, "Ekle", async f => { await api("amortismanatolye", f); AS.atolye = ""; await yenile(); location.hash = "#/amortisman/demirbas"; bildir("Atölye eklendi."); }),
  "am-atolye-sil": e => pencere("Kaldırılsın mı?", `<p><b>${kac(kisaAd(e.dataset.atolye))}</b> amortisman listesinden kaldırılacak.</p>`, "Kaldır", async () => { await api("amortismanatolye", { ad: e.dataset.atolye, sil: true }); await yenile(); bildir("Kaldırıldı."); }, true),
  "am-duzenle": e => amPenceresi(AM.demirbaslar.find(x => x.id === Number(e.dataset.id))),
  "am-sil": e => { const x = AM.demirbaslar.find(x => x.id === Number(e.dataset.id)); $("#pencere").close();
    pencere("Silinsin mi?", `<p><b>${kac(x.ad)}</b>, ${kac(kisaAd(x.atolye))} atölyesinden ve bütün yılların hesabından silinecek. Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur: "demirbas", id: x.id }); if (takipYol() === "d" + x.id) location.hash = "#/amortisman/demirbas"; await yenile(); bildir("Silindi."); }, true); },
  "am-aya": e => { AS.ay = Number(e.dataset.ay); location.hash = "#/amortisman/ay"; },
  "am-yila": e => { AS.yil = e.dataset.yil; AM = null; location.hash = "#/amortisman"; },
  "am-pusula": () => { const i = AS.ay - 1, l = AM.atolyeler.filter(a => (!AS.atolye || a.ad === AS.atolye) && a.pusula[i] && Math.abs(a.pusula[i] - a.verilen[i]) > 0.005);
    if (!l.length) return bildir("Verilen tutarlar pusulalardakiyle zaten aynı.");
    pencere("Pusulalardaki amortismanı yaz", `<p>${AY_AD[i]} ${AM.yil} için pusulalarda yazan toplamlar, verilen tutarların yerine geçecek:</p><div class="secim"><table><thead><tr><th>Atölye</th><th class="r">Şimdi</th><th class="r">Yazılacak</th></tr></thead><tbody>${l.map(a => `<tr><td>${kac(kisaAd(a.ad))}</td><td class="r">${tl(a.verilen[i])}</td><td class="r"><b>${tl(a.pusula[i])}</b></td></tr>`).join("")}</tbody></table></div>`, "Yaz", async () => { await verilenYaz(Object.fromEntries(l.map(a => [a.ad, a.pusula[i]]))); bildir("Yazıldı."); }); },
  "am-yazdir": () => pencere("Yazdır", `<label class="alan">Ne yazdırılsın?<select name="ne">${secenek([["|yillar", "Aylara ve yıllara göre, birlikte"], ...AM_GORUNUM, ["|yillar|demirbas", "Aylık, yıllık ve demirbaş listesi"]], "|yillar")}</select></label><label class="alan">Atölye<select name="atolye">${secenek([["", "Bütün atölyeler"], ...AM.atolyeler.map(a => [a.ad, kisaAd(a.ad)])], AS.atolye)}</select></label><label class="alan">Ay (“Tek ay” için)<select name="ay">${secenek(aylar(), AS.ay)}</select></label>`, "Yazdır", async f => { AS.atolye = f.atolye; AS.ay = Number(f.ay); bas(AS, f.ne.split("|")); }),
  "am-al": () => dosyaSec(TABLO, false, async ([d]) => {
    const yol = is => `${is}?ad=${encodeURIComponent(d.name)}`, x = await api(yol("amortismanbak"), d);
    pencere("Amortisman cetvelini yükle", `<p><b>${x.yil}</b> yılı: ${x.atolye} atölyede <b>${x.demirbas} demirbaş</b>. Yılda ayrılacak ${tl(x.yillik)} TL, verilen ${tl(x.verilen)} TL.</p>${uyariListe(x.uyarilar)}${x.eski || x.eskiVerilen ? `<p class="uyari">Şimdiki ${x.eski} demirbaşın${x.eskiVerilen ? ` ve ${x.yil} yılında verilen ${tl(x.eskiVerilen)} TL'nin` : ""} yerine geçer. Önce yedek alınır.</p>` : ""}`, "Yükle", async () => { AS.yil = (await api(yol("amortismanal"), d)).yil; await yenile(); bildir("Amortisman cetveli yüklendi."); }); }),
  "gm-ekle": e => gmPenceresi(null, e.dataset.yer, e.dataset.tur === "uretim"),
  "gm-duzenle": e => gmPenceresi(GM.kayitlar.find(x => x.id === Number(e.dataset.id))),
  "gm-sil": e => { const x = GM.kayitlar.find(x => x.id === Number(e.dataset.id)); $("#pencere").close();
    pencere("Silinsin mi?", `<p><b>${kac(x.yer || x.urun)}</b>, ${x.ay ? AY_AD[x.ay - 1] + " " : ""}${GM.yil}: ${x.tur === "fatura" ? `${tl(x.tutar)} TL fatura` : `${sayiYaz(x.adet)} ${kac(x.urun)}`} silinecek. Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur: "gonderim", id: x.id }); await yenile(); bildir("Silindi."); }, true); },
  "gm-yazdir": () => pencere("Yazdır", `<label class="alan">Ne yazdırılsın?<select name="ne">${secenek([["liste", "Ekrandaki liste (arama ve seçimlerle)"], ["urun", "Ürün toplamları"], ...(GM.kurumlar.length ? [["kurum", "İstihkak gönderilmeyen kurumlar"]] : [])], "liste")}</select></label><p class="soluk">Tek bir yeri yazdırmak için listede adına basın.</p>`, "Yazdır", async f => bas(GS, f.ne)),
  "gm-al": () => dosyaSec(TABLO, true, async dosyalar => {
    const liste = [], yol = (is, d) => `${is}?ad=${encodeURIComponent(d.name)}`;
    for (const d of dosyalar) { try { liste.push({ d, x: await api(yol("gonderimbak", d), d) }); } catch (e) { liste.push({ d, hata: e.message }); } }
    const iyi = liste.filter(l => l.x), hepsi = iyi.flatMap(l => l.x), eski = hepsi.filter(x => x.eski);
    if (!iyi.length) throw Error(liste.map(l => `${l.d.name}: ${l.hata}`).join(" "));
    const cift = hepsi.map(x => x.liste + x.yil); if (new Set(cift).size < cift.length) throw Error("Aynı listeden ve aynı yıldan iki dosya seçildi. Birini seçin.");
    pencere("Gönderim listelerini yükle", `<ul>${liste.map(l => l.hata ? `<li class="eks">${kac(l.d.name)}: ${kac(l.hata)}</li>` : l.x.map(x => `<li><b>${x.liste} ${x.yil}</b>: ${x.yer} yer, ${sayiYaz(x.adet) || 0} adet${x.fatura ? `, fatura ${tl(x.fatura)} TL` : ""}</li>`).join("")).join("")}</ul>${uyariListe(hepsi.flatMap(x => x.uyarilar))}${eski.length ? `<p class="uyari">Yerine geçilecek: ${eski.map(x => `${x.liste} ${x.yil}, ${x.eski} kayıt${x.elle ? ` (${x.elle} tanesi elle yazılmış)` : ""}`).join("; ")}. Öbür listelere dokunulmaz, önce yedek alınır.</p>` : ""}`, "Yükle", async () => {
      for (const l of iyi) GS.yil = (await api(yol("gonderimal", l.d), l.d)).yil;
      GS.q = GS.sec = GS.ay = ""; await yenile(); bildir("Gönderim listeleri yüklendi."); }); }),
};
function takipDegis(e) { // sayfadaki seçimler
  const v = e.target.value;
  ({ "am-gorunum": () => location.hash = "#/amortisman" + (v && "/" + v), "am-atolye": () => AS.atolye = v, "am-ay": () => AS.ay = Number(v), "am-yil": () => { AS.yil = v; AM = null; },
    "gm-sec": () => GS.sec = v, "gm-ay": () => GS.ay = v, "gm-yil": () => { GS.yil = v; GM = null; } })[e.target.dataset.takip]();
  ciz();
}

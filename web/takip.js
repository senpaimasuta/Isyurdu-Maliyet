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
// Tek liste: her satır bir kayıttır, birlikte giden ürünler ile faturası bir arada durur, birlikte düzenlenir ve silinir.
const URETIM = "=uretim", URUNLER = "=urunler"; // yer adı yerine üretilen adetler ya da ürün listesi açılır
const kucukHarf = s => s.toLocaleLowerCase("tr").replace(/\s+/g, " ").trim(), tr = (a, b) => a.localeCompare(b, "tr");
const yerAnahtar = s => kucukHarf(kucukHarf(s).replace("(işyurdu)", "")); // "X AÇIK (İŞYURDU)" faturası, "X AÇIK" gönderimiyle aynı satıra gelir
const aramaHali = s => kucukHarf(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i"); // "gomlek" yazınca GÖMLEK de bulunur
const urunAd = u => u.replace(/\s*\((ERKEK|BAYAN)\)$/, ""); // erkek ve bayan ayrı girilir, ürün olarak birlikte gösterilir (takip.py'deki urun_adi ile aynı)
const anahtar = k => k.grup || [yerAnahtar(k.yer), k.liste, k.ay].join("|"); // aynı kaydın satırları; dosyadan gelende yer, liste ve ay
const kayitBul = a => GM.kayitlar.filter(k => k.tur !== "uretim" && anahtar(k) === a);
const adetYaz = x => x ? sayiYaz(x) : "";
const gmGetir = async () => { GM ||= await api("gonderim" + (GS.yil ? "?yil=" + GS.yil : "")); };
const faturaTop = l => topla(l.filter(k => !k.iade).map(k => k.tutar));
const ayAd = m => m ? AY_AD[m - 1] : "Ayı yazılmamış";
const faturaGun = k => k.tarih ? tarihYaz(k.tarih) : k.ay ? `${AY_AD[k.ay - 1]} ${GM.yil}` : "Tarih yok";
const urunler = liste => [...new Set(GM.kayitlar.filter(k => k.tur === "gonderim" && k.liste === liste).map(k => urunAd(k.urun)))].sort(tr);
function faturadaki(k, adlar) { // "GÖMLEK, KETEN GÖMLEK.KRAVAT" gibi birleşik yazılmış ürünler
  let s = k.urun; const l = new Set();
  for (const u of [...adlar].sort((a, b) => b.length - a.length)) if (s.includes(u)) { l.add(u); s = s.replaceAll(u, " "); }
  return l;
}
function gmSatirlar() {
  const [, liste, urun] = GS.sec.split("|"), q = aramaHali(GS.q), adlar = urun ? urunler(liste) : [], uyar = k => !q || aramaHali(k.yer).includes(q) || aramaHali(k.urun).includes(q), listede = k => !liste || k.liste === liste;
  const acik = GM.kayitlar.filter(k => !GS.ay || k.ay === Number(GS.ay)), l = acik.filter(k => k.tur === "gonderim" && listede(k) && (!urun || urunAd(k.urun) === urun) && uyar(k)), giden = new Set(l.map(anahtar));
  return kayitlaraAyir([...l, ...acik.filter(k => k.tur === "fatura" && (giden.has(anahtar(k)) || listede(k) && (!urun || faturadaki(k, adlar).has(urun)) && uyar(k)))]);
}
function kayitlaraAyir(l) { // [{k: anahtar, yer, ay, u: {ürün: adet}, adet, f: [faturalar]}]
  const s = new Map();
  for (const k of l) {
    const a = anahtar(k); if (!s.has(a)) s.set(a, { k: a, yer: k.yer, ay: k.ay, u: {}, adet: 0, f: [] });
    const y = s.get(a);
    if (k.tur === "fatura") y.f.push(k); else { const u = urunAd(k.urun); y.u[u] = (y.u[u] || 0) + k.adet; y.adet += k.adet; }
  }
  return [...s.values()].sort((x, y) => tr(yerAnahtar(x.yer), yerAnahtar(y.yer)) || (x.ay || 13) - (y.ay || 13));
}
const yerBag = ad => `<a href="#/gonderim/${encodeURIComponent(yerAnahtar(ad))}" title="Bu yerin bütün kayıtlarını aç">${kac(ad)}</a>`;
const iadeEtiket = k => k.iade ? ' <span class="etiket k">İade</span>' : "";
const urunYazi = y => y.adet || Object.keys(y.u).length ? Object.entries(y.u).map(([u, n]) => `${sayiYaz(n)} ${kac(u)}`).join(", ") : `<span class="soluk">Yalnız fatura: ${kac([...new Set(y.f.map(k => k.urun).filter(Boolean))].join(", ")) || "ürünü yazılmamış"}</span>`;
function kayitTablosu(l, yerli) { // yerli: yer sütunu da olsun
  return `<div class="kaydir"><table class="sik"><thead><tr>${yerli ? "<th>Yer</th>" : ""}<th>Ay</th><th>Gönderilen ürünler</th><th class="r">Adet</th><th>Fatura tarihi</th><th class="r">Fatura (TL)</th><th class="ekran"></th></tr></thead><tbody>
      ${l.map(y => `<tr>${yerli ? `<td>${yerBag(y.yer)}</td>` : ""}<td>${ayAd(y.ay)}</td><td>${urunYazi(y)}</td><td class="r"><b>${adetYaz(y.adet)}</b></td>
        <td>${y.f.map(k => `<div>${faturaGun(k)}${iadeEtiket(k)}</div>`).join("") || '<span class="soluk">Fatura yok</span>'}</td><td class="r">${y.f.map(k => `<div${k.iade ? ' class="eks"' : ""}>${tl(k.tutar)}</div>`).join("")}</td><td class="r ekran"><button class="kucuk" data-is="gm-duzenle" data-k="${kac(y.k)}" aria-label="${kac(y.yer)}, ${ayAd(y.ay)} kaydını düzenle">Düzenle</button></td></tr>`).join("")}</tbody>
      <tfoot><tr><td colspan="${yerli ? 3 : 2}">Toplam</td><td class="r">${adetYaz(topla(l.map(y => y.adet)))}</td><td></td><td class="r">${tl(faturaTop(l.flatMap(y => y.f)))}</td><td class="ekran"></td></tr></tfoot></table></div>`;
}
function gmSonuc() {
  const l = gmSatirlar(), f = l.flatMap(y => y.f), iade = topla(f.filter(k => k.iade).map(k => k.tutar)), [, liste, urun] = GS.sec.split("|");
  return `<section class="kart sonuclar"><div><span>Gönderilen</span><b>${sayiYaz(topla(l.map(y => y.adet))) || 0} adet</b><small>${new Set(l.map(y => yerAnahtar(y.yer))).size} yer</small></div>
      <div><span>Fatura toplamı</span><b>${tl(faturaTop(f))} TL</b><small>${f.length} fatura${iade ? `, ${tl(iade)} TL iade toplama katılmadı` : ""}${urun || liste && f.some(k => k.grup) ? ". Faturada başka ürün de olabilir." : ""}</small></div></section>
    <section class="kart">${l.length ? kayitTablosu(l, true) : "<p>Bu aramada kayıt yok.</p>"}</section>`;
}
const gmTazele = () => { $("#gm-sonuc").innerHTML = gmSonuc(); }; // yazarken yalnız sonuç değişsin, arama kutusu yerinde kalsın
function gonderimSayfa() {
  if (!GM) return bekleyen("Gönderim takibi", gmGetir);
  const yol = takipYol();
  if (yol) return yol === URETIM ? gmUretim() : yol === URUNLER ? gmUrunListesi() : gmYer(yol);
  const dugmeler = `<button${GM.kayitlar.length ? "" : ' class="birincil"'} data-is="gm-al">Dosyadan yükle</button><button data-is="gm-ekle">Kayıt ekle</button><a class="dugme" href="#/gonderim/${encodeURIComponent(URUNLER)}">Ürün listesi</a>`, yil = secim("gm-yil", "Yıl", GM.yillar.map(y => [y, y]), GM.yil);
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
  const top = (tur, liste, u) => topla(GM.kayitlar.filter(k => k.tur === tur && k.liste === liste && urunAd(k.urun) === u && (!GS.ay || k.ay === Number(GS.ay))).map(k => k.adet));
  const l = GM.listeler.flatMap(x => [...new Set(GM.kayitlar.filter(k => k.liste === x && k.tur !== "fatura").map(k => urunAd(k.urun)))].sort(tr).map(u => [u, x, top("gonderim", x, u), top("uretim", x, u)])).filter(x => x[2] || x[3]);
  return `<div class="kaydir"><table class="sik"><thead><tr><th>Ürün</th><th>Liste</th><th class="r">Gönderilen</th><th class="r">Üretilen</th></tr></thead><tbody>${l.map(([u, x, g, r]) => `<tr><td><b>${kac(u)}</b></td><td>${x}</td><td class="r">${adetYaz(g)}</td><td class="r">${adetYaz(r)}</td></tr>`).join("")}</tbody></table></div><p class="ekran" style="margin-top:10px"><a href="#/gonderim/${encodeURIComponent(URETIM)}">Üretilen adetleri ay ay aç, düzelt</a></p>`;
}
function gmYer(yol) { // bir yerin bütün kayıtları
  const h = GM.kayitlar.filter(k => k.tur !== "uretim" && yerAnahtar(k.yer) === yol), l = kayitlaraAyir(h), ad = h.find(k => k.tur === "gonderim")?.yer || h[0]?.yer || yol, f = l.flatMap(y => y.f);
  return [kac(ad), `Gönderim takibi, ${GM.yil}`, `<h2 class="sadece-cikti">${kac(ad)}, ${GM.yil}</h2>
    <section class="kart sonuclar"><div><span>Gönderilen</span><b>${sayiYaz(topla(l.map(y => y.adet))) || 0} adet</b></div><div><span>Fatura toplamı</span><b>${tl(faturaTop(f))} TL</b><small>${f.length} fatura</small></div></section>
    <section class="kart"><div class="ust"><h2>${l.length} kayıt</h2><div class="dugmeler ekran"><button data-is="gm-ekle" data-yer="${kac(ad)}">Kayıt ekle</button><button data-is="yazdir">Yazdır</button></div></div>${l.length ? kayitTablosu(l) : "<p>Kayıt yok.</p>"}</section>`];
}
function gmUretim() {
  const l = GM.kayitlar.filter(k => k.tur === "uretim").sort((x, y) => (x.ay || 13) - (y.ay || 13));
  return ["Üretilen adetler", `Gönderim takibi, ${GM.yil}`, `<h2 class="sadece-cikti">Üretilen adetler, ${GM.yil}</h2>
    <section class="kart"><div class="ust"><h2>Toplam ${sayiYaz(topla(l.map(k => k.adet))) || 0} adet</h2><div class="dugmeler ekran"><button data-is="gm-uretim">Üretim ekle</button><button data-is="yazdir">Yazdır</button></div></div>
      ${l.length ? `<div class="kaydir"><table><thead><tr><th>Ay</th><th>Ürün</th><th class="r">Adet</th><th class="ekran"></th></tr></thead><tbody>${l.map(k => `<tr><td>${ayAd(k.ay)}</td><td>${kac(k.urun)}</td><td class="r">${adetYaz(k.adet)}</td><td class="r ekran"><button class="kucuk" data-is="gm-uretim" data-id="${k.id}">Düzenle</button></td></tr>`).join("")}</tbody></table></div>` : "<p>Kayıt yok.</p>"}</section>`];
}
const listeUrunleri = liste => GM.urunler.filter(u => u.liste === liste).sort((x, y) => tr(x.ad, y.ad));
function gmUrunListesi() { // kayıt eklerken seçilen ürünler
  const giden = u => topla(GM.kayitlar.filter(k => k.tur === "gonderim" && k.liste === u.liste && kucukHarf(urunAd(k.urun)) === kucukHarf(u.ad)).map(k => k.adet));
  return ["Ürün listesi", "Gönderim takibi", `<section class="kart"><div class="ust"><h2>${GM.urunler.length} ürün</h2><div class="dugmeler ekran"><button class="birincil" data-is="gm-urun-ekle">Ürün ekle</button><button data-is="yazdir">Yazdır</button></div></div><p class="ekran">Kayıt eklerken ürünler buradan seçilir. Listeden çıkarılan ürünün eski kayıtları silinmez.</p>
    <div class="kaydir"><table><thead><tr><th>Ürün</th><th class="r">${GM.yil} yılında gönderilen</th><th class="ekran"></th></tr></thead>${GM.listeler.map(l => [l, listeUrunleri(l)]).filter(x => x[1].length).map(([l, x]) => `<tbody class="grup"><tr><th colspan="3" scope="rowgroup">${l}</th></tr>${x.map(u => `<tr><td><b>${kac(u.ad)}</b>${u.cins ? "<small>Kayıtta erkek ve bayan ayrı yazılır</small>" : ""}</td><td class="r">${adetYaz(giden(u))}</td><td class="r ekran"><button class="kucuk tehlike" data-is="gm-urun-sil" data-liste="${kac(u.liste)}" data-ad="${kac(u.ad)}" aria-label="${kac(u.ad)} ürününü listeden çıkar">Listeden çıkar</button></td></tr>`).join("")}</tbody>`).join("")}</table></div></section>`];
}
const listeSec = (secili, ek = 'name="liste"') => `<label class="alan">Hangi listede<select ${ek}>${secenek(GM.listeler.map(l => [l, l]), secili)}</select></label>`;

// ---------- gönderim kaydı penceresi ----------
// x: { urun: "liste|ürün", adet, erkek, bayan, id: { adet, erkek, bayan } }. Pantolon ve gocukta erkek ile bayan adedi ayrı kutudadır.
const CINS = { adet: "", erkek: " (ERKEK)", bayan: " (BAYAN)" };
function urunSatiri(x = {}) {
  const varMi = !x.urun || GM.urunler.some(u => `${u.liste}|${u.ad}` === x.urun), kutu = (k, etiket) => `<label class="alan" data-kutu="${k}">${etiket}<input inputmode="decimal" data-id="${x.id?.[k] || ""}" value="${sayiYaz(x[k])}"></label>`;
  return `<div class="gm-satir"><label class="alan urun">Ürün<select onchange="satirAyarla(this.closest('.gm-satir'))"><option value="">Seçin</option>${varMi ? "" : `<option value="${kac(x.urun)}" selected>${kac(x.urun.split("|")[1])}</option>`}${GM.listeler.map(l => [l, listeUrunleri(l)]).filter(y => y[1].length).map(([l, y]) => `<optgroup label="${l}">${secenek(y.map(u => [`${l}|${u.ad}`, u.ad]), x.urun)}</optgroup>`).join("")}<option value="+">+ Listede olmayan ürün</option></select></label>
    ${kutu("adet", "Adet")}${kutu("erkek", "Erkek")}${kutu("bayan", "Bayan")}<button type="button" class="kucuk tehlike" data-is="gm-satir-sil" aria-label="Bu ürün satırını sil">Sil</button>
    <div class="alanlar yeni" hidden><label class="alan">Yeni ürünün adı<input class="yeni-ad" maxlength="200"></label>${listeSec("", 'class="yeni-liste"')}</div></div>`;
}
function satirAyarla(s) { // seçilen ürüne göre tek adet ya da erkek ve bayan kutuları
  const v = s.querySelector("select").value, kutu = k => s.querySelector(`[data-kutu=${k}]`), u = GM.urunler.find(u => `${u.liste}|${u.ad}` === v), cins = u ? u.cins : v !== "" && v !== "+" && ["erkek", "bayan"].some(k => kutu(k).querySelector("input").dataset.id); // listeden çıkarılmış ürünün eski kaydı da açılabilsin
  if (cins && !kutu("adet").querySelector("input").dataset.id) kutu("adet").querySelector("input").value = "";
  kutu("adet").hidden = cins && !kutu("adet").querySelector("input").value; kutu("erkek").hidden = kutu("bayan").hidden = !cins; s.querySelector(".yeni").hidden = v !== "+";
}
const faturaSatiri = k => `<div class="gm-fatura" data-id="${k?.id || ""}"><div class="alanlar"><label class="alan">Fatura tutarı (TL)<input class="tutar" inputmode="decimal" value="${paraYaz(k?.tutar)}" placeholder="Fatura yoksa boş"></label><label class="alan">Fatura tarihi<input class="tarih" type="date" min="2000-01-01" max="2100-12-31" value="${k?.tarih || ""}"></label></div>${k ? `<label><input type="checkbox" class="iade"${k.iade ? " checked" : ""}> Bu fatura iade edildi</label>` : ""}</div>`;
function satirlaraAyir(l) { // kayıttaki "PANTOLON (ERKEK)" ile "PANTOLON (BAYAN)" aynı satıra gelir
  const s = [];
  for (const k of l) {
    const urun = `${k.liste}|${urunAd(k.urun)}`, kutu = Object.keys(CINS).find(c => CINS[c] && k.urun.endsWith(CINS[c])) || "adet";
    let x = s.find(y => y.urun === urun && !y.id[kutu]); if (!x) s.push(x = { urun, id: {} });
    x[kutu] = k.adet; x.id[kutu] = k.id;
  }
  return s;
}
function gmPenceresi(a, yer = "") { // a: düzenlenecek kaydın anahtarı
  const l = a ? kayitBul(a) : [], mal = l.filter(k => k.tur === "gonderim"), fat = l.filter(k => k.tur === "fatura"), yerler = [...new Set([...GM.kayitlar.map(k => k.yer).filter(Boolean).sort(tr), ...GM.kurumlar])], eskiYer = (mal[0] || fat[0])?.yer, eskiAd = [...new Set(mal.map(k => urunAd(k.urun)))].join(", "), [, secLi, secUr] = GS.sec.split("|");
  pencere(a ? "Kaydı düzenle" : "Kayıt ekle", `<div class="alanlar iki">${alan("yer", "Gönderilen yer", eskiYer ?? yer, 'required list="gm-yerler" maxlength="200"')}<label class="alan">Ay<select name="ay">${secenek([...aylar(), [0, "Yazılmadı"]], a ? l[0].ay : GS.ay || (ay ? Number(ay.ay.slice(5)) : new Date().getMonth() + 1))}</select></label></div>
    <datalist id="gm-yerler">${yerler.map(y => `<option value="${kac(y)}">`).join("")}</datalist>
    <div id="gm-urunler">${(mal.length ? satirlaraAyir(mal) : [{ urun: !a && secUr ? `${secLi}|${secUr}` : "" }]).map(urunSatiri).join("")}</div><div><button type="button" class="kucuk" data-is="gm-satir-ekle">+ Ürün satırı ekle</button></div>
    <div id="gm-faturalar">${(fat.length ? fat : [null]).map(k => faturaSatiri(k)).join("")}</div><div><button type="button" class="kucuk" data-is="gm-fatura-ekle">+ Başka fatura ekle</button></div>
    ${a ? `<p><button type="button" class="kucuk tehlike" data-is="gm-sil" data-k="${kac(a)}">Bu kaydı sil</button></p>` : ""}`, a ? "Kaydet" : "Ekle", async (f, form) => {
      const adlar = [], yeniler = [], satirlar = [], yerOku = id => id && kucukHarf(f.yer) === kucukHarf(eskiYer) ? l.find(k => k.id === id).yer : f.yer; // yer değişmediyse faturadaki “(İŞYURDU)” gibi ekler kalır
      const faturalar = [...form.querySelectorAll(".gm-fatura")].map(e => ({ id: Number(e.dataset.id) || undefined, tutar: sayiOku(e.querySelector(".tutar").value), tarih: e.querySelector(".tarih").value, iade: !!e.querySelector(".iade")?.checked }));
      if (faturalar.some(x => Number.isNaN(x.tutar))) throw Error("Fatura tutarı okunamadı.");
      if (faturalar.some(x => x.tarih && !x.tutar)) throw Error("Fatura tarihi yazıldı, tutarı da yazın.");
      for (const s of form.querySelectorAll(".gm-satir")) {
        let v = s.querySelector("select").value;
        const kutular = [...s.querySelectorAll("[data-kutu]")].filter(e => !e.hidden).map(e => { const g = e.querySelector("input"); return { ek: CINS[e.dataset.kutu], id: Number(g.dataset.id) || undefined, adet: sayiOku(g.value) }; }), dolu = kutular.filter(x => x.adet);
        if (kutular.some(x => Number.isNaN(x.adet))) throw Error("Adet okunamadı.");
        if (!v && !dolu.length) continue;
        if (v === "+") {
          const ad = s.querySelector(".yeni-ad").value.replace(/\s+/g, " ").trim(), liste = s.querySelector(".yeni-liste").value, eski = GM.urunler.find(u => u.liste === liste && aramaHali(u.ad) === aramaHali(ad));
          if (!ad) throw Error("Yeni ürünün adını yazın.");
          if (eski?.cins) throw Error(`${eski.ad} listede var; erkek ve bayan adetlerini yazmak için listeden seçin.`);
          v = `${liste}|${eski?.ad || ad}`; if (!eski) yeniler.push({ liste, ad });
        }
        if (!v) throw Error("Adedi yazılan ürünü seçin.");
        const [liste, ...u] = v.split("|"), urun = u.join("|");
        if (!dolu.length && !faturalar.some(x => x.tutar)) throw Error(`${urun}: adet yazılmalı.`);
        if (!adlar.some(x => x.urun === urun)) adlar.push({ liste, urun });
        satirlar.push(...dolu.map(x => ({ id: x.id, tur: "gonderim", liste, yer: yerOku(x.id), urun: urun + x.ek, adet: x.adet })));
      }
      const yeniAd = adlar.map(x => x.urun).join(", ");
      for (const x of faturalar.filter(x => x.tutar)) {
        const e = fat.find(k => k.id === x.id), liste = e && (!adlar.length || adlar.some(y => y.liste === e.liste)) ? e.liste : adlar[0]?.liste;
        if (!liste) throw Error("Faturanın ürününü seçin.");
        satirlar.push({ ...x, tur: "fatura", liste, yer: yerOku(x.id), urun: e?.urun && (!yeniAd || urunAd(e.urun) !== eskiAd) ? e.urun : yeniAd });
      }
      if (!satirlar.length) throw Error("Ürün ve adet ya da fatura tutarı yazılmalı.");
      for (const u of yeniler) { await api("gonderimurun", u); GM.urunler.push({ ...u, cins: false }); }
      await api("gonderimkayit", { yil: GM.yil, ay: Number(f.ay), idler: l.map(k => k.id), satirlar });
      if (a && takipYol() === yerAnahtar(eskiYer) && yerAnahtar(f.yer) !== takipYol()) history.replaceState(null, "", "#/gonderim/" + encodeURIComponent(yerAnahtar(f.yer)));
      await yenile(); bildir(a ? "Kaydedildi." : "Kayıt eklendi."); });
  $("#pencere").className = "genis"; document.querySelectorAll(".gm-satir").forEach(satirAyarla);
}
function uretimPenceresi(x) {
  const l = [...new Set(GM.urunler.map(u => u.ad))].sort(tr);
  pencere(x ? "Üretimi düzenle" : "Üretilen adet ekle", `<div class="alanlar">${listeSec(x?.liste || "Gömlek")}<label class="alan">Ay<select name="ay">${secenek([...aylar(), [0, "Yazılmadı"]], x ? x.ay : GS.ay || new Date().getMonth() + 1)}</select></label></div><div class="alanlar">${alan("urun", "Ürün", x?.urun, 'required list="gm-uretilen" maxlength="200"')}${alan("adet", "Adet", sayiYaz(x?.adet), 'required inputmode="decimal"')}</div>
    <datalist id="gm-uretilen">${l.map(u => `<option value="${kac(u)}">`).join("")}</datalist>${x ? `<p><button type="button" class="kucuk tehlike" data-is="gm-sil" data-id="${x.id}">Bu kaydı sil</button></p>` : ""}`, x ? "Kaydet" : "Ekle", async f => {
      const adet = sayiOku(f.adet); if (Number.isNaN(adet)) throw Error("Adet okunamadı.");
      await api("gonderim", { yil: GM.yil, id: x?.id, tur: "uretim", liste: f.liste, ay: Number(f.ay), urun: f.urun, adet }); await yenile(); bildir(x ? "Kaydedildi." : "Eklendi."); });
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
  "gm-ekle": e => gmPenceresi(null, e.dataset.yer),
  "gm-duzenle": e => gmPenceresi(e.dataset.k),
  "gm-uretim": e => uretimPenceresi(GM.kayitlar.find(x => x.id === Number(e.dataset.id))),
  "gm-satir-ekle": () => { const k = $("#gm-urunler"); k.insertAdjacentHTML("beforeend", urunSatiri()); satirAyarla(k.lastElementChild); k.lastElementChild.querySelector("select").focus(); },
  "gm-satir-sil": e => { const s = e.closest(".gm-satir"); if (!s.nextElementSibling && !s.previousElementSibling) TAKIP_ISLER["gm-satir-ekle"](); s.remove(); },
  "gm-fatura-ekle": () => { const k = $("#gm-faturalar"); k.insertAdjacentHTML("beforeend", faturaSatiri()); k.lastElementChild.querySelector("input").focus(); },
  "gm-sil": e => { const l = e.dataset.k ? kayitBul(e.dataset.k) : GM.kayitlar.filter(x => x.id === Number(e.dataset.id)), x = l[0], [y] = kayitlaraAyir(l); $("#pencere").close();
    pencere("Silinsin mi?", `<p><b>${kac(x.yer || "Üretilen adet")}</b>, ${x.ay ? AY_AD[x.ay - 1] + " " : ""}${GM.yil}: ${[Object.keys(y.u).length ? urunYazi(y) : "", ...y.f.map(k => `${tl(k.tutar)} TL fatura`)].filter(Boolean).join(", ")} silinecek. Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur: "gonderim", idler: l.map(k => k.id) }); await yenile(); bildir("Silindi."); }, true); },
  "gm-urun-ekle": () => pencere("Ürün ekle", `${alan("ad", "Ürünün adı", "", 'required maxlength="200"')}${listeSec("")}<label><input type="checkbox" name="cins"> Erkek ve bayan adetleri ayrı yazılsın</label>`, "Ekle", async f => { await api("gonderimurun", { ...f, cins: !!f.cins }); await yenile(); bildir("Ürün eklendi."); }),
  "gm-urun-sil": async e => { await api("gonderimurun", { liste: e.dataset.liste, ad: e.dataset.ad, sil: true }); await yenile(); bildir("Listeden çıkarıldı. Geri almak için aynı adla yeniden ekleyin."); },
  "gm-yazdir": () => pencere("Yazdır", `<label class="alan">Ne yazdırılsın?<select name="ne">${secenek([["liste", "Ekrandaki liste (arama ve seçimlerle)"], ["urun", "Ürün toplamları"], ...(GM.kurumlar.length ? [["kurum", "İstihkak gönderilmeyen kurumlar"]] : [])], "liste")}</select></label><p class="soluk">Tek bir yeri yazdırmak için listede adına basın.</p>`, "Yazdır", async f => bas(GS, f.ne)),
  "gm-al": () => dosyaSec(TABLO, true, async dosyalar => {
    const liste = [], yol = (is, d) => `${is}?ad=${encodeURIComponent(d.name)}`;
    for (const d of dosyalar) { try { liste.push({ d, x: await api(yol("gonderimbak", d), d) }); } catch (e) { liste.push({ d, hata: e.message }); } }
    const iyi = liste.filter(l => l.x), hepsi = iyi.flatMap(l => l.x), eski = hepsi.filter(x => x.eski), elle = topla(hepsi.map(x => x.yeni));
    if (!iyi.length) throw Error(liste.map(l => `${l.d.name}: ${l.hata}`).join(" "));
    const cift = hepsi.map(x => x.liste + x.yil); if (new Set(cift).size < cift.length) throw Error("Aynı listeden ve aynı yıldan iki dosya seçildi. Birini seçin.");
    pencere("Gönderim listelerini yükle", `<ul>${liste.map(l => l.hata ? `<li class="eks">${kac(l.d.name)}: ${kac(l.hata)}</li>` : l.x.map(x => `<li><b>${x.liste} ${x.yil}</b>: ${x.yer} yer, ${sayiYaz(x.adet) || 0} adet${x.fatura ? `, fatura ${tl(x.fatura)} TL` : ""}</li>`).join("")).join("")}</ul>${uyariListe(hepsi.flatMap(x => x.uyarilar))}${eski.length ? `<p class="uyari">Yerine geçilecek: ${eski.map(x => `${x.liste} ${x.yil}, ${x.eski} kayıt${x.elle ? ` (${x.elle} tanesi elle yazılmış)` : ""}`).join("; ")}. Öbür listelere dokunulmaz, önce yedek alınır.</p>` : ""}${elle ? `<label><input type="checkbox" name="koru" checked> Programda elle eklenen ${elle} satır dursun. Dosyaya da yazdıysanız işareti kaldırın, yoksa iki kez sayılır.</label>` : ""}`, "Yükle", async f => {
      for (const l of iyi) GS.yil = (await api(yol("gonderimal", l.d) + (f.koru ? "&koru=1" : ""), l.d)).yil;
      GS.q = GS.sec = GS.ay = ""; await yenile(); bildir("Gönderim listeleri yüklendi."); }); }),
};
function takipDegis(e) { // sayfadaki seçimler
  const v = e.target.value;
  ({ "am-gorunum": () => location.hash = "#/amortisman" + (v && "/" + v), "am-atolye": () => AS.atolye = v, "am-ay": () => AS.ay = Number(v), "am-yil": () => { AS.yil = v; AM = null; },
    "gm-sec": () => GS.sec = v, "gm-ay": () => GS.ay = v, "gm-yil": () => { GS.yil = v; GM = null; } })[e.target.dataset.takip]();
  ciz();
}

const H = Hesap, $ = s => document.querySelector(s);
const kac = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const tl = x => x == null ? "" : (Math.abs(x) < 0.005 ? 0 : x).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const tam = x => x.toLocaleString("tr-TR", { maximumFractionDigits: 0 });
const sayiYaz = x => x ? x.toLocaleString("tr-TR", { maximumFractionDigits: 8 }) : "";
const paraYaz = x => x ? tl(x) : "";
const yuzde = x => x == null ? "" : (x < 0 ? "-%" : "%") + Math.abs(x * 100).toLocaleString("tr-TR", { maximumFractionDigits: 1 });
const renk = x => x < -0.005 ? "eks" : "art";
const kisaAd = ad => ad.replace(/ ATÖLYESİ$/i, "");
const tarihYaz = t => t.split("-").reverse().join(".");
const ayYaz = a => new Date(a + "-01T00:00").toLocaleDateString("tr-TR", { month: "long", year: "numeric" });

// "1.633,66", "1633,66" ve "1633.66" aynı sayıdır; "1.500" bin beş yüzdür. Boş = 0, okunamayan = NaN.
function sayiOku(s) {
  s = s.trim().replace(/\s/g, "");
  if (!s) return 0;
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
  return /^\d*\.?\d+$|^\d+\.$/.test(s) ? Number(s) : NaN;
}

let genel, ay, taslak = null, kirli = false, tumu = false, secili = new Set(); // secili: ürün çizelgesinde işaretlenenler

async function api(yol, govde) {
  const y = await fetch("/api/" + yol, govde === undefined ? {} : { method: "POST", body: govde instanceof Blob ? govde : JSON.stringify(govde) }).catch(() => { throw Error("Programa ulaşılamıyor. Programı kapatıp yeniden açın."); });
  const v = await y.json();
  if (!y.ok) throw Error(v.hata || "İşlem yapılamadı.");
  return v;
}
let bildirimSaati;
function bildir(m, hatali) {
  const b = $("#bildirim"); b.textContent = m; b.className = "acik" + (hatali ? " hatali" : "");
  clearTimeout(bildirimSaati); bildirimSaati = setTimeout(() => b.className = "", hatali ? 7000 : 3000);
}
const dene = f => async (...a) => { try { return await f(...a); } catch (e) { bildir(e.message, true); } };

async function yukle(donemId) {
  DP = DK = AM = GM = null;
  genel = await api("durum");
  const id = [donemId, ay?.id, Number(localStorage.maliyetAy)].find(i => genel.donemler.some(d => d.id === i)) || genel.donemler[0]?.id;
  const eskiAy = ay?.id; ay = id ? await api("donem?id=" + id) : null;
  if (ay) localStorage.maliyetAy = ay.id;
  if (eskiAy !== ay?.id) gezi = gezi.filter(g => !/^#\/(a|p|c|ca|cs)\//.test(g.yol)); // öbür ayın atölye ve ürünlerine dönülmez
  $("#donem").innerHTML = genel.donemler.map(d => `<option value="${d.id}"${d.id === ay?.id ? " selected" : ""}>${d.ad}</option>`).join("") + `<option value="yeni">+ Yeni ay aç</option>`;
}
const yenile = async id => { await yukle(id); ciz(); };

// ---------- pencere ----------
function pencere(baslik, govde, dugme, isle, tehlike) {
  const p = $("#pencere"); p.className = "";
  p.innerHTML = `<form><h2>${baslik}</h2>${govde}<div class="dugmeler"><button type="button" value="iptal">Vazgeç</button><button class="${tehlike ? "tehlike" : "birincil"}">${dugme}</button></div></form>`;
  p.querySelector("[value=iptal]").onclick = () => p.close();
  p.oncancel = null;
  p.querySelector("form").onsubmit = async e => {
    e.preventDefault(); p.querySelector(".hata-yazi")?.remove();
    try { await isle(Object.fromEntries(new FormData(e.target)), e.target); p.close(); }
    catch (x) { p.querySelector(".dugmeler").insertAdjacentHTML("beforebegin", `<p class="uyari hata-yazi" role="alert">${kac(x.message)}</p>`); }
  };
  p.showModal();
}
// Okunup kapatılana kadar ekranda kalan bilgi
function uyar(baslik, govde) {
  const p = $("#pencere"); p.className = "";
  p.innerHTML = `<form method="dialog"><h2>${baslik}</h2>${govde}<div class="dugmeler"><button class="birincil">Tamam</button></div></form>`;
  p.oncancel = null; if (!p.open) p.showModal();
}
const alan = (ad, etiket, deger = "", ek = "") => `<label class="alan">${etiket}<input name="${ad}" value="${kac(deger)}" ${ek}></label>`;

// İmza sahibi seçimi: göreve uyanlar önce gelir. Kayıtlı ad listeden silinmiş olsa da seçili kalır.
const UNVANLAR = ["İşyurdu Müdürü", "İşyurdu Müdür V."], unvan = () => genel.ayar.mudurUnvan || UNVANLAR[0];
const unvanSec = ek => `<label class="alan">Müdür unvanı<select ${ek}>${UNVANLAR.map(u => `<option${u === unvan() ? " selected" : ""}>${u}</option>`).join("")}</select></label>`;
const GOREVLER = { mudur: "İşyurdu Müdürü", sef: "Atölye Şefi", tasinir: "Taşınır Kayıt Yetkilisi" };
function imzaSec(ad, etiket, deger = "", ek = `name="${ad}"`) {
  const kucuk = x => x.toLocaleLowerCase("tr").trim(), g = kucuk(GOREVLER[ad]), l = genel.personel, uyar = k => ad === "mudur" ? UNVANLAR.some(u => kucuk(u) === kucuk(k.gorev)) : kucuk(k.gorev) === g, uyan = l.filter(uyar), oteki = l.filter(k => !uyar(k));
  const sec = k => `<option value="${kac(k.ad)}"${k.ad === deger ? " selected" : ""}>${kac(k.ad)}${kucuk(k.gorev) === g || !k.gorev ? "" : `, ${kac(k.gorev)}`}</option>`, grup = (e, x) => x.length ? `<optgroup label="${e}">${x.map(sec).join("")}</optgroup>` : "";
  return `<label class="alan">${etiket}<select ${ek}><option value="">Boş</option>${deger && !l.some(k => k.ad === deger) ? `<option selected>${kac(deger)}</option>` : ""}${grup(GOREVLER[ad], uyan)}${grup("Öbür personel", oteki)}</select></label>`;
}

function yeniAy() {
  const son = genel.donemler[0];
  let y = new Date().getFullYear(), a = new Date().getMonth() + 1;
  if (son) { [y, a] = son.ay.split("-").map(Number); if (++a > 12) { y++; a = 1; } }
  pencere("Yeni ay aç", `${alan("ay", "Ay", `${y}-${String(a).padStart(2, "0")}`, 'type="month" required')}
    ${genel.donemler.length ? `<label class="alan">Başlangıç<select name="kaynak">${genel.donemler.map(d => `<option value="${d.id}">${d.ad} ayındaki atölye ve ürünlerle başla</option>`).join("")}<option value="">Boş başla</option></select></label>
    <p class="soluk">Ürünler, malzemeler ve fiyatlar gelir; miktarlar, satış adetleri ve giderler boş başlar.</p>` : ""}`,
    "Ayı aç", async f => { const r = await api("donem", { ay: f.ay, kaynak: Number(f.kaynak) || null }); location.hash = "#/"; await yenile(r.id); if (genel.depo.length) bildir(`${ay.ad} açıldı. Deposu, önceki aydan kalan malzemelerle başlıyor.`); });
}

function atolyePenceresi(a) {
  pencere(a ? "Atölye bilgileri" : "Yeni atölye", `${alan("ad", "Atölye adı", a?.ad, "required")}
    <div class="alanlar"><label class="alan">Tür<select name="tur"><option value="mal">Mal üretimi (Ek-37)</option><option value="hizmet"${a?.tur === "hizmet" ? " selected" : ""}>Hizmet (Ek-38)</option></select></label>${alan("grup", "Pusula sıra no", a?.grup, 'type="number" min="0"')}</div>
    ${imzaSec("sef", "Atölye şefi", a?.sef)}
    <label class="alan">Satış fiyatları<select name="kdvli"><option value="1">KDV dahil yazılıyor</option><option value=""${a && !a.fiyatKdvli ? " selected" : ""}>KDV hariç yazılıyor</option></select></label>`,
    "Kaydet", async f => {
      const r = await api("atolye", { id: a?.id, donem_id: ay.id, ad: f.ad, tur: f.tur, sef: f.sef, grup: f.grup, fiyatKdvli: !!f.kdvli, hedef: a?.hedef });
      await yukle(); location.hash = "#/a/" + r.id; ciz();
    });
}
function silPenceresi(tur, id, ad, ek, sonra) {
  pencere("Silinsin mi?", `<p><b>${kac(ad)}</b> ${ek} Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur, id }); kirli = false; location.hash = sonra; await yenile(); bildir("Silindi."); }, true);
}

// ---------- ortak parçalar ----------
const karHucre = h => h.eksik ? `<td class="r"><span class="etiket">Maliyet yazılmamış</span></td><td></td>` : `<td class="r ${renk(h.kar)}">${tl(h.kar)}</td><td class="r">${yuzde(h.oran)}</td>`;
function ozetKart(o, ek = "") {
  return `<section class="kart sonuclar"><div><span>Toplam maliyet</span><b>${tl(o.maliyet)}</b><small>Malzeme ${tl(o.malzeme)}</small></div>
    <div><span>KDV'siz satış</span><b>${tl(o.kdvsiz)}</b></div>
    <div><span>${o.kar < 0 ? "Zarar" : "Kâr"}</span><b class="${renk(o.kar)}">${tl(o.kar)}</b><small>${o.oran == null ? "" : `Satışa oranı ${yuzde(o.oran)}`}</small></div>
    <div><span>Hükümlü ücreti ve SGK</span><b>${tl(o.isci)}</b><small>${o.maliyet ? `Maliyetteki payı ${yuzde(o.isci / o.maliyet)}` : ""}</small></div>${ek}</section>`;
}
const eksikUyari = o => o.eksik ? `<p class="uyari">${o.eksik} üründe satış var ama maliyet yazılmamış. Bunların ${tl(o.eksikSatis)} TL'lik satışı toplamlara ve kâra katılmadı.</p>` : "";
// Satışın yüzde kaçı maliyete gidiyor? Uzunluklar en büyük orana göre; %100'ü geçen zarardır.
function oranGrafik(liste) {
  liste = liste.filter(x => x.kdvsiz > 0 && x.maliyet > 0).map(x => ({ ...x, o: x.maliyet / x.kdvsiz })).sort((x, y) => y.o - x.o);
  const enb = Math.max(1, ...liste.map(x => x.o));
  if (!liste.length) return "<p>Hem maliyeti hem satışı yazılmış kayıt yok.</p>";
  return `<div class="cubuklar">${liste.map(x => `<div class="cubuk" title="${kac(x.ad)}: maliyet ${tl(x.maliyet)}, KDV'siz satış ${tl(x.kdvsiz)}"><a href="${x.url}">${kac(x.ad)}</a><div><i style="--p:${x.o / enb};${x.o > 1 ? "--r:var(--gk)" : ""}">${yuzde(x.o)}${x.o > 1 ? " · zarar" : ""}</i></div></div>`).join("")}</div>`;
}

// ---------- sayfalar ----------
function genelSayfa() {
  const l = ay.atolyeler.map(H.atolye), o = { ...H.ozet(l.flatMap(x => x.satirlar)) };
  const dolu = l.filter(x => x.o.maliyet || x.o.kdvsiz), enb = Math.max(1, ...dolu.flatMap(x => [x.o.maliyet, x.o.kdvsiz]));
  return [`Genel Bakış`, `${ay.ad}, ${l.length} atölye`, `
    <h2 class="sadece-cikti">İşyurdu atölyeleri maliyet çizelgesi, ${ay.ad}</h2>
    ${ozetKart(o)}${eksikUyari(o)}
    <section class="kart"><div class="ust"><h2>Atölye çizelgesi</h2><div class="dugmeler ekran"><button data-is="atolye-ekle">Atölye ekle</button><button data-is="yazdir">Yazdır</button><a class="dugme" href="/api/disa?id=${ay.id}">Excel'e aktar</a></div></div>
    <div class="kaydir"><table><thead><tr><th>Atölye</th><th class="r">Malzeme</th><th class="r">Ücret</th><th class="r">SGK</th><th class="r">Diğer giderler</th><th class="r">Amortisman</th><th class="r">Toplam maliyet</th><th class="r">KDV'siz satış</th><th class="r">Kâr / zarar</th><th class="r">Oran</th></tr></thead><tbody>
    ${l.map(({ a, o }) => { const g = k => o.giderler[k] || 0, diger = o.maliyet - o.malzeme - g("ucret") - g("sgk") - g("amortisman");
      return `<tr${o.calisan ? "" : ' class="sessiz"'}><td><a href="#/a/${a.id}">${kac(kisaAd(a.ad))}</a>${o.eksik ? `<small>${o.eksik} üründe maliyet yok</small>` : ""}</td><td class="r">${tl(o.malzeme)}</td><td class="r">${tl(g("ucret"))}</td><td class="r">${tl(g("sgk"))}</td><td class="r">${tl(diger)}</td><td class="r">${tl(g("amortisman"))}</td><td class="r"><b>${tl(o.maliyet)}</b></td><td class="r">${tl(o.kdvsiz)}</td><td class="r ${renk(o.kar)}">${tl(o.kar)}</td><td class="r">${yuzde(o.oran)}</td></tr>`; }).join("")}
    </tbody><tfoot><tr><td>Toplam</td><td class="r">${tl(o.malzeme)}</td><td class="r">${tl(o.giderler.ucret || 0)}</td><td class="r">${tl(o.giderler.sgk || 0)}</td><td class="r">${tl(o.maliyet - o.malzeme - (o.giderler.ucret || 0) - (o.giderler.sgk || 0) - (o.giderler.amortisman || 0))}</td><td class="r">${tl(o.giderler.amortisman || 0)}</td><td class="r">${tl(o.maliyet)}</td><td class="r">${tl(o.kdvsiz)}</td><td class="r ${renk(o.kar)}">${tl(o.kar)}</td><td class="r">${yuzde(o.oran)}</td></tr></tfoot></table></div></section>
    <div class="ikili ekran"><section class="kart"><h2>Maliyet ve satış</h2><div class="gosterge"><span style="--r:var(--g1)">Toplam maliyet</span><span style="--r:var(--g2)">KDV'siz satış</span></div>
      <div class="cubuklar">${dolu.sort((x, y) => y.o.maliyet - x.o.maliyet).map(({ a, o }) => `<div class="cubuk" title="${kac(a.ad)}: maliyet ${tl(o.maliyet)}, KDV'siz satış ${tl(o.kdvsiz)}"><a href="#/a/${a.id}">${kac(kisaAd(a.ad))}</a><div><i style="--p:${o.maliyet / enb}">${tam(o.maliyet)}</i><i style="--p:${o.kdvsiz / enb};--r:var(--g2)">${tam(o.kdvsiz)}</i></div></div>`).join("")}</div></section>
    <section class="kart"><h2>Satışın yüzde kaçı maliyet?</h2><p style="margin-bottom:12px">%100'ü geçen atölye zarar ediyor.</p>${oranGrafik(l.map(({ a, o }) => ({ ad: kisaAd(a.ad), url: "#/a/" + a.id, maliyet: o.maliyet, kdvsiz: o.kdvsiz })))}</section></div>`];
}

const GIDER_YON = [["malzeme", "Malzeme tutarına göre"], ["satis", "Satış tutarına göre"], ["adet", "Miktara göre"], ["esit", "Eşit"]];
// Ürün çizelgesinin satırları. Hizmet pusulasında birden çok ürün satılır ama maliyet hepsine ortak yazılır:
// tek ürün varsa maliyet onundur; çoksa ürünlerde yalnız satış, altta ortak maliyet satırı görünür.
function urunSatirlari({ p, h }, mal) {
  const satir = (ad, bos, x) => ({ bos, id: p.id, html: `<tr${bos ? ' class="sessiz"' : ""}>${mal ? `<td class="ekran sec"><input type="checkbox" data-sec="${p.id}"${secili.has(p.id) ? " checked" : ""} aria-label="${kac(ad)} ürününü seç"></td>` : ""}<td><a href="#/p/${p.id}">${kac(ad)}</a></td><td class="r">${sayiYaz(x.miktar)} ${x.miktar ? kac(p.birim || "Adet") : ""}</td><td class="r">${tl(x.malzeme)}</td><td class="r">${tl(x.isci)}</td><td class="r">${tl(x.diger)}</td><td class="r"><b>${tl(x.maliyet)}</b></td><td class="r">${tl(x.birim)}</td><td class="r">${tl(x.fiyat)}</td><td class="r">${tl(x.kdvsiz)}</td>${x.kar || "<td></td><td></td>"}</tr>` });
  const gider = { malzeme: h.malzeme, isci: h.isci, diger: h.gider - h.isci, maliyet: h.maliyet };
  if (mal || !p.satislar.length) return [satir(p.urun, h.bos, { ...gider, miktar: h.miktar, birim: h.birim, fiyat: p.satislar[0]?.fiyat, kdvsiz: h.kdvsiz, kar: h.bos ? "" : karHucre(h) })];
  const satilan = p.satislar.filter(s => s.adet), tek = satilan.length === 1;
  const l = p.satislar.map(s => { const kdvsiz = h.satis ? h.kdvsiz * s.adet * s.fiyat / h.satis : 0;
    return satir(s.ad || p.urun, !s.adet, { miktar: s.adet, fiyat: s.fiyat, kdvsiz, ...(s.adet && tek ? { ...gider, birim: h.maliyet / s.adet } : {}), kar: s.adet && (tek || h.eksik) ? karHucre(h) : "" }); });
  if (h.maliyet && !tek) l.push(satir("Ortak malzeme ve giderler", false, gider));
  return l;
}
function atolyeSayfa(id) {
  const a = ay.atolyeler.find(x => x.id === id);
  if (!a) return yok();
  const { satirlar, o } = H.atolye(a), mal = a.tur === "mal", urunler = satirlar.flatMap(x => urunSatirlari(x, mal)), bos = urunler.filter(x => x.bos);
  const goster = tumu ? urunler : urunler.filter(x => !x.bos), dag = H.topla;
  secili = new Set(goster.map(x => x.id).filter(x => secili.has(x))); // görünmeyen ürün seçili kalmaz
  const nereden = [["Malzeme", o.malzeme], ...H.GIDERLER.map(([k, , kisa]) => [kisa, o.giderler[k] || 0])].filter(x => x[1] > 0).sort((x, y) => y[1] - x[1]);
  const enb = Math.max(1, ...nereden.map(x => x[1]));
  return [kac(kisaAd(a.ad)), `${ay.ad}${a.sef ? ", şef " + kac(a.sef) : ""}, fiyatlar KDV ${a.fiyatKdvli ? "dahil" : "hariç"}`, `
    <h2 class="sadece-cikti">${kac(a.ad)} maliyet çizelgesi, ${ay.ad}</h2>
    ${ozetKart(o)}${eksikUyari(o)}
    <section class="kart"><div class="ust"><h2>Ürün çizelgesi</h2><div class="dugmeler ekran">${!mal && a.pusulalar.length ? `<button class="birincil" data-is="urun-ekle" data-id="${id}">Ürün ekle</button>` : ""}${mal ? `<button class="birincil" data-is="urun-al" data-id="${id}">Excel'den ürün ekle</button>` : `<button${a.pusulalar.length ? "" : ' class="birincil"'} data-is="pusula-ekle" data-id="${id}">Pusula ekle</button>`}<button data-is="atolye-al" data-id="${id}">Excel'den al</button><a class="dugme" href="/api/atolyedisa?id=${id}">Excel'e dök</a><button data-is="yazdir">Çizelgeyi yazdır</button><a class="dugme" href="#/ca/${id}">Pusulaları yazdır</a><button data-is="atolye-duzenle" data-id="${id}">Atölye bilgileri</button><button class="tehlike" data-is="atolye-sil" data-id="${id}">Sil</button></div></div>
    ${mal ? `<div id="secili" class="ekran" hidden><b></b><button data-is="secili-yazdir" data-id="${id}">Pusulalarını yazdır</button><button class="tehlike" data-is="secili-sil" data-id="${id}">Seçilenleri sil</button><button data-is="secim-birak">Seçimi bırak</button></div>` : ""}
    <div class="kaydir"><table><thead><tr>${mal ? '<th class="ekran sec"><input type="checkbox" id="hepsini-sec" aria-label="Görünen bütün ürünleri seç"></th>' : ""}<th>Ürün</th><th class="r">Miktar</th><th class="r">Malzeme</th><th class="r">Ücret ve SGK</th><th class="r">Diğer giderler</th><th class="r">Toplam maliyet</th><th class="r">Birim maliyet</th><th class="r">Satış fiyatı</th><th class="r">KDV'siz satış</th><th class="r">Kâr / zarar</th><th class="r">Oran</th></tr></thead><tbody>
    ${goster.map(x => x.html).join("") || `<tr><td colspan="12" class="soluk">Bu ay kayıt yok.</td></tr>`}
    </tbody><tfoot><tr>${mal ? '<td class="ekran"></td>' : ""}<td>Toplam</td><td></td><td class="r">${tl(o.malzeme)}</td><td class="r">${tl(o.isci)}</td><td class="r">${tl(o.maliyet - o.malzeme - o.isci)}</td><td class="r">${tl(o.maliyet)}</td><td></td><td></td><td class="r">${tl(o.kdvsiz)}</td><td class="r ${renk(o.kar)}">${tl(o.kar)}</td><td class="r">${yuzde(o.oran)}</td></tr></tfoot></table></div>
    ${bos.length ? `<p class="ekran" style="margin-top:12px"><button class="kucuk" data-is="tumu">${tumu ? "Bu ay çalışılmayanları gizle" : `Bu ay çalışılmayan ${bos.length} ürünü göster`}</button></p>` : ""}</section>
    <div class="ikili ekran"><section class="kart"><h2 style="margin-bottom:12px">Maliyet nereden geliyor?</h2>${nereden.length ? `<div class="cubuklar">${nereden.map(([ad, x]) => `<div class="cubuk" title="${ad}: ${tl(x)}"><span>${ad}</span><div><i style="--p:${x / enb}">${tam(x)} (${yuzde(x / o.maliyet)})</i></div></div>`).join("")}</div>` : "<p>Henüz maliyet yok.</p>"}</section>
    <section class="kart"><h2>Satışın yüzde kaçı maliyet?</h2><p style="margin-bottom:12px">%100'ü geçen ürün zarar ediyor.</p>${oranGrafik(satirlar.map(({ p, h }) => ({ ad: p.urun, url: "#/p/" + p.id, maliyet: h.maliyet, kdvsiz: h.kdvsiz })))}</section></div>
    ${mal ? `<section class="kart ekran" id="dagitim" data-id="${id}"><div class="ust"><div><h2>Atölye giderlerini ürünlere dağıt</h2><p class="soluk">Atölyeye o ay düşen toplamı yazın. Dağıt, bu ay satışı ya da maliyeti olan ürünlere böler. Sıfırla, o gideri bütün ürünlerden siler.</p></div>
      <div class="dugmeler"><select id="yon" style="width:auto" aria-label="Dağıtım yöntemi">${GIDER_YON.map(([k, e]) => `<option value="${k}"${k === "satis" && a.pusulalar[0]?.kodlar.malzeme?.startsWith("740") ? " selected" : ""}>${e}</option>`).join("")}</select><button data-is="hedef-kaydet">Toplamları kaydet</button><button data-is="yuvarla">Birim maliyetleri kuruşa yuvarla</button></div></div>
      <div class="kaydir"><table class="giris"><thead><tr><th>Gider</th><th class="r" style="width:170px">Dağıtılacak toplam</th><th class="r">Ürünlere yazılan</th><th class="r">Kalan</th><th></th></tr></thead><tbody>
      ${H.GIDERLER.map(([k, ad]) => { const y = dag(a.pusulalar, p => p.giderler[k]), h = a.hedef[k] || 0, kalan = h - y;
        return `<tr><td>${ad}</td><td><input class="r" inputmode="decimal" data-hedef="${k}" value="${paraYaz(h)}" aria-label="${ad} toplamı"></td><td class="r">${tl(y)}</td><td class="r">${h ? (Math.abs(kalan) < 0.005 ? '<span class="etiket y">Tamam</span>' : `<span class="etiket k">${tl(kalan)}</span>`) : ""}</td><td class="r" style="white-space:nowrap"><button class="kucuk" data-is="dagit" data-k="${k}">Dağıt</button> <button class="kucuk" data-is="sifirla" data-k="${k}" aria-label="${ad} için ürünlere yazılanı sıfırla"${a.pusulalar.some(p => p.giderler[k]) ? "" : " disabled"}>Sıfırla</button></td></tr>`; }).join("")}
      </tbody></table></div></section>` : ""}`];
}

function pusulaBul(id) { for (const a of ay.atolyeler) { const p = a.pusulalar.find(x => x.id === id); if (p) return [a, p]; } return []; }
function pusulaSayfa(id) {
  const [a, p] = pusulaBul(id);
  if (!p) return yok();
  if (taslak?.id !== id) { taslak = structuredClone(p); kirli = false; }
  const t = taslak, mal = a.tur === "mal";
  const say = (yol, x, et) => `<input class="r" inputmode="decimal" data-s="${yol}" value="${/fiyat$|^giderler/.test(yol) ? paraYaz(x) : sayiYaz(x)}" aria-label="${et}">`;
  return [kac(t.urun), `${kac(kisaAd(a.ad))}, ${ay.ad}`, `
    <div class="dugmeler"><a class="dugme" href="#/a/${a.id}">Atölyeye dön</a><button class="birincil" data-is="kaydet">Kaydet</button><a class="dugme" href="#/c/${id}">Pusulayı yazdır</a><button class="tehlike" data-is="pusula-sil" data-id="${id}">Sil</button><span id="kirli" class="etiket"${kirli ? "" : " hidden"}>Kaydedilmedi</span></div>
    <div class="pusula"><div>
    <section class="kart"><div class="alanlar">${`<label class="alan">${mal ? "Ürün" : "Pusula adı"}<input data-m="urun" value="${kac(t.urun)}"></label><label class="alan">Sipariş fişi no<input data-m="siparis" value="${kac(t.siparis)}"></label>${mal ? `<label class="alan">Ürün birimi<input data-m="birim" value="${kac(t.birim)}"></label>` : ""}<label class="alan">Satış KDV oranı (%)${say("kdv", t.kdv, "KDV oranı")}</label>`}</div></section>
    <section class="kart"><h2 style="margin-bottom:10px">${mal ? "Üretilen miktar ve satış fiyatı" : "Ürünler ve satış fiyatları"}</h2><div class="kaydir"><table class="giris"><thead><tr><th>Ürün</th><th class="r">${mal ? "Miktar" : "Adet"}</th><th class="r">Fiyat (KDV ${a.fiyatKdvli ? "dahil" : "hariç"})</th><th class="r">Tutar</th><th></th></tr></thead><tbody>
      ${t.satislar.map((s, i) => `<tr><td>${mal ? kac(t.urun) : `<input data-m="satislar.${i}.ad" value="${kac(s.ad)}" aria-label="Ürün adı">`}</td><td style="width:130px">${say(`satislar.${i}.adet`, s.adet, "Miktar")}</td><td style="width:150px">${say(`satislar.${i}.fiyat`, s.fiyat, "Satış fiyatı")}</td><td class="r" data-t="s${i}"></td><td class="r">${mal ? "" : `<button class="kucuk tehlike" data-is="satir-sil" data-l="satislar" data-i="${i}">Sil</button>`}</td></tr>`).join("")}
      </tbody></table></div>${mal ? "" : '<p style="margin-top:8px"><button class="kucuk" data-is="satis-ekle">Ürün ekle</button></p>'}</section>
    <section class="kart"><h2 style="margin-bottom:10px">Kullanılan malzemeler</h2><div class="kaydir"><table class="giris"><thead><tr><th>Malzeme</th><th class="r">Miktar</th><th>Birim</th><th class="r">Birim fiyatı</th><th class="r">Tutar</th><th></th></tr></thead><tbody>
      ${t.kalemler.map((k, i) => `<tr><td style="min-width:200px"><input list="malzeme-adlari" data-m="kalemler.${i}.ad" value="${kac(k.ad)}" aria-label="Malzeme"></td><td style="width:105px">${say(`kalemler.${i}.miktar`, k.miktar, "Miktar")}</td><td style="width:70px"><input data-m="kalemler.${i}.birim" value="${kac(k.birim)}" aria-label="Birim"></td><td style="width:125px">${say(`kalemler.${i}.fiyat`, k.fiyat, "Birim fiyatı")}</td><td class="r" data-t="k${i}"></td><td class="r"><button class="kucuk tehlike" data-is="satir-sil" data-l="kalemler" data-i="${i}">Sil</button></td></tr>`).join("") || '<tr><td colspan="6" class="soluk">Malzeme yok.</td></tr>'}
      </tbody></table></div><p style="margin-top:8px"><button class="kucuk" data-is="kalem-ekle">Malzeme ekle</button></p>
      <datalist id="malzeme-adlari">${[...new Set([...genel.depo.map(k => k.ad), ...ay.atolyeler.flatMap(x => x.pusulalar.flatMap(y => y.kalemler.map(k => k.ad)))])].sort((x, y) => x.localeCompare(y, "tr")).map(x => `<option value="${kac(x)}">`).join("")}</datalist></section>
    ${mal ? `<section class="kart"><h2>Reçete: ambardan düşülecek miktar</h2><p style="margin-bottom:10px">Bir ürüne giren miktarı ve paketin içindeki miktarı aynı ölçüyle (gram ya da mililitre) yazın. Maliyeti değiştirmez, yalnız miktarı hesaplar.</p>${(t.recete ||= []).length ? `<div class="kaydir"><table class="giris"><thead><tr><th>Malzeme</th><th>Birim</th><th class="r">Bir üründe</th><th class="r">Paketin içi</th><th class="r">Düşülecek</th><th></th></tr></thead><tbody>
      ${t.recete.map((k, i) => `<tr><td style="min-width:180px"><input list="malzeme-adlari" data-m="recete.${i}.ad" value="${kac(k.ad)}" aria-label="Malzeme"></td><td style="width:70px"><input data-m="recete.${i}.birim" value="${kac(k.birim)}" aria-label="Birim"></td><td style="width:110px">${say(`recete.${i}.basi`, k.basi, "Bir üründe kullanılan")}</td><td style="width:110px">${say(`recete.${i}.paket`, k.paket, "Paketin içi")}</td><td class="r" data-t="r${i}"></td><td class="r"><button class="kucuk tehlike" data-is="satir-sil" data-l="recete" data-i="${i}">Sil</button></td></tr>`).join("")}</tbody></table></div>` : ""}<p style="margin-top:8px"><button class="kucuk" data-is="recete-ekle">Reçete satırı ekle</button></p></section>` : ""}
    <section class="kart"><h2 style="margin-bottom:10px">Diğer giderler</h2><table class="giris"><tbody>${H.GIDERLER.map(([k, ad]) => `<tr><td>${ad}${t.kodlar[k] ? `<small>${kac(t.kodlar[k])}</small>` : ""}</td><td style="width:170px">${say(`giderler.${k}`, t.giderler[k] || 0, ad)}</td></tr>`).join("")}</tbody></table></section>
    </div><aside><section class="kart" id="sonuc"></section></aside></div>`];
}
function sonucCiz() {
  const kutu = $("#sonuc");
  if (!kutu) return;
  const [a] = pusulaBul(taslak.id), h = H.pusula(taslak, a), t = taslak;
  t.satislar.forEach((s, i) => $(`[data-t=s${i}]`).textContent = tl(s.adet * s.fiyat));
  t.kalemler.forEach((k, i) => $(`[data-t=k${i}]`).textContent = tl(k.miktar * k.fiyat));
  (t.recete || []).forEach((k, i) => { const e = $(`[data-t=r${i}]`); if (e) e.textContent = k.paket ? `${(h.miktar * k.basi / k.paket).toLocaleString("tr-TR", { maximumFractionDigits: 3 })} ${k.birim}` : ""; });
  const hedefKar = Number(localStorage.hedefKar || 20), oneri = h.birim ? H.yukari(h.birim * (1 + hedefKar / 100) * (a.fiyatKdvli ? 1 + t.kdv / 100 : 1)) : null;
  const odak = document.activeElement?.id === "hedef-kar";
  kutu.innerHTML = `<h2>Hesap</h2><table class="dokum"><tbody>
    <tr><td>Malzeme</td><td class="r">${tl(h.malzeme)}</td></tr><tr><td>Ücret ve SGK</td><td class="r">${tl(h.isci)}</td></tr><tr><td>Diğer giderler</td><td class="r">${tl(h.gider - h.isci)}</td></tr>
    <tr class="kalin"><td>Toplam maliyet</td><td class="r">${tl(h.maliyet)}</td></tr>
    ${h.birim == null ? "" : `<tr class="kalin"><td>Birim maliyet</td><td class="r">${tl(h.birim)}</td></tr>`}
    <tr><td>Satış tutarı</td><td class="r">${tl(h.satis)}</td></tr><tr><td>KDV'siz satış</td><td class="r">${tl(h.kdvsiz)}</td></tr>
    ${h.eksik ? "" : `<tr class="kalin"><td>${h.kar < -0.005 ? "Zarar" : "Kâr"}</td><td class="r ${renk(h.kar)}">${tl(h.kar)}</td></tr>`}</tbody></table>
    ${h.eksik ? '<p class="uyari">Satış var, maliyet yazılmamış. Bu ürün atölye toplamına katılmıyor.</p>' : ""}${h.miktarsiz ? '<p class="uyari">Miktar yazılmadığı için birim maliyet hesaplanamıyor.</p>' : ""}
    ${!h.birim ? "" : `<h3 style="margin:14px 0 4px">Amortisman</h3>${h.amortismanFarki > 0.004 ? `<p style="margin:0 0 8px">Birim maliyet tam kuruş değil. ${tl(h.yuvarlak)} TL olması için amortismana <b>${tl(h.amortismanFarki)} TL</b> eklenmeli${t.giderler.amortisman ? `; amortisman ${tl(h.amortismanYeni)} TL olur` : ""}.</p><button data-is="amortisman">Amortismana ekle</button>`
      : `<p style="margin:0">Birim maliyet ${tl(h.yuvarlak)} TL, tam kuruş. ${t.giderler.amortisman ? `Yazılı amortisman <b>${tl(t.giderler.amortisman)} TL</b>, ekleme gerekmiyor.` : "Amortisman eklemek gerekmiyor."}</p>`}`}
    ${oneri ? `<label class="alan" style="margin-top:14px">Maliyetin üzerine istenen kâr (%)<input id="hedef-kar" type="number" min="0" value="${hedefKar}"></label><p style="margin-top:6px">Satış fiyatı <b style="color:var(--baslik)">${tl(oneri)} TL</b> olmalı (KDV ${a.fiyatKdvli ? "dahil" : "hariç"}).</p>` : ""}`;
  if (odak) { const e = $("#hedef-kar"); e?.focus(); }
  const g = $("#hedef-kar");
  if (g) g.onchange = () => { localStorage.hedefKar = Math.max(0, Number(g.value) || 0); sonucCiz(); };
}

function evrak(a, p) {
  const h = H.pusula(p, a), mal = a.tur === "mal", k = x => p.kodlar[x] || "", ana = !mal || k("malzeme").startsWith("740") ? "740" : "710", kap = ana === "710" ? "(710+720+730)" : "(740)";
  const isim = kisaAd(a.ad).toLocaleLowerCase("tr").replace(/(^|\s)\S/g, x => x.toLocaleUpperCase("tr"));
  return `<article class="evrak"><div style="text-align:right">(Değişik: 11/04/2018 - 9 md.) Ek-${mal ? 37 : 38}</div>
    <div class="ust-bilgi"><span></span><div class="orta">T.C.<br>ADALET BAKANLIĞI<br>Sinop E Tipi Kapalı ve Açık Ceza İnfaz Kurumu<br>İşyurdu Müdürlüğü</div><span></span><span></span><div class="orta"><h2>MALİYET PUSULASI</h2>(${mal ? "Mal" : "Hizmet"})${mal ? `<br>${kac(p.urun)}` : ""}</div><div>Cilt : ${Number(ay.ay.slice(5))}<br>Sıra No : ${a.grup || ""} / ${p.no || ""}<br>Sipariş Fişi No : ${kac(p.siparis)}</div></div>
    <p style="margin:6px 0">Müşterinin Adı : ${kac(a.ad)}</p>
    <table><thead><tr><th>${mal ? "Kullanılan Hammadde ve Yapılan Masraflar" : "Kullanılan Malzemeler ve Yapılan Masraflar"}</th><th>Miktar</th><th>Birim</th><th>Birim Fiyatı (TL)</th><th>Tutarı (TL)</th></tr></thead><tbody>
    ${p.kalemler.filter(x => x.miktar).map(x => `<tr><td>${kac(x.ad)}</td><td class="r">${sayiYaz(x.miktar)}</td><td style="text-align:center">${kac(x.birim)}</td><td class="r">${tl(x.fiyat)}</td><td class="r">${tl(x.miktar * x.fiyat)}</td></tr>`).join("")}
    ${mal ? `<tr class="beyan-bas"><td>BEYAN</td><td>MİKTAR</td><td>BİRİM</td><td>BİRİM FİYATI</td><td>TUTAR</td></tr><tr class="beyan-urun"><td>${kac(p.urun)}</td><td class="r">${sayiYaz(h.miktar)}</td><td style="text-align:center">${kac(p.birim)}</td><td class="r">${tl(h.birim)}</td><td class="r">${tl(h.maliyet)}</td></tr>` : ""}
    <tr><td colspan="4">${ana} - Direkt İlk Madde ve Malzeme Giderleri</td><td class="r">${tl(h.malzeme)}</td></tr>
    ${H.GIDERLER.filter(([g]) => k(g) || p.giderler[g]).map(([g, ad]) => `<tr><td colspan="4">${k(g)} (${ad})</td><td class="r">${tl(p.giderler[g] || 0)}</td></tr>`).join("")}
    <tr><td colspan="4"><b>Direkt Üretim Giderleri Toplamı ${kap}</b></td><td class="r"><b>${tl(h.maliyet)}</b></td></tr><tr><td colspan="4"><b>Maliyet Bedeli ${kap}</b></td><td class="r"><b>${tl(h.maliyet)}</b></td></tr></tbody></table>
    <p class="beyan">${mal ? `Sinop E Tipi Kapalı ve Açık C.İ.K. İşyurdunun sunduğu ${kac(isim)} Atölyesinde imal olunan ; ${sayiYaz(h.miktar)} ${kac(p.birim)} ${kac(p.urun)} ${tl(h.maliyet)} TL bedelle imal olunduğu ve mamuller ambarına alınması icabettiği,`
      : `Sinop E Tipi Kapalı ve Açık C.İ.K. İşyurdunun sunduğu ${kac(isim)} ; ${p.satislar.filter(s => s.adet).map(s => `${kac(s.ad)} ${sayiYaz(s.adet)} Adet`).join(", ")} hizmetinin ${tl(h.maliyet)} TL bedel maliyetle gerçekleştirildiği,`}</p>
    <div class="imzalar"><div class="imza"><div><br>${kac(genel.ayar.mudur || "")}<br>${unvan()}</div><div>${tarihYaz(ay.tarih)}<br>${kac(a.sef)}<br>Atölye Şefi</div></div>
    ${mal ? `<p style="text-align:center">Yukarıda yazılı mamul eşyalar teslim alınmıştır.</p>` : ""}<div class="imza"><span></span><div>${tarihYaz(ay.tarih)}<br>${kac(genel.ayar.tasinir || "")}<br>Taşınır Kayıt Yetkilisi</div></div></div></article>`;
}
function ciktiSayfa(a, ps, don) {
  return ["Maliyet pusulası çıktısı", `${kac(kisaAd(a.ad))}, ${ay.ad}`, `<div class="dugmeler ekran"><a class="dugme" href="${don}">Geri</a><button class="birincil" data-is="yazdir">Yazdır</button></div>
    <section class="kart ekran" data-atolye="${a.id}"><h2 style="margin-bottom:10px">İmzalar</h2><div class="alanlar">${imzaSec("mudur", "İşyurdu Müdürü", genel.ayar.mudur, 'data-imza="mudur"')}${unvanSec('data-imza="mudurUnvan"')}${imzaSec("sef", "Atölye Şefi", a.sef, 'data-imza="sef"')}${imzaSec("tasinir", "Taşınır Kayıt Yetkilisi", genel.ayar.tasinir, 'data-imza="tasinir"')}</div>
      <p style="margin-top:10px">Seçim hemen kaydedilir. Müdür ve taşınır yetkilisi bütün pusulalarda, şef yalnız bu atölyenin ${ay.ad} pusulalarında değişir. Yeni ad eklemek için <a href="#/personel">Personel</a> sayfasını açın.</p></section><div>${ps.map(p => evrak(a, p)).join("") || "<p>Bu ay yazdırılacak pusula yok.</p>"}</div>`];
}

function personelSayfa() {
  return ["Personel", `${genel.personel.length} kişi`, `<section class="kart"><h2>Kişi ekle</h2><form id="personel-form" class="alanlar" style="margin-top:10px">${alan("ad", "Ad soyad", "", 'required maxlength="100"')}${alan("gorev", "Görevi", "Atölye Şefi", 'list="gorevler" maxlength="100"')}<div class="dugmeler" style="align-self:end"><button class="birincil">Ekle</button></div></form>
    <datalist id="gorevler">${[...UNVANLAR, GOREVLER.sef, GOREVLER.tasinir].map(g => `<option value="${g}">`).join("")}</datalist></section>
    <section class="kart"><h2>Personel listesi</h2><p style="margin-bottom:10px">İmza bölümlerinde bu adlar çıkar; göreve uyanlar önce gelir. Yazdığınız değişiklik kutudan çıkınca kaydedilir.</p><table class="giris"><thead><tr><th>Ad soyad</th><th>Görevi</th><th></th></tr></thead><tbody>
    ${genel.personel.map((k, i) => `<tr><td><input data-kisi="${i}" data-a="ad" value="${kac(k.ad)}" maxlength="100" aria-label="Ad soyad"></td><td><input data-kisi="${i}" data-a="gorev" value="${kac(k.gorev)}" list="gorevler" maxlength="100" aria-label="Görevi"></td><td class="r" style="width:60px"><button class="kucuk tehlike" data-is="kisi-sil" data-i="${i}" aria-label="${kac(k.ad)} kişisini sil">Sil</button></td></tr>`).join("") || '<tr><td colspan="3" class="soluk">Henüz kimse yok.</td></tr>'}</tbody></table></section>`];
}
const personelYaz = async liste => { await api("personel", { liste }); genel.personel = (await api("durum")).personel; };

function malzemeSayfa() {
  const l = H.malzemeler(ay.atolyeler), top = H.topla(l, x => x.tutar);
  return ["Malzemeler", `${ay.ad}, ${l.length} malzeme`, `<section class="kart"><div class="ust"><h2>Bütün atölyelerde kullanılan malzemeler</h2><input id="ara" type="search" data-tablo="malzemeler" placeholder="Malzeme ara" aria-label="Malzeme ara" style="width:240px"></div>
    <div class="kaydir"><table id="malzemeler"><thead><tr><th>Malzeme</th><th>Kullanan atölyeler</th><th class="r">Miktar</th><th class="r">En düşük fiyat</th><th class="r">En yüksek fiyat</th><th class="r">Tutar</th><th class="r">Pay</th></tr></thead><tbody>
    ${l.map(x => `<tr><td><b>${kac(x.ad)}</b></td><td class="soluk">${kac(x.yerler.map(kisaAd).join(", "))}</td><td class="r">${sayiYaz(x.miktar)} ${kac(x.birim)}</td><td class="r">${tl(x.enaz)}</td><td class="r">${tl(x.encok)}${x.enaz > 0 && x.encok / x.enaz >= 1.5 ? ` <span class="etiket">${(x.encok / x.enaz).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} kat</span>` : ""}</td><td class="r">${tl(x.tutar)}</td><td class="r">${yuzde(x.tutar / top)}</td></tr>`).join("")}
    </tbody></table></div></section>`];
}

// ---------- depo ----------
const KISA = { Adet: "AD", Kilogram: "KG", Metre: "MT", Paket: "PK", Rulo: "RU", Litre: "LT", Takım: "TK" };
let DP = null, DK = null, DS = {}; // DP: depo, DK: döküm, DS: dökümde seçilen aylar ve atölye
const yerYaz = (y, birim) => Object.entries(y).map(([ad, m]) => `${kac(kisaAd(ad))} ${sayiYaz(m)}${birim ? " " + kac(birim) : ""}`).join(", ");
// Sayfa sunucudan veri bekler; gelince, hâlâ aynı sayfadaysa yeniden çizilir.
function bekleyen(baslik, getir) {
  const yol = location.hash;
  dene(async () => { await getir(); if (location.hash === yol) ciz(); })();
  return [baslik, "", `<section class="kart bos"><p>Yükleniyor…</p></section>`];
}
let bitenler = false; // önceki aylarda bitmiş malzemeler de görünsün
const depoGetir = async () => { DP ||= await api("depo" + (ay ? "?ay=" + ay.ay : "")); };
function depoSayfa() {
  if (!DP) return bekleyen("Depo", depoGetir);
  const l = DP.satirlar, biten = l.filter(x => x.biten).length, acik = bitenler ? l : l.filter(x => !x.biten), eksi = l.filter(x => x.kalan < 0), farkli = l.filter((x, i) => x.birimFarki && l.findIndex(y => y.birimFarki && y.ad === x.ad) === i), dugmeler = `<button data-is="depo-ekle">Malzeme ekle</button><button${l.length ? "" : ' class="birincil"'} data-is="depo-al">UYAP listesini al</button>`;
  if (!l.length) return ["Depo", "", `<section class="kart bos"><h2>Depo listesi boş</h2><p>UYAP'tan inen depo sayım listesini alın ya da malzemeleri elle ekleyin.</p><div class="dugmeler">${dugmeler}</div></section>`];
  return ["Depo", `${DP.ayAdi}, ${acik.length} satır${DP.tarih ? `, UYAP listesi ${tarihYaz(DP.tarih)}` : ""}`, `
    <h2 class="sadece-cikti">Depo listesi, ${DP.ayAdi}</h2>
    ${ay && ay.ay < DP.baslangic ? `<div class="uyari ust ekran"><span>${ay.ad} pusulalarında kullanılan malzeme depodan düşülmüyor, çünkü düşüm ${DP.baslangicAdi} ayında başlıyor. Aşağıda ${DP.ayAdi} deposu var.</span><button data-is="depo-baslat">${ay.ad} ayından başlat</button></div>` : ""}
    <section class="kart sonuclar"><div><span>Depoda kalan</span><b>${tl(H.topla(l, x => x.kalan * x.fiyat))}</b><small>${l.filter(x => x.kalan > 0).length} satırda malzeme var</small></div>
      <div><span>Ay başında</span><b>${tl(H.topla(l, x => x.acilis * x.fiyat))}</b><small>${DP.oncekiAdi ? `${DP.oncekiAdi} sonunda kalan` : "Başlangıç listesi"}</small></div>
      <div><span>Eklenen / çıkarılan</span><b>${tl(H.topla(l, x => (x.giren - x.acilis) * x.fiyat))}</b></div>
      <div><span>Pusulalarda kullanılan</span><b>${tl(H.topla(l, x => x.kullanilan * x.fiyat))}</b><small>Depo fiyatıyla</small></div></section>
    ${eksi.length ? `<p class="uyari">${eksi.length} malzemede kullanılan, depodakinden çok: ${eksi.slice(0, 5).map(x => kac(x.ad)).join(", ")}${eksi.length > 5 ? " ve ötekiler" : ""}. Kalan miktarı eksi görünür.</p>` : ""}
    ${farkli.length ? `<p class="uyari">Birimi pusulada farklı yazılan ${farkli.length} malzeme var: ${farkli.map(x => `${kac(x.ad)} (depoda ${kac(x.birim)}, pusulada ${kac(x.birimFarki)})`).join(", ")}. Miktar çevrilmeden, yazıldığı gibi düşülür.</p>` : ""}
    <section class="kart ekran"><div class="alanlar" style="align-items:end"><label class="alan" style="max-width:240px">Düşümün başladığı ay<input type="month" id="depo-bas" value="${DP.baslangic}" required></label></div><p style="margin-top:8px">Pusulalarda kullanılan malzeme bu aydan başlayarak düşülür. Ay sonunda kalan, sonraki ayın deposu olur. Başka ayın deposu için yukarıdan ay seçin.</p></section>
    <section class="kart"><div class="ust"><h2>Depo listesi</h2><div class="dugmeler ekran"><input type="search" data-tablo="depo-tablo" placeholder="Malzeme ara" aria-label="Malzeme ara" style="width:200px">${dugmeler}<a class="dugme" href="/api/depodisa?ay=${DP.ay}">Excel'e aktar</a><button data-is="yazdir">Yazdır</button><a class="dugme" href="#/dokum">Kullanım dökümü</a></div></div>
    <div class="kaydir"><table id="depo-tablo"><thead><tr><th>Malzeme</th><th>Birim</th><th class="r">Ay başında</th><th class="r">Eklenen / çıkarılan</th><th class="r">Kullanılan</th><th class="r">Kalan</th><th class="r">Birim fiyatı</th><th class="r">Kalan tutar</th><th class="ekran"></th></tr></thead><tbody>
    ${acik.map(x => { const h = x.giren - x.acilis; return `<tr><td><b>${kac(x.ad)}</b><small>${kac(x.kod)}${x.el ? `${x.kod ? ", " : ""}elle eklendi` : ""}</small></td><td>${kac(x.birim)}</td><td class="r">${sayiYaz(x.acilis) || 0}</td><td class="r">${h ? (h > 0 ? "+" : "") + sayiYaz(H.kurus(h * 1e4) / 1e4) : ""}</td><td class="r">${sayiYaz(x.kullanilan)}${x.kullanilan ? `<small style="white-space:normal">${yerYaz(x.yerler)}</small>` : ""}</td><td class="r"><b${x.kalan < 0 ? ' class="eks"' : ""}>${sayiYaz(x.kalan) || 0}</b></td><td class="r">${tl(x.fiyat)}</td><td class="r">${tl(x.kalan * x.fiyat)}</td><td class="r ekran"><button class="kucuk" data-is="depo-hareket" data-id="${x.id}" aria-label="${kac(x.ad)} için giriş ya da çıkış yaz">Ekle / çıkar</button> <button class="kucuk" data-is="depo-duzenle" data-id="${x.id}" aria-label="${kac(x.ad)} malzemesini düzenle">Düzenle</button></td></tr>`; }).join("")}
    </tbody><tfoot><tr><td colspan="7">Toplam</td><td class="r">${tl(H.topla(l, x => x.kalan * x.fiyat))}</td><td class="ekran"></td></tr></tfoot></table></div>
    ${biten ? `<div class="ust ekran" style="margin:12px 0 0"><span class="soluk">Önceki aylarda biten ${biten} malzeme ${bitenler ? "de listede" : "gizli"}.</span><button data-is="bitenler">${bitenler ? "Gizle" : "Göster"}</button></div>` : ""}</section>
    ${DP.olmayan.length ? `<section class="kart"><h2>Pusulalarda olup depo listesinde bulunmayanlar</h2><p style="margin-bottom:10px">Bunlar hiçbir yerden düşülmedi. Depoda başka adla duruyorsa iki yerde aynı adı yazın.</p><div class="kaydir"><table><thead><tr><th>Malzeme</th><th class="r">Kullanılan</th><th>Atölyeler</th><th class="r">Tutar</th></tr></thead><tbody>${DP.olmayan.map(x => `<tr><td><b>${kac(x.ad)}</b></td><td class="r">${sayiYaz(x.miktar)} ${kac(x.birim)}</td><td class="soluk">${yerYaz(x.yerler)}</td><td class="r">${tl(x.tutar)}</td></tr>`).join("")}</tbody></table></div></section>` : ""}`];
}
// Bugün açık aydaysa bugün, değilse o ayın son günü: yazılan hareket bakılan ayda görünür.
function hareketGunu() {
  const b = new Date().toLocaleDateString("sv"), [y, a] = DP.ay.split("-").map(Number);
  return b.startsWith(DP.ay) ? b : `${DP.ay}-${new Date(y, a, 0).getDate()}`;
}
function depoPenceresi(x) {
  pencere(x ? "Malzemeyi düzenle" : "Depoya malzeme ekle", `${alan("ad", "Malzeme adı", x?.ad, 'required maxlength="200"')}<div class="alanlar">${alan("birim", "Birim", x?.birim || "Adet", 'list="birimler" maxlength="30"')}${alan("miktar", x ? `Miktar (${ayYaz(x.ilkAy)} başında)` : "Miktar", sayiYaz(x?.miktar || 0), 'inputmode="decimal"')}${alan("fiyat", "Birim fiyatı", paraYaz(x?.fiyat || 0), 'inputmode="decimal"')}</div>${alan("kod", "Taşınır kodu (isteğe bağlı)", x?.kod, 'maxlength="60"')}
    <datalist id="birimler">${Object.keys(KISA).map(b => `<option value="${b}">`).join("")}</datalist>${x ? `<p><button type="button" class="kucuk tehlike" data-is="depo-sil" data-id="${x.id}">Bu malzemeyi listeden sil</button></p>` : ""}`, x ? "Kaydet" : "Ekle", async f => {
      const miktar = sayiOku(f.miktar), fiyat = sayiOku(f.fiyat);
      if (Number.isNaN(miktar + fiyat)) throw Error("Miktar ya da fiyat okunamadı.");
      await api("depo", { id: x?.id, ad: f.ad, birim: f.birim, kod: f.kod, miktar, fiyat, ay: DP.ay }); await yenile(); bildir(x ? "Kaydedildi." : "Malzeme eklendi."); });
}
function dokumSayfa() {
  const aylar = genel.donemler;
  if (!aylar.length) return ["Depo dökümü", "", `<section class="kart bos"><p>Henüz pusula yok.</p></section>`];
  for (const k of ["ilk", "son"]) if (!aylar.some(d => d.ay === DS[k])) DS[k] = ay.ay;
  if (!DK) return bekleyen("Depo dökümü", async () => { const y = `ilk=${DS.ilk}&son=${DS.son}`; await depoGetir(); DK = await api(`dokum?${y}&atolye=${encodeURIComponent(DS.atolye || "")}`); });
  const sec = (k, et, l) => `<label class="alan">${et}<select data-dokum="${k}">${l.map(([d, ad]) => `<option value="${kac(d)}"${d === (DS[k] || "") ? " selected" : ""}>${kac(ad)}</option>`).join("")}</select></label>`, ayl = [...aylar].reverse().map(d => [d.ay, d.ad]);
  const bas = `<th>Malzeme</th><th class="r">Miktar</th><th class="r">Ortalama fiyat</th><th class="r">Tutar</th>`, sat = x => `<td><b>${kac(x.ad)}</b></td><td class="r">${sayiYaz(x.miktar)} ${kac(x.birim)}</td><td class="r">${tl(x.tutar / x.miktar)}</td><td class="r">${tl(x.tutar)}</td>`;
  return ["Depo dökümü", DK.aralik, `<h2 class="sadece-cikti">Atölyelerin malzeme kullanımı, ${DK.aralik}</h2>
    <section class="kart ekran"><div class="alanlar" style="align-items:end">${sec("ilk", "Başlangıç ayı", ayl)}${sec("son", "Bitiş ayı", ayl)}${sec("atolye", "Atölye", [["", "Bütün atölyeler"], ...DP.atolyeler.map(a => [a, kisaAd(a)])])}<div class="dugmeler"><button data-is="yazdir">Yazdır</button><a class="dugme" href="/api/dokumdisa?ilk=${DS.ilk}&son=${DS.son}&atolye=${encodeURIComponent(DS.atolye || "")}">Excel'e aktar</a></div></div><p style="margin-top:10px">Seçilen aylardaki bütün pusulalar sayılır. Tutarlar pusulada yazan fiyatladır.</p></section>
    ${DK.atolyeler.length ? "" : '<section class="kart bos"><p>Bu seçimde kullanılmış malzeme yok.</p></section>'}
    ${DK.atolyeler.length > 1 ? `<section class="kart"><h2>Atölye özeti</h2><div class="kaydir"><table><thead><tr><th>Atölye</th><th class="r">Malzeme çeşidi</th><th class="r">Tutar</th><th class="r">Pay</th></tr></thead><tbody>${DK.atolyeler.map(a => `<tr><td><b>${kac(kisaAd(a.ad))}</b></td><td class="r">${a.malzemeler.length}</td><td class="r">${tl(a.tutar)}</td><td class="r">${yuzde(DK.tutar ? a.tutar / DK.tutar : null)}</td></tr>`).join("")}</tbody><tfoot><tr><td>Toplam</td><td class="r">${DK.malzemeler.length}</td><td class="r">${tl(DK.tutar)}</td><td></td></tr></tfoot></table></div></section>` : ""}
    ${DK.atolyeler.map(a => `<section class="kart"><h2>${kac(kisaAd(a.ad))}</h2><div class="kaydir"><table><thead><tr>${bas}</tr></thead><tbody>${a.malzemeler.map(x => `<tr>${sat(x)}</tr>`).join("")}</tbody><tfoot><tr><td colspan="3">Toplam</td><td class="r">${tl(a.tutar)}</td></tr></tfoot></table></div></section>`).join("")}
    ${DK.atolyeler.length > 1 ? `<section class="kart"><h2>Malzeme toplamı, bütün atölyeler</h2><div class="kaydir"><table><thead><tr>${bas}<th>Kullanan atölyeler</th></tr></thead><tbody>${DK.malzemeler.map(x => `<tr>${sat(x)}<td class="soluk">${yerYaz(x.yerler)}</td></tr>`).join("")}</tbody><tfoot><tr><td colspan="3">Toplam</td><td class="r">${tl(DK.tutar)}</td><td></td></tr></tfoot></table></div></section>` : ""}`];
}

function ayarSayfa() {
  return ["Dosyalar ve ayarlar", ay ? ay.ad : "", `
    <section class="kart"><div class="ust"><div><h2>Excel'den al</h2><p class="soluk">Maliyet pusulası dosyalarını seçin: Excel (.xlsx, .xls) ya da LibreOffice (.ods). Atölyeler, dosyanın üzerindeki tarihe göre kendi ayına yazılır.</p></div><button class="birincil" data-is="excel-sec">Dosya seç</button></div></section>
    ${ay ? `<section class="kart"><h2 style="margin-bottom:10px">Pusuladaki tarih ve imzalar</h2><form id="ayar-form" class="alanlar">${alan("tarih", ay.ad + " pusula tarihi", ay.tarih, 'type="date" required')}${imzaSec("mudur", "İşyurdu Müdürü", genel.ayar.mudur)}${unvanSec('name="mudurUnvan"')}${imzaSec("tasinir", "Taşınır Kayıt Yetkilisi", genel.ayar.tasinir)}<div class="dugmeler" style="align-self:end"><button class="birincil">Kaydet</button></div></form><p style="margin-top:10px">Aradığınız ad listede yoksa <a href="#/personel">Personel</a> sayfasına ekleyin.</p></section>` : ""}
    <section class="kart"><h2>Yedek</h2><p>Kayıtlar yalnız bu bilgisayarda, programın yanındaki Veri klasöründe durur. Her gün kendiliğinden yedek alınır.</p><div class="dugmeler" style="margin-top:12px"><a class="dugme" href="/api/yedek">Yedek indir</a><button data-is="yedek-sec">Yedekten dön</button></div></section>
    ${ay ? `<section class="kart"><div class="ust" style="margin:0"><div><h2>${ay.ad} ayını sil</h2><p class="soluk">Ayın bütün atölyeleri ve pusulaları silinir.</p></div><button class="tehlike" data-is="ay-sil">Ayı sil</button></div></section>` : ""}
    <section class="kart"><div class="ust" style="margin:0"><div><h2>Güncelleme</h2><p class="soluk">Bu programın sürümü ${genel.surum}. Yeni sürüm internetten iner, kayıtlarınız yerinde kalır.</p></div><button data-is="surum-bak">Güncellemeleri denetle</button></div></section>`];
}
const notSayfa = () => ["Güncelleme notları", `Kullandığınız sürüm ${genel.surum}`, genel.notlar.map(n => `<section class="kart"><h2>Sürüm ${n.surum} <span class="soluk" style="font-weight:400">${n.tarih}</span></h2><ul class="notlar">${n.notlar.map(m => `<li>${kac(m)}</li>`).join("")}</ul></section>`).join("")];
const yok = () => ["Kayıt bulunamadı", "", `<section class="kart bos"><p>Bu kayıt silinmiş ya da başka bir ayda.</p><div class="dugmeler"><a class="dugme" href="#/">Genel Bakış'a dön</a></div></section>`];

// ---------- çizim ----------
let sonYol = null, gezi = []; // gezi: "Geri" düğmesinin izlediği sayfalar ve bırakıldıkları yer
function ciz() {
  const yol = location.hash || "#/"; let geri = null;
  if (gezi.at(-1)?.yol !== yol) {
    if (gezi.length) gezi.at(-1).y = scrollY;
    if (gezi.at(-2)?.yol === yol) { gezi.pop(); geri = gezi.at(-1); } else gezi.push({ yol });
  }
  $("#geri").hidden = gezi.length < 2;
  const [, s = "", id = ""] = (location.hash || "#/").split("/"), n = Number(id);
  if (s !== "p") { taslak = null; kirli = false; }
  let v;
  if (s === "ayar") v = ayarSayfa();
  else if (s === "notlar") v = notSayfa();
  else if (s === "personel") v = personelSayfa();
  else if (s === "depo") v = depoSayfa();
  else if (s === "dokum") v = dokumSayfa();
  else if (s === "amortisman") v = amortismanSayfa();
  else if (s === "gonderim") v = gonderimSayfa();
  else if (!ay || !ay.atolyeler.length && !s) v = ["İşyurdu Maliyet", ay?.ad || "", `<section class="kart bos"><h2>${ay ? "Bu ayda atölye yok" : "Henüz kayıt yok"}</h2><p>Maliyet pusulası dosyalarınızı (Excel ya da LibreOffice) seçin ya da ayı elle doldurun.</p><div class="dugmeler"><button class="birincil" data-is="excel-sec">Dosya seç</button>${ay ? '<button data-is="atolye-ekle">Atölye ekle</button>' : '<button data-is="yeni-ay">Boş ay aç</button>'}</div></section>`];
  else if (s === "a") v = atolyeSayfa(n);
  else if (s === "p") v = pusulaSayfa(n);
  else if (s === "c") { const [a, p] = pusulaBul(n); v = p ? ciktiSayfa(a, [p], "#/p/" + n) : yok(); }
  else if (s === "ca") { const a = ay.atolyeler.find(x => x.id === n); v = a ? ciktiSayfa(a, a.pusulalar.filter(p => H.pusula(p, a).maliyet > 0), "#/a/" + n) : yok(); }
  else if (s === "cs") { const l = id.split(",").map(Number), a = ay.atolyeler.find(x => x.pusulalar.some(p => l.includes(p.id))); v = a ? ciktiSayfa(a, a.pusulalar.filter(p => l.includes(p.id)), "#/a/" + a.id) : yok(); }
  else if (s === "malzeme") v = malzemeSayfa();
  else v = genelSayfa();
  $("#baslik").innerHTML = v[0]; $("#altbaslik").innerHTML = v[1]; $("#sayfa").innerHTML = v[2];
  const ust = s === "p" || s === "c" ? pusulaBul(n)[0]?.id : s === "a" || s === "ca" ? n : s === "cs" ? pusulaBul(parseInt(id))[0]?.id : null;
  const bag = (url, ad, secili, ek = "") => `<a href="${url}"${secili ? ' aria-current="page"' : ""}><span>${ad}</span>${ek}</a>`;
  $("#menu").innerHTML = bag("#/", "Genel Bakış", !s) + (ay ? `<p class="buyuk">ATÖLYELER</p>` + ay.atolyeler.map(a => bag("#/a/" + a.id, kac(kisaAd(a.ad)), a.id === ust)).join("") : "") + `<p>Takip</p>` + bag("#/amortisman", "Amortisman takibi", s === "amortisman") + bag("#/gonderim", "Gönderim takibi", s === "gonderim") + `<p>Araçlar</p>` + (ay ? bag("#/malzeme", "Malzemeler", s === "malzeme") : "") + bag("#/depo", "Depo", s === "depo") + bag("#/dokum", "Depo dökümü", s === "dokum") + bag("#/personel", "Personel", s === "personel") + bag("#/ayar", "Dosyalar ve ayarlar", s === "ayar") + bag("#/notlar", "Güncelleme notları", s === "notlar");
  $("#ay-sil").hidden = !ay;
  $("#surum").textContent = "Sürüm " + genel.surum;
  $("#tema").textContent = document.documentElement.dataset.tema === "acik" ? "Koyu görünüm" : "Açık görünüm";
  // Malzemesi çok olan pusula, imzalarıyla birlikte tek A4'e sığsın: dik A4'ün basılabilir boyu 281 mm = 1062 px.
  for (const e of document.querySelectorAll(".evrak")) { const boy = [...e.children].at(-1).getBoundingClientRect().bottom - e.children[0].getBoundingClientRect().top; if (boy > 1040) e.style.setProperty("--olcek", Math.max(0.6, 1040 / boy).toFixed(3)); }
  if (taslak) sonucCiz();
  secimGoster();
  if (sonYol !== location.hash) { scrollTo(0, geri?.y || 0); sonYol = location.hash; }
}
function secimGoster() {
  const c = $("#secili"), h = $("#hepsini-sec"), k = document.querySelectorAll("[data-sec]");
  if (!c) return;
  c.hidden = !secili.size; c.querySelector("b").textContent = `${secili.size} ürün seçildi`;
  h.checked = k.length > 0 && secili.size === k.length; h.indeterminate = secili.size > 0 && !h.checked;
}
function kirlet() { kirli = true; const e = $("#kirli"); if (e) e.hidden = false; }
function koy(yol, x) { const y = yol.split("."), son = y.pop(); y.reduce((o, k) => o[k], taslak)[son] = x; }

async function dagitimYaz(degistir) {
  const a = ay.atolyeler.find(x => x.id === Number($("#dagitim").dataset.id)), hedef = {};
  for (const e of document.querySelectorAll("[data-hedef]")) { const x = sayiOku(e.value); if (Number.isNaN(x)) { e.focus(); throw Error("Okunamayan bir tutar var."); } hedef[e.dataset.hedef] = x; }
  const giderler = {};
  degistir?.(a, hedef, (p, k, x) => (giderler[p.id] ??= { ...p.giderler })[k] = x);
  await api("dagitim", { atolye_id: a.id, hedef, giderler });
  await yenile();
}
const ISLER = {
  ...TAKIP_ISLER,
  "geri": () => { if (gezi.length > 1) location.hash = gezi.at(-2).yol; },
  "yazdir": () => print(),
  "secim-birak": () => { secili.clear(); ciz(); },
  "secili-yazdir": () => { location.hash = "#/cs/" + [...secili].join(","); },
  "secili-sil": e => { const a = ay.atolyeler.find(x => x.id === Number(e.dataset.id)), l = a.pusulalar.filter(p => secili.has(p.id)), gider = H.topla(l, p => H.pusula(p, a).gider);
    pencere("Emin misiniz?", `<p><b>${kac(kisaAd(a.ad))}</b> atölyesinin ${ay.ad} ayından <b>${l.length} ürün</b> silinecek:</p><ul class="secim">${l.map(p => `<li>${kac(p.urun)}</li>`).join("")}</ul>${gider ? `<p class="uyari">Bu ürünlere yazılmış ${tl(gider)} TL ücret ve diğer gider de silinir.</p>` : ""}<p class="soluk">Silmeden önce yedek alınır.</p>`, `${l.length} ürünü sil`, async () => {
      await api("sil", { tur: "pusula", idler: l.map(p => p.id) }); secili.clear(); await yenile(); bildir(`${l.length} ürün silindi.`); }, true); },
  "kisi-sil": e => { const i = Number(e.dataset.i);
    pencere("Silinsin mi?", `<p><b>${kac(genel.personel[i].ad)}</b> personel listesinden silinecek. İmzası bulunan pusulalarda adı kalır.</p>`, "Sil", async () => { await personelYaz(genel.personel.filter((_, j) => j !== i)); ciz(); bildir("Silindi."); }, true); },
  "pencere": async e => { if (!(await api("pencere?is=" + e.dataset.k, {})).oldu) throw Error("Olmadı. Tam ekran için F11, kapatmak için Alt+F4 tuşlarına basın."); },
  "urun-al": e => { const a = ay.atolyeler.find(x => x.id === Number(e.dataset.id)); dosyaSec(TABLO, true, d => urunAl(a, d)); },
  "surum-bak": async () => { SR = await api("surumbak", {}); surumGoster(); if (SR.yeni) return ISLER.guncelle(); bildir(`En yeni sürümü kullanıyorsunuz: ${SR.surum}`); },
  "guncelle": () => { if (kirli) throw Error("Önce açık üründeki değişiklikleri kaydedin.");
    const y = SR.yeni, ilk = SR.acilis;
    pencere("Güncelleme var", `<p>Sürüm <b>${kac(y.surum)}</b> çıktı. Kullandığınız sürüm ${kac(SR.surum)}.</p>${y.yenilikler.length ? `<ul>${y.yenilikler.map(m => `<li>${kac(m)}</li>`).join("")}</ul>` : ""}<p>Kayıtlarınız silinmez, önce yedekleri alınır. Program kısa süre kapanıp bu pencerede yeniden açılır.</p>`, "İndir ve kur",
      async () => { await api("guncelle", {}); setTimeout(() => guncellemeIzle(ilk)); }); },
  "depo-ekle": () => depoPenceresi(),
  "bitenler": () => { bitenler = !bitenler; ciz(); },
  "depo-baslat": async () => { const ad = ay.ad; await api("depoayar", { baslangic: ay.ay }); await yenile(); bildir(`Düşüm ${ad} ayından başlıyor.`); },
  "depo-duzenle": e => depoPenceresi(DP.satirlar.find(x => x.id === Number(e.dataset.id))),
  "depo-sil": e => { const x = DP.satirlar.find(x => x.id === Number(e.dataset.id)); $("#pencere").close();
    pencere("Silinsin mi?", `<p><b>${kac(x.ad)}</b>, ${sayiYaz(x.miktar) || 0} ${kac(x.birim)}, giriş ve çıkışlarıyla birlikte bütün ayların depo listesinden silinecek. Pusulalar değişmez. Silmeden önce yedek alınır.</p>`, "Sil", async () => { await api("sil", { tur: "depo", id: x.id }); await yenile(); bildir("Silindi."); }, true); },
  "depo-hareket": e => { const x = DP.satirlar.find(x => x.id === Number(e.dataset.id));
    pencere("Depoya ekle ya da çıkar", `<p><b>${kac(x.ad)}</b>, kalan ${sayiYaz(x.kalan) || 0} ${kac(x.birim)}</p><div class="alanlar"><label class="alan">İşlem<select name="yon"><option value="1">Depoya ekle</option><option value="-1">Depodan çıkar</option></select></label>${alan("miktar", "Miktar", "", 'inputmode="decimal" required')}${alan("tarih", "Tarih", hareketGunu(), 'type="date" required')}</div>${alan("aciklama", "Açıklama (isteğe bağlı)", "", 'maxlength="200"')}
      ${x.hareketler.length ? `<div class="secim"><table><thead><tr><th>Tarih</th><th class="r">Miktar</th><th>Açıklama</th><th></th></tr></thead><tbody>${x.hareketler.map((h, i) => `<tr><td>${tarihYaz(h.tarih)}</td><td class="r">${h.miktar > 0 ? "+" : ""}${sayiYaz(h.miktar)}</td><td>${kac(h.aciklama)}</td><td class="r"><button type="button" class="kucuk tehlike" data-is="hareket-sil" data-id="${x.id}" data-i="${i}">Geri al</button></td></tr>`).join("")}</tbody></table></div>` : ""}`, "Kaydet", async f => {
        const m = sayiOku(f.miktar), ayi = DP.ay; if (!m) throw Error("Miktar okunamadı.");
        await api("depohareket", { id: x.id, miktar: m * Number(f.yon), tarih: f.tarih, aciklama: f.aciklama }); await yenile(); bildir(f.tarih.slice(0, 7) > ayi ? `Kaydedildi, ${ayYaz(f.tarih.slice(0, 7))} deposunda görünür.` : "Kaydedildi."); }); },
  "hareket-sil": async e => { await api("depohareket", { id: Number(e.dataset.id), sil: Number(e.dataset.i) }); $("#pencere").close(); await yenile(); bildir("Geri alındı."); },
  "depo-al": () => dosyaSec(TABLO, false, async ([d]) => {
    const x = await api("depobak", d), silinen = [x.eski ? `Şimdiki ${x.eski} satırın yerine geçer` : "", x.elle ? `elle eklenen ${x.elle} malzeme` : "", x.hareket ? `yazılmış ${x.hareket} giriş çıkış` : ""].filter(Boolean), liste = (x.tarih || new Date().toLocaleDateString("sv")).slice(0, 7), ilk = genel.donemler.find(d => d.ay <= liste)?.ay || liste; // pusulası olan son ay
    pencere("UYAP depo listesini al", `<p><b>${x.kalem} satır</b>, toplam <b>${tl(x.tutar)} TL</b>${x.tarih ? `, liste tarihi ${tarihYaz(x.tarih)}` : ""}.</p><label class="alan">Düşümün başlayacağı ay<input name="ay" type="month" required value="${ilk}"></label><p class="soluk">Bu ay ve sonrasındaki pusulalarda kullanılanlar listeden düşülür. Bu ayın kullanımı UYAP'ta zaten düşüldüyse bir sonraki ayı seçin.</p>${silinen.length ? `<p class="uyari">${silinen[0]}${silinen.length > 1 ? `; ${silinen.slice(1).join(" ve ")} de silinir` : ""}. Önce yedek alınır.</p>` : ""}`, "Al", async f => { await api("depoal?baslangic=" + f.ay, d); await yenile(); bildir("Depo listesi alındı."); }); }),
  "tumu": () => { tumu = !tumu; ciz(); },
  "yeni-ay": yeniAy,
  "atolye-ekle": () => atolyePenceresi(),
  "atolye-duzenle": e => atolyePenceresi(ay.atolyeler.find(a => a.id === Number(e.dataset.id))),
  "atolye-sil": e => { const a = ay.atolyeler.find(x => x.id === Number(e.dataset.id)); silPenceresi("atolye", a.id, a.ad, `${ay.ad} ayından ${a.pusulalar.length} pusulasıyla birlikte silinecek.`, "#/"); },
  "pusula-sil": e => silPenceresi("pusula", Number(e.dataset.id), taslak.urun, `${ay.ad} ayından silinecek.`, "#/a/" + pusulaBul(taslak.id)[0].id),
  "ay-sil": () => { const { id, ad } = ay;
    pencere("Emin misiniz?", `<p><b>${ad}</b> ayı silinecek: ${ay.atolyeler.length} atölye ve ${H.topla(ay.atolyeler, a => a.pusulalar.length)} ürün, bütün maliyet ve satış kayıtlarıyla birlikte. Öbür aylar etkilenmez.</p><p class="soluk">Silmeden önce yedek alınır.</p>`, `${ad} ayını sil`, async () => {
      await api("sil", { tur: "donem", id }); kirli = false; taslak = null; ay = null; history.replaceState(null, "", "#/"); onceki = "#/"; await yenile(); bildir(`${ad} silindi.`); }, true); },
  "atolye-al": e => { const id = Number(e.dataset.id); dosyaSec(TABLO, false, async ([d]) => {
    const x = await api("atolyebak?id=" + id, d), l = (ad, u) => u.length ? `<p><b>${ad}:</b> ${u.map(kac).join(", ")}</p>` : "";
    pencere("Excel'den al", `<p><b>${kac(x.ad)}</b>, ${x.ay}: dosyada ${x.urun} ürün var.</p>${l("Yeni eklenecek", x.eklenecek)}${l("Dosyada olmadığı için silinecek", x.silinecek)}
      <p class="uyari">Bu atölyenin ${x.ay} kayıtları dosyadakilerle değişir. Öbür atölyelere dokunulmaz. Önce yedek alınır.</p>`, "Al", async () => { await api("atolyeal?id=" + id, d); await yenile(); bildir("Atölye Excel'den alındı."); }); }); },
  "pusula-ekle": e => { const a = ay.atolyeler.find(x => x.id === Number(e.dataset.id)), ornek = a.pusulalar[0];
    pencere(a.tur === "mal" ? "Yeni ürün" : "Yeni pusula", `${alan("urun", "Ad", "", "required")}<div class="alanlar">${alan("birim", "Birim", "Adet")}${alan("kdv", "Satış KDV oranı (%)", ornek?.kdv ?? 20, 'type="number" min="0" max="100" step="any"')}</div>`, "Ekle", async f => {
      const r = await api("pusula", { atolye_id: a.id, urun: f.urun, birim: f.birim, kdv: Number(f.kdv), no: Math.max(0, ...a.pusulalar.map(p => p.no)) + 1, kodlar: ornek?.kodlar || {}, kalemler: [], giderler: {}, satislar: a.tur === "mal" ? [{ ad: f.urun, adet: 0, fiyat: 0 }] : [] });
      await yukle(); location.hash = "#/p/" + r.id;
    }); },
  "urun-ekle": e => { const a = ay.atolyeler.find(x => x.id === Number(e.dataset.id)), p = a.pusulalar[0];
    pencere("Yeni ürün", `${alan("ad", "Ad", "", "required")}<div class="alanlar">${alan("adet", "Adet", "", 'inputmode="decimal"')}${alan("fiyat", `Satış fiyatı (KDV ${a.fiyatKdvli ? "dahil" : "hariç"})`, "", 'inputmode="decimal"')}</div>`, "Ekle", async f => {
      const adet = sayiOku(f.adet), fiyat = sayiOku(f.fiyat);
      if (Number.isNaN(adet + fiyat)) throw Error("Adet ya da fiyat okunamadı.");
      await api("pusula", { ...p, satislar: [...p.satislar, { ad: f.ad.trim(), adet, fiyat }] });
      if (!adet) tumu = true; // adedi yazılmamış ürün gizli kalmasın
      await yenile(); bildir("Ürün eklendi."); }); },
  "kaydet": async () => {
    const h = document.querySelector("main .hatali");
    if (h) { h.focus(); throw Error("Kırmızı kutudaki sayı okunamadı."); }
    if (pusulaBul(taslak.id)[0].tur === "mal") taslak.satislar[0].ad = taslak.urun;
    await api("pusula", taslak); kirli = false; taslak = null; await yenile(); bildir("Kaydedildi.");
  },
  "kalem-ekle": () => { taslak.kalemler.push({ ad: "", miktar: 0, birim: "", fiyat: 0 }); kirlet(); ciz(); $(`[data-m="kalemler.${taslak.kalemler.length - 1}.ad"]`).focus(); },
  "satis-ekle": () => { taslak.satislar.push({ ad: "", adet: 0, fiyat: 0 }); kirlet(); ciz(); $(`[data-m="satislar.${taslak.satislar.length - 1}.ad"]`).focus(); },
  "recete-ekle": () => { taslak.recete.push({ ad: "", birim: "KG", basi: 0, paket: 1000 }); kirlet(); ciz(); $(`[data-m="recete.${taslak.recete.length - 1}.ad"]`).focus(); },
  "satir-sil": e => { taslak[e.dataset.l].splice(Number(e.dataset.i), 1); kirlet(); ciz(); },
  "amortisman": () => { const h = H.pusula(taslak, pusulaBul(taslak.id)[0]); taslak.giderler.amortisman = h.amortismanYeni; kirlet(); ciz(); },
  "hedef-kaydet": async () => { await dagitimYaz(); bildir("Toplamlar kaydedildi."); },
  "dagit": e => { const k = e.dataset.k, ad = H.GIDERLER.find(x => x[0] === k)[1], a = ay.atolyeler.find(x => x.id === Number($("#dagitim").dataset.id)), yon = $("#yon").value, x = sayiOku($(`[data-hedef=${k}]`).value);
    if (Number.isNaN(x)) throw Error(`${ad} için yazılan tutar okunamadı.`);
    if (!x) { // boş tutar: gider hiç girilmemiş gibi olur
      const temizle = () => dagitimYaz((a, _, yaz) => a.pusulalar.forEach(p => yaz(p, k, 0))).then(() => bildir(`${ad} temizlendi.`)), yazili = H.topla(a.pusulalar, p => p.giderler[k]);
      return yazili ? pencere("Gider silinsin mi?", `<p>${ad} için ürünlere yazılmış <b>${tl(yazili)} TL</b> silinecek, hiç girilmemiş gibi olacak.</p>`, "Sil", temizle, true) : temizle();
    }
    const isle = () => dagitimYaz((a, hedef, yaz) => {
      const l = H.atolye(a).satirlar.filter(({ h }) => !h.bos), pay = H.dagit(hedef[k], l.map(({ h }) => yon === "malzeme" ? h.malzeme : yon === "satis" ? h.kdvsiz : yon === "adet" ? h.miktar : 1));
      if (!pay.some(x => x > 0)) throw Error("Bu yönteme göre dağıtılacak ürün yok.");
      a.pusulalar.forEach(p => yaz(p, k, 0)); l.forEach(({ p }, i) => yaz(p, k, pay[i]));
    }).then(() => bildir(`${ad} dağıtıldı.`));
    if (!a.pusulalar.some(p => p.giderler[k])) return isle();
    pencere("Yeniden dağıtılsın mı?", `<p>${ad} ürünlere zaten yazılmış. Dağıtım, ürünlerdeki tutarların yerine geçer.</p>`, "Yeniden dağıt", isle); },
  "sifirla": e => { // ürünlere yazılanı siler, yazılmış toplam durur
    const k = e.dataset.k, ad = H.GIDERLER.find(x => x[0] === k)[1], a = ay.atolyeler.find(x => x.id === Number($("#dagitim").dataset.id)), l = a.pusulalar.filter(p => p.giderler[k]);
    pencere("Gider sıfırlansın mı?", `<p>${ad} için ${l.length} üründe yazılı toplam <b>${tl(H.topla(l, p => p.giderler[k]))} TL</b> sıfırlanacak. Dağıtılacak toplam yerinde kalır.</p>`, "Sıfırla", () => dagitimYaz((a, _, yaz) => a.pusulalar.forEach(p => yaz(p, k, 0))).then(() => bildir(`${ad} ürünlerde sıfırlandı.`)), true); },
  "yuvarla": async () => { let n = 0; await dagitimYaz((a, _, yaz) => H.atolye(a).satirlar.forEach(({ p, h }) => { if (h.maliyet > 0 && h.amortismanFarki > 0.004) { n++; yaz(p, "amortisman", h.amortismanYeni); } })); bildir(n ? `${n} ürünün farkı amortismana eklendi.` : "Bütün birim maliyetler zaten tam kuruş."); },
  "excel-sec": () => dosyaSec(TABLO, true, excelAl),
  "yedek-sec": () => dosyaSec(".db", false, ([d]) => pencere("Yedekten dönülsün mü?", `<p>Şu anki kayıtların yerine <b>${kac(d.name)}</b> gelir. Önce şimdiki kayıtlar da yedeklenir.</p>`, "Yedekten dön", async () => { await api("yedektendon", d); ay = null; location.hash = "#/"; await yenile(); bildir("Yedek yüklendi."); })),
};
const TABLO = ".xlsx,.xlsm,.xls,.ods,.ots,.fods";
function dosyaSec(uzanti, coklu, isle) {
  const g = document.createElement("input"); // sayfadan bağımsız: sayfa yeniden çizilse de seçim kaybolmaz
  g.type = "file"; g.accept = uzanti; g.multiple = coklu; g.onchange = async () => {
    if (!g.files.length) return;
    try { await isle([...g.files]); }
    catch (x) { uyar("Dosya alınamadı", `<p><b>${[...g.files].map(d => kac(d.name)).join(", ")}</b></p><p class="uyari">${kac(x.message)}</p><p class="soluk">Hiçbir kayıt değişmedi. Sürüm ${genel.surum}</p>`); }
  };
  g.click();
}
// ---------- güncelleme ----------
let SR = null;
const surumGoster = () => { const d = $("#guncelle"); d.hidden = !SR?.yeni; d.title = SR?.yeni ? `Yeni sürüm var: ${SR.yeni.surum}` : ""; };
let soylenen = ""; // yeni sürüm her açılışta bir kez kendiliğinden söylenir; açık pencerenin ya da kaydedilmemiş işin üstüne çıkmaz
async function surumBak() {
  try { SR = await api("surum"); surumGoster(); } catch { return; }
  if (SR.yeni && !SR.asama && soylenen !== SR.yeni.surum && !kirli && !$("#pencere").open) { soylenen = SR.yeni.surum; ISLER.guncelle(); }
}
async function guncellemeIzle(ilk) {
  const p = $("#pencere"); p.className = "";
  p.innerHTML = `<h2>Güncelleniyor</h2><p role="status" style="margin:10px 0"></p><progress max="100"></progress>`;
  p.oncancel = e => e.preventDefault(); p.showModal();
  const yaz = m => { const s = p.querySelector("p"); if (s.textContent !== m) s.textContent = m; }, cubuk = p.querySelector("progress");
  for (let i = 0; ; i++) {
    let v = null;
    try { v = await api("surum"); } catch {}
    if (v && v.acilis !== ilk) return location.reload();
    if (v?.hata && !v.asama) { p.close(); return uyar("Güncellenemedi", `<p class="uyari">${kac(v.hata)}</p>`); }
    if (v?.asama === "iniyor") { yaz("Yeni sürüm indiriliyor…"); cubuk.value = v.yuzde; }
    else { yaz(i > 180 ? "Beklenenden uzun sürdü. Bu pencereyi kapatıp programı yeniden açın." : "Kuruluyor. Pencereyi kapatmayın, program birazdan kendiliğinden açılır."); cubuk.removeAttribute("value"); }
    await new Promise(r => setTimeout(r, 500));
  }
}
// UYAP'tan inen ürün dosyaları: her dosya bir ürün. Yazmadan önce hangi ürüne gideceği gösterilir ve değiştirilebilir.
async function urunAl(a, dosyalar) {
  const liste = [];
  for (const d of dosyalar) { try { liste.push({ d, u: await api(`urunbak?id=${a.id}&ad=${encodeURIComponent(d.name)}`, d) }); } catch (x) { liste.push({ d, hata: x.message }); } }
  const iyi = liste.filter(x => x.u), kotu = liste.filter(x => x.hata);
  if (!iyi.length) throw Error(kotu.map(x => `${x.d.name}: ${x.hata}`).join(" "));
  const bilgi = u => [`${sayiYaz(u.miktar)} ${kac(u.birim)}, satış ${tl(u.fiyat)} TL, ${u.kalemler.length} malzeme: ${tl(u.malzeme)} TL`, `Sipariş ${kac(u.siparis)}${u.tarih ? ", dosya tarihi " + tarihYaz(u.tarih) : ""}`].join("<br>");
  const uyarilar = u => [u.yazilan ? `Dosyanın açıklamasında ${sayiYaz(u.yazilan)}, tablosunda ${sayiYaz(u.miktar)} yazıyor; tablodaki alınır.` : "", u.gider ? `Dosyadaki ${tl(u.gider)} TL ücret ve diğer gider alınmaz; atölye sayfasından dağıtın.` : ""].filter(Boolean).map(m => `<small class="eks">${m}</small>`).join("");
  pencere("Excel'den ürün ekle", `<p><b>${kac(kisaAd(a.ad))}</b>, <b>${ay.ad}</b> ayına yazılacak.</p>
    ${kotu.length ? `<p class="uyari">Alınamayan: ${kotu.map(x => `${kac(x.d.name)}: ${kac(x.hata)}`).join("<br>")}</p>` : ""}
    <div class="secim"><table><thead><tr><th>Dosya</th><th style="width:46%">Yazılacağı ürün</th></tr></thead><tbody>${iyi.map(({ d, u }, i) => `<tr><td><b>${kac(d.name)}</b><small>${bilgi(u)}</small>${uyarilar(u)}</td><td><select name="id${i}" aria-label="${kac(d.name)} için ürün"><option value="">+ Yeni ürün</option>${a.pusulalar.map(p => `<option value="${p.id}"${p.id === u.id ? " selected" : ""}>${kac(p.urun)}</option>`).join("")}</select><input name="ad${i}" value="${kac(u.urun)}" aria-label="Yeni ürünün adı"><small data-not></small></td></tr>`).join("")}</tbody></table></div>
    <label class="alan" id="yeni-kdv" style="max-width:220px">Yeni ürünlerin KDV oranı (%)<input name="kdv" type="number" min="0" max="100" step="any" value="${a.pusulalar[0]?.kdv ?? 1}"></label>
    <p class="soluk">Seçilen ürünün malzemesi, miktarı ve satış fiyatı dosyadakiyle değişir; ücret, SGK ve öbür giderleri kalır. Önce yedek alınır.</p>`, iyi.length > 1 ? `${iyi.length} ürünü al` : "Al", async f => {
      await api("urunal", { atolye_id: a.id, kdv: Number(f.kdv), urunler: iyi.map(({ u }, i) => ({ id: Number(f["id" + i]) || null, urun: f["ad" + i], siparis: u.siparis, birim: u.birim, miktar: u.miktar, fiyat: u.fiyat, kalemler: u.kalemler })) });
      await yenile(); bildir(iyi.length > 1 ? `${iyi.length} ürün alındı.` : "Ürün alındı."); });
  const p = $("#pencere"); p.className = "genis";
  const goster = () => { let yeni = 0; iyi.forEach(({ u }, i) => { const s = p.querySelector(`[name=id${i}]`), ad = p.querySelector(`[name=ad${i}]`), k = Number(s.value); ad.hidden = !!k; if (!k) yeni++;
    s.closest("td").querySelector("[data-not]").textContent = !k ? "Yeni ürün olarak eklenecek" : u.dolu.includes(k) ? "Dolu: malzemesi ve satışı yenilenecek" : "Boş ürün doldurulacak"; }); $("#yeni-kdv").hidden = !yeni; };
  p.querySelectorAll(".secim select").forEach(s => s.onchange = goster); goster();
}
async function excelAl(dosyalar) {
  const liste = [];
  for (const d of dosyalar) { try { liste.push({ d, a: await api("excelbak", d) }); } catch (e) { liste.push({ d, hata: e.message }); } }
  const iyi = liste.filter(x => x.a);
  if (!iyi.length) throw Error(liste.map(x => `${x.d.name}: ${x.hata}`).join(" "));
  const ustune = iyi.some(x => x.a.some(y => y.var));
  pencere("Excel'den al", `<ul>${liste.map(x => x.hata ? `<li class="eks">${kac(x.d.name)}: ${kac(x.hata)}</li>` : x.a.map(y => `<li>${kac(y.ad)}, ${kac(y.ay)}: ${y.urun} pusula${y.var ? ' <span class="etiket">yerine geçecek</span>' : ""}</li>`).join("")).join("")}</ul>${ustune ? '<p class="uyari">İşaretli atölyelerin o aydaki kayıtları silinir, dosyadaki bilgiler yazılır. Önce yedek alınır.</p>' : ""}`, "Al", async () => {
    let son; for (const x of iyi) son = await api("excelal", x.d);
    location.hash = "#/"; await yenile(son.donem); bildir("Excel kayıtları alındı.");
  });
}

document.addEventListener("click", dene(async e => { const d = e.target.closest("[data-is]"); if (d) await ISLER[d.dataset.is](d); }));
document.addEventListener("change", dene(async e => {
  const { sec, imza, kisi, a: ozellik } = e.target.dataset;
  if (e.target.id === "hepsini-sec") { document.querySelectorAll("[data-sec]").forEach(k => { k.checked = e.target.checked; secili[k.checked ? "add" : "delete"](Number(k.dataset.sec)); }); return secimGoster(); }
  if (sec) { secili[e.target.checked ? "add" : "delete"](Number(sec)); return secimGoster(); }
  if (imza) {
    const gorev = genel.personel.find(k => k.ad === e.target.value)?.gorev; // listede vekil yazan seçilince unvan da değişir
    const { pusulalar, ...a } = ay.atolyeler.find(x => x.id === Number(e.target.closest("[data-atolye]").dataset.atolye));
    try { await (imza === "sef" ? api("atolye", { ...a, sef: e.target.value }) : api("ayar", { [imza]: e.target.value, ...(imza === "mudur" && UNVANLAR.includes(gorev) ? { mudurUnvan: gorev } : {}) })); } finally { await yenile(); }
    return bildir("İmza değişti.");
  }
  if (/^kalemler\.\d+\.ad$/.test(e.target.dataset.m)) { // depodaki malzeme seçilince boş duran birim ve fiyat dolar
    const k = taslak.kalemler[e.target.dataset.m.split(".")[1]], d = genel.depo.find(x => x.ad === e.target.value);
    if (d && !k.fiyat && !k.birim) { k.birim = KISA[d.birim] || d.birim; k.fiyat = d.fiyat; for (const x of ["birim", "fiyat"]) { const g = $(`[data-m="${e.target.dataset.m.replace("ad", x)}"], [data-s="${e.target.dataset.m.replace("ad", x)}"]`); g.value = x === "fiyat" ? paraYaz(k.fiyat) : k.birim; } sonucCiz(); }
  }
  if (e.target.dataset.takip) return takipDegis(e);
  if (e.target.dataset.verilen != null) { const x = sayiOku(e.target.value); if (Number.isNaN(x)) throw Error("Okunamayan tutar kaydedilmedi."); await verilenYaz({ [e.target.dataset.verilen]: H.kurus(x) }); return bildir("Kaydedildi."); }
  if (e.target.id === "depo-bas") { try { await api("depoayar", { baslangic: e.target.value }); } finally { await yenile(); } return bildir("Düşüm başlangıcı değişti."); }
  if (e.target.dataset.dokum) { { const k = e.target.dataset.dokum; DS[k] = e.target.value; if (DS.ilk > DS.son) DS[k === "ilk" ? "son" : "ilk"] = DS[k]; } DK = null; return ciz(); }
  if (kisi) {
    const liste = genel.personel.map((k, i) => i === Number(kisi) ? { ...k, [ozellik]: e.target.value } : k);
    try { await personelYaz(liste); } catch (x) { e.target.value = genel.personel[kisi][ozellik]; throw x; }
    bildir("Kaydedildi.");
  }
}));
document.addEventListener("input", e => {
  const { s, m } = e.target.dataset;
  if (e.target.id === "gm-ara") { GS.q = e.target.value; return gmTazele(); }
  if (e.target.dataset.tablo) { const q = e.target.value.toLocaleLowerCase("tr"); document.querySelectorAll(`#${e.target.dataset.tablo} tbody tr`).forEach(r => r.hidden = !r.textContent.toLocaleLowerCase("tr").includes(q)); }
  if (e.target.dataset.hedef || e.target.dataset.verilen) e.target.classList.toggle("hatali", Number.isNaN(sayiOku(e.target.value)));
  if (!taslak || !s && !m) return;
  if (s) { const x = sayiOku(e.target.value); e.target.classList.toggle("hatali", Number.isNaN(x)); if (Number.isNaN(x)) return kirlet(); koy(s, x); } else koy(m, e.target.value);
  kirlet(); sonucCiz();
});
document.addEventListener("submit", dene(async e => { if (e.target.id !== "personel-form") return; e.preventDefault(); await personelYaz([...genel.personel, Object.fromEntries(new FormData(e.target))]); ciz(); $("#personel-form [name=ad]").focus(); bildir("Eklendi."); }));
document.addEventListener("submit", dene(async e => { if (e.target.id !== "ayar-form") return; e.preventDefault(); const f = Object.fromEntries(new FormData(e.target)); await api("donemtarih", { id: ay.id, tarih: f.tarih }); await api("ayar", f); await yenile(); bildir("Kaydedildi."); }));
$("#donem").onchange = dene(async e => {
  if (e.target.value === "yeni") { e.target.value = ay?.id ?? ""; return yeniAy(); }
  const id = Number(e.target.value), ad = /^#\/(a|p|c|ca|cs)\//.test(location.hash) && ay.atolyeler.find(a => location.hash === "#/a/" + a.id)?.ad;
  if (kirli && !confirm("Kaydedilmemiş değişiklikler silinsin mi?")) return e.target.value = ay.id;
  kirli = false; taslak = null; await yukle(id);
  const a = ad && ay.atolyeler.find(x => x.ad === ad); // aynı atölyenin öbür ayına geçer
  if (location.hash.length > 2 && !/malzeme|ayar|notlar|personel|depo|dokum|amortisman|gonderim/.test(location.hash)) history.replaceState(null, "", a ? "#/a/" + a.id : "#/");
  ciz();
});
let onceki = location.hash;
addEventListener("hashchange", () => {
  if (kirli && taslak && location.hash !== "#/p/" + taslak.id) {
    if (!confirm("Kaydedilmemiş değişiklikler silinsin mi?")) return history.replaceState(null, "", onceki);
    kirli = false; taslak = null;
  }
  onceki = location.hash; ciz();
});
addEventListener("beforeunload", e => { if (kirli) e.preventDefault(); });
$("#tema").onclick = () => { const acik = document.documentElement.dataset.tema !== "acik"; if (acik) document.documentElement.dataset.tema = "acik"; else delete document.documentElement.dataset.tema; localStorage.gorunum = acik ? "acik" : "koyu"; $("#tema").textContent = acik ? "Koyu görünüm" : "Açık görünüm"; };
const ses = () => fetch("/api/ses", { method: "POST" }).catch(() => {});
ses(); setInterval(ses, 30000);
addEventListener("pageshow", ses);
addEventListener("pagehide", () => navigator.sendBeacon("/api/kapandi"));
dene(yenile)();
surumBak(); setTimeout(surumBak, 4000); setTimeout(surumBak, 12000); setInterval(surumBak, 600000);

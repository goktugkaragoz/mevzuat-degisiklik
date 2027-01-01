// Mevzuat değişiklik paneli. Verisi panel/veri/*.js dosyalarından gelir (kod/panel_veri.py yazar)
{
  const {islemler: ISLEM, aylar: OZET, mevzuatlar: MEV} = window.OZET;
  const DIZIN = window.DIZIN;  // [ay, aydaki sıra, belge, mevzuat, yer, işlem, notlu]
  const AYLAR = Object.keys(OZET);
  const AD = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
    "Ekim", "Kasım", "Aralık"];
  const TURLER = ["Kanun", "Cumhurbaşkanlığı Kararnamesi", "Kanun Hükmünde Kararname", "Yönetmelik",
    "Tebliğ", "Karar", "Diğer"];
  const NOTLAR = {
    "yeni metin ekte": "Yeni metin ekte ya da resimde",
    "sonraki numaralar kaydı": "Sonraki numaralar kaydı",
    "yeni metin ayrılamadı": "Yeni metin ayrılamadı, elle bakılmalı",
    "yeni metin bulunamadı": "Yeni metin bulunamadı, elle bakılmalı",
    "yer bulunamadı": "Yeri bulunamadı, elle bakılmalı",
    "mevzuat bulunamadı": "Mevzuatı bulunamadı, elle bakılmalı",
    "düzeltme ilanı": "Düzeltme ilanı"};
  const icerik = document.getElementById("icerik"), soru = document.getElementById("soru");
  const oneri = document.getElementById("oneri");

  // ---- Küçük yardımcılar ----
  const k = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`);
  const say = n => n.toLocaleString("tr-TR");
  const topla = d => d.reduce((a, b) => a + b, 0);
  const ayAdi = a => `${AD[a.slice(5) - 1]} ${a.slice(0, 4)}`;
  const gunAdi = g => new Date(g.slice(0, 4), g.slice(4, 6) - 1, g.slice(6, 8))
    .toLocaleDateString("tr-TR", {day: "numeric", month: "long", year: "numeric", weekday: "long"});
  const turAdi = t => t.toLocaleLowerCase("tr").replace(/^./, c => c.toLocaleUpperCase("tr"));
  const mukerrer = g => g.length > 8 ? ` · ${g.slice(9) === "1" ? "" : g.slice(9) + ". "}mükerrer` : "";
  // Büyük-küçük harf, şapka ve Türkçe harf ayrımı aramayı bozmasın
  const duz = s => s.replace(/İ/g, "i").replace(/I/g, "ı").toLowerCase()
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ı/g, "i");
  const gazete = d => `https://www.resmigazete.gov.tr/eskiler/${d.slice(0, 4)}/${d.slice(4, 6)}/${d}`;
  const mevAd = m => m < 0 ? "Mevzuatı bulunamadı" : MEV[m][5] ? `${MEV[m][5]} sayılı ${MEV[m][0]}` : MEV[m][0];
  const kayitli = new Map();
  const ayYukle = a => {  // ayın dosyası gerektiğinde bir kez açılır
    if (!kayitli.has(a)) kayitli.set(a, new Promise((tamam, hata) => {
      const s = document.createElement("script");
      s.src = `veri/${a}.js`;
      s.onload = () => tamam(window.AYLAR[a]);
      s.onerror = () => { kayitli.delete(a); hata(new Error(`${ayAdi(a)} verisi açılamadı`)); };
      document.head.append(s);
    }));
    return kayitli.get(a);
  };

  // "m.74 f.1 c.3" -> "74. madde, 1. fıkra, 3. cümle"
  const BIRIM = {m: ["madde", "maddeler"], f: ["fıkra", "fıkralar"], b: ["bendi", "bentleri"],
    ab: ["alt bent", "alt bentler"], p: ["paragraf", "paragraflar"], c: ["cümle", "cümleler"]};
  const yerOku = y => !y ? "" : y.split("; ").map(g => g.trim().split(/\s+(?=(?:m|f|b|ab|p|c)\.)/).map(t => {
    // "ekinde", "Ek-1’inde", "“Liste” nde": hâl ekleri atılır
    if (!/^(m|f|b|ab|p|c)\./.test(t)) return t.replace(/^(ekli|eki) (?=ek-|“)/i, "").replace(/^ekinde(?=$| )/i, "eki")
      .replace(/^(ek[-–]\S+?)[’'][a-zçğıöşü]+$/i, "$1").replace(/” ?n?d[ae](?= |$)/, "”");
    if (/ tablo$/.test(t)) return `${yerOku(t.replace(/ tablo$/, ""))}, tablo`;
    const q = /^(m|f|b|ab|p|c)\.([\s\S]+)$/.exec(t);
    const d = q[2].split(","), ad = BIRIM[q[1]][d.length > 1 ? 1 : 0];
    if (d.length > 6) return `${d[0]}–${d.at(-1)}. ${ad} (${d.length})`;
    return (q[1] === "b" ? d.map(x => `(${x})`) : d.map(x => /\d$/.test(x) ? x + "." : x)).join(", ") + " " + ad;
  }).join(", ").replace(/^[a-zçğıöşü]/, h => h.toLocaleUpperCase("tr"))).join("; ").replace(/, [A-ZÇĞİÖŞÜ](?=\S* ?\d*\. (madde|fıkra|cümle))/g, h => h.toLocaleLowerCase("tr"));
  const maddeleri = y => [...y.matchAll(/(?:^|[\s;])m\.(\S+(?: \d+(?:\/\S+)?)?)/g)]
    .flatMap(e => e[1].split(",")).map(x => x.trim()).filter(Boolean);

  // İki metnin yalnız değişen kelimelerini boyar (en uzun ortak dizi)
  const kelimeFarki = (a, b) => {
    const x = a.split(/(\s+)/), y = b.split(/(\s+)/), n = x.length, m = y.length;
    if (n * m > 400000 || n < 6 || m < 6) return [`<del>${k(a)}</del>`, `<ins>${k(b)}</ins>`];
    const t = Array.from({length: n + 1}, () => new Uint16Array(m + 1));
    for (let i = n; i--;) for (let j = m; j--;) t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
    if (t[0][0] < 0.4 * Math.min(n, m)) return [k(a), k(b)];  // baştan yazılmış; boyamak bir şey anlatmaz
    let i = 0, j = 0, p = "", q = "";
    while (i < n || j < m) {
      if (i < n && j < m && x[i] === y[j]) { p += k(x[i++]); q += k(y[j++]); }
      else if (j >= m || (i < n && t[i + 1][j] >= t[i][j + 1])) p += `<del>${k(x[i++])}</del>`;
      else q += `<ins>${k(y[j++])}</ins>`;
    }
    const birlestir = s => s.replace(/<\/(del|ins)><\1>/g, "");
    return [birlestir(p), birlestir(q)];
  };

  const etiket = i => `<span class="et ${/ekleme/.test(ISLEM[i]) ? "e" : /kaldırma/.test(ISLEM[i]) ? "s" : ""}">${ISLEM[i]}</span>`;
  const uzun = (h, n) => n > 900 ? `<div class=kes>${h}</div><button class=ac type=button>Tamamını göster</button>` : h;
  const kutu = (tur, ad, html, n) => `<div class="kutu ${tur}"><small>${ad}</small><div class=metin>${uzun(`<div class=par>${html}</div>`, n)}</div></div>`;
  const paragraf = s => {  // "1 | 27.288" biçimindeki satırlar gerçek tabloya döner
    let tablo = [], son = "";
    const bitir = () => {
      const st = tablo.map(x => x.split("|").map(h => h.trim())).filter(h => h.some(Boolean)), en = Math.max(0, ...st.map(h => h.length));
      if (st.length) son += `<div class=tab><table>${st.map(h => `<tr>${h.map((x, i) => `<td${i === h.length - 1 && h.length < en ? ` colspan=${en - i}` : ""}>${k(x)}</td>`).join("")}</tr>`).join("")}</table></div>`;
      tablo = [];
    };
    for (const x of s.split("\n")) if (x.includes("|")) tablo.push(x); else { bitir(); son += k(x) + "\n"; }
    bitir();
    return son.trimEnd();
  };

  /** Tek değişikliğin kartı. r: aydaki kayıt, v: ayın verisi */
  const kart = (r, v, {mevzuat = true, belge = true, cumle = true} = {}) => {
    const [b, , , m, yer, i, eski, yeni, konum, birim, not, c] = r, d = v.belgeler[b], ad = ISLEM[i];
    const yeniYer = birim && /ekleme/.test(ad) && /^(m|f|b|ab|c|p)\./.test(birim) ? ` → ${yerOku(birim)} eklendi` : "";
    let ic = "";
    if (ad === "ibare ekleme") {
      const onde = konum === "önce";
      const ek = `<ins>${k(yeni)}</ins>`;
      ic = kutu("e", "Eklenen ibare (altı çizili)", !eski ? ek : onde ? `… ${ek} ${k(eski)} …` : `… ${k(eski)} ${ek} …`, 0);
    } else if (eski && yeni) {
      const [p, q] = kelimeFarki(eski, yeni);
      ic = `<div class=kars>${kutu("s", "Eski", p, eski.length)}${kutu("e", "Yeni", q, yeni.length)}</div>`;
    } else if (/kaldırma/.test(ad)) {
      ic = eski ? kutu("s", "Kaldırılan ibare", `<del>${k(eski)}</del>`, eski.length)
        : kutu("s", ad === "mevzuatı kaldırma" ? "Mevzuatın tamamı yürürlükten kaldırıldı" : "Bu hüküm yürürlükten kaldırıldı", "", 0);
    } else if (yeni) {
      ic = kutu("e", /ekleme/.test(ad) ? "Eklenen metin" : "Yeni metin", paragraf(yeni), yeni.length);
    }
    const notlar = not.split(";").map(x => x.trim()).filter(Boolean).map(x => `<span class="et n">${NOTLAR[x] || k(x)}</span>`).join("");
    const g = d[0].split("-")[0];
    return `<article class=kayit><header><h3>${k(yerOku(yer)) || ({"mevzuatı kaldırma": "Tamamı", "ad değiştirme": "Mevzuatın adı"}[ad] || "Yeri yazılmamış")}<span class=soluk>${k(yeniYer)}</span></h3>${etiket(i)}${notlar}</header>
      ${mevzuat ? `<p><a href="#/mevzuat/${m}">${k(mevAd(m))}</a></p>` : ""}${ic}
      ${cumle && v.cumleler[c] ? `<details class=cumle><summary>Gazete’deki cümle</summary><p class=metin>${k(v.cumleler[c])}</p></details>` : ""}
      ${belge ? `<div class=dip><a href="#/belge/${d[0]}">${k(gunAdi(g))}</a><a href="${gazete(d[0])}" target=_blank rel=noopener>Resmî Gazete’de aç</a></div>` : ""}</article>`;
  };

  // ---- Genel bakış ----
  const basamak = (() => {  // aylar beş eşit gruba ayrılır
    const d = AYLAR.map(a => OZET[a].kayit).sort((a, b) => a - b), s = [.2, .4, .6, .8].map(o => d[Math.floor(o * d.length)]);
    return n => 1 + s.filter(x => n >= x).length;
  })();
  const TOPLAM = DIZIN.length, YILLAR = [...new Set(AYLAR.map(a => a.slice(0, 4)))];
  const mevSay = new Map(), mevYil = new Map();
  for (const r of DIZIN) {
    mevSay.set(r[3], (mevSay.get(r[3]) || 0) + 1);
    if (!mevYil.has(r[3])) mevYil.set(r[3], new Array(YILLAR.length).fill(0));
    mevYil.get(r[3])[YILLAR.indexOf(AYLAR[r[0]].slice(0, 4))]++;
  }
  const SIRALI = [...mevSay.keys()].filter(m => m >= 0).sort((a, b) => mevSay.get(b) - mevSay.get(a));
  const yilCubugu = m => { const d = mevYil.get(m), u = Math.max(...d); return `<span class=yillar title="${YILLAR.map((y, i) => `${y}: ${d[i]}`).join(", ")}">${d.map(n => `<i style="height:${100 * n / u}%"></i>`).join("")}</span>`; };
  const mevSatir = (m, _, __, n = mevSay.get(m), ek = "") => `<li><a href="#/mevzuat/${m}${ek}"><div><h3>${k(mevAd(m))}</h3><small>${MEV[m][1]}</small></div><span class=sagda>${yilCubugu(m)}<b>${say(n)}</b></span></a></li>`;
  const cubuklar = (satirlar, adres) => { const u = Math.max(...satirlar.map(s => s[1])); return `<ul class=cubuk>${satirlar.map(([ad, n]) => `<li><a href="${adres(ad)}"><span>${ad}</span><span class=yol><i style="width:${100 * n / u}%"></i></span><span class=say>${say(n)}</span></a></li>`).join("")}</ul>`; };

  const genel = async () => {
    const belge = topla(AYLAR.map(a => OZET[a].degisen)), son = AYLAR.at(-1);
    const izgara = YILLAR.map(y => `<div class=yil><b>${y}</b>${AD.map((ad, i) => {
      const a = `${y}-${String(i + 1).padStart(2, "0")}`, o = OZET[a];
      return o ? `<a class="ayk k${basamak(o.kayit)}" href="#/ay/${a}" aria-label="${ayAdi(a)}: ${say(o.kayit)} değişiklik"><i>${ad.slice(0, 3)}</i><strong>${say(o.kayit)}</strong></a>`
        : `<span class="ayk yok"><i>${ad.slice(0, 3)}</i><i>yok</i></span>`;
    }).join("")}<span class=say>${say(topla(AYLAR.filter(a => a.startsWith(y)).map(a => OZET[a].kayit)))}</span></div>`).join("");
    const islem = ISLEM.map((ad, i) => [ad, topla(AYLAR.map(a => OZET[a].islem[i]))]).sort((a, b) => b[1] - a[1]);
    const tur = TURLER.map(t => [t, 0]), ts = Object.fromEntries(tur.map(t => [t[0], t]));
    mevSay.forEach((n, m) => { if (m >= 0) ts[MEV[m][1]][1] += n; });
    icerik.innerHTML = `<h1>${AYLAR.length} ayda ${say(TOPLAM)} mevzuat değişikliği</h1>
      <p class=alt>${ayAdi(AYLAR[0])} – ${ayAdi(son)} arasındaki Resmî Gazetelerde ${say(belge)} belge, ${say(MEV.length)} ayrı mevzuatı değiştirmiş. Ayrıntısı için bir aya tıkla.</p>
      <div class=izgara>${izgara}</div>
      <div class=olcek>Az ${[1, 2, 3, 4, 5].map(i => `<span class=k${i}></span>`).join("")} Çok değişiklik olan ay</div>
      <div class=iki><section><h2>En çok değişen mevzuat</h2><ul class=liste>${SIRALI.slice(0, 8).map(mevSatir).join("")}</ul><p class=kucuk style="margin-top:12px">Küçük çubuklar ${YILLAR[0]}–${YILLAR.at(-1)} yıllarını gösterir. <a href="#/mevzuatlar">Bütün mevzuatlar</a></p></section>
      <div><section style="margin-bottom:40px"><h2>Ne yapılmış</h2>${cubuklar(islem, ad => `#/ara?islem=${ISLEM.indexOf(ad)}`)}</section>
      <section><h2>Neyi değiştirmiş</h2>${cubuklar(tur.sort((a, b) => b[1] - a[1]), ad => `#/ara?tur=${encodeURIComponent(ad)}`)}</section></div></div>
      <section><h2>Son Gazeteler</h2><div id=songun></div></section>`;
    const v = await ayYukle(son), g = gunler(v).slice(-7).reverse(), yer = document.getElementById("songun");
    if (yer) yer.innerHTML = g.map(x => gunHtml(x, v)).join("");
  };

  // ---- Ay ve gün ----
  const gunler = v => {
    const g = new Map();
    v.belgeler.forEach((b, i) => { const x = b[0].split("-")[0]; if (!g.has(x)) g.set(x, {gun: x, belgeler: [], n: 0}); g.get(x).belgeler.push(i); });
    v.sayac ??= v.kayitlar.reduce((s, r) => { s[r[0]] = (s[r[0]] || 0) + 1; return s; }, {});
    g.forEach(x => { x.n = topla(x.belgeler.map(i => v.sayac[i] || 0)); });
    return [...g.values()].sort((a, b) => a.gun < b.gun ? -1 : 1);
  };
  const gunHtml = (x, v, acik) => {
    let tur = "";
    return `<details class=gun id="g${x.gun}" ${acik ? "open" : ""}><summary><div><h3>${gunAdi(x.gun)}</h3><small class=soluk>Sayı ${v.sayilar[x.gun] || "?"}${mukerrer(x.gun)} · ${x.belgeler.length} belge</small></div>
      ${x.n ? `<span class="et">${say(x.n)} değişiklik</span>` : `<small class=soluk>değişiklik yok</small>`}</summary>
      <ul class=belgeler>${x.belgeler.map(i => {
        const b = v.belgeler[i], n = v.sayac[i], bas = b[1] !== tur ? `<li class=tur>${k(turAdi(tur = b[1]))}</li>` : "";
        return `${bas}<li>${n ? `<a href="#/belge/${b[0]}">${k(b[2])}</a><span class="et">${say(n)}</span>` : `<a class=dis href="${gazete(b[0])}" target=_blank rel=noopener>${k(b[2])}</a>`}</li>`;
      }).join("")}</ul></details>`;
  };
  const ay = async a => {
    a = OZET[a] ? a : AYLAR.at(-1);
    const o = OZET[a], s = AYLAR.indexOf(a), v = await ayYukle(a), g = gunler(v), u = Math.max(...g.map(x => x.n), 1);
    const son = new Date(a.slice(0, 4), a.slice(5), 0).getDate();
    const cubuk = Array.from({length: son}, (_, i) => {
      const gun = a.replace("-", "") + String(i + 1).padStart(2, "0"), n = topla(g.filter(x => x.gun.startsWith(gun)).map(x => x.n));
      const var_ = g.some(x => x.gun === gun);
      return `<a ${var_ ? `href="#/ay/${a}" data-gun="g${gun}"` : ""} class="${n ? "" : "sifir"}" title="${i + 1} ${ayAdi(a)}: ${var_ ? n + " değişiklik" : "Gazete yok"}"><i style="height:${82 * n / u}%"></i><span>${i + 1}</span></a>`;
    }).join("");
    icerik.innerHTML = `<div class=bas><h1>${ayAdi(a)}</h1><div class=gec>
        <a class="dugme ince" ${s ? `href="#/ay/${AYLAR[s - 1]}"` : "aria-disabled=true"} style="display:grid;place-items:center;text-decoration:none">Önceki<span class=genis> ay</span></a>
        <select id=aysec aria-label="Ay seç" class="dugme ince">${AYLAR.map(x => `<option value="${x}" ${x === a ? "selected" : ""}>${ayAdi(x)}</option>`).join("")}</select>
        <a class="dugme ince" ${s < AYLAR.length - 1 ? `href="#/ay/${AYLAR[s + 1]}"` : "aria-disabled=true"} style="display:grid;place-items:center;text-decoration:none">Sonraki<span class=genis> ay</span></a></div></div>
      <p class=alt>${o.gazete} Gazete, ${say(o.belge)} belge. Bunların ${say(o.degisen)} tanesi mevzuat değiştirmiş, toplam ${say(o.kayit)} değişiklik var.</p>
      <div class=gunler>${cubuk}</div>${g.map(x => gunHtml(x, v)).join("")}`;
    document.getElementById("aysec").onchange = e => { location.hash = `#/ay/${e.target.value}`; };
  };

  // ---- Belge ----
  const belge = async d => {
    const a = `${d.slice(0, 4)}-${d.slice(4, 6)}`;
    if (!OZET[a]) return bulunamadi("Bu belgenin ayı panelde yok.");
    const v = await ayYukle(a), i = v.belgeler.findIndex(b => b[0] === d);
    if (i < 0) return bulunamadi("Bu belge panelde yok.");
    const b = v.belgeler[i], g = d.split("-")[0], r = v.kayitlar.filter(x => x[0] === i), mv = [...new Set(r.map(x => x[3]))], grup = new Map();
    r.forEach(x => { const y = `${x[1]}-${x[2]}`; if (!grup.has(y)) grup.set(y, []); grup.get(y).push(x); });
    const cok = new Set(r.map(x => x[1])).size > 1;
    icerik.innerHTML = `<p class=kucuk><a href="#/ay/${a}">${ayAdi(a)}</a></p><h1 style="font-size:clamp(24px,2.6vw,34px)">${k(b[2])}</h1>
      <p class=alt>${gunAdi(g)}, sayı ${v.sayilar[g] || "?"}${mukerrer(g)} · ${k(turAdi(b[1]))} · ${say(r.length)} değişiklik · <a href="${gazete(d)}" target=_blank rel=noopener>Resmî Gazete’de aç</a></p>
      ${mv.length === 1 ? `<p>Değişen mevzuat: <a href="#/mevzuat/${mv[0]}">${k(mevAd(mv[0]))}</a></p>` : ""}
      ${[...grup.values()].map(l => `<section style="margin:34px 0"><h2>${cok ? `${l[0][1]}. karar, ` : ""}${l[0][2] ? `Madde ${l[0][2]}` : "Giriş"}</h2>
        ${v.cumleler[l[0][11]] ? `<p class="metin soluk" style="max-width:85ch">${k(v.cumleler[l[0][11]])}</p>` : ""}${l.map(x => kart(x, v, {mevzuat: mv.length > 1, belge: false, cumle: false})).join("")}</section>`).join("") || "<p class=bos>Bu belgede mevzuat değişikliği bulunmadı.</p>"}`;
  };

  // ---- Mevzuat ----
  const mevzuat = async (m, s) => {
    m = +m;
    if (!MEV[m]) return bulunamadi("Bu mevzuat panelde yok.");
    const [ad, tur, tarih, sayi, muk] = MEV[m], hepsi = DIZIN.filter(r => r[3] === m), madde = s.get("madde");
    const sayac = new Map();
    hepsi.forEach(r => new Set(maddeleri(r[4])).forEach(x => sayac.set(x, (sayac.get(x) || 0) + 1)));
    const secilen = madde ? hepsi.filter(r => maddeleri(r[4]).includes(madde)) : hepsi;
    const cipler = [...sayac].sort((a, b) => b[1] - a[1]).slice(0, 24);
    if (madde && !cipler.some(c => c[0] === madde)) cipler.unshift([madde, sayac.get(madde) || 0]);
    icerik.innerHTML = `<h1 style="font-size:clamp(25px,2.8vw,36px)">${k(mevAd(m))}</h1>
      <p class=alt>${tur}${tarih ? ` · ${k(tarih)}${sayi ? ` / ${k(sayi)}${muk ? " mükerrer" : ""}` : ""}` : ""} · ${say(hepsi.length)} değişiklik, ${new Set(hepsi.map(r => r[0] + "-" + r[2])).size} ayrı belgede</p>
      ${cipler.length > 1 ? `<h3 style="margin-bottom:10px">En çok değişen maddeler</h3><div class=cips><button class=cip data-m="" aria-pressed="${!madde}">Hepsi</button>${cipler.map(([x, n]) => `<button class=cip data-m="${k(x)}" aria-pressed="${x === madde}">${k(/\d$/.test(x) ? "m. " + x : x)} <small>${n}</small></button>`).join("")}</div>` : ""}
      <p class="soluk kucuk">Yeniden eskiye. Bir madde baştan yazıldığında Gazete yalnız yeni metni basar; o kayıtlarda eski metin görünmez.</p>
      <div class=zaman id=zaman></div><div class=sayfa id=dahasi></div>`;
    icerik.querySelectorAll(".cip").forEach(c => { c.onclick = () => { history.replaceState(0, "", `#/mevzuat/${m}${c.dataset.m ? `?madde=${encodeURIComponent(c.dataset.m)}` : ""}`); mevzuat(m, new URLSearchParams(c.dataset.m ? {madde: c.dataset.m} : "")); }; });
    const grup = new Map();
    secilen.forEach(r => { const y = `${r[0]}|${r[2]}`; if (!grup.has(y)) grup.set(y, []); grup.get(y).push(r); });
    const liste = [...grup.values()].reverse(), zaman = document.getElementById("zaman"), dahasi = document.getElementById("dahasi");
    let i = 0;
    const devam = async () => {
      dahasi.innerHTML = "";
      let n = 0;
      while (i < liste.length && n < 25) {  // bir seferde en çok 25 kart kadar
        const l = liste[i++], v = await ayYukle(AYLAR[l[0][0]]), b = v.belgeler[l[0][2]], g = b[0].split("-")[0];
        if (!zaman.isConnected) return;
        const etk = [...new Set(l.flatMap(r => maddeleri(r[4])))], az = l.slice(0, 12);
        n += az.length;
        zaman.insertAdjacentHTML("beforeend", `<section><h2>${gunAdi(g)}</h2><p class=etk>Değiştiren: <a href="#/belge/${b[0]}">${k(b[2])}</a> (sayı ${v.sayilar[g] || "?"})${etk.length ? `<br>Etkilenen maddeler: ${k(etk.slice(0, 30).join(", "))}${etk.length > 30 ? " …" : ""}` : ""}</p>
          ${az.map(r => kart(v.kayitlar[r[1]], v, {mevzuat: false, belge: false})).join("")}${l.length > 12 ? `<p><a href="#/belge/${b[0]}">Bu belgedeki ${l.length} değişikliğin tamamı</a></p>` : ""}</section>`);
      }
      if (i < liste.length) { dahasi.innerHTML = `<button class="dugme ince">Daha eskiler (${liste.length - i} belge)</button>`; dahasi.firstChild.onclick = devam; }
    };
    if (!secilen.length) zaman.outerHTML = "<p class=bos>Bu madde için kayıt yok.</p>"; else await devam();
  };

  const mevzuatlar = s => {
    const tur = s.get("tur") || "", q = s.get("q") || "", p = +(s.get("s") || 0), par = duz(q).split(/[^a-z0-9/]+/).filter(Boolean);
    const l = SIRALI.filter(m => (!tur || MEV[m][1] === tur) && uyar(m, par));
    const git = d => { const y = new URLSearchParams(Object.entries({tur, q, s: 0, ...d}).filter(e => e[1])); location.hash = `#/mevzuatlar${y.size ? "?" + y : ""}`; };
    icerik.innerHTML = `<h1>Mevzuatlar</h1><p class=alt>En az bir kez değişmiş ${say(MEV.length)} mevzuat, en çok değişenden başlayarak.</p>
      <div class=suz><input id=mq type=search aria-label="Mevzuat adı" placeholder="Adında geçen kelime" value="${k(q)}" class="dugme ince" style="flex:1 1 220px;max-width:380px;cursor:text;font-weight:400">
      <select id=mt aria-label="Mevzuat türü"><option value="">Bütün türler</option>${TURLER.map(t => `<option ${t === tur ? "selected" : ""}>${t}</option>`).join("")}</select><span class=soluk>${say(l.length)} mevzuat</span></div>
      <ul class=liste>${l.slice(p * 40, p * 40 + 40).map(mevSatir).join("")}</ul>${l.length ? "" : "<p class=bos>Bu adda bir mevzuat bulunamadı. Daha kısa bir kelimeyle dene.</p>"}
      ${l.length > 40 ? `<div class=sayfa><button class="dugme ince" id=onc ${p ? "" : "disabled"}>Önceki</button><span class=say>${p + 1} / ${Math.ceil(l.length / 40)}</span><button class="dugme ince" id=snr ${(p + 1) * 40 < l.length ? "" : "disabled"}>Sonraki</button></div>` : ""}`;
    document.getElementById("mt").onchange = e => git({tur: e.target.value});
    document.getElementById("mq").onchange = e => git({q: e.target.value});
    if (l.length > 40) { document.getElementById("onc").onclick = () => git({s: p - 1}); document.getElementById("snr").onclick = () => git({s: p + 1}); }
  };

  // ---- Arama ----
  const ARA = MEV.map(m => " " + duz(`${m[5]} ${m[0]} ${m[3]}`).replace(/[^a-z0-9/]+/g, " ") + " ");
  // Kelimeler sözcük başından eşleşir ("iş", "vergisi" içinde bulunmasın); sayılar bütünüyle
  /** "iş kanunu m.74" -> {kelimeler: ["is","kanunu"], madde: "74"} */
  const KISA = {kvkk: 6698, tck: 5237, cmk: 5271, hmk: 6100, ttk: 6102, tbk: 6098, tmk: 4721, vuk: 213,
    iik: 2004, iyuk: 2577, fsek: 5846, kdvk: 3065, gvk: 193, kvk: 5520, dmk: 657, kik: 4734, spkn: 6362,
    tkhk: 6502, ktk: 2918, avk: 1136, smk: 6769, sgk: "sosyal guvenlik kurumu", sut: "saglik uygulama tebligi"};
  const ayir = s => duz(s).split(/[^a-z0-9/]+/).filter(Boolean);
  const cozumle = q => {
    let madde = "";
    const kalan = q.replace(/(?:^|\s)(?:m\.?\s*|madde\s+)((?:(?:ek|geçici)\s+)?\d+(?:\/[\wçğıöşü]+)?)(?=\s|$)|(?:^|\s)((?:(?:ek|geçici)\s+)?\d+(?:\/[\wçğıöşü]+)?)\s*(?:\.|[iıuü]?nc[iıuü])\s*madde\S*/iu,
      (_, a, b) => { madde = a || b; return " "; });
    const kelimeler = ayir(kalan).filter((x, i, d) => !(x === "sayili" && /^\d+$/.test(d[i - 1])))
      .flatMap(x => KISA[x] ? String(KISA[x]).split(" ") : x);
    return {madde, kelimeler};
  };
  const uyar = (m, kel) => kel.every(x => ARA[m].includes(/^\d+$/.test(x) ? ` ${x} ` : ` ${x}`));
  const mevBul = kel => {  // adı aranan sözle başlayan en üstte, sonra çok değişen
    const soz = " " + kel.join(" "), puan = m => ARA[m].replace(/^ \d+(?= )/, "").startsWith(soz) ? 0 : ARA[m].includes(soz) ? 1 : 2;
    return SIRALI.filter(m => uyar(m, kel)).map(m => [puan(m), m]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
  };
  let aramaNo = 0;
  const ara = async s => {
    const no = ++aramaNo, q = s.get("q") || "", tur = s.get("tur") || "", islem = s.get("islem") ?? "", yil = s.get("yil") || "", notlu = s.get("notlu") === "1", metin = s.get("metin") === "1";
    const {madde, kelimeler} = cozumle(q), git = d => { const y = new URLSearchParams(Object.entries({q, tur, islem, yil, notlu: notlu ? "1" : "", metin: metin ? "1" : "", ...d}).filter(e => e[1] !== "")); location.hash = `#/ara?${y}`; };
    soru.value = q;
    const sozler = [...q.matchAll(/["“]([^"”]+)["”]/g)].map(x => ayir(x[1]).join(" ")).concat(ayir(q.replace(/["“][^"”]+["”]/g, " "))).filter(Boolean);
    const metinde = metin && sozler.length;
    const mev = kelimeler.length ? new Set(mevBul(kelimeler)) : null;
    const suz = r => (islem === "" || r[5] === +islem) && (!yil || AYLAR[r[0]].startsWith(yil)) && (!notlu || r[6]) && (!tur || (r[3] >= 0 && MEV[r[3]][1] === tur)) && (!madde || maddeleri(r[4]).some(x => duz(x) === duz(madde)));
    let l = metinde ? [] : DIZIN.filter(r => suz(r) && (!mev || mev.has(r[3]))).reverse();
    icerik.innerHTML = `<h1>${q ? `“${k(q)}” araması` : "Değişiklik ara"}</h1><div class=suz>
      <select id=fi aria-label="İşlem"><option value="">Bütün işlemler</option>${ISLEM.map((x, i) => `<option value=${i} ${islem === String(i) ? "selected" : ""}>${x}</option>`).join("")}</select>
      <select id=ft aria-label="Mevzuat türü"><option value="">Bütün mevzuat türleri</option>${TURLER.map(t => `<option ${t === tur ? "selected" : ""}>${t}</option>`).join("")}</select>
      <select id=fy aria-label="Yıl"><option value="">Bütün yıllar</option>${YILLAR.map(y => `<option ${y === yil ? "selected" : ""}>${y}</option>`).join("")}</select>
      <label class=on><input type=checkbox id=fn ${notlu ? "checked" : ""}>Yalnız notlular</label>
      <label class=on><input type=checkbox id=fm ${metin ? "checked" : ""}>Eski ve yeni metinlerin içinde ara</label></div>
      ${metin ? "<p class='soluk kucuk'>Yazdığın kelimelerin hepsi geçen metinler gelir. Sözü aynen aramak için tırnak içine al: “kira artışı”.</p>" : ""}<div id=eslesen></div><div class=ilerle id=ilerle hidden><i></i></div><div class=bas style="align-items:center;margin-bottom:14px"><p id=adet class=soluk style="margin:0" aria-live=polite></p><button class="dugme ince" id=csv hidden>Tabloyu indir (CSV)</button></div><div id=sonuclar></div><div class=sayfa id=dahasi></div>`;
    const el = i => document.getElementById(i);
    el("fi").onchange = e => git({islem: e.target.value}); el("ft").onchange = e => git({tur: e.target.value}); el("fy").onchange = e => git({yil: e.target.value});
    el("fn").onchange = e => git({notlu: e.target.checked ? "1" : ""}); el("fm").onchange = e => git({metin: e.target.checked ? "1" : ""});
    if (mev && l.length) {  // sonuçta geçen mevzuatlar, madde yazıldıysa o maddeye bağlı
      const n = new Map();
      l.forEach(r => n.set(r[3], (n.get(r[3]) || 0) + 1));
      const c = [...mev].filter(m => n.has(m));
      el("eslesen").innerHTML = `<h2>${say(c.length)} mevzuat</h2><ul class=liste style="margin-bottom:26px">${c.slice(0, 5).map(m => mevSatir(m, 0, 0, n.get(m), madde ? `?madde=${encodeURIComponent(madde)}` : "")).join("")}</ul>`;
    }
    let i = 0;
    const adetYaz = () => { el("adet").textContent = l.length ? `${say(l.length)} değişiklik, yeniden eskiye` : ""; el("csv").hidden = !l.length; };
    const boya = h => {  // kart yazıldıktan sonra aranan kelimeleri işaretler
      if (!metinde) return;
      const gez = document.createTreeWalker(h, NodeFilter.SHOW_TEXT), d = [];
      const kalip = new RegExp(`(?<![a-z0-9])(?:${sozler.map(x => x.replaceAll(" ", "[^a-z0-9/]+")).join("|")})`, "g");
      while (gez.nextNode()) if (gez.currentNode.parentElement.closest(".metin")) d.push(gez.currentNode);
      for (const n of d) {
        const dz = [...n.data].map(c => duz(c)[0] ?? "\u0001").join("");
        if (dz.length !== n.data.length) continue;
        for (const e of [...dz.matchAll(kalip)].reverse()) {
          const a = n.splitText(e.index), mk = document.createElement("mark");
          a.splitText(e[0].length); a.replaceWith(mk); mk.append(a);
        }
      }
    };
    const devam = async () => {
      const son = Math.min(i + 20, l.length);
      el("dahasi").innerHTML = "";
      while (i < son) {
        const r = l[i++], v = await ayYukle(AYLAR[r[0]]);
        if (no !== aramaNo) return;
        el("sonuclar").insertAdjacentHTML("beforeend", kart(v.kayitlar[r[1]], v));
        boya(el("sonuclar").lastElementChild);
      }
      if (i < l.length) { el("dahasi").innerHTML = `<button class="dugme ince">20 tane daha göster</button>`; el("dahasi").firstChild.onclick = devam; }
    };
    if (metinde) {  // bütün ayların metni gerekir; yeniden eskiye açılır
      const aylar = AYLAR.filter(a => !yil || a.startsWith(yil)).reverse(), sinir = new Map();
      DIZIN.forEach((r, j) => { if (!sinir.has(r[0])) sinir.set(r[0], j); });
      el("ilerle").hidden = false;
      for (const [n, a] of aylar.entries()) {
        const v = await ayYukle(a), ai = AYLAR.indexOf(a), bas = sinir.get(ai);
        if (no !== aramaNo) return;
        v.duz ??= v.kayitlar.map(r => ` ${duz(`${r[6]} ${r[7]}`).replace(/[^a-z0-9/]+/g, " ")}`);
        for (let j = v.kayitlar.length; j--;) if (sozler.every(x => v.duz[j].includes(" " + x)) && suz(DIZIN[bas + j])) l.push(DIZIN[bas + j]);
        el("ilerle").firstChild.style.width = `${100 * (n + 1) / aylar.length}%`;
        el("adet").textContent = `${n + 1} / ${aylar.length} ay tarandı, ${say(l.length)} değişiklik bulundu`;
        if (i < 20 && l.length > i) await devam();
      }
      el("ilerle").hidden = true;
      if (i < l.length && !el("dahasi").firstChild) { el("dahasi").innerHTML = `<button class="dugme ince">20 tane daha göster</button>`; el("dahasi").firstChild.onclick = devam; }
    } else await devam();
    if (no !== aramaNo) return;
    adetYaz();
    if (!l.length) el("sonuclar").innerHTML = `<div class=bos><h2>Sonuç yok</h2><p>${metin ? "Daha az kelimeyle ya da süzgeçleri kaldırarak dene." : "Mevzuat adında geçmiyor olabilir. “Eski ve yeni metinlerin içinde ara” kutusunu işaretleyip yeniden dene."}</p></div>`;
    el("csv").onclick = async () => {
      const d = el("csv"); d.disabled = true;
      const st = [["tarih", "sayi", "belge", "degistiren_madde", "mevzuat", "mevzuat_turu", "yer", "islem", "eski", "yeni", "not", "adres"]];
      for (const r of l) {
        const v = await ayYukle(AYLAR[r[0]]), x = v.kayitlar[r[1]], b = v.belgeler[x[0]][0], g = b.split("-")[0];
        st.push([`${g.slice(6, 8)}.${g.slice(4, 6)}.${g.slice(0, 4)}`, v.sayilar[g] || "", b, x[2], mevAd(x[3]), x[3] < 0 ? "" : MEV[x[3]][1], x[4], ISLEM[x[5]], x[6], x[7], x[10], gazete(b)]);
      }
      const c = "\ufeff" + st.map(s => s.map(h => { h = String(h).replace(/^([=+@-])/, "'$1"); return /[;"\n]/.test(h) ? `"${h.replace(/"/g, '""')}"` : h; }).join(";")).join("\r\n");
      const bag = Object.assign(document.createElement("a"), {href: URL.createObjectURL(new Blob([c], {type: "text/csv"})), download: "degisiklikler.csv"});
      bag.click(); setTimeout(() => URL.revokeObjectURL(bag.href), 5000); d.disabled = false;
    };
  };

  // ---- Veri durumu ----
  const veri = () => {
    const t = (f, l = AYLAR) => topla(l.map(a => OZET[a][f] || 0)), oran = (a, b) => `<span class=oran><i style="--o:${b ? 100 * a / b : 0}%"></i>%${b ? Math.floor(100 * a / b) : 0}</span>`;
    const satir = (ad, l, x) => `<tr ${x ? "class=top" : ""}><td>${ad}</td><td>${say(t("gazete", l))}</td><td>${say(t("html", l))}</td><td>${say(t("pdf", l))}</td><td>${say(t("ek", l))}</td><td>${say(t("resim", l))}</td><td class=sol>${x ? "" : OZET[l[0]].metin === "OCR" ? "kendi OCR’ımız" : "hazır veri seti"}</td><td class=sol>${oran(t("okunan", l), t("okunacak", l))}</td><td>${say(t("kayit", l))}</td><td>${say(t("notlu", l))}</td></tr>`;
    icerik.innerHTML = `<h1>Veri durumu</h1><p class=alt>İndirilen aylar, metinlerin nereden geldiği ve kendi OCR’ımızın nereye kadar ilerlediği.</p>
      <ul class=rakam><li><b>${say(t("gazete"))}</b><span>Resmî Gazete</span></li><li><b>${say(t("belge"))}</b><span>belge, ${say(t("ek"))} ek ve ${say(t("resim"))} resim</span></li><li><b>${say(t("okunan"))}</b><span>PDF’i kendi OCR’ımız okudu (toplam ${say(t("okunacak"))})</span></li><li><b>${say(t("notlu"))}</b><span>notlu değişiklik; bir bölümüne elle bakılmalı</span></li></ul>
      <div class=kay><table><thead><tr><th>Ay<th>Gazete<th>HTML<th>PDF<th>Ek<th>Resim<th class=sol>PDF metni<th class=sol>Okunan PDF<th>Değişiklik<th>Notlu</tr></thead><tbody>${YILLAR.map(y => { const l = AYLAR.filter(a => a.startsWith(y)); return satir(y, l, 1) + l.map(a => satir(`<a href="#/ay/${a}">${AD[a.slice(5) - 1]}</a>`, [a])).join(""); }).join("")}</tbody></table></div>
      <h2>Kurallar ne kadar doğru</h2>
      <ul class=rakam><li><b>%99,89</b><span>değişen maddeyi bulma, mevzuat.gov.tr notlarına göre (185 yönetmelik ve tebliğ)</span></li><li><b>%98,18</b><span>aynı ölçüm, 117 kanunda</span></li><li><b>94 / 100</b><span>rastgele seçilen maddede kayıtlar eksiksiz doğru; örneklem küçük, gerçek oran büyük olasılıkla %88–97</span></li><li><b>%98,5</b><span>yeni metnin mevzuat.gov.tr’deki güncel maddede aynen bulunması (3.844 kayıt)</span></li></ul>
      <p class=soluk>Bu ölçümler 31 Aralık 2026’da yapıldı. Değişen mevzuatın eski metni ancak Gazete’de yazıyorsa gösterilir. “Hazır veri seti”, Hugging Face’teki açık Resmî Gazete veri kümesidir. Panel bilgi içindir; hukuki işlemde Resmî Gazete’nin kendisine bakılmalıdır.</p>`;
  };
  const bulunamadi = y => { icerik.innerHTML = `<div class=bos><h1>Bulunamadı</h1><p>${y} <a href="#/">Genel bakışa dön</a></p></div>`; };

  // ---- Arama kutusunun önerileri ----
  let secili = -1;
  const oneriKapat = () => { oneri.hidden = true; secili = -1; soru.setAttribute("aria-expanded", "false"); };
  soru.oninput = () => {
    const {kelimeler, madde} = cozumle(soru.value), l = kelimeler.length && soru.value.length > 1 ? mevBul(kelimeler).slice(0, 7) : [];
    secili = -1;
    oneri.innerHTML = l.map((m, i) => `<li role=option id=on${i} aria-selected=false data-git="#/mevzuat/${m}${madde ? `?madde=${encodeURIComponent(madde)}` : ""}"><span>${k(mevAd(m))}${madde ? `, m. ${k(madde)}` : ""}</span><small>${say(mevSay.get(m))} değişiklik</small></li>`).join("");
    oneri.hidden = !l.length; soru.setAttribute("aria-expanded", String(!!l.length));
  };
  soru.onkeydown = e => {
    const l = [...oneri.children];
    if (e.key === "Escape") oneriKapat();
    if (!oneri.hidden && l.length && ["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault(); secili = (secili + (e.key === "ArrowDown" ? 1 : l.length + (secili < 0 ? 0 : -1))) % l.length;
      l.forEach((x, i) => x.setAttribute("aria-selected", String(i === secili))); soru.setAttribute("aria-activedescendant", `on${secili}`);
    }
  };
  soru.onblur = () => setTimeout(oneriKapat, 150);
  oneri.onpointerdown = e => { const x = e.target.closest("li"); if (x) { e.preventDefault(); location.hash = x.dataset.git; oneriKapat(); soru.blur(); } };
  document.querySelector(".arama").onsubmit = e => {
    e.preventDefault();
    const x = oneri.children[secili], y = soru.value.trim();
    const eski = location.hash.startsWith("#/ara?") ? new URLSearchParams(location.hash.slice(6)) : new URLSearchParams();
    oneriKapat();
    if (x) location.hash = x.dataset.git;
    else if (y) { eski.set("q", y); location.hash = `#/ara?${eski}`; }
  };

  // ---- Sayfalar arası geçiş ----
  icerik.addEventListener("click", e => {
    const ac = e.target.closest(".ac"), gun = e.target.closest("[data-gun]");
    if (ac) { ac.previousElementSibling.classList.remove("kes"); ac.remove(); }
    if (gun) { e.preventDefault(); const d = document.getElementById(gun.dataset.gun); d.open = true; d.scrollIntoView({block: "start"}); d.firstElementChild.focus({preventScroll: true}); }
  });
  const git = async () => {
    const [yol, soruKismi = ""] = location.hash.slice(2).split("?"), [ad = "", ...kalan] = yol.split("/"), s = new URLSearchParams(soruKismi), no = decodeURIComponent(kalan.join("/"));
    const sayfa = {"": genel, ay: () => ay(no), belge: () => belge(no), mevzuat: () => mevzuat(no, s), mevzuatlar: () => mevzuatlar(s), ara: () => ara(s), veri}[ad];
    if (ad !== "ara") { aramaNo++; soru.value = ""; }
    document.querySelectorAll(".yan nav a").forEach(a => a.dataset.s === ({belge: "ay", mevzuat: "mevzuatlar"}[ad] ?? ad) ? (a.setAttribute("aria-current", "page"), a.parentElement.scrollLeft = a.offsetLeft - 60) : a.removeAttribute("aria-current"));
    scrollTo(0, 0);
    try { await (sayfa ? sayfa() : bulunamadi("Böyle bir sayfa yok.")); }
    catch (h) { console.error(h); icerik.innerHTML = `<div class=bos><h1>Açılamadı</h1><p>${k(h.message)}. Panelin verisini <code>kod/panel_veri.py</code> hazırlar.</p></div>`; }
    document.title = `${icerik.querySelector("h1")?.textContent || "Genel bakış"} – Mevzuat değişiklik paneli`;
  };
  addEventListener("hashchange", git);
  git();
}

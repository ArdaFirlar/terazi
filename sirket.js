/* Şirket detayı ve tanıtım notu (okuma sayfası) */
(function () {
  const durum = { siklik: 'yillik', aralik: '10 yıl', eksen: 'urun' };
  const GRAFIK_RENK = { gelir: '#7CC4FF', favok: '#7CC4FF', sna: '#3DDC97', hbk: '#3DDC97', net_marj: '#F5C04A', hisse_sayisi: '#B9A4FF', net_borc: '#FF7A59', roic: '#F5C04A', hissedara_donen: '#3DDC97' };
  const TERS = new Set(['hisse_sayisi', 'net_borc']);   // azalması iyi olanlar

  function kesit(veri, aralik, siklik) {
    if (aralik === 'Tümü') return veri;
    const n = (aralik === '5 yıl' ? 5 : 10) * (siklik === 'ceyreklik' ? 4 : 1);
    return veri.slice(-n);
  }

  async function sirket(el, t) {
    t = (t || '').toUpperCase();
    el.innerHTML = '<div class="yukleniyor">Yükleniyor…</div>';
    let d;
    try { d = await V.sirket(t); } catch (e) {
      el.innerHTML = `<div class="sayfa dar"><a href="#/pano">← Pano</a><div class="kart bos">${e.kod === 404 ? B.esc(t) + ' bulunamadı.' : 'Hata: ' + B.esc(e.message)}</div></div>`; return;
    }
    const dg = d.deger || {};
    const f = d.fiyat || {};
    const yerel = V.yerelMi;
    el.innerHTML = `<div class="sayfa dar">
      <a href="#/pano" style="font-size:13px">← Pano</a>
      <header class="ust" style="align-items:flex-end;gap:20px">
        <div><div style="display:flex;flex-wrap:wrap;align-items:center;gap:12px">
          <h1 class="baslik" style="font-size:40px">${B.esc(d.t)}</h1>${B.sinyalCip(dg.sinyal)}
          <span class="cip">${B.esc(dg.spekulatif ? 'Spekülatif' : (d.deger_turu || 'Normal') === 'Normal' ? 'Normal işletme · DCF' : d.deger_turu)}</span></div>
          <div style="font-size:15px;color:var(--muted);margin-top:6px">${B.esc(d.a || '')} · ${B.esc(d.sektor || '')}${d.borsa ? ' · ' + B.esc(d.borsa) : ''}${d.son_beyan ? ' · son ' + B.esc(d.son_beyan_formu || 'beyan') + ': ' + B.tarih(d.son_beyan) : ''}</div></div>
        <div style="text-align:right"><div class="num" style="font-size:36px">${B.dolar(f.son)}</div>
          <div class="num ${B.renk(f.haftalik)}" style="font-size:14px">${f.haftalik != null ? 'haftalık ' + B.yuzde(f.haftalik, 0, true) : (f.tarih ? B.tarih(f.tarih) : '')}</div></div>
      </header>
      ${d.eksik ? `<div class="not izlenmeli">Bu şirketin ayrıntılı sayfası sitede yayınlanmıyor (yalnızca seçili ${'şirketler'}). Tamamı yerel arayüzde.</div>` : ''}
      ${d.filtre_neden ? `<div class="not izlenmeli">Tarama dışında: ${B.esc(d.filtre_neden)}.</div>` : ''}
      <div style="display:flex;flex-wrap:wrap;gap:12px">
        <button type="button" class="dugme ana" disabled title="Aşama 2: yerel model son haberleri okuyacak">Sebebini araştır</button>
        ${yerel ? `<button type="button" class="dugme" id="yenile">Veriyi yenile</button>
        <button type="button" class="dugme" id="izle">${d.izlemede ? 'İzleme listesinden çıkar' : 'İzleme listesine ekle'}</button>
        <button type="button" class="dugme" id="pf-ekle">Portföye ekle</button>` : ''}
      </div>
      <a href="#/rapor/${B.esc(d.t)}" aria-label="Şirket özetini oku" class="kart k3" style="display:block;color:var(--text);text-decoration:none">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;align-items:baseline">
          <span style="font-family:'Space Grotesk',sans-serif;font-size:18px;font-weight:600">Şirket özeti</span>
          <span class="alt-yazi" style="font-size:12px">Tanıtım notu Aşama 2'de yerel modelle yazılacak</span></div>
        <p class="serif" style="margin:14px 0 18px;max-width:900px;font-size:19px;line-height:1.6;color:var(--dim)">${B.esc(d.a || d.t)}: ${B.esc(d.sektor || '')} sektöründe${d.website ? ' (' + B.esc(d.website) + ')' : ''}. ${dg.baz ? `Algoritmanın baz değeri ${B.dolar(dg.baz)}; fiyat ${dg.iskonto >= 0 ? 'bunun ' + B.yuzde(dg.iskonto) + ' altında' : 'bunun ' + B.yuzde(-dg.iskonto) + ' üstünde'}.` : ''}</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;font-size:13px">
          ${(d.bayraklar || []).length ? `<span class="cip kotu">${d.bayraklar.length} kırmızı bayrak</span>` : '<span class="cip iyi">Kırmızı bayrak yok</span>'}
          ${d.insider && (d.insider.alim_usd || d.insider.satim_usd) ? `<span class="cip ${d.insider.alim_usd > d.insider.satim_usd ? 'iyi' : ''}">Insider: ${d.insider.alim_usd > d.insider.satim_usd ? 'net alım' : 'net satış'}</span>` : ''}
          ${d.carpanlar && d.carpanlar.fk ? `<span class="cip">F/K ${B.sayi(d.carpanlar.fk, 1)}</span>` : ''}
          <span style="margin-left:auto;font-weight:600;color:var(--accent)">Tamamını oku →</span></div></a>
      ${degerBolumu(d)}
      ${donemselBolum(d)}
      <section class="kart k3" aria-label="Finansal grafikler" id="finansal"><div class="yukleniyor">Finansallar yükleniyor…</div></section>
      <section class="kart k3" aria-label="Gelir kaynakları" id="segment"></section>
      <section class="kart k3" aria-label="Karşılaştırmalı grafikler" id="kars"></section>
      <div class="satir">${skorBolumu(d)}${yonetimBolumu(d)}</div>
      ${beyanBolumu(d)}
      <section class="kart k3" aria-label="Yerel model notu">
        <div class="ust" style="align-items:baseline"><h2 class="h2">Son bilançodan model notu</h2><span class="alt-yazi" style="font-size:12px">Qwen4-35B-A3B · yerel · Aşama 2</span></div>
        <p class="soluk" style="margin:0;max-width:820px;font-size:15px;line-height:1.65">Yönetimin bu çeyrek ne söylediği, hedeflerdeki değişiklikler ve risk faktörlerine eklenen yeni maddeler model devreye girince burada olacak.</p>
        ${f.haftalik != null && f.haftalik <= -0.1 ? `<div class="not izlenmeli" style="margin-top:16px">Fiyattaki düşüş son bilançodan sonra oldu. Sebebi henüz değerlemeye yansımamış olabilir.</div>` : ''}
      </section>
    </div>`;
    if (yerel) {
      el.querySelector('#yenile').addEventListener('click', async () => { await V.sirketYenile(d.t); B.toast('SEC verisi yeniden çekilecek (kuyruğa eklendi)'); });
      el.querySelector('#izle').addEventListener('click', async () => { await V.izleme(d.t, d.izlemede); B.toast(d.izlemede ? 'Listeden çıkarıldı' : 'İzleme listesine eklendi'); sirket(el, t); });
      el.querySelector('#pf-ekle').addEventListener('click', async () => {
        const adet = parseFloat(prompt(`${d.t}: kaç adet?`) || ''); if (!adet) return;
        const fiyat = parseFloat((prompt('Alış fiyatı (USD):', f.son || '') || '').replace(',', '.')); if (!fiyat) return;
        await V.portfoyEkle({ ticker: d.t, tur: 'al', adet, fiyat_usd: fiyat }); B.toast('Portföye eklendi');
      });
    }
    finansalCiz(el, d);
    segmentCiz(el, d);
  }

  function degerBolumu(d) {
    const dg = d.deger || {}, f = d.fiyat || {};
    if (!dg.baz) {
      return `<section class="kart k3"><h2 class="h2">Gerçek değer aralığı</h2><div class="not izlenmeli">${dg.spekulatif ? 'Spekülatif: normalleştirilmiş serbest nakit akışı negatif ya da geçmiş yetersiz; DCF değeri üretilmedi.' : 'Değerleme henüz hesaplanmadı.'}</div>
        ${(dg.notlar || []).map(n => `<div class="aciklama" style="margin-top:8px">${B.esc(n)}</div>`).join('')}</section>`;
    }
    const lo = Math.min(dg.kotu, f.son || dg.kotu) * 0.85, hi = Math.max(dg.iyi, f.son || dg.iyi) * 1.1;
    const P = (v) => ((v - lo) / (hi - lo) * 100).toFixed(1);
    const va = dg.varsayim || {};
    return `<section class="kart k3" aria-label="Değer aralığı"><h2 class="h2">Gerçek değer aralığı</h2>
      <div class="bant">
        <div class="ray"></div>
        <div class="ara-b" style="left:${P(dg.kotu)}%;width:${P(dg.iyi) - P(dg.kotu)}%"></div>
        <div class="baz" style="left:${P(dg.baz)}%"></div>
        ${f.son ? `<div class="fiyat" style="left:${P(f.son)}%"></div><div class="fe" style="left:${P(f.son)}%;${Math.abs(P(f.son) - P(dg.baz)) < 22 ? 'top:84px' : ''}">Fiyat ${B.dolar(f.son)}</div>` : ''}
        <div class="le num" style="left:${P(dg.kotu)}%;${P(dg.kotu) > 18 ? 'transform:translateX(-100%)' : ''}">Kötü ${B.dolar(dg.kotu)}</div>
        <div class="le num" style="left:${P(dg.baz)}%;transform:translateX(-50%);color:var(--good);top:16px">Baz ${B.dolar(dg.baz)}</div>
        <div class="le num" style="left:${P(dg.iyi)}%;${P(dg.iyi) > 82 ? 'transform:translateX(-100%)' : ''}">İyi ${B.dolar(dg.iyi)}</div>
      </div>
      <div class="kpi" style="margin-top:20px">
        <div><div class="e" style="font-size:12px;color:var(--muted)">İskonto (baza göre)</div><div class="num ${B.renk(dg.iskonto)}" style="font-size:22px;margin-top:4px">${B.yuzde(dg.iskonto)}</div></div>
        <div><div style="font-size:12px;color:var(--muted)">Beklenen yıllık getiri (reel)</div><div class="num" style="font-size:22px;margin-top:4px">${B.yuzde(dg.beklenen_reel, 1)} <span class="soluk" style="font-size:14px">(${B.isaretli(dg.y)})</span></div></div>
        <div><div style="font-size:12px;color:var(--muted)">Güvenlik</div><div class="num ${B.renk(dg.guvenlik)}" style="font-size:22px;margin-top:4px">${B.isaretli(dg.guvenlik)}</div></div>
        <div><div style="font-size:12px;color:var(--muted)">Ters DCF: fiyatın ima ettiği büyüme</div><div class="num" style="font-size:22px;margin-top:4px">yıllık ${B.yuzde(dg.ima_buyume, 1)}</div></div>
      </div>
      <div class="aciklama" style="margin-top:16px">Varsayımlar: iskonto oranı ${B.yuzde(va.r, 1)} (enflasyon ${B.yuzde(va.enflasyon, 1)} + hedef reel getiri) · başlangıç büyümesi ${B.yuzde(va.buyume, 1)} → ${B.yuzde(va.g_t, 1)} · normalleştirilmiş serbest nakit marjı ${B.yuzde(va.fcf_marji, 1)} · piyasa değeri ${B.buyuk(dg.piyasa_degeri)}${dg.carpan_degeri ? ' · sektör çarpanlarına göre ' + B.dolar(dg.carpan_degeri) : ''}. Hisse bazlı ödemeler maliyet sayılır.</div>
      ${d.carpanlar ? `<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:12px">${[['fk', 'F/K'], ['f_sna', 'F/SNA'], ['fd_favok', 'FD/FAVÖK'], ['fd_satis', 'FD/Satış'], ['pd_dd', 'PD/DD']].filter(([k]) => d.carpanlar[k]).map(([k, ad]) => `<span class="cip num">${ad} ${B.sayi(d.carpanlar[k], 1)}</span>`).join('')}</div>` : ''}
    </section>`;
  }

  function donemselBolum(d) {
    if (!d.donemsel) return '';
    return `<section class="kart k3" aria-label="Dönemsel değişim">
      <div class="ust" style="align-items:baseline;gap:8px"><h2 class="h2">Dönemsel değişim</h2><span class="alt-yazi" style="font-size:12px">Fiyat mı düştü, değer mi? İkisi yan yana.</span></div>
      <div class="donem">${d.donemsel.map(p => `<div style="opacity:${p.fiyat == null && p.deger == null ? .55 : 1}">
        <div style="font-size:12px;color:var(--muted);font-weight:600">${p.ad}</div>
        <div class="num ${B.renk(p.fiyat)}" style="font-size:20px;margin-top:8px">${B.yuzde(p.fiyat, 0, true)}</div><div style="font-size:11px;color:var(--muted);margin-top:2px">fiyat</div>
        <div class="num ${B.renk(p.deger)}" style="font-size:14px;margin-top:8px">${B.yuzde(p.deger, 0, true)}</div><div style="font-size:11px;color:var(--muted);margin-top:2px">değer</div></div>`).join('')}</div>
      <div class="aciklama" style="margin-top:12px">Değer değişimi, o tarihte bilinen beyanlarla yeniden hesaplanır (point-in-time). Ücretsiz fiyat verisi 2 yıl geriye gidiyor; 3 ve 5 yıllık fiyat değişimi veri biriktikçe dolar.</div></section>`;
  }

  function skorBolumu(d) {
    const s = d.skor || [];
    return `<section class="kart k3" aria-label="Skor dökümü" style="flex:1 1 420px"><h2 class="h2">Neden bu skor?</h2>
      ${s.map(p => {
        const v = p.deger || 0; const sol = v >= 0 ? 50 : 50 + v * 50; const gen = Math.abs(v * 50);
        return `<div class="skor-s"><span class="soluk">${B.esc(p.ad)}</span><div class="skor-ray"><div class="o"></div><div class="d" style="left:${sol}%;width:${gen}%;background:${v >= 0 ? 'var(--good)' : 'var(--bad)'}"></div></div><span class="num ${B.renk(v)}" style="text-align:right">${B.isaretli(v)}</span></div>`;
      }).join('') || '<div class="soluk">—</div>'}
      ${(d.bayraklar || []).length ? `<div style="display:flex;flex-direction:column;gap:8px;margin-top:14px">${d.bayraklar.map(b => `<div class="not uyari">${b.ciddiyet === 'yuksek' ? '⚑ ' : ''}${B.esc(b.metin)}</div>`).join('')}</div>`
        : '<div class="aciklama" style="margin-top:12px">Kırmızı bayrak yok.</div>'}
      <div class="aciklama" style="margin-top:12px">Ağırlıklar Ayarlar'dan değişir. Her kırmızı bayrak skoru sola iter.</div></section>`;
  }

  function yonetimBolumu(d) {
    const i = d.insider;
    return `<section class="kart k3" aria-label="Yönetim karnesi" style="flex:1 1 420px"><h2 class="h2">Yönetim karnesi</h2>
      <div class="not izlenmeli">Söz tutma karnesi Aşama 2'de, yerel model yönetimin hedef cümlelerini okuyunca dolacak.</div>
      <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:18px;font-size:13px">
        <div style="padding:12px 14px;border-radius:12px;border:1px solid var(--line)"><div class="soluk">Insider (12 ay, açık piyasa)</div>
          <div class="num ${i && i.alim_usd > i.satim_usd ? 'iyi-r' : i && i.satim_usd ? 'kotu-r' : ''}" style="margin-top:4px">${i ? (i.alim_usd > i.satim_usd ? 'net alım ' : 'net satış ') + B.buyuk(Math.abs((i.alim_usd || 0) - (i.satim_usd || 0))) : 'işlem yok'}</div></div>
        <div style="padding:12px 14px;border-radius:12px;border:1px solid var(--line)"><div class="soluk">Alım yapan insider</div><div class="num" style="margin-top:4px">${i ? i.alici_sayisi + ' kişi' : '—'}</div></div>
      </div>
      ${(d.insider_islemler || []).length ? `<div class="kaydir" style="margin-top:14px"><table class="tablo"><thead><tr><th>Tarih</th><th>Kişi</th><th>İşlem</th><th class="s">Tutar</th></tr></thead><tbody>
        ${d.insider_islemler.slice(0, 8).map(x => `<tr><td class="num">${B.esc(x.tarih)}</td><td>${B.esc(x.kisi)} <span class="soluk">${B.esc(x.unvan || '')}</span></td><td class="${x.kod === 'P' ? 'iyi-r' : 'kotu-r'}">${x.kod === 'P' ? 'Alım' : 'Satım'}</td><td class="s num">${B.buyuk(x.deger)}</td></tr>`).join('')}</tbody></table></div>` : ''}
    </section>`;
  }

  function beyanBolumu(d) {
    if (!(d.beyanlar || []).length) return '';
    const link = (b) => d.cik ? `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${d.cik}&type=${encodeURIComponent(b.form)}&dateb=&owner=include&count=10` : '#';
    return `<section class="kart k3"><h2 class="h2">Son beyanlar</h2><div class="kaydir"><table class="tablo"><thead><tr><th>Tarih</th><th>Form</th><th>8-K maddeleri</th></tr></thead><tbody>
      ${d.beyanlar.map(b => `<tr><td class="num">${B.esc(b.filed)}</td><td><a href="${link(b)}" target="_blank" rel="noopener">${B.esc(b.form)}</a></td><td class="soluk">${B.esc(b.items || '')}</td></tr>`).join('')}</tbody></table></div></section>`;
  }

  async function finansalCiz(el, d) {
    const kap = el.querySelector('#finansal'), kars = el.querySelector('#kars');
    let v;
    try { v = await V.finansal(d.t, durum.siklik); } catch (e) { v = null; }
    if (!v || !v.grafikler || !v.grafikler.some(g => g.veri.length)) {
      kap.innerHTML = '<h2 class="h2">Finansal grafikler</h2><div class="not izlenmeli">Finansal veri yok (SEC XBRL beyanı bulunamadı ya da sitede yayınlanmıyor).</div>';
      kars.innerHTML = ''; return;
    }
    const sec = (ad, deger, liste) => `<div class="grup" role="group" aria-label="${ad}">${liste.map(([k, l]) => `<button type="button" class="${deger === k ? 'sec' : ''}" data-${ad}="${k}">${l}</button>`).join('')}</div>`;
    kap.innerHTML = `<div class="ust" style="margin-bottom:18px"><div><h2 class="h2" style="margin:0">Finansal grafikler</h2><div class="alt-yazi" style="font-size:12px;margin-top:4px">SEC beyanlarından · 2009'dan bu yana · taralı çubuklar türetilmiş (Ç4 = yıllık − ilk üç çeyrek)</div></div>
      <div style="display:flex;flex-wrap:wrap;gap:8px">${sec('siklik', durum.siklik, [['yillik', 'Yıllık'], ['ceyreklik', 'Çeyreklik']])}${sec('aralik', durum.aralik, [['5 yıl', '5 yıl'], ['10 yıl', '10 yıl'], ['Tümü', 'Tümü']])}</div></div>
      <div class="ızgara" style="grid-template-columns:repeat(auto-fill,minmax(300px,1fr))">${v.grafikler.map(g => {
        const veri = kesit(g.veri, durum.aralik, durum.siklik);
        const son = veri.length ? veri[veri.length - 1].v : null, ilk = veri.length ? veri[0].v : null;
        const ch = (son != null && ilk && ilk > 0 && son > 0) ? son / ilk - 1 : null;
        const iyi = ch == null ? null : (TERS.has(g.kod) ? ch <= 0 : ch >= 0);
        return `<div class="grafik-kart"><div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline"><span style="font-size:13px;font-weight:600">${g.ad}</span>
          <span class="num ${iyi == null ? 'soluk' : iyi ? 'iyi-r' : 'kotu-r'}" style="font-size:12px">${ch == null ? '' : (ch >= 0 ? '▲ ' : '▼ ') + B.yuzde(Math.abs(ch)) + ' · ' + durum.aralik}</span></div>
          <div class="num" style="font-size:20px;margin-top:4px">${B.birimli(son, g.birim)}</div>
          ${G.cubuk(veri, GRAFIK_RENK[g.kod] || '#7CC4FF', g.birim)}
          <div class="eksen"><span>${veri.length ? veri[0].d : ''}</span><span>${veri.length ? veri[veri.length - 1].d : ''}</span></div></div>`;
      }).join('')}</div>
      <div class="aciklama" style="margin-top:14px">Çubuğun üzerine gelince değeri görünür. F/K ve fiyat geçmişi, ücretsiz fiyat verisi nedeniyle son 2 yılla sınırlı.</div>`;
    kap.querySelectorAll('[data-siklik]').forEach(b => b.addEventListener('click', () => { durum.siklik = b.dataset.siklik; finansalCiz(el, d); segmentCiz(el, d); }));
    kap.querySelectorAll('[data-aralik]').forEach(b => b.addEventListener('click', () => { durum.aralik = b.dataset.aralik; finansalCiz(el, d); }));
    // karşılaştırmalı
    const band = await V.band(d.t).catch(() => null);
    const n = durum.siklik === 'yillik' ? 10 : 12;
    kars.innerHTML = `<div class="ust" style="margin-bottom:18px"><div><h2 class="h2" style="margin-bottom:4px">Rakamlar birlikte ne söylüyor?</h2>
        <div class="alt-yazi">Tek başına bakınca görünmeyenler: iki kalem yan yana, altında kurallardan üretilen tek cümlelik yorum. ${durum.siklik === 'yillik' ? 'Son 10 yıl.' : 'Son 12 çeyrek.'}</div></div>
      ${sec('siklik2', durum.siklik, [['yillik', 'Yıllık'], ['ceyreklik', 'Çeyreklik']])}</div>
      <div class="ızgara" style="grid-template-columns:repeat(auto-fill,minmax(340px,1fr))">${v.karsilastirmalar.map(c => {
        const birim = /ROIC|marj|büyüme/i.test(c.a_ad) ? '%' : '$';
        const veri = c.veri.slice(-n);
        return `<div class="grafik-kart" style="display:flex;flex-direction:column;gap:10px"><div style="font-size:14px;font-weight:600">${B.esc(c.soru)}</div>
          <div style="display:flex;flex-wrap:wrap;gap:12px;font-size:11px;color:var(--muted)"><span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#7CC4FF"></span> ${B.esc(c.a_ad)}</span><span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:#F5C04A"></span> ${B.esc(c.b_ad)}</span></div>
          ${G.ikili(veri, '#7CC4FF', '#F5C04A', c.a_ad, c.b_ad, birim)}
          <div class="eksen" style="margin:0"><span>${veri.length ? veri[0].d : ''}</span><span>${veri.length ? veri[veri.length - 1].d : ''}</span></div>
          <div class="not ${c.ton}">${B.esc(c.yorum)}</div></div>`;
      }).join('')}
        <div class="grafik-kart" style="display:flex;flex-direction:column;gap:10px"><div style="font-size:14px;font-weight:600">Fiyat, değer aralığının neresinde?</div>
          <div style="display:flex;flex-wrap:wrap;gap:12px;font-size:11px;color:var(--muted)"><span>■ Değer aralığı</span><span style="color:var(--text)">— Fiyat</span><span>- - Baz</span></div>
          ${G.bant(band && band.fiyat, band && band.band)}
          <div class="eksen" style="margin:0"><span>${band && band.band.length ? band.band[0].d.slice(0, 7) : ''}</span><span>${band && band.band.length ? band.band[band.band.length - 1].d.slice(0, 7) : ''}</span></div>
          ${band && band.yorum ? `<div class="not iyi">${B.esc(band.yorum)}</div>` : ''}</div>
      </div>`;
    kars.querySelectorAll('[data-siklik2]').forEach(b => b.addEventListener('click', () => { durum.siklik = b.dataset.siklik2; finansalCiz(el, d); segmentCiz(el, d); }));
  }

  async function segmentCiz(el, d) {
    const kap = el.querySelector('#segment');
    let v;
    try { v = await V.segment(d.t, durum.siklik); } catch (e) { v = null; }
    const eks = v && v.eksenler ? v.eksenler : {};
    const s = eks[durum.eksen] || { donemler: [], kalemler: [] };
    const n = durum.siklik === 'yillik' ? 10 : 20;
    const donemler = s.donemler.slice(-n);
    const son = donemler[donemler.length - 1], once = donemler[Math.max(0, donemler.length - 1 - (durum.siklik === 'yillik' ? 1 : 4))];
    const toplam = (dd) => s.kalemler.reduce((t, k) => t + Math.max(0, k.degerler[dd] || 0), 0);
    const yorum = v ? (v.yorum && durum.eksen === 'urun' ? v.yorum : segYorum(s, durum.siklik)) : '';
    kap.innerHTML = `<div class="ust" style="margin-bottom:18px"><div><h2 class="h2" style="margin:0">Gelir kaynakları</h2><div class="alt-yazi" style="font-size:12px;margin-top:4px">Şirketin kendi raporladığı kırılım · segment adları şirkete özel · SEC Financial Statement and Notes veri setleri</div></div>
      <div style="display:flex;flex-wrap:wrap;gap:8px">
        <div class="grup">${[['yillik', 'Yıllık'], ['ceyreklik', 'Çeyreklik']].map(([k, l]) => `<button type="button" class="${durum.siklik === k ? 'sec' : ''}" data-ss="${k}">${l}</button>`).join('')}</div>
        <div class="grup">${[['urun', 'Ürün ve hizmet'], ['faaliyet', 'Faaliyet segmenti'], ['cografya', 'Coğrafya']].map(([k, l]) => `<button type="button" class="${durum.eksen === k ? 'sec' : ''}" data-ek="${k}">${l}${eks[k] && eks[k].donemler.length ? '' : ' ·'}</button>`).join('')}</div>
      </div></div>
      ${donemler.length ? `<div class="satir"><div style="flex:999 1 520px;min-width:0">${G.yigin(donemler, s.kalemler)}
          <div class="eksen"><span>${donemler[0]}</span><span>${donemler[donemler.length - 1]}</span></div></div>
        <div style="flex:1 1 300px;min-width:0"><div style="display:grid;grid-template-columns:1fr auto auto auto;gap:8px 14px;font-size:13px;align-items:center">
          <span style="font-size:11px;color:var(--muted)">Segment</span><span style="font-size:11px;color:var(--muted);text-align:right">Pay</span><span style="font-size:11px;color:var(--muted);text-align:right">Büyüme</span><span style="font-size:11px;color:var(--muted);text-align:right">Marj</span>
          ${s.kalemler.map((k, j) => {
            const pay = toplam(son) ? (k.degerler[son] || 0) / toplam(son) : null;
            const b = (k.degerler[once] && k.degerler[son] && once !== son) ? k.degerler[son] / k.degerler[once] - 1 : null;
            return `<span><span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${G.PALET[j % G.PALET.length]};margin-right:6px"></span>${B.esc(k.ad)}</span>
              <span class="num" style="text-align:right">${B.yuzde(pay)}</span><span class="num ${b != null && b >= 0.08 ? 'iyi-r' : b != null && b < 0 ? 'kotu-r' : ''}" style="text-align:right">${B.yuzde(b, 0, true)}</span>
              <span class="num soluk" style="text-align:right">${k.marj && k.marj[son] != null ? B.yuzde(k.marj[son]) : '—'}</span>`;
          }).join('')}</div>
          <div class="not izlenmeli" style="margin-top:16px">${B.esc(yorum)}</div></div></div>`
        : `<div class="not izlenmeli">Bu kırılım için veri yok. Segment verisi (2009'dan bugüne ~30 GB) arka planda dönem dönem indiriliyor; tamamlandıkça dolacak.</div>`}`;
    kap.querySelectorAll('[data-ss]').forEach(b => b.addEventListener('click', () => { durum.siklik = b.dataset.ss; finansalCiz(el, d); segmentCiz(el, d); }));
    kap.querySelectorAll('[data-ek]').forEach(b => b.addEventListener('click', () => { durum.eksen = b.dataset.ek; segmentCiz(el, d); }));
  }

  function segYorum(s, siklik) {
    const don = s.donemler; if (don.length < 2 || !s.kalemler.length) return 'Tek dönemlik veri: eğilim için daha fazla dönem gerekiyor.';
    const ilk = don[Math.max(0, don.length - (siklik === 'yillik' ? 6 : 9))], son = don[don.length - 1];
    const pay = (dd) => { const t = s.kalemler.reduce((a, k) => a + Math.max(0, k.degerler[dd] || 0), 0); return Object.fromEntries(s.kalemler.map(k => [k.ad, t ? (k.degerler[dd] || 0) / t : 0])); };
    const p0 = pay(ilk), p1 = pay(son);
    const en = Object.keys(p1).map(a => [p1[a] - (p0[a] || 0), a]).sort((a, b) => b[0] - a[0])[0];
    if (!en || Math.abs(en[0]) < 0.03) return `${ilk}–${son} arasında karışım büyük ölçüde aynı kaldı.`;
    return `${en[1]} kaleminin payı ${ilk}'den ${son}'e %${Math.round((p0[en[1]] || 0) * 100)}'ten %${Math.round(p1[en[1]] * 100)}'e çıktı.`;
  }

  // ------------------------------------------------------------------ tanıtım notu (okuma sayfası)
  async function rapor(el, t) {
    t = (t || '').toUpperCase();
    const d = await V.sirket(t).catch(() => ({ t }));
    let tema = 'kagit';
    try { tema = localStorage.getItem('terazi_okuma') || 'kagit'; } catch (e) {}
    const renk = tema === 'kagit' ? { bg: '#F7F3EA', fg: '#22201C', muted: '#6B655A', line: '#E4DCCB' } : { bg: '#0F1218', fg: '#D9DEE7', muted: '#8B95A6', line: '#252C3A' };
    const bolumler = ['Şirket ne iş yapıyor', 'Nasıl para kazanıyor', 'Rekabet avantajı', 'Sektör ve rakipler', 'Yönetim', 'Büyüme beklentileri', 'Riskler', 'İlk bakışta görünmeyenler', 'Davalar ve gündem', 'İzlenecek konular', 'Ekibin görüşü'];
    el.innerHTML = `<div style="margin:-28px -40px -48px;min-height:100vh;background:${renk.bg};color:${renk.fg}">
      <div style="position:sticky;top:0;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;padding:14px 32px;background:${renk.bg};border-bottom:1px solid ${renk.line};font-size:13px;z-index:2">
        <a href="#/sirket/${B.esc(t)}" style="color:${renk.muted}">← ${B.esc(t)} detayı</a>
        <div style="display:flex;align-items:center;gap:8px"><span style="color:${renk.muted}">Okuma teması</span>
          <button type="button" class="hap" data-ot="kagit" style="color:${renk.fg};border-color:${renk.line};${tema === 'kagit' ? 'background:' + renk.line : ''}">Kâğıt</button>
          <button type="button" class="hap" data-ot="gece" style="color:${renk.fg};border-color:${renk.line};${tema === 'gece' ? 'background:' + renk.line : ''}">Gece</button>
          <button type="button" class="hap" style="color:${renk.fg};border-color:${renk.line}" onclick="window.print()">PDF indir</button></div></div>
      <div style="display:flex;flex-wrap:wrap;justify-content:center;gap:56px;padding:64px 32px 120px">
        <nav aria-label="İçindekiler" style="flex:0 1 220px;font-size:13px;color:${renk.muted}"><div style="font-size:11px;font-weight:600;letter-spacing:.12em;margin-bottom:8px">İÇİNDEKİLER</div>
          <div style="padding:6px 0">Kısaca</div>${bolumler.map((b, i) => `<div style="padding:6px 0">${i + 1}. ${b}</div>`).join('')}<div style="padding:6px 0">Kaynaklar</div></nav>
        <article class="okuma" style="flex:1 1 560px">
          <div style="font-family:Inter,sans-serif;font-size:12px;letter-spacing:.12em;color:${renk.muted}">ŞİRKET TANITIM NOTU</div>
          <h1 style="font-size:40px;line-height:1.15;margin:12px 0 8px">${B.esc(d.a || t)}</h1>
          <div style="font-family:Inter,sans-serif;font-size:14px;color:${renk.muted}">${B.esc(t)} · ${B.esc(d.sektor || '')} · ~7 dakika okuma</div>
          <div style="margin:36px 0;padding:22px 24px;border:1px solid ${renk.line};border-radius:14px">
            <div style="font-family:Inter,sans-serif;font-size:12px;font-weight:600;letter-spacing:.12em;color:${renk.muted};margin-bottom:10px">KISACA</div>
            <p style="margin:0"><b>Bu not henüz yazılmadı.</b> Tanıtım notunu yerel model (Qwen4-35B-A3B) Aşama 2'de, 10-K'nın 1, 1A ve 3. maddelerinden çıkardığı profil ve yönetim metinleriyle yazacak. Yapı ve üslup kılavuzu hazır: analist ekibinden yöneticiye bir not; her paragraf sonucu söyleyen kalın bir cümleyle başlar, her iddia bir kaynağa bağlanır.</p>
          </div>
          ${bolumler.map((b, i) => `<h2 style="font-family:Inter,sans-serif;font-size:13px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;margin:2.6em 0 1em;color:${renk.muted}">${i + 1}. ${b}</h2><p style="color:${renk.muted}">—</p>`).join('')}
        </article></div></div>`;
    el.querySelectorAll('[data-ot]').forEach(b => b.addEventListener('click', () => { try { localStorage.setItem('terazi_okuma', b.dataset.ot); } catch (e) {} rapor(el, t); }));
  }

  window.Sirket = { sirket, rapor };
})();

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
        ${yerel ? '<button type="button" class="dugme ana" id="sebep-d" title="Yerel model son haberleri ve beyanları okuyup fiyat hareketinin olası sebebini çıkarır">Sebebini araştır</button>' : ''}
        ${yerel ? `<button type="button" class="dugme" id="yenile">Veriyi yenile</button>
        <button type="button" class="dugme" id="izle">${d.izlemede ? 'İzleme listesinden çıkar' : 'İzleme listesine ekle'}</button>
        <button type="button" class="dugme" id="pf-ekle">Portföye ekle</button>` : ''}
      </div>
      <a href="#/rapor/${B.esc(d.t)}" aria-label="Şirket özetini oku" class="kart k3" style="display:block;color:var(--text);text-decoration:none">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;align-items:baseline">
          <span style="font-family:'Space Grotesk',sans-serif;font-size:18px;font-weight:600">Şirket özeti</span>
          <span class="alt-yazi" style="font-size:12px" id="ozet-durum"></span></div>
        <p class="serif" id="ozet-p" style="margin:14px 0 18px;max-width:900px;font-size:19px;line-height:1.6;color:var(--dim)">${B.esc(d.a || d.t)}: ${B.esc(d.sektor || '')} sektöründe${d.website ? ' (' + B.esc(d.website) + ')' : ''}. ${dg.baz ? `Algoritmanın baz değeri ${B.dolar(dg.baz)}; fiyat ${dg.iskonto >= 0 ? 'bunun ' + B.yuzde(dg.iskonto) + ' altında' : 'bunun ' + B.yuzde(-dg.iskonto) + ' üstünde'}.` : ''}</p>
        <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;font-size:13px">
          ${(d.bayraklar || []).length ? `<span class="cip kotu">${d.bayraklar.length} kırmızı bayrak</span>` : '<span class="cip iyi">Kırmızı bayrak yok</span>'}
          ${d.insider && (d.insider.alim_usd || d.insider.satim_usd) ? `<span class="cip ${d.insider.alim_usd > d.insider.satim_usd ? 'iyi' : ''}">Insider: ${d.insider.alim_usd > d.insider.satim_usd ? 'net alım' : 'net satış'}</span>` : ''}
          ${d.carpanlar && d.carpanlar.fk ? `<span class="cip">F/K ${B.sayi(d.carpanlar.fk, 1)}</span>` : ''}
          <span style="margin-left:auto;font-weight:600;color:var(--accent)">Tamamını oku →</span></div></a>
      <section class="kart k3" id="sebep-kap" aria-label="Sebebini araştır" style="display:none"></section>
      ${degerBolumu(d)}
      ${donemselBolum(d)}
      <section class="kart k3" aria-label="Finansal grafikler" id="finansal"><div class="yukleniyor">Finansallar yükleniyor…</div></section>
      <section class="kart k3" aria-label="Gelir kaynakları" id="segment"></section>
      <section class="kart k3" aria-label="Karşılaştırmalı grafikler" id="kars"></section>
      <section class="kart k3" aria-label="Yönetimin hedefi ve gerçekleşen" id="ai-hedef" style="display:none"></section>
      <div class="satir">${skorBolumu(d)}${yonetimBolumu(d)}</div>
      ${beyanBolumu(d)}
      <section class="kart k3" aria-label="Yerel model notu" id="model-notu"><h2 class="h2">Son bilançodan model notu</h2><div class="yukleniyor">Yükleniyor…</div></section>
      <section class="kart k3" aria-label="Haberler" id="haberler" style="display:none"></section>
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
    aiCiz(el, d);
  }

  // ------------------------------------------------------------------ Aşama 2: yerel model bölümleri
  const TON = { olumlu: ['iyi', 'Olumlu'], notr: ['', 'Nötr'], temkinli: ['uyari', 'Temkinli'], olumsuz: ['kotu', 'Olumsuz'] };
  const SONUC = { tuttu: ['iyi-r', 'Tuttu'], asti: ['iyi-r', 'Aştı'], kacirdi: ['kotu-r', 'Kaçırdı'], bekliyor: ['soluk', 'Dönem bitmedi'],
    olculemez: ['soluk', 'Ölçülemez'], guncelleme_tuttu: ['soluk', 'Güncelleme · tuttu'], guncelleme_asti: ['soluk', 'Güncelleme · aştı'], guncelleme_kacirdi: ['soluk', 'Güncelleme · kaçırdı'] };
  const METRIK = { gelir: 'Gelir', gelir_buyume: 'Gelir büyümesi', hisse_basi_kazanc: 'Hisse başı kazanç', faaliyet_marji: 'Faaliyet marjı',
    brut_marj: 'Brüt marj', faaliyet_kari: 'Faaliyet kârı', serbest_nakit_akisi: 'Serbest nakit akışı', yatirim_harcamasi: 'Yatırım harcaması', diger: 'Diğer' };
  const FORM_AD = { '10-K': 'Yıllık rapor', '10-Q': 'Çeyrek raporu', '8-K': 'Sonuç bülteni', '10-KT': 'Geçiş raporu', '20-F': 'Yıllık rapor (20-F)', '40-F': 'Yıllık rapor (40-F)', '6-K': 'Sonuç bülteni (6-K)' };

  function hedefDeger(h, v) {
    if (v == null) return '—';
    if (h.birim === 'yuzde') return '%' + B.sayi(v, 1);
    if (h.birim === 'hisse_basi_usd') return B.dolar(v);
    return B.buyuk(v);
  }
  function donemAd(h) { return h.mali_yil ? (h.ceyrek ? `MY${h.mali_yil} Ç${h.ceyrek}` : `MY${h.mali_yil}`) : '—'; }

  async function aiCiz(el, d) {
    let ai = null;
    try { ai = await V.sirketAI(d.t); } catch (e) { ai = null; }
    const yerel = V.yerelMi;
    const notu = el.querySelector('#model-notu'), karneK = el.querySelector('#karne-kap');
    const bekleyen = (ai && ai.bekleyen) || {};
    // özet kartı
    const od = el.querySelector('#ozet-durum'), op = el.querySelector('#ozet-p');
    if (ai && ai.profil && ai.profil.ne_yapar && op) op.textContent = ai.profil.ne_yapar.split(/(?<=\.)\s+/).slice(0, 2).join(' ');
    if (od) od.textContent = ai && ai.not ? `Tanıtım notu hazır · ${B.sayi(ai.not.kelime)} kelime` : bekleyen.ai_not ? 'Tanıtım notu yazılıyor…' : 'Tanıtım notu henüz yazılmadı';
    // sebebini araştır
    const sb = el.querySelector('#sebep-d');
    if (sb) {
      if (bekleyen.ai_sebep) { sb.disabled = true; sb.textContent = 'Araştırılıyor…'; }
      sb.addEventListener('click', async () => {
        const r = await V.sebepAra(d.t); sb.disabled = true; sb.textContent = 'Araştırılıyor…';
        B.toast(r.model_acik ? 'Model sebebi araştırıyor; sonuç birkaç dakika içinde burada' : 'Model kapalı: iş kuyrukta bekliyor', 6000);
        bekle(el, d, 'ai_sebep');
      });
    }
    sebepCiz(el, ai);
    if (!ai) {
      notu.innerHTML = '<h2 class="h2">Son bilançodan model notu</h2><div class="not izlenmeli">Model notu yok.</div>';
      karneK.innerHTML = '<div class="not izlenmeli">Söz tutma karnesi yok.</div>'; return;
    }
    // yönetim karnesi
    const k = ai.karne, olculen = (ai.hedefler || []).filter(h => ['tuttu', 'asti', 'kacirdi'].includes(h.sonuc));
    karneK.innerHTML = k && k.olculen ? `<div style="display:flex;flex-wrap:wrap;align-items:baseline;gap:14px">
        <span class="num ${k.oran >= 0.7 ? 'iyi-r' : k.oran >= 0.45 ? '' : 'kotu-r'}" style="font-size:40px">%${B.sayi(k.oran * 100, 0)}</span>
        <span class="soluk" style="font-size:14px">${B.esc(k.ozet)}</span></div>
      <div class="aciklama" style="margin-top:8px">Yönetimin ölçülebilir hedefleri (yıllık ve çeyreklik) gerçekleşen SEC verisiyle algoritma tarafından karşılaştırılır. Aynı dönem için sonradan güncellenen hedefler ayrıca sayılmaz.${k.olculen < 3 ? ' Örnek az: skora henüz katılmıyor.' : ''}</div>`
      : `<div class="not izlenmeli">${(ai.belgeler || {}).okundu ? 'Ölçülebilir, dönemi bitmiş bir hedef henüz yok.' : 'Yönetim metinleri henüz okunmadı; ilk okuma sırası gelince dolacak.'}</div>`;
    // model notu
    const ok = ai.okumalar || [];
    const son = ok[0];
    const madde = (baslik, liste, fn) => liste && liste.length ? `<div style="margin-top:16px"><div style="font-size:12px;font-weight:600;color:var(--muted);letter-spacing:.06em">${baslik}</div>
      <ul style="margin:8px 0 0;padding-left:18px;display:flex;flex-direction:column;gap:8px;font-size:14px;line-height:1.55">${liste.map(fn).join('')}</ul></div>` : '';
    const alinti = (a) => a ? `<div class="soluk serif" style="font-size:13px;margin-top:2px">“${B.esc(a)}”</div>` : '';
    notu.innerHTML = `<div class="ust" style="align-items:baseline"><h2 class="h2">Son bilançodan model notu</h2><span class="alt-yazi" style="font-size:12px">Qwen4-35B-A3B · yerel${son ? ' · ' + B.esc(FORM_AD[son.form] || son.form) + ' ' + B.tarih(son.filed) : ''}</span></div>
      ${son ? `<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center"><span class="cip ${(TON[son.ton] || ['', ''])[0]}">${(TON[son.ton] || ['', son.ton])[1]}</span>
          <span class="soluk" style="font-size:12px">${B.sayi((ai.belgeler || {}).okundu || 0)} belge okundu</span>
          ${yerel ? `<button type="button" class="dugme" id="yeniden-oku-d" style="margin-left:auto;font-size:12px;padding:4px 10px" title="Bu şirketin tüm belgeleri ve profili güncel okuma kurallarıyla yeniden okunur (model zamanı harcar)">${bekleyen.ai_sirket ? 'Okuma sırada…' : 'Yeniden oku'}</button>` : ''}</div>
        <p style="margin:12px 0 0;max-width:860px;font-size:15px;line-height:1.65">${B.esc(son.ozet || '')}</p>
        ${madde('YÖNETİMİN HEDEFLERİ', son.hedefler, h => `<li><b>${B.esc(METRIK[h.metrik] || h.metrik)}</b> · ${B.esc(h.aciklama)}${alinti(h.alinti)}</li>`)}
        ${madde('YENİ YA DA AĞIRLAŞAN RİSKLER', son.yeni_riskler, r => `<li><b>${B.esc(r.baslik)}</b>${r.onem === 'yuksek' ? ' <span class="cip kotu" style="font-size:11px;padding:2px 8px">yüksek</span>' : ''} · ${B.esc(r.aciklama)}${alinti(r.alinti)}</li>`)}
        ${madde('YÖNETİMİN BEYANLARI', son.beyanlar, b => `<li><b>${B.esc(b.kim)}</b> · ${B.esc(b.konu)}: ${B.esc(b.ifade)}${alinti(b.alinti)}</li>`)}
        ${madde('DİKKAT', son.dikkat, x => `<li class="kotu-r">${B.esc(x.aciklama)}${alinti(x.alinti)}</li>`)}
        ${ok.length > 1 ? `<details style="margin-top:18px"><summary style="cursor:pointer;font-size:13px;color:var(--muted)">Önceki ${ok.length - 1} okuma</summary>
          ${ok.slice(1).map(o => `<div style="padding:12px 0;border-top:1px solid var(--line);font-size:14px;line-height:1.55"><div class="soluk" style="font-size:12px">${B.esc(FORM_AD[o.form] || o.form)} · ${B.tarih(o.filed)} · ${(TON[o.ton] || ['', o.ton])[1]}</div>${B.esc(o.ozet || '')}</div>`).join('')}</details>` : ''}
        <div class="aciklama" style="margin-top:14px">Model yalnızca metni okur; her madde belgeden birebir alıntıyla gelir, alıntısı belgede bulunamayan madde atılır. Rakamlar ve değerleme algoritmanındır.</div>`
      : `<div class="not izlenmeli">${ai.model_acik === false && yerel ? 'Model kapalı. ' : ''}Bu şirketin yönetim metinleri henüz okunmadı.${bekleyen.ai_sirket ? ' Okuma sırada.' : ''}</div>`}
      ${f_dusus(d) ? `<div class="not izlenmeli" style="margin-top:16px">Fiyattaki düşüş son bilançodan sonra oldu. Sebebi henüz değerlemeye yansımamış olabilir.${yerel ? ' "Sebebini araştır" ile yerel modele baktırabilirsiniz.' : ''}</div>` : ''}`;
    const yb = notu.querySelector('#yeniden-oku-d');
    if (yb) {
      if (bekleyen.ai_sirket) yb.disabled = true;
      yb.onclick = async () => {
        if (!confirm(`${d.t} için tüm belgeler yeniden okunsun mu? Model zamanı harcar (belge başına ~1 dk).`)) return;
        yb.disabled = true;
        const r = await V.yenidenOku(d.t);
        yb.textContent = 'Okuma sırada…';
        B.toast((r.sonuc || '') + (r.model_acik ? '' : ' · model kapalı, iş kuyrukta bekliyor'), 6000);
      };
    }
    // 9. karşılaştırma: yönetimin hedefi ↔ gerçekleşen
    const hk = el.querySelector('#ai-hedef');
    const gosterilen = olculen.concat((ai.hedefler || []).filter(h => h.sonuc === 'bekliyor')).slice(0, 14);
    if (gosterilen.length) {
      hk.style.display = '';
      hk.innerHTML = `<h2 class="h2" style="margin-bottom:4px">Yönetimin hedefi ↔ gerçekleşen</h2>
        <div class="alt-yazi" style="margin-bottom:16px">Hedef aralığı (çizgi) ve gerçekleşen (nokta). Söylenene değil, yapılana bakılır.</div>
        <div style="display:flex;flex-direction:column;gap:14px">${gosterilen.map(h => {
          const lo = Math.min(h.alt ?? h.ust, h.gerceklesen ?? Infinity), hi = Math.max(h.ust ?? h.alt, h.gerceklesen ?? -Infinity);
          const pad = (hi - lo) * 0.25 || Math.abs(hi) * 0.05 || 1, a = lo - pad, b = hi + pad;
          const P = v => ((v - a) / (b - a) * 100).toFixed(1);
          const [sinif, ad] = SONUC[h.sonuc] || ['soluk', h.sonuc];
          return `<div style="display:grid;grid-template-columns:minmax(160px,1.2fr) 2fr auto;gap:14px;align-items:center;font-size:13px">
            <div><b>${B.esc(METRIK[h.metrik] || h.metrik)}</b> · ${donemAd(h)}<div class="soluk" style="font-size:12px">verildi ${B.tarih(h.filed)}</div></div>
            <div style="position:relative;height:18px"><div style="position:absolute;left:0;right:0;top:8px;height:2px;background:var(--line)"></div>
              <div style="position:absolute;left:${P(h.alt ?? h.ust)}%;width:${Math.max(0.8, P(h.ust ?? h.alt) - P(h.alt ?? h.ust))}%;top:5px;height:8px;border-radius:4px;background:var(--accent);opacity:.55"></div>
              ${h.gerceklesen != null ? `<div title="Gerçekleşen ${hedefDeger(h, h.gerceklesen)}" style="position:absolute;left:calc(${P(h.gerceklesen)}% - 6px);top:3px;width:12px;height:12px;border-radius:50%;background:${sinif === 'kotu-r' ? 'var(--bad)' : 'var(--good)'}"></div>` : ''}</div>
            <div class="num" style="text-align:right"><span class="${sinif}">${ad}</span><div class="soluk" style="font-size:12px">${hedefDeger(h, h.alt)}${h.ust != null && h.ust !== h.alt ? '–' + hedefDeger(h, h.ust) : ''} → ${hedefDeger(h, h.gerceklesen)}</div></div></div>`;
        }).join('')}</div>`;
    }
    // haberler
    const hb = el.querySelector('#haberler');
    if ((ai.haberler || []).length) {
      hb.style.display = '';
      hb.innerHTML = `<div class="ust" style="align-items:baseline"><h2 class="h2">Haberler</h2><span class="alt-yazi" style="font-size:12px">GDELT · yalnızca adaylar · doğrulanmamış üçüncü taraf içeriği</span></div>
        ${ai.haber_ozet ? `<p style="margin:0 0 12px;font-size:14px;line-height:1.6">${B.esc(ai.haber_ozet.ozet)}</p>` : ''}
        ${ai.haberler.map(h => `<div style="padding:10px 0;border-top:1px solid var(--line);font-size:14px"><a href="${B.esc(h.url)}" target="_blank" rel="noopener noreferrer">${B.esc(h.baslik)}</a>
          <div class="soluk" style="font-size:12px;margin-top:2px">${B.esc(h.kaynak || '')} · ${B.tarih((h.tarih || '').slice(0, 10))}${h.onem ? ' · önem: ' + B.esc(h.onem) : ''}${h.ton ? ' · ' + B.esc(h.ton) : ''}</div>
          ${h.ozet ? `<div style="font-size:13px;margin-top:4px">${B.esc(h.ozet)}</div>` : ''}</div>`).join('')}`;
    }
  }

  function f_dusus(d) { const f = d.fiyat || {}; return f.haftalik != null && f.haftalik <= -0.1; }

  function sebepCiz(el, ai) {
    const k = el.querySelector('#sebep-kap');
    const s = ai && ai.sebep;
    if (!s || !s.sonuc) { k.style.display = 'none'; return; }
    const r = s.sonuc;
    k.style.display = '';
    k.innerHTML = `<div class="ust" style="align-items:baseline"><h2 class="h2">Sebebini araştır</h2><span class="alt-yazi" style="font-size:12px">yerel model · ${B.saat(s.zaman)}</span></div>
      <p style="margin:0;max-width:860px;font-size:15px;line-height:1.65">${B.esc(r.ozet || '')}</p>
      ${(r.olasi_sebepler || []).length ? `<ul style="margin:12px 0 0;padding-left:18px;font-size:14px;line-height:1.55">${r.olasi_sebepler.map(x => `<li>${B.esc(x.sebep)} <span class="soluk">(${B.esc(x.kaynak)} · güven: ${B.esc(x.guven)})</span></li>`).join('')}</ul>` : ''}
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:12px"><span class="cip ${r.kalici_mi === 'kalici' ? 'kotu' : r.kalici_mi === 'gecici' ? 'iyi' : ''}">${r.kalici_mi === 'kalici' ? 'Kalıcı olabilir' : r.kalici_mi === 'gecici' ? 'Geçici görünüyor' : 'Belirsiz'}</span></div>
      ${r.degerlemeye_etkisi ? `<div class="not izlenmeli" style="margin-top:12px">${B.esc(r.degerlemeye_etkisi)}</div>` : ''}
      ${(s.haberler || []).length ? `<details style="margin-top:12px"><summary style="cursor:pointer;font-size:13px;color:var(--muted)">Bakılan ${s.haberler.length} haber</summary>${s.haberler.map(h => `<div style="font-size:13px;padding:6px 0;border-top:1px solid var(--line)">${B.esc(h.no)} · <a href="${B.esc(h.url)}" target="_blank" rel="noopener noreferrer">${B.esc(h.baslik)}</a> <span class="soluk">${B.esc(h.kaynak || '')}</span></div>`).join('')}</details>` : ''}`;
  }

  function bekle(el, d, tur) {
    let n = 0;
    const z = setInterval(async () => {
      n++;
      if (!el.isConnected || n > 120 || !location.hash.includes(d.t)) { clearInterval(z); return; }
      const ai = await V.sirketAI(d.t).catch(() => null);
      if (ai && !(ai.bekleyen || {})[tur]) { clearInterval(z); sirket(el, d.t); }
    }, 10000);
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
      <div id="karne-kap"><div class="soluk" style="font-size:13px">Söz tutma karnesi yükleniyor…</div></div>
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
  // Küçük, güvenli Markdown çevirici: önce kaçış, sonra yalnızca başlık, alıntı, liste, kalın, italik ve dipnot.
  function satirIci(t, renk) {
    return B.esc(t)
      .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
      .replace(/(^|[^*])\*([^*\s][^*]*?)\*/g, '$1<i>$2</i>')
      .replace(/\[(\d{1,2})\]/g, `<sup><a href="javascript:void 0" data-dn="$1" style="color:${renk.muted};text-decoration:none">[$1]</a></sup>`);
  }
  function md(metin, renk) {
    const satirlar = (metin || '').replace(/\r/g, '').split('\n');
    const out = [], basliklar = [];
    let liste = null, paragraf = [], alinti = [];
    const bosalt = () => {
      if (paragraf.length) { out.push(`<p>${satirIci(paragraf.join(' '), renk)}</p>`); paragraf = []; }
      if (liste) { out.push(`<${liste.tur}>${liste.ogeler.map(o => `<li>${satirIci(o, renk)}</li>`).join('')}</${liste.tur}>`); liste = null; }
      if (alinti.length) {
        const ic = alinti.join('\n');
        const kutu = /^\*\*kısaca\*\*/i.test(ic.trim());
        const govde = ic.split('\n').filter(x => x.trim()).map(x => `<p style="margin:.4em 0">${satirIci(x, renk)}</p>`).join('');
        out.push(kutu ? `<div id="b-kisaca" style="margin:36px 0;padding:22px 24px;border:1px solid ${renk.line};border-radius:14px">${govde}</div>`
          : `<blockquote style="margin:1.2em 0;padding:14px 18px;border-left:3px solid ${renk.muted};background:${renk.line}33;border-radius:0 10px 10px 0">${govde}</blockquote>`);
        alinti = [];
      }
    };
    for (const ham of satirlar) {
      const s = ham.trimEnd();
      let m;
      if (!s.trim()) { bosalt(); continue; }
      if (/^\s*([-*_])\1{2,}\s*$/.test(s)) { bosalt(); out.push(`<hr style="border:0;border-top:1px solid ${renk.line};margin:2em 0">`); continue; }
      if ((m = s.match(/^\s*>\s?(.*)$/))) { if (paragraf.length || liste) { const a = alinti; alinti = []; bosalt(); alinti = a; } alinti.push(m[1]); continue; }
      if (alinti.length) bosalt();
      if ((m = s.match(/^(#{1,3})\s+(.*)$/))) {
        bosalt();
        if (m[1].length === 1) continue;     // sayfanın kendi başlığı zaten var
        const id = 'b-' + basliklar.length;
        basliklar.push({ id, ad: m[2].replace(/\*\*/g, '') });
        out.push(m[1].length === 1 ? `<h1 id="${id}" style="font-size:34px;line-height:1.2;margin:.6em 0">${satirIci(m[2], renk)}</h1>`
          : `<h2 id="${id}" style="font-family:Inter,sans-serif;font-size:13px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;margin:2.6em 0 1em;color:${renk.muted}">${satirIci(m[2], renk)}</h2>`);
        continue;
      }
      if ((m = s.match(/^\s*(?:[-*•]|(\d+)[.)])\s+(.*)$/))) {
        const tur = m[1] ? 'ol' : 'ul';
        if (paragraf.length) { out.push(`<p>${satirIci(paragraf.join(' '), renk)}</p>`); paragraf = []; }
        if (!liste || liste.tur !== tur) { if (liste) bosalt(); liste = { tur, ogeler: [] }; }
        liste.ogeler.push(m[2]); continue;
      }
      if (liste) bosalt();
      paragraf.push(s.trim());
    }
    bosalt();
    return { html: out.join('\n'), basliklar };
  }

  async function rapor(el, t) {
    t = (t || '').toUpperCase();
    const [d, n] = await Promise.all([V.sirket(t).catch(() => ({ t })), V.not(t).catch(() => ({ t, yok: true }))]);
    let tema = 'kagit';
    try { tema = localStorage.getItem('terazi_okuma') || 'kagit'; } catch (e) {}
    const renk = tema === 'kagit' ? { bg: '#F7F3EA', fg: '#22201C', muted: '#6B655A', line: '#E4DCCB' } : { bg: '#0F1218', fg: '#D9DEE7', muted: '#8B95A6', line: '#252C3A' };
    const yerel = V.yerelMi;
    let govde, toc;
    if (n && !n.yok && n.metin) {
      // Modelin "## Kaynaklar" bölümü yerine kayıtlı kaynak listesi gösterilir (bağlantılar doğrulanmış)
      const metin = n.metin.replace(/\n#{1,3}\s*Kaynaklar[\s\S]*$/i, '');
      const r = md(metin, renk);
      const kaynak = (n.kaynaklar || []).map((k, i) => `<li id="k-${i + 1}" style="margin:.4em 0;font-size:15px"><a href="${B.esc(k.url)}" target="_blank" rel="noopener noreferrer" style="color:${renk.fg}">${B.esc(k.ad)}</a></li>`).join('');
      govde = `${r.html}<h2 id="b-kaynak" style="font-family:Inter,sans-serif;font-size:13px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;margin:2.6em 0 1em;color:${renk.muted}">Kaynaklar</h2><ol>${kaynak}</ol>
        <p style="font-family:Inter,sans-serif;font-size:13px;color:${renk.muted};margin-top:2em">${B.esc(n.model || 'Yerel model')} · ${B.saat(n.tarih)} · ${B.sayi(n.kelime)} kelime. Model metni okur ve yorumlar; değerleme rakamları algoritmanındır. Yatırım tavsiyesi değildir.</p>`;
      toc = (r.basliklar.some(b => b.id) ? '<div style="padding:6px 0"><a href="javascript:void 0" data-git="b-kisaca" style="color:inherit">Kısaca</a></div>' : '')
        + r.basliklar.map(b => `<div style="padding:6px 0"><a href="javascript:void 0" data-git="${b.id}" style="color:inherit">${B.esc(b.ad)}</a></div>`).join('')
        + '<div style="padding:6px 0"><a href="javascript:void 0" data-git="b-kaynak" style="color:inherit">Kaynaklar</a></div>';
    } else {
      govde = `<div style="margin:36px 0;padding:22px 24px;border:1px solid ${renk.line};border-radius:14px">
        <div style="font-family:Inter,sans-serif;font-size:12px;font-weight:600;letter-spacing:.12em;color:${renk.muted};margin-bottom:10px">KISACA</div>
        <p style="margin:0"><b>Bu not henüz yazılmadı.</b> ${yerel ? 'Yerel model notu 10-K\'nın 1, 1A ve 3. maddelerinden çıkardığı profil, okuduğu yönetim metinleri, söz tutma karnesi ve haberlerle yazar; yazım birkaç dakika sürer.' : 'Notlar yerel arayüzden istenir.'}</p>
        ${yerel ? `<button type="button" class="dugme ana" id="not-yaz" style="margin-top:16px">Tanıtım notunu yaz</button>` : ''}</div>`;
      toc = '';
    }
    el.innerHTML = `<div class="okuma-sayfa" style="margin:-28px -40px -48px;min-height:100vh;background:${renk.bg};color:${renk.fg}">
      <div class="okuma-ust" style="position:sticky;top:0;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;padding:14px 32px;background:${renk.bg};border-bottom:1px solid ${renk.line};font-size:13px;z-index:2">
        <a href="#/sirket/${B.esc(t)}" style="color:${renk.muted}">← ${B.esc(t)} detayı</a>
        <div style="display:flex;align-items:center;gap:8px"><span style="color:${renk.muted}">Okuma teması</span>
          <button type="button" class="hap" data-ot="kagit" style="color:${renk.fg};border-color:${renk.line};${tema === 'kagit' ? 'background:' + renk.line : ''}">Kâğıt</button>
          <button type="button" class="hap" data-ot="gece" style="color:${renk.fg};border-color:${renk.line};${tema === 'gece' ? 'background:' + renk.line : ''}">Gece</button>
          ${yerel && n && !n.yok ? `<button type="button" class="hap" id="not-yenile" style="color:${renk.fg};border-color:${renk.line}">Yeniden yaz</button>` : ''}
          <button type="button" class="hap" style="color:${renk.fg};border-color:${renk.line}" onclick="window.print()">PDF indir</button></div></div>
      <div style="display:flex;flex-wrap:wrap;justify-content:center;gap:56px;padding:64px 32px 120px">
        ${toc ? `<nav aria-label="İçindekiler" class="okuma-toc" style="flex:0 1 220px;font-size:13px;color:${renk.muted};position:sticky;top:80px;align-self:flex-start"><div style="font-size:11px;font-weight:600;letter-spacing:.12em;margin-bottom:8px">İÇİNDEKİLER</div>${toc}</nav>` : ''}
        <article class="okuma" style="flex:1 1 560px;max-width:720px">
          <div style="font-family:Inter,sans-serif;font-size:12px;letter-spacing:.12em;color:${renk.muted}">ŞİRKET TANITIM NOTU</div>
          <h1 style="font-size:40px;line-height:1.15;margin:12px 0 8px">${B.esc(d.a || (n && n.a) || t)}</h1>
          <div style="font-family:Inter,sans-serif;font-size:14px;color:${renk.muted}">${B.esc(t)} · ${B.esc(d.sektor || (n && n.sektor) || '')}${n && n.kelime ? ' · ~' + Math.max(1, Math.round(n.kelime / 200)) + ' dakika okuma' : ''}</div>
          ${govde}
        </article></div></div>`;
    el.querySelectorAll('[data-ot]').forEach(b => b.addEventListener('click', () => { try { localStorage.setItem('terazi_okuma', b.dataset.ot); } catch (e) {} rapor(el, t); }));
    el.querySelectorAll('[data-git]').forEach(a => a.addEventListener('click', () => { const h = el.querySelector('#' + a.dataset.git); if (h) h.scrollIntoView({ behavior: 'smooth', block: 'start' }); }));
    el.querySelectorAll('[data-dn]').forEach(a => a.addEventListener('click', () => { const h = el.querySelector('#k-' + a.dataset.dn); if (h) h.scrollIntoView({ behavior: 'smooth', block: 'center' }); }));
    const yaz = async () => {
      const r = await V.notYaz(t);
      B.toast(r.model_acik ? 'Not yazılıyor; birkaç dakika sürer, sayfa kendiliğinden yenilenecek' : 'Model kapalı: iş kuyrukta bekliyor', 7000);
      bekle(el, { t }, 'ai_not');
      const z = setInterval(async () => {
        if (!el.isConnected || !location.hash.startsWith('#/rapor/' + t)) { clearInterval(z); return; }
        const ai = await V.sirketAI(t).catch(() => null);
        if (ai && !(ai.bekleyen || {}).ai_not && ai.not) { clearInterval(z); rapor(el, t); }
      }, 10000);
    };
    const b1 = el.querySelector('#not-yaz'); if (b1) b1.addEventListener('click', yaz);
    const b2 = el.querySelector('#not-yenile'); if (b2) b2.addEventListener('click', () => { if (confirm('Not yeniden yazılsın mı? Mevcut not, yenisi bitince değişir.')) yaz(); });
  }

  window.Sirket = { sirket, rapor };
})();

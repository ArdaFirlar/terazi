/* Sayfalar: Pano, Harita, Fırsatlar ve tehlikeler, Portföy, İşler, Ayarlar, Makro ve Aşama 2 yer tutucuları */
(function () {
  const SEKTORLER = ['Teknoloji', 'Sağlık', 'Finans', 'Endüstriyel', 'Tüketici', 'Enerji', 'Malzeme', 'Gayrimenkul', 'Kamu hizmeti', 'İletişim'];
  const GRUPLAR = () => [
    ['SEKTÖR', 'sektor', ['Yetkinlik alanım', ...SEKTORLER]],
    ['PİYASA DEĞERİ', 'pd', ['Dev', 'Büyük', 'Orta', 'Küçük']],
    ['HARİTA BÖLGESİ', 'bolge', ['Alım', 'Spekülatif', 'Güvenli', 'Kaçın']],
    ['DEĞERLEME TÜRÜ', 'tur', ['Normal', 'Banka/sigorta', 'REIT', 'Emtia', 'Spekülatif']],
    ['KIRMIZI BAYRAK', 'bayrak', ['Gizle', 'Sadece bayraklılar']],
    ['MOAT', 'moat', ['Geniş', 'Dar', 'Yok']],
    ['YÖNETİM KARNESİ', 'karne', ['İyi (≥%70)', 'Orta', 'Zayıf']],
    ['INSIDER (12 AY)', 'ins', ['Net alım', 'Net satış']],
    ['TEMETTÜ', 'dt', ['Temettü ya da geri alım']],
    ['GÜNCELLİK', 'guncel', ['Son 30 günde bilanço', 'Yeni fırsat (7 gün)', 'Rapor var']],
    ...(V.yerelMi ? [['LİSTELER', 'liste', ['Portföyüm', 'İzleme listem']]] : []),
  ];

  function eslesir(n, sel, yetkinlik) {
    for (const [kod, set] of Object.entries(sel)) {
      if (!set || !set.size) continue;
      let ok = false;
      for (const s of set) {
        switch (kod) {
          case 'sektor': ok = s === 'Yetkinlik alanım' ? yetkinlik.includes(n.s) : n.s === s; break;
          case 'pd': ok = s === 'Dev' ? n.m >= 2e11 : s === 'Büyük' ? (n.m >= 1e10 && n.m < 2e11) : s === 'Orta' ? (n.m >= 2e9 && n.m < 1e10) : n.m < 2e9; break;
          case 'bolge': ok = s === 'Alım' ? (n.x > 0 && n.y > 0) : s === 'Spekülatif' ? (n.x <= 0 && n.y > 0) : s === 'Güvenli' ? (n.x > 0 && n.y <= 0) : (n.x <= 0 && n.y <= 0); break;
          case 'tur': ok = s === 'Spekülatif' ? !!n.sp : (n.tur === s && !n.sp); break;
          case 'bayrak': ok = s === 'Gizle' ? !n.k : n.k > 0; break;
          case 'ins': ok = s === 'Net alım' ? n.ins > 0 : n.ins < 0; break;
          case 'dt': ok = !!n.dt; break;
          case 'guncel': ok = s === 'Son 30 günde bilanço' ? !!n.b30 : s === 'Yeni fırsat (7 gün)' ? !!n.f7 : !!n.r; break;
          case 'moat': ok = n.mo === ({ 'Geniş': 'genis', 'Dar': 'dar', 'Yok': 'yok' })[s]; break;
          case 'karne': ok = n.kr === ({ 'İyi (≥%70)': 'iyi', 'Orta': 'orta', 'Zayıf': 'zayif' })[s]; break;
          case 'liste': ok = s === 'Portföyüm' ? !!n.pf : !!n.iz_l; break;
          default: ok = true;
        }
        if (ok) break;
      }
      if (!ok) return false;
    }
    return true;
  }

  // ------------------------------------------------------------------ harita bölümü
  async function haritaBolumu(kok, buyuk) {
    const durum = { izler: true, pf: false, filtre: false, sel: {}, yetkinlik: [] };
    try { Object.assign(durum, JSON.parse(localStorage.getItem('terazi_harita') || '{}')); } catch (e) {}
    for (const k in durum.sel) durum.sel[k] = new Set(durum.sel[k]);
    if (V.yerelMi) { try { durum.yetkinlik = (await V.ayarlar()).ayarlar.yetkinlik_alanim || []; } catch (e) {} }
    kok.innerHTML = `
      <div class="ust" style="margin-bottom:16px">
        <div><h2 class="h2" style="margin:0;font-size:20px">Fırsat haritası</h2><div class="alt-yazi hb-alt" style="margin-top:2px"></div></div>
        <div style="display:flex;flex-wrap:wrap;gap:8px">
          <button type="button" class="hap hb-iz">Hareket izleri</button>
          ${V.yerelMi ? '<button type="button" class="hap hb-pf">Sadece portföyüm</button>' : ''}
          <button type="button" class="hap vurgu hb-f">Filtreler</button>
        </div>
      </div>
      <div class="hb-panel"></div>
      <div class="harita-kap ${buyuk ? 'buyuk' : ''}"></div>
      <div style="display:flex;justify-content:space-between;margin-top:10px;font-size:12px;color:var(--muted)"><span>← Riskli</span><span>Güvenlik →</span></div>
      <div style="display:flex;flex-wrap:wrap;gap:18px;margin-top:12px;font-size:12px;color:var(--muted)">
        <span class="hb-dikey">Dikey: beklenen yıllık getiri (hedef reel getiriye göre)</span><span>Nokta boyu: piyasa değeri</span>${V.yerelMi ? '<span>Halka: portföyünde</span>' : ''}
      </div>`;
    const h = new Harita(kok.querySelector('.harita-kap'), { izler: durum.izler });
    let veri = { noktalar: [] };
    const kaydet = () => {
      const s = {}; for (const k in durum.sel) s[k] = [...durum.sel[k]];
      try { localStorage.setItem('terazi_harita', JSON.stringify({ izler: durum.izler, pf: durum.pf, filtre: durum.filtre, sel: s })); } catch (e) {}
    };
    const filtreSayisi = () => Object.values(durum.sel).reduce((t, s) => t + (s ? s.size : 0), 0);
    const uygula = () => {
      let n = veri.noktalar.filter(p => eslesir(p, durum.sel, durum.yetkinlik));
      if (durum.pf) n = n.filter(p => p.pf);
      h.veri(n); h.secenek({ izler: durum.izler });
      kok.querySelector('.hb-alt').textContent = `${B.sayi(n.length)} / ${B.sayi(veri.noktalar.length)} şirket · ${veri.tarih ? 'değerleme ' + B.saat(veri.tarih) : 'veri bekleniyor'}`;
      kok.querySelector('.hb-f').textContent = 'Filtreler' + (filtreSayisi() ? ' · ' + filtreSayisi() : '');
      kok.querySelector('.hb-iz').classList.toggle('acik', durum.izler);
      const pfb = kok.querySelector('.hb-pf'); if (pfb) pfb.classList.toggle('acik', durum.pf);
      const say = kok.querySelector('.hb-say'); if (say) say.innerHTML = `Gösterilen: <b style="color:var(--text)">${B.sayi(n.length)}</b> / ${B.sayi(veri.noktalar.length)} şirket`;
      kaydet();
    };
    const panelCiz = async () => {
      const p = kok.querySelector('.hb-panel');
      kok.querySelector('.hb-f').classList.toggle('acik', durum.filtre);
      if (!durum.filtre) { p.innerHTML = ''; return; }
      const kayitli = await V.filtreler().catch(() => []);
      p.innerHTML = `<div class="filtreler">
        ${kayitli.length ? `<div class="tam" style="grid-column:1/-1"><div class="fb">KAYITLI FİLTRELER</div><div class="fs">${kayitli.map(k => `<button type="button" data-kayitli='${B.esc(JSON.stringify(k.secimler))}'>${B.esc(k.ad)}</button>`).join('')}</div></div>` : ''}
        ${GRUPLAR().map(([baslik, kod, sec, kapali]) => `<div><div class="fb">${baslik}</div><div class="fs">
          ${sec.map(s => {
            const dis = kapali || (s === 'Yetkinlik alanım' && !durum.yetkinlik.length && V.yerelMi);
            const on = durum.sel[kod] && durum.sel[kod].has(s);
            return `<button type="button" class="${on ? 'sec' : ''}" data-kod="${kod}" data-s="${B.esc(s)}" ${dis ? `disabled title="${B.esc(kapali || (s === 'Rapor var' ? 'Aşama 2: tanıtım notları' : 'Ayarlar\'dan yetkinlik alanını seçin'))}"` : ''}>${B.esc(s)}</button>`;
          }).join('')}</div></div>`).join('')}
        <div class="alt-s"><span class="soluk hb-say"></span>
          <div style="display:flex;gap:8px"><button type="button" class="dugme kucuk hb-temizle">Temizle</button>
          <button type="button" class="dugme kucuk hb-kaydet">Filtreyi kaydet</button></div></div></div>`;
      p.querySelectorAll('button[data-kod]').forEach(b => b.addEventListener('click', () => {
        const k = b.dataset.kod, s = b.dataset.s;
        durum.sel[k] = durum.sel[k] || new Set();
        durum.sel[k].has(s) ? durum.sel[k].delete(s) : durum.sel[k].add(s);
        b.classList.toggle('sec'); uygula();
      }));
      p.querySelectorAll('button[data-kayitli]').forEach(b => b.addEventListener('click', () => {
        const s = JSON.parse(b.dataset.kayitli); durum.sel = {};
        for (const k in s) durum.sel[k] = new Set(s[k]);
        panelCiz(); uygula();
      }));
      p.querySelector('.hb-temizle').addEventListener('click', () => { durum.sel = {}; panelCiz(); uygula(); });
      p.querySelector('.hb-kaydet').addEventListener('click', async () => {
        const ad = prompt('Filtre setinin adı:'); if (!ad) return;
        const s = {}; for (const k in durum.sel) s[k] = [...durum.sel[k]];
        await V.filtreKaydet(ad, s); B.toast('Filtre kaydedildi'); panelCiz();
      });
      uygula();
    };
    kok.querySelector('.hb-iz').addEventListener('click', () => { durum.izler = !durum.izler; uygula(); });
    const pfb = kok.querySelector('.hb-pf'); if (pfb) pfb.addEventListener('click', () => { durum.pf = !durum.pf; uygula(); });
    kok.querySelector('.hb-f').addEventListener('click', () => { durum.filtre = !durum.filtre; panelCiz(); kaydet(); });
    try {
      veri = await V.harita();
      if (veri.hedef_reel != null) kok.querySelector('.hb-dikey').textContent = `Dikey: beklenen yıllık getiri (hedef ${B.yuzde(veri.hedef_reel)} reel'e göre)`;
    } catch (e) { veri = { noktalar: [] }; }
    if (!veri.noktalar.length) kok.querySelector('.hb-alt').textContent = 'Henüz değerlenmiş şirket yok: ilk veri indirmesi sürüyor (İşler ekranından izleyin).';
    await panelCiz(); uygula();
    return h;
  }

  // ------------------------------------------------------------------ Pano
  async function pano(el) {
    const [d, bil, top] = await Promise.all([V.durum().catch(() => ({})), V.bildirimler().catch(() => []), V.firsatlar('firsat').catch(() => [])]);
    let pf = null;
    if (V.yerelMi) pf = await V.portfoy().catch(() => null);
    const bugun = new Date().toLocaleDateString('tr-TR', { weekday: 'long', day: 'numeric', month: 'long' });
    const alim = d.alim_bolgesi != null ? d.alim_bolgesi : top.filter(x => x.x > 0 && x.y > 0).length;
    const kpi = V.yerelMi ? `
      <div class="kart"><div class="e">Portföy (USD)</div><div class="d num">${pf && pf.toplam_usd ? B.dolar(pf.toplam_usd, 0) : '$—'}</div>
        <div class="a num ${pf && pf.maliyet_usd ? B.renk(pf.toplam_usd - pf.maliyet_usd) : ''}">${pf && pf.maliyet_usd ? (pf.toplam_usd >= pf.maliyet_usd ? '▲ ' : '▼ ') + B.yuzde(pf.toplam_usd / pf.maliyet_usd - 1, 1) + ' maliyete göre' : 'işlem ekleyin'}</div></div>
      <div class="kart"><div class="e">Portföy (gram altın)</div><div class="d num">${pf && pf.toplam_gram ? B.sayi(pf.toplam_gram, 0) + ' g' : '— g'}</div>
        <div class="a num ${pf && pf.maliyet_gram ? B.renk(pf.toplam_gram - pf.maliyet_gram) : ''}">${pf && pf.maliyet_gram ? (pf.toplam_gram >= pf.maliyet_gram ? '▲ ' : '▼ ') + 'altına göre ' + B.yuzde(pf.toplam_gram / pf.maliyet_gram - 1, 1) : (pf && pf.gram_altin_usd ? 'gram ' + B.dolar(pf.gram_altin_usd) : 'altın fiyatı bekleniyor')}</div></div>`
      : `<div class="kart"><div class="e">Taranan şirket</div><div class="d num">${B.sayi(d.sirket_sayisi)}</div><div class="a">ABD · OTC ve penny hariç</div></div>
      <div class="kart"><div class="e">Son fiyat kontrolü</div><div class="d num" style="font-size:22px">${B.saat(d.son_fiyat_kontrol)}</div><div class="a">yayın: ${B.saat(d.yayin_zamani)}</div></div>`;
    el.innerHTML = `<div class="sayfa">
      <div class="ust"><div class="alt-yazi">${bugun} · son fiyat kontrolü ${B.saat(d.son_fiyat_kontrol)}</div>${aramaKutusu()}</div>
      <div class="kpi">${kpi}
        <div class="kart"><div class="e">Alım bölgesinde</div><div class="d num">${B.sayi(alim)} şirket</div><div class="a">güvenlik ve getiri pozitif</div></div>
        <div class="kart"><div class="e">Kuyruktaki iş</div><div class="d num">${B.sayi(d.kuyruk_bekleyen)}</div><div class="a ${d.kuyruk_hata ? 'kotu-r' : 'soluk'}">${d.kuyruk_hata ? d.kuyruk_hata + ' iş hata verdi' : 'bilanço okuma Aşama 2\'de'}</div></div>
      </div>
      <div class="satir">
        <section class="kart" aria-label="Fırsat haritası" style="flex:999 1 560px" id="pano-harita"></section>
        <div style="flex:1 1 320px;min-width:0;display:flex;flex-direction:column;gap:24px">
          <section class="kart k2" aria-label="Bildirimler"><h2 class="h2" style="margin-bottom:14px">Bugünün bildirimleri</h2>
            <div style="display:flex;flex-direction:column;gap:12px">${bil.length ? bil.slice(0, 6).map(bildirimKarti).join('') : '<div class="soluk" style="font-size:13px">Bildirim yok.</div>'}</div></section>
          <section class="kart k2" aria-label="En iyi fırsatlar">
            <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:10px"><h2 class="h2" style="margin:0">En iyi fırsatlar</h2><a href="#/firsatlar" style="font-size:13px">Tümü</a></div>
            ${top.slice(0, 6).map(r => `<a class="sira" href="#/sirket/${r.t}"><span class="num soluk">${r.sira}</span><div style="min-width:0"><b>${B.esc(r.t)}</b> <span class="soluk">${B.esc(r.s || '')}</span></div><span class="num iyi-r">${B.isaretli(r.skor)}</span></a>`).join('') || '<div class="soluk" style="font-size:13px">Veri bekleniyor.</div>'}
          </section>
        </div>
      </div></div>`;
    aramaBagla(el);
    return haritaBolumu(el.querySelector('#pano-harita'), false);
  }

  function bildirimKarti(b) {
    const tur = { firsat: ['Fırsat', 'iyi-r'], portfoy: ['Portföy', 'kotu-r'], hatirlatma: ['Hatırlatma', 'uyari-r'], sistem: ['Sistem', 'uyari-r'] }[b.tur] || ['', 'soluk'];
    return `<div class="bil"><div class="u"><b>${B.esc(b.baslik)}</b><span class="${tur[1]}">${tur[0]}</span></div>
      <div class="m">${B.esc(b.metin)}</div>
      ${b.ticker ? `<a href="#/sirket/${B.esc(b.ticker)}">${b.tur === 'firsat' ? 'Detayı aç →' : 'Detayı aç →'}</a>` : ''}</div>`;
  }

  function aramaKutusu() {
    return `<label class="ara"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="7" cy="7" r="5" stroke="currentColor" stroke-width="1.5" style="color:var(--muted)"/><path d="M11 11l3 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" style="color:var(--muted)"/></svg>
      <span class="gizli">Şirket ara</span><input type="search" placeholder="Şirket adı ya da ticker" autocomplete="off"><div class="ara-sonuc" hidden></div></label>`;
  }

  function aramaBagla(el) {
    const kutu = el.querySelector('.ara'); if (!kutu) return;
    const inp = kutu.querySelector('input'), son = kutu.querySelector('.ara-sonuc');
    let zaman, sec = -1, liste = [];
    const ciz = () => {
      son.hidden = !liste.length;
      son.innerHTML = liste.map((r, i) => `<a href="#/sirket/${r.t}" class="${i === sec ? 'sec' : ''}"><span><b>${B.esc(r.t)}</b> <span class="soluk">${B.esc(r.a || '')}</span></span><span class="soluk">${B.esc(r.g || '')}</span></a>`).join('');
    };
    inp.addEventListener('input', () => {
      clearTimeout(zaman);
      zaman = setTimeout(async () => { liste = inp.value.trim() ? await V.ara(inp.value.trim()).catch(() => []) : []; sec = -1; ciz(); }, 150);
    });
    inp.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { sec = Math.min(liste.length - 1, sec + 1); ciz(); e.preventDefault(); }
      if (e.key === 'ArrowUp') { sec = Math.max(0, sec - 1); ciz(); e.preventDefault(); }
      if (e.key === 'Enter' && liste.length) { location.hash = '#/sirket/' + liste[Math.max(0, sec)].t; }
      if (e.key === 'Escape') { liste = []; ciz(); }
    });
    inp.addEventListener('blur', () => setTimeout(() => { son.hidden = true; }, 200));
  }

  // ------------------------------------------------------------------ Harita (tam ekran)
  async function harita(el) {
    el.innerHTML = `<div class="sayfa"><section class="kart" id="tam-harita"></section></div>`;
    return haritaBolumu(el.querySelector('#tam-harita'), true);
  }

  // ------------------------------------------------------------------ Fırsatlar ve tehlikeler
  async function firsatlar(el, parametre) {
    const tur = parametre === 'tehlike' ? 'tehlike' : 'firsat';
    const liste = await V.firsatlar(tur).catch(() => []);
    el.innerHTML = `<div class="sayfa dar">
      <div class="ust"><div><h1 class="baslik">Fırsatlar ve tehlikeler</h1><div class="alt-yazi" style="margin-top:4px">Fırsatlar fırsat değerine, tehlikeler tehlikesine göre sıralı. Sinyaller tavsiye değildir.</div></div>
        <div class="grup"><button type="button" class="${tur === 'firsat' ? 'sec' : ''}" onclick="location.hash='#/firsatlar'">Fırsatlar</button><button type="button" class="${tur === 'tehlike' ? 'sec' : ''}" onclick="location.hash='#/firsatlar/tehlike'">Tehlikeler</button></div></div>
      <section class="kart kaydir"><table class="tablo"><thead><tr><th>#</th><th>Şirket</th><th>Sektör</th><th class="s">Güvenlik</th><th class="s">Getiri</th><th class="s">İskonto</th><th class="s">Fiyat</th><th class="s">Baz değer</th><th>Sinyal</th><th class="gizle-mobil">Bayrak</th></tr></thead>
      <tbody>${liste.map(r => `<tr class="tik" onclick="location.hash='#/sirket/${r.t}'"><td class="num soluk">${r.sira}</td><td><b>${B.esc(r.t)}</b> <span class="soluk">${B.esc((r.a || '').slice(0, 28))}</span></td>
        <td class="soluk">${B.esc(r.s || '')}</td><td class="s num ${B.renk(r.x)}">${B.isaretli(r.x)}</td><td class="s num ${B.renk(r.y)}">${B.isaretli(r.y)}</td>
        <td class="s num">${B.yuzde(r.i)}</td><td class="s num">${B.dolar(r.f)}</td><td class="s num">${B.dolar(r.baz)}</td><td>${r.g === 'AL' ? '<span class="iyi-r">AL</span>' : r.g === 'SAT' ? '<span class="kotu-r">SAT</span>' : 'TUT'}</td>
        <td class="gizle-mobil kotu-r" style="font-size:12px">${B.esc((r.bayrak || []).join(' · '))}</td></tr>`).join('') || '<tr><td colspan="10" class="soluk">Veri bekleniyor.</td></tr>'}</tbody></table></section></div>`;
  }

  // ------------------------------------------------------------------ Portföy (yalnızca yerel)
  async function portfoy(el) {
    if (!V.yerelMi) { el.innerHTML = '<div class="sayfa dar"><div class="kart bos">Portföy yalnızca şirket bilgisayarındaki yerel arayüzde görünür.</div></div>'; return; }
    const p = await V.portfoy();
    const DUYGULAR = ['', 'Sakin', 'Heyecanlı', 'Korkmuş', 'Aceleci', 'Emin', 'Kararsız'];
    el.innerHTML = `<div class="sayfa dar">
      <div class="ust"><div><h1 class="baslik">Portföy</h1><div class="alt-yazi" style="margin-top:4px">USD ve gram altın bazında · yalnızca bu bilgisayarda, sitede asla yer almaz</div></div></div>
      <div class="kpi">
        <div class="kart"><div class="e">Toplam (USD)</div><div class="d num">${B.dolar(p.toplam_usd, 0)}</div><div class="a num ${B.renk(p.toplam_usd - p.maliyet_usd)}">${p.maliyet_usd ? B.yuzde(p.toplam_usd / p.maliyet_usd - 1, 1, true) + ' maliyete göre' : '—'}</div></div>
        <div class="kart"><div class="e">Toplam (gram altın)</div><div class="d num">${p.toplam_gram ? B.sayi(p.toplam_gram, 1) + ' g' : '—'}</div><div class="a num ${B.renk((p.toplam_gram || 0) - p.maliyet_gram)}">${p.maliyet_gram && p.toplam_gram ? B.yuzde(p.toplam_gram / p.maliyet_gram - 1, 1, true) + ' altına göre' : '—'}</div></div>
        <div class="kart"><div class="e">Gram altın</div><div class="d num">${B.dolar(p.gram_altin_usd)}</div><div class="a">spot ons / 31,1035</div></div>
        <div class="kart"><div class="e">Pozisyon</div><div class="d num">${p.pozisyonlar.length}</div><div class="a">${p.islemler.length} işlem</div></div>
      </div>
      <section class="kart kaydir"><h2 class="h2">Pozisyonlar</h2><table class="tablo"><thead><tr><th>Şirket</th><th class="s">Adet</th><th class="s">Maliyet</th><th class="s">Değer</th><th class="s">Getiri</th><th class="s">Gram</th><th class="s">Güvenlik</th><th class="s">İskonto</th><th>Sinyal</th></tr></thead>
        <tbody>${p.pozisyonlar.map(r => `<tr class="tik" onclick="location.hash='#/sirket/${r.ticker}'"><td><b>${B.esc(r.ticker)}</b></td><td class="s num">${B.sayi(r.adet, 2)}</td><td class="s num">${B.dolar(r.maliyet, 0)}</td><td class="s num">${B.dolar(r.deger, 0)}</td>
          <td class="s num ${B.renk((r.deger || 0) - r.maliyet)}">${r.deger && r.maliyet ? B.yuzde(r.deger / r.maliyet - 1, 1, true) : '—'}</td><td class="s num">${B.sayi(r.deger_gram, 1)}</td>
          <td class="s num ${B.renk(r.guvenlik)}">${B.isaretli(r.guvenlik)}</td><td class="s num">${B.yuzde(r.iskonto)}</td><td>${B.esc(r.sinyal || '—')}</td></tr>`).join('') || '<tr><td colspan="9" class="soluk">Henüz pozisyon yok.</td></tr>'}</tbody></table></section>
      <section class="kart"><h2 class="h2">İşlem ekle</h2>
        <form class="form" id="islem-form">
          <label>Tarih<input name="tarih" type="date" value="${new Date().toISOString().slice(0, 10)}" required></label>
          <label>Ticker<input name="ticker" required placeholder="ör. AAPL" style="text-transform:uppercase"></label>
          <label>İşlem<select name="tur"><option value="al">Alış</option><option value="sat">Satış</option></select></label>
          <label>Adet<input name="adet" type="number" step="any" min="0" required></label>
          <label>Fiyat (USD)<input name="fiyat_usd" type="number" step="any" min="0" required></label>
          <label>Duygu<select name="duygu">${DUYGULAR.map(d => `<option>${d}</option>`).join('')}</select></label>
          <label class="tam">Not (neden aldım/sattım?)<textarea name="notlar" rows="2"></textarea></label>
          <div><button class="dugme ana" type="submit">Ekle</button></div>
        </form></section>
      <section class="kart kaydir"><h2 class="h2">İşlem ve duygu günlüğü</h2><table class="tablo"><thead><tr><th>Tarih</th><th>Şirket</th><th>İşlem</th><th class="s">Adet</th><th class="s">Fiyat</th><th>Duygu</th><th>Not</th><th></th></tr></thead>
        <tbody>${p.islemler.map(r => `<tr><td>${B.esc(r.tarih)}</td><td><b>${B.esc(r.ticker)}</b></td><td>${r.tur === 'al' ? 'Alış' : 'Satış'}</td><td class="s num">${B.sayi(r.adet, 2)}</td><td class="s num">${B.dolar(r.fiyat_usd)}</td>
          <td>${B.esc(r.duygu || '')}</td><td class="soluk">${B.esc(r.notlar || '')}</td><td><button type="button" class="dugme kucuk" data-sil="${r.id}">Sil</button></td></tr>`).join('') || '<tr><td colspan="8" class="soluk">Kayıt yok.</td></tr>'}</tbody></table></section>
    </div>`;
    el.querySelector('#islem-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(e.target));
      try { await V.portfoyEkle(f); B.toast('İşlem eklendi'); portfoy(el); } catch (h) { B.toast('Hata: ' + h.message); }
    });
    el.querySelectorAll('[data-sil]').forEach(b => b.addEventListener('click', async () => {
      if (!confirm('Bu işlem kaydı silinsin mi?')) return;
      await V.portfoySil(b.dataset.sil); portfoy(el);
    }));
  }

  // ------------------------------------------------------------------ İşler
  const IS_ADLARI = {
    sec_tickers: 'SEC ticker listesi', sec_toplu_submissions: 'SEC toplu: submissions', sec_toplu_facts: 'SEC toplu: companyfacts',
    sec_gunluk: 'SEC yeni beyan kontrolü', sec_sirket: 'Yeni beyan: şirket güncelleme', fred: 'FRED makro', altin: 'Altın fiyatı',
    fiyat_gunluk: 'Günlük fiyat kontrolü', fiyat_gecmis: '2 yıllık fiyat geçmişi', degerle_hepsi: 'Tüm şirketleri değerle',
    degerle: 'Tek şirket değerleme', bildirim_uret: 'Bildirimler', insider_toplu: 'Form 4 toplu', fsnds_hepsi: 'Segment dönemlerini planla',
    fsnds_donem: 'Segment verisi (dönem)', site_yayinla: 'GitHub Pages yayını', kod_yayinla: 'Kod yayını', logo_hepsi: 'Logolar', temizle: 'Temizlik',
    ai_olcum: 'Model hız ölçümü', ai_sirket: 'AI: şirket okuma', ai_not: 'AI: tanıtım notu', ai_haber: 'AI: haberler', ai_sebep: 'AI: sebebini araştır',
    ai_sohbet: 'AI: sohbet', ai_test: 'Model test seti', ai_ilk_okuma_planla: 'İlk okumayı planla', ai_haber_planla: 'Haber taraması planı',
  };

  const FORM_AD = { '10-K': 'yıllık rapor', '10-Q': 'çeyrek raporu', '8-K': 'sonuç bülteni', '10-KT': 'geçiş raporu', '20-F': 'yıllık rapor (20-F)', '40-F': 'yıllık rapor (40-F)', '6-K': 'sonuç bülteni (6-K)' };
  function sure(saat) {
    if (saat == null) return '—';
    if (saat < 1) return Math.max(1, Math.round(saat * 60)) + ' dk';
    if (saat < 48) return B.sayi(saat, saat < 10 ? 1 : 0) + ' saat';
    return B.sayi(saat / 24, 0) + ' gün';
  }
  function ilkOkumaKarti(io, yerel) {
    const y = io.yuzde || 0, su = io.su_an, o = io.olcum;
    let on = null;
    try { on = o && o.notlar ? JSON.parse(o.notlar) : null; } catch (e) {}
    const bitis = io.kalan_saat != null ? new Date(Date.now() + io.kalan_saat * 3600e3) : null;
    return `<section class="kart k3" aria-label="İlk geriye dönük okuma">
      <div class="ust" style="align-items:baseline"><h2 class="h2" style="margin:0">İlk geriye dönük okuma</h2><span class="alt-yazi">Herkes 3 yıl · adaylar CEO dönemi (≤10 yıl) · önce adaylar, sonra piyasa değeri</span></div>
      <div style="display:flex;flex-wrap:wrap;align-items:baseline;gap:14px;margin-top:18px"><span class="num" style="font-size:56px;letter-spacing:-.03em">%${B.sayi(y * 100, y < 0.1 ? 1 : 0)}</span>
        <span class="num soluk" style="font-size:16px">${B.sayi(io.okundu || 0)} / ~${B.sayi((io.okundu || 0) + (io.kalan_belge || 0))} belge · ${B.sayi(io.biten_sirket || 0)} / ${B.sayi(io.toplam_sirket || 0)} şirket tamamlandı</span></div>
      <div class="soluk" style="font-size:13px;margin-top:6px">Okumasına başlanan: ${B.sayi(io.baslanan_sirket || 0)} şirket · son 1 saatte ${B.sayi(io.son_saat_belge || 0)} belge okundu${io.son_belge_at ? ' · son belge ' + B.esc(B.saat(io.son_belge_at)) : ''}. <span title="Tamamlanan = profili çıkarılmış ve bekleyen belgesi kalmamış şirket. Profil ve büyüme türü işleri belge sayacına girmez.">ⓘ</span></div>
      <div style="height:12px;border-radius:999px;background:var(--soft);margin-top:16px;overflow:hidden"><div style="height:12px;width:${(y * 100).toFixed(2)}%;background:var(--good)"></div></div>
      <div class="kpi" style="margin-top:18px">
        <div><div style="font-size:12px;color:var(--muted)">Hız</div><div class="num" style="font-size:20px;margin-top:4px">${io.belge_saat != null ? B.sayi(io.belge_saat, 1) + ' belge/saat' : '—'}</div><div class="soluk" style="font-size:12px">${io.sn_belge != null ? B.sayi(io.sn_belge, 0) + ' sn/belge · ' + B.sayi(io.token_sn || 0, 0) + ' token/sn' : B.esc(io.hiz_kaynagi || '')}</div></div>
        <div><div style="font-size:12px;color:var(--muted)">Kalan (model açıkken)</div><div class="num" style="font-size:20px;margin-top:4px">${sure(io.kalan_saat)}</div><div class="soluk" style="font-size:12px">${bitis ? 'kesintisiz çalışırsa ' + bitis.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long' }) : B.esc(io.hiz_kaynagi || '')}</div></div>
        <div><div style="font-size:12px;color:var(--muted)">Atlanan / hatalı</div><div class="num" style="font-size:20px;margin-top:4px">${B.sayi((io.belge || {}).atlandi || 0)} / ${B.sayi((io.belge || {}).hata || 0)}</div><div class="soluk" style="font-size:12px">MD&amp;A ayrı ekteyse belge atlanır</div></div>
        ${on ? `<div><div style="font-size:12px;color:var(--muted)">Son hız ölçümü</div><div class="num" style="font-size:20px;margin-top:4px">${B.sayi(o.girdi_hizi || 0, 0)} / ${B.sayi(o.cikti_hizi || 0, 1)}</div><div class="soluk" style="font-size:12px">okuma / üretim token/sn · ${B.saat(o.tarih)}</div></div>` : ''}
      </div>
      ${su && su.ticker ? `<div style="margin-top:16px;padding:14px 16px;border-radius:14px;background:var(--soft);font-size:14px">${su.ne === 'okuma' ? 'Şu an okunuyor' : 'Şu an'}: <b>${B.esc(su.ticker)}</b> ${B.esc(su.ad || '')} · ${B.esc(su.form || '')} ${B.esc(FORM_AD[su.form] || '')} · ${B.esc(su.filed || '')}${su.ne === 'profil' ? ' · profil (Madde 1, 1A, 3; belge sayacına girmez)' : ''}${su.ne === 'buyume' ? ' · büyüme türü (fiyat geçişi mi, hacim mi; belge sayacına girmez)' : ''}</div>`
        : su && su.baslik ? `<div style="margin-top:16px;padding:14px 16px;border-radius:14px;background:var(--soft);font-size:14px">Şu an: <b>${B.esc(su.baslik)}</b> <span class="soluk">· belge sayacına girmeyen bir iş</span></div>` : ''}
      ${!io.planlandi ? `<div class="aciklama" style="margin-top:14px">İlk okuma henüz başlatılmadı.${yerel ? '' : ''}</div>` : ''}
      ${yerel ? `<div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:16px">
        ${!io.planlandi ? '<button type="button" class="dugme ana" id="io-basla">İlk okumayı başlat</button>' : ''}
        <button type="button" class="dugme" id="io-olcum">Hızı yeniden ölç</button>
        <button type="button" class="dugme" id="io-test">Test setini çalıştır</button></div>` : ''}
      ${io.test ? `<details style="margin-top:14px"><summary style="cursor:pointer;font-size:14px">Model test seti: <b class="${io.test.gecen === io.test.toplam ? 'iyi-r' : io.test.gecen / io.test.toplam >= 0.8 ? '' : 'kotu-r'}">${io.test.gecen}/${io.test.toplam}</b> kontrol geçti <span class="soluk">· ${B.saat(io.test.zaman)}</span></summary>
        ${(io.test.testler || []).map(t => `<div style="padding:10px 0;border-top:1px solid var(--line);font-size:13px"><b>${B.esc(t.ad)}</b> <span class="soluk">${t.sure} sn</span>${t.hata ? ` <span class="kotu-r">${B.esc(t.hata)}</span>` : ''}
          ${(t.kontroller || []).map(k => `<div class="${k.gecti ? 'iyi-r' : 'kotu-r'}" style="margin-top:4px">${k.gecti ? '✓' : '✗'} ${B.esc(k.ad)}</div>`).join('')}</div>`).join('')}</details>` : ''}
      ${!io.model_acik ? '<div class="not izlenmeli" style="margin-top:14px">Model kapalı: AI işleri kuyrukta bekliyor.</div>' : ''}
    </section>`;
  }

  async function isler(el) {
    const v = await V.isler();
    const d = v.durum || {};
    const yerel = V.yerelMi;
    el.innerHTML = `<div class="sayfa dar">
      <header class="ust" style="align-items:flex-end"><div><h1 class="baslik">İşler</h1><div class="alt-yazi" style="margin-top:4px">İşçinin ve modelin şu an ne yaptığı${yerel ? '' : ' · salt okunur'}</div></div>
        ${yerel ? `<div style="display:flex;flex-wrap:wrap;gap:10px">
          <button type="button" class="dugme ana" id="model-d" style="background:${d.model_acik ? 'var(--warn)' : 'var(--good)'}">${d.model_acik ? 'Modeli durdur' : 'Modeli aç'}</button>
          <button type="button" class="dugme" id="isci-d">${d.isci_acik ? 'İşçiyi duraklat' : 'İşçiyi başlat'}</button>
          <button type="button" class="dugme" id="fiyat-d">Şimdi fiyat kontrolü</button>
          <button type="button" class="dugme" id="yayin-d">Siteyi yayınla</button></div>` : ''}
      </header>
      ${ilkOkumaKarti(v.ilk_okuma || {}, yerel)}
      <div class="satir">
        <section class="kart k3" style="flex:1 1 420px" aria-label="Şu an"><h2 class="h2">Şu an</h2>
          ${(v.calisan || []).length ? v.calisan.map(c => `<div style="padding:16px;border-radius:14px;background:var(--soft)">
            <div style="display:flex;justify-content:space-between;gap:8px;font-size:14px"><b>${B.esc(c.baslik || IS_ADLARI[c.tur] || c.tur)}</b><span class="num soluk">${c.basladi ? B.once(c.basladi) : ''}</span></div>
            <div class="alt-yazi" style="margin-top:6px">${B.esc(c.mesaj || '')}</div>
            <div style="height:6px;border-radius:999px;background:var(--line);margin-top:12px;overflow:hidden"><div style="width:${((c.ilerleme || 0) * 100).toFixed(1)}%;height:6px;background:var(--good)"></div></div></div>`).join('')
            : `<div class="not izlenmeli">${d.isci_acik === false ? 'İşçi duraklatıldı.' : 'Şu an çalışan iş yok.'}</div>`}
          <div style="margin-top:16px;padding:16px;border-radius:14px;border:1px solid var(--line);font-size:13px;color:var(--muted);line-height:1.55">
            <div style="display:flex;justify-content:space-between;gap:8px"><span>Model</span><span style="color:var(--text)">${d.model_acik ? 'açık' : 'kapalı'}${(d.model_durum || {}).zaman ? ' · ' + B.once(d.model_durum.zaman) : ''}</span></div>
            <div style="display:flex;justify-content:space-between;gap:8px;margin-top:6px"><span>Son fiyat kontrolü</span><span style="color:var(--text)">${B.saat(d.son_fiyat_kontrol)}</span></div>
            <div style="display:flex;justify-content:space-between;gap:8px;margin-top:6px"><span>Son SEC kontrolü</span><span style="color:var(--text)">${B.saat(d.son_sec_kontrol)}</span></div>
            <div style="display:flex;justify-content:space-between;gap:8px;margin-top:6px"><span>Son değerleme</span><span style="color:var(--text)">${B.saat(d.son_degerleme)}</span></div>
            <div style="display:flex;justify-content:space-between;gap:8px;margin-top:6px"><span>İşçi son görülme</span><span style="color:var(--text)">${B.once(d.isci_nabiz)}</span></div>
            ${yerel && d.anahtarlar ? `<div style="display:flex;justify-content:space-between;gap:8px;margin-top:6px"><span>Anahtarlar</span><span style="color:var(--text)">${Object.entries(d.anahtarlar).map(([k, v]) => `<span class="${v ? 'iyi-r' : 'kotu-r'}">${k.replace('_API_KEY', '').replace('_TOKEN', '')} ${v ? '✓' : '✗'}</span>`).join(' · ')}</span></div>` : ''}
          </div></section>
        <section class="kart k3" style="flex:1 1 420px" aria-label="İş türleri"><h2 class="h2">Kuyruktaki işler</h2>
          ${(v.turler || []).map(k => `<div style="padding:10px 0;border-top:1px solid var(--line)">
            <div style="display:flex;justify-content:space-between;gap:8px;font-size:13px"><span>${B.esc(IS_ADLARI[k.tur] || k.tur)}${k.hata ? ` <span class="kotu-r">· ${k.hata} hata</span>` : ''}</span><span class="num soluk">${B.sayi(k.bitti)} / ${B.sayi(k.toplam)}</span></div>
            <div style="height:6px;border-radius:999px;background:var(--soft);margin-top:8px;overflow:hidden"><div style="height:6px;border-radius:999px;width:${(k.bitti / Math.max(1, k.toplam) * 100).toFixed(1)}%;background:var(--accent)"></div></div></div>`).join('') || `<div class="soluk" style="font-size:13px">${yerel ? 'Kuyruk boş.' : `Kuyrukta ${B.sayi(d.kuyruk_bekleyen)} iş bekliyor.`}</div>`}
        </section>
      </div>
      ${yerel ? `<section class="kart k3" aria-label="Sıradaki işler"><h2 class="h2">Sıradakiler</h2>
        ${(v.siradaki || []).map((n, i) => `<div style="display:grid;grid-template-columns:28px 1fr auto auto;gap:14px;align-items:center;padding:10px 0;border-top:1px solid var(--line);font-size:13px">
          <span class="num soluk">${i + 1}</span><span style="min-width:0">${B.esc(n.baslik || IS_ADLARI[n.tur] || n.tur)}</span>
          <span class="cip ${n.oncelik <= 10 ? 'uyari' : n.model_gerekli ? '' : ''}" style="font-size:12px;padding:4px 10px">${n.oncelik <= 10 ? 'Sen istedin' : n.model_gerekli ? 'Model' : n.oncelik >= 60 ? 'Arka plan' : 'Algoritma'}</span>
          <button type="button" class="dugme kucuk" data-one="${n.id}">Öne al</button></div>`).join('') || '<div class="soluk" style="font-size:13px">Bekleyen iş yok.</div>'}
      </section>
      <section class="kart k3"><h2 class="h2">Son biten işler</h2>
        ${(v.son || []).map(n => `<div style="display:grid;grid-template-columns:1fr auto;gap:10px;padding:8px 0;border-top:1px solid var(--line);font-size:13px">
          <span><b>${B.esc(n.baslik || IS_ADLARI[n.tur] || n.tur)}</b> <span class="${n.durum === 'hata' ? 'kotu-r' : 'soluk'}">${B.esc(n.mesaj || '')}</span></span><span class="soluk num">${B.saat(n.bitti)}</span></div>`).join('') || '<div class="soluk" style="font-size:13px">—</div>'}
      </section>` : ''}
    </div>`;
    if (yerel) {
      el.querySelector('#model-d').addEventListener('click', async () => {
        try { const r = await V.model(!d.model_acik); B.toast('Model ' + r.sonuc); } catch (h) { B.toast('Hata: ' + h.message, 6000); }
        isler(el);
      });
      el.querySelector('#isci-d').addEventListener('click', async () => { await V.isci(!d.isci_acik); isler(el); });
      el.querySelector('#fiyat-d').addEventListener('click', async () => { await V.isEkle('fiyat_gunluk', 'Günlük fiyat kontrolü'); B.toast('Kuyruğa eklendi'); isler(el); });
      el.querySelector('#yayin-d').addEventListener('click', async () => { await V.isEkle('site_yayinla', 'Siteyi yayınla'); B.toast('Kuyruğa eklendi'); isler(el); });
      el.querySelectorAll('[data-one]').forEach(b => b.addEventListener('click', async () => { await V.oneAl(b.dataset.one); isler(el); }));
      const iob = el.querySelector('#io-basla'); if (iob) iob.addEventListener('click', async () => { await V.ilkOkumaBaslat(); B.toast('İlk okuma sıraya konuyor'); isler(el); });
      const iot = el.querySelector('#io-test'); if (iot) iot.addEventListener('click', async () => { await V.testSeti(); B.toast('Test seti kuyruğa eklendi (öncelikli, ~10 dk)'); isler(el); });
      const ioo = el.querySelector('#io-olcum'); if (ioo) ioo.addEventListener('click', async () => { await V.olcum(); B.toast('Hız ölçümü kuyruğa eklendi (öncelikli)'); isler(el); });
    }
    return { yenile: () => isler(el), aralik: 5000 };
  }

  // ------------------------------------------------------------------ Ayarlar
  const ETIKET = {
    esikler: ['Bildirim eşikleri', { guvenlik_min: 'En az güvenlik skoru (fırsat)', iskonto_min: 'En az iskonto (0,30 = %30)', haftalik_dusus: 'Haftalık düşüş uyarısı (0,15 = %15)', tehlike_guvenlik: 'Portföy tehlike eşiği (güvenlik)' }],
    filtre: ['Tarama filtresi (OTC ve penny)', { min_fiyat: 'En düşük fiyat ($)', min_piyasa_degeri: 'En düşük piyasa değeri ($)', borsalar: 'Borsalar (virgülle)' }],
    degerleme: ['Değerleme varsayımları', { hedef_reel_getiri: 'Hedef reel getiri', enflasyon_kaynagi: 'Enflasyon kaynağı (m2 / elle)', enflasyon_elle: 'Elle enflasyon', enflasyon_yil: 'M2 − reel büyüme penceresi (yıl)', ufuk_yil: 'Ufuk (yıl)', dcf_yil: 'DCF süresi (yıl)', normal_fcf_yil: 'Normalleştirme (yıl)', buyume_taban: 'Büyüme tabanı', buyume_tavan: 'Büyüme tavanı', terminal_buyume_tavan: 'Terminal büyüme tavanı', kotu_carpan: 'Kötü senaryo büyüme çarpanı', kotu_eksi: 'Kötü senaryo büyüme eksi', iyi_carpan: 'İyi senaryo büyüme çarpanı', carpan_agirligi: 'Baz değerde çarpanların payı (0–1)' }],
    agirliklar: ['Güvenlik skoru ağırlıkları', { saglamlik: 'Finansal sağlamlık', kar_kalitesi: 'Kâr kalitesi', istikrar: 'İstikrar', yonetim: 'Yönetim', belirsizlik: 'Belirsizlik', piyasa: 'Piyasa' }],
    zamanlama: ['Zamanlama', { fiyat_saati: 'Günlük fiyat kontrolü saati (TR)', sec_kontrol_dk: 'SEC beyan kontrolü aralığı (dk)' }],
    bildirim: ['Bildirimler', { acik: 'Windows bildirimleri açık', model_hatirlatma_saat: 'Model kapalı hatırlatması (saat, 0 = kapalı)' }],
    model: ['Yerel model (Aşama 2)', { llama_server: 'llama-server yolu', model: 'Model (.gguf) yolu', mmproj: 'mmproj yolu', port: 'Port', ek_argumanlar: 'Ek argümanlar' }],
    yayin: ['GitHub Pages yayını', { acik: 'Yayın açık', depo: 'Depo (kullanıcı/ad)', site_dali: 'Site dalı', kod_dali: 'Kod dalı', sirket_sayisi: 'Sitede detayı olan şirket sayısı' }],
  };

  async function ayarlar(el) {
    if (!V.yerelMi) { el.innerHTML = '<div class="sayfa dar"><div class="kart bos">Ayarlar yalnızca yerel arayüzde değiştirilebilir. Tema: <span id="tema-site"></span></div></div>'; temaSecici(el.querySelector('#tema-site')); return; }
    const v = await V.ayarlar();
    const a = v.ayarlar;
    const alan = (grup, k, deger) => {
      const ad = `${grup}.${k}`;
      if (typeof deger === 'boolean') return `<label style="flex-direction:row;align-items:center;gap:10px"><input type="checkbox" name="${ad}" ${deger ? 'checked' : ''}> ${B.esc(ETIKET[grup][1][k] || k)}</label>`;
      const tip = typeof deger === 'number' ? 'number' : 'text';
      const deg = Array.isArray(deger) ? deger.join(', ') : deger;
      return `<label>${B.esc(ETIKET[grup][1][k] || k)}<input name="${ad}" type="${tip}" step="any" value="${B.esc(deg)}" data-tip="${Array.isArray(deger) ? 'liste' : tip}"></label>`;
    };
    el.innerHTML = `<div class="sayfa dar">
      <div class="ust"><div><h1 class="baslik">Ayarlar</h1><div class="alt-yazi" style="margin-top:4px">Tüm eşikler, ağırlıklar ve varsayımlar. Kaydedince şirketler yeniden değerlenir.</div></div>
        <div style="display:flex;gap:10px"><button class="dugme" type="button" id="varsayilan">Varsayılana dön</button><button class="dugme ana" type="button" id="kaydet">Kaydet</button></div></div>
      <section class="kart"><h2 class="h2">Görünüm ve başlangıç</h2><div class="form">
        <label>Tema<span id="tema-sec"></span></label>
        <label style="flex-direction:row;align-items:center;gap:10px"><input type="checkbox" id="baslangic" ${v.baslangic_kisayolu ? 'checked' : ''}> Windows açılınca başlat</label>
        <div class="aciklama tam">Veri klasörü: <span class="num">${B.esc((v.yerel && v.yerel.veri_klasoru) || 'F:\\Terazi_Project\\veri (varsayılan)')}</span> · değiştirmek için proje klasöründeki <b>Klasörleri seç.bat</b></div>
      </div></section>
      <section class="kart"><h2 class="h2">Yetkinlik alanım</h2><div class="fs" style="display:flex;flex-wrap:wrap;gap:6px">${v.sektorler.map(s => `<button type="button" class="hap ${a.yetkinlik_alanim.includes(s) ? 'acik vurgu' : ''}" data-yet="${B.esc(s)}">${B.esc(s)}</button>`).join('')}</div>
        <div class="aciklama" style="margin-top:10px">Haritadaki "Yetkinlik alanım" filtresi bu sektörleri gösterir.</div></section>
      ${Object.entries(ETIKET).map(([grup, [baslik, alanlar]]) => `<section class="kart"><h2 class="h2">${baslik}</h2><div class="form">${Object.keys(alanlar).filter(k => a[grup] && k in a[grup]).map(k => alan(grup, k, a[grup][k])).join('')}</div></section>`).join('')}
      <section class="kart"><h2 class="h2">Diğer</h2><div class="form">
        <label>Kırmızı bayrak cezası (bayrak başına)<input name=".bayrak_cezasi" type="number" step="any" value="${a.bayrak_cezasi}"></label>
        <label>Harita dikey ölçeği<input name=".harita_olcek" type="number" step="any" value="${a.harita_olcek}"></label>
        <label>Segment verisi başlangıç yılı<input name=".segment_baslangic_yili" type="number" value="${a.segment_baslangic_yili}"></label></div>
        <div class="aciklama" style="margin-top:12px">Gizli anahtarlar (GitHub, Massive, FRED) burada gösterilmez; <span class="num">gizli\\terazi.env</span> dosyasında durur.</div></section>
    </div>`;
    temaSecici(el.querySelector('#tema-sec'));
    const yet = new Set(a.yetkinlik_alanim);
    el.querySelectorAll('[data-yet]').forEach(b => b.addEventListener('click', () => {
      const s = b.dataset.yet; yet.has(s) ? yet.delete(s) : yet.add(s); b.classList.toggle('acik'); b.classList.toggle('vurgu');
    }));
    el.querySelector('#baslangic').addEventListener('change', async (e) => {
      const r = await V.baslangic(e.target.checked); B.toast(r.acik ? 'Windows açılışında başlayacak' : 'Başlangıçtan kaldırıldı');
    });
    el.querySelector('#varsayilan').addEventListener('click', async () => {
      if (!confirm('Tüm ayarlar varsayılana dönsün mü?')) return;
      await V.ayarlariKaydet(v.varsayilan); B.toast('Varsayılana döndü'); ayarlar(el);
    });
    el.querySelector('#kaydet').addEventListener('click', async () => {
      const yeni = { yetkinlik_alanim: [...yet] };
      el.querySelectorAll('input[name]').forEach(i => {
        const [g, k] = i.name.split('.');
        let deger = i.type === 'checkbox' ? i.checked : i.dataset.tip === 'number' || i.type === 'number' ? parseFloat(i.value) : i.value;
        if (i.dataset.tip === 'liste') deger = i.value.split(',').map(x => x.trim()).filter(Boolean);
        if (typeof deger === 'number' && isNaN(deger)) return;
        if (g) { yeni[g] = yeni[g] || {}; yeni[g][k] = deger; } else yeni[k] = deger;
      });
      try { await V.ayarlariKaydet(yeni); B.toast('Kaydedildi; şirketler yeniden değerleniyor'); } catch (h) { B.toast('Hata: ' + h.message); }
    });
  }

  function temaSecici(kap) {
    const mevcut = document.documentElement.dataset.tema;
    kap.innerHTML = `<div class="grup" style="margin-top:4px">${['Gece', 'Gündüz', 'Terminal'].map(t => `<button type="button" class="${t === mevcut ? 'sec' : ''}" data-t="${t}">${t}</button>`).join('')}</div>`;
    kap.querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
      document.documentElement.dataset.tema = b.dataset.t;
      try { localStorage.setItem('terazi_tema', b.dataset.t); } catch (e) {}
      kap.querySelectorAll('button').forEach(x => x.classList.toggle('sec', x === b));
    }));
  }

  // ------------------------------------------------------------------ Makro
  async function makro(el) {
    const m = await V.makro().catch(() => ({}));
    const kart = (k) => m[k] ? `<div class="kart"><div class="e">${B.esc(m[k].ad)}</div><div class="d num" style="font-size:24px">${B.sayi(m[k].deger, 2)}</div><div class="a">${B.esc(m[k].tarih)}</div></div>` : '';
    el.innerHTML = `<div class="sayfa dar"><div><h1 class="baslik">Makro</h1><div class="alt-yazi" style="margin-top:4px">FRED verileri · enflasyon varsayımı değerlemede iskonto oranına girer</div></div>
      <div class="kpi">
        <div class="kart"><div class="e">Enflasyon varsayımı</div><div class="d num">${m.enflasyon ? B.yuzde(m.enflasyon.deger, 1) : '—'}</div><div class="a">${B.esc(m.enflasyon ? m.enflasyon.aciklama : '')}</div></div>
        <div class="kart"><div class="e">Altın (ons)</div><div class="d num">${m.altin ? B.dolar(m.altin.ons, 0) : '—'}</div><div class="a">gram ${m.altin ? B.dolar(m.altin.gram) : '—'}</div></div>
        ${kart('DGS10')}${kart('T10YIE')}${kart('M2SL')}${kart('CPIAUCSL')}${kart('GDPC1')}${kart('PCEPILFE')}
      </div>
      <div class="kart aciklama">Piyasa geneli ucuzluk/pahalılık göstergesi (ör. Shiller CAPE) ve Fed karnesi sonraki aşamalarda eklenecek.</div></div>`;
  }

  // ------------------------------------------------------------------ Raporlar (tanıtım notları)
  async function raporlar(el) {
    const l = await V.raporlar().catch(() => []);
    el.innerHTML = `<div class="sayfa dar"><div><h1 class="baslik">Raporlar</h1><div class="alt-yazi" style="margin-top:4px">Yerel modelin yazdığı şirket tanıtım notları${V.yerelMi ? ' · yeni not için şirket sayfasında "Tamamını oku"' : ''}</div></div>
      <div class="kart">${l.length ? l.map(r => `<a href="#/rapor/${B.esc(r.t)}" style="display:grid;grid-template-columns:90px 1fr auto;gap:14px;padding:14px 6px;border-bottom:1px solid var(--line);color:var(--text);align-items:baseline">
        <b class="num">${B.esc(r.t)}</b><span>${B.esc(r.a || '')} <span class="soluk">· ${B.esc(r.s || '')}</span></span><span class="soluk num" style="font-size:12px">${B.sayi(r.kelime)} kelime · ${B.tarih((r.tarih || '').slice(0, 10))}</span></a>`).join('')
        : '<div class="not izlenmeli">Henüz tanıtım notu yok. Şirket sayfasında "Tamamını oku" → "Tanıtım notunu yaz" ile yerel modele yazdırılır.</div>'}</div>
      <div class="kart aciklama">Haftalık özet rapor sonraki adımda eklenecek.</div></div>`;
  }

  // ------------------------------------------------------------------ Sohbet (yalnızca yerel)
  async function sohbet(el, t) {
    if (!V.yerelMi) { el.innerHTML = '<div class="sayfa dar"><h1 class="baslik">Sohbet</h1><div class="kart"><div class="not izlenmeli">Sohbet yalnızca şirket PC\'sindeki yerel arayüzde çalışır (yerel model).</div></div></div>'; return; }
    let oturum = null;
    try { oturum = sessionStorage.getItem('terazi_sohbet'); } catch (e) {}
    let ticker = (t || '').toUpperCase();
    el.innerHTML = `<div class="sayfa dar"><div><h1 class="baslik">Sohbet</h1><div class="alt-yazi" style="margin-top:4px">Yerel model (Qwen4-35B-A3B) · şirket seçersen onun verileriyle konuşur · araç erişimi yok</div></div>
      <div class="kart" style="display:flex;flex-direction:column;gap:12px">
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center"><label class="soluk" style="font-size:13px">Şirket</label><input id="s-t" class="girdi" style="max-width:120px" placeholder="ör. AAPL" value="${B.esc(ticker)}">
          <button type="button" class="dugme kucuk" id="s-yeni">Yeni sohbet</button><span class="soluk" id="s-durum" style="font-size:12px"></span></div>
        <div id="s-akis" style="display:flex;flex-direction:column;gap:12px;min-height:240px"></div>
        <form id="s-form" style="display:flex;gap:10px"><textarea id="s-m" class="girdi" rows="2" style="flex:1" placeholder="Sorunu yaz… (Enter gönderir, Shift+Enter yeni satır)"></textarea><button class="dugme ana" type="submit">Gönder</button></form>
      </div></div>`;
    const akis = el.querySelector('#s-akis'), durumEl = el.querySelector('#s-durum');
    async function ciz() {
      if (!oturum) { akis.innerHTML = '<div class="soluk" style="font-size:14px">Model yönetimin söylediklerine ve haberlere şüpheyle bakar, gerekirse itiraz eder. Değerleme rakamlarını üretmez.</div>'; durumEl.textContent = ''; return false; }
      const v = await V.sohbet(oturum).catch(() => null); if (!v) return false;
      akis.innerHTML = v.mesajlar.map(m => `<div style="align-self:${m.rol === 'model' ? 'flex-start' : 'flex-end'};max-width:85%;padding:12px 14px;border-radius:14px;background:${m.rol === 'model' ? 'var(--soft)' : 'var(--accent)'};color:${m.rol === 'model' ? 'var(--text)' : '#fff'};white-space:pre-wrap;font-size:14px;line-height:1.55">${B.esc(m.metin)}</div>`).join('');
      durumEl.textContent = v.bekliyor ? (v.model_acik ? 'Model yazıyor…' : 'Model kapalı: yanıt kuyrukta bekliyor') : '';
      return v.bekliyor;
    }
    el.querySelector('#s-yeni').addEventListener('click', () => { oturum = null; try { sessionStorage.removeItem('terazi_sohbet'); } catch (e) {} ciz(); });
    const m = el.querySelector('#s-m');
    m.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); el.querySelector('#s-form').requestSubmit(); } });
    el.querySelector('#s-form').addEventListener('submit', async e => {
      e.preventDefault();
      const metin = m.value.trim(); if (!metin) return;
      ticker = el.querySelector('#s-t').value.trim().toUpperCase();
      const r = await V.sohbetGonder(metin, oturum, ticker || null);
      oturum = r.oturum; try { sessionStorage.setItem('terazi_sohbet', oturum); } catch (e2) {}
      m.value = ''; ciz();
    });
    await ciz();
    return { yenile: ciz, aralik: 4000 };
  }

  function yerTutucu(baslik, metin) {
    return (el) => { el.innerHTML = `<div class="sayfa dar"><h1 class="baslik">${baslik}</h1><div class="kart"><div class="not izlenmeli">${metin}</div></div></div>`; };
  }

  window.Sayfalar = {
    pano, harita, firsatlar, portfoy, isler, ayarlar, makro, temaSecici,
    raporlar, sohbet,
    karne: yerTutucu('Karne', 'Sinyal karnesi en erken 1 yılda çıkar; ölçüm her gün kaydediliyor (Aşama 4\'te raporlanacak).'),
  };
})();

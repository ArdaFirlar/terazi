/* Yönlendirici, menüler, tema ve durum kartı */
(function () {
  const MENU = [
    ['pano', 'Pano'], ['harita', 'Harita'], ['firsatlar', 'Fırsatlar ve tehlikeler'],
    ...(V.yerelMi ? [['portfoy', 'Portföy']] : []),
    ['raporlar', 'Raporlar'], ['karne', 'Karne'], ['makro', 'Makro'], ['sohbet', 'Sohbet'],
  ];
  const IKON = {
    pano: '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="2" stroke="currentColor" stroke-width="1.6"/><rect x="12" y="3" width="7" height="7" rx="2" stroke="currentColor" stroke-width="1.6"/><rect x="3" y="12" width="7" height="7" rx="2" stroke="currentColor" stroke-width="1.6"/><rect x="12" y="12" width="7" height="7" rx="2" stroke="currentColor" stroke-width="1.6"/></svg>',
    harita: '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true"><path d="M11 3v16M3 11h16" stroke="currentColor" stroke-width="1.6"/><circle cx="15" cy="7" r="2" fill="currentColor"/><circle cx="7" cy="15" r="1.5" fill="currentColor"/></svg>',
    firsatlar: '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true"><path d="M4 17l5-6 4 3 5-8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    portfoy: '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true"><rect x="3" y="6" width="16" height="12" rx="2" stroke="currentColor" stroke-width="1.6"/><path d="M8 6V4h6v2" stroke="currentColor" stroke-width="1.6"/></svg>',
    isler: '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true"><path d="M4 6h14M4 11h10M4 16h7" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    daha: '<svg width="22" height="22" viewBox="0 0 22 22" fill="none" aria-hidden="true"><circle cx="5" cy="11" r="1.6" fill="currentColor"/><circle cx="11" cy="11" r="1.6" fill="currentColor"/><circle cx="17" cy="11" r="1.6" fill="currentColor"/></svg>',
  };

  // tema: kayıtlı yoksa masaüstünde Gece, telefonda Gündüz (taslaklardaki gibi)
  let tema = null;
  try { tema = localStorage.getItem('terazi_tema'); } catch (e) {}
  document.documentElement.dataset.tema = tema || (window.matchMedia('(max-width: 760px)').matches ? 'Gündüz' : 'Gece');

  function yanMenu(aktif) {
    const el = document.getElementById('yanmenu');
    el.innerHTML = `<div class="logo"><svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true"><path d="M14 4v20M6 24h16M5 9h18M5 9l-3 7h6zM23 9l-3 7h6z" stroke="var(--accent)" stroke-width="1.6" stroke-linejoin="round"/></svg><span>Terazi</span></div>
      ${MENU.map(([k, ad]) => `<a class="m ${aktif === k ? 'etkin' : ''}" href="#/${k}">${ad}</a>`).join('')}
      <div class="bosluk"></div>
      <a class="m ${aktif === 'isler' ? 'etkin' : ''}" href="#/isler">İşler</a>
      <a class="m ${aktif === 'ayarlar' ? 'etkin' : ''}" href="#/ayarlar">Ayarlar</a>
      <div class="durumkart" id="durumkart"></div>`;
    durumKarti();
  }

  function altMenu(aktif) {
    const el = document.getElementById('altmenu');
    const ogeler = [['pano', 'Pano'], ['harita', 'Harita'], ['firsatlar', 'Fırsatlar'], V.yerelMi ? ['portfoy', 'Portföy'] : ['isler', 'Durum'], ['daha', 'Daha fazla']];
    el.innerHTML = ogeler.map(([k, ad]) => `<a href="#/${k}" class="${aktif === k ? 'etkin' : ''}">${IKON[k]}${ad}</a>`).join('');
  }

  let sonDurum = null;
  async function durumKarti() {
    const el = document.getElementById('durumkart'); if (!el) return;
    try { sonDurum = await V.durum(); } catch (e) { el.innerHTML = '<div class="s"><span>İşçi</span><span class="kotu-r">● Ulaşılamıyor</span></div>'; return; }
    const d = sonDurum;
    const nabiz = d.isci_nabiz ? (Date.now() - new Date(d.isci_nabiz).getTime()) / 60000 : 999;
    const isci = !d.isci_acik ? '<span class="uyari-r">○ Duraklatıldı</span>' : nabiz < 5 || V.yerelMi ? '<span class="iyi-r">● Çalışıyor</span>' : `<span class="uyari-r">○ ${B.once(d.isci_nabiz)}</span>`;
    const mz = d.model_durum && d.model_durum.zaman ? ' · ' + B.once(d.model_durum.zaman).replace(' önce', '') : '';
    el.innerHTML = `<div class="s"><span>İşçi</span>${isci}</div>
      <div class="s"><span>Model</span><span class="${d.model_acik ? 'iyi-r' : 'uyari-r'}">${d.model_acik ? '● Açık' : '○ Kapalı'}${mz}</span></div>
      <div class="s"><span>Kuyruk</span><span class="num">${B.sayi(d.kuyruk_bekleyen)} iş</span></div>
      ${V.yerelMi ? `<button type="button" class="dugme kucuk" id="model-ac" style="margin-top:4px;min-height:36px;font-size:13px">${d.model_acik ? 'Modeli durdur' : 'Modeli aç'}</button>` : `<div class="soluk" style="font-size:11px">Salt okunur site · ${B.esc(d.yayin_zamani || '')}</div>`}`;
    const b = el.querySelector('#model-ac');
    if (b) b.addEventListener('click', async () => {
      try { const r = await V.model(!d.model_acik); B.toast('Model ' + r.sonuc); } catch (h) { B.toast('Model: ' + h.message, 6000); }
      durumKarti();
    });
  }

  function dahaFazla(el) {
    el.innerHTML = `<div class="sayfa dar"><h1 class="baslik">Daha fazla</h1><div class="kart" style="display:flex;flex-direction:column;gap:4px">
      ${[['isler', 'İşler'], ['makro', 'Makro'], ['raporlar', 'Raporlar'], ['karne', 'Karne'], ['sohbet', 'Sohbet'], ['ayarlar', 'Ayarlar']].map(([k, ad]) => `<a href="#/${k}" style="padding:14px 6px;border-bottom:1px solid var(--line);color:var(--text)">${ad}</a>`).join('')}
      <div style="padding:14px 6px"><div class="alt-yazi" style="margin-bottom:6px">Tema</div><span id="tema-d"></span></div></div></div>`;
    Sayfalar.temaSecici(el.querySelector('#tema-d'));
  }

  let aktifBilesen = null, yenileZaman = null;
  async function yonlendir() {
    const h = location.hash.replace(/^#\/?/, '') || 'pano';
    const [sayfa, param] = h.split('/');
    yanMenu(sayfa); altMenu(sayfa === 'sirket' ? '' : sayfa);
    if (aktifBilesen && aktifBilesen.yokEt) aktifBilesen.yokEt();
    clearInterval(yenileZaman); aktifBilesen = null; B.ipucu(null);
    const el = document.getElementById('icerik');
    el.scrollTop = 0; window.scrollTo(0, 0);
    const ad = { pano: 'Pano', harita: 'Harita', firsatlar: 'Fırsatlar', portfoy: 'Portföy', isler: 'İşler', ayarlar: 'Ayarlar', makro: 'Makro', sirket: param, rapor: param };
    document.title = (ad[sayfa] ? ad[sayfa] + ' · ' : '') + 'Terazi';
    try {
      let r;
      if (sayfa === 'sirket') r = await Sirket.sirket(el, param);
      else if (sayfa === 'rapor') r = await Sirket.rapor(el, param);
      else if (sayfa === 'daha') r = dahaFazla(el);
      else if (Sayfalar[sayfa]) r = await Sayfalar[sayfa](el, param);
      else r = await Sayfalar.pano(el);
      aktifBilesen = r;
      if (r && r.yenile && r.aralik) yenileZaman = setInterval(() => { if (!document.hidden) r.yenile(); }, r.aralik);
    } catch (e) {
      console.error(e);
      el.innerHTML = `<div class="sayfa dar"><div class="kart"><div class="not uyari">Sayfa yüklenemedi: ${B.esc(e.message)}</div></div></div>`;
    }
  }

  window.addEventListener('hashchange', yonlendir);
  setInterval(() => { if (!document.hidden) durumKarti(); }, 15000);
  yonlendir();
})();

/* Veri katmanı: yerelde API'ye (anahtar başlığıyla), sitede statik JSON dosyalarına gider.
   Arayüz kodu iki modda da aynıdır. */
(function () {
  const MOD = window.TERAZI_MOD || 'site';
  const ANAHTAR = window.TERAZI_ANAHTAR || '';
  const onbellek = new Map();

  async function getir(url, secenek) {
    const r = await fetch(url, secenek);
    if (!r.ok) {
      let mesaj = r.status + '';
      try { const j = await r.json(); mesaj = j.hata || mesaj; } catch (e) {}
      const h = new Error(mesaj); h.kod = r.status; throw h;
    }
    return r.json();
  }

  function yerel(yol, secenek = {}) {
    const b = { 'X-Terazi-Anahtar': ANAHTAR };
    if (secenek.govde !== undefined) b['Content-Type'] = 'application/json';
    return getir('/api' + yol, { method: secenek.yontem || 'GET', headers: b,
      body: secenek.govde !== undefined ? JSON.stringify(secenek.govde) : undefined });
  }

  async function statik(dosya) {
    if (onbellek.has(dosya)) return onbellek.get(dosya);
    const p = getir('veri/' + dosya + '?v=' + Math.floor(Date.now() / 600000));
    onbellek.set(dosya, p);
    p.catch(() => onbellek.delete(dosya));
    return p;
  }

  async function sirketPaketi(t) {
    try { return await statik('sirket/' + t + '.json'); }
    catch (e) { return null; }
  }

  const V = {
    MOD, yerelMi: MOD === 'yerel',
    async durum() { return V.yerelMi ? yerel('/durum') : statik('durum.json'); },
    async harita() { return V.yerelMi ? yerel('/harita') : statik('harita.json'); },
    async firsatlar(tur = 'firsat') {
      return V.yerelMi ? yerel('/firsatlar?tur=' + tur + '&limit=150') : statik(tur === 'firsat' ? 'firsatlar.json' : 'tehlikeler.json');
    },
    async bildirimler() { return V.yerelMi ? yerel('/bildirimler') : statik('bildirimler.json'); },
    async makro() { return V.yerelMi ? yerel('/makro') : statik('makro.json'); },
    async ara(q) {
      if (V.yerelMi) return yerel('/ara?q=' + encodeURIComponent(q));
      const h = await statik('harita.json'); const Q = q.toUpperCase();
      return h.noktalar.filter(n => n.t.startsWith(Q) || (n.a || '').toUpperCase().includes(Q))
        .sort((a, b) => (b.t === Q) - (a.t === Q) || (b.m || 0) - (a.m || 0)).slice(0, 15)
        .map(n => ({ t: n.t, a: n.a, s: n.s, g: n.g }));
    },
    async sirket(t) {
      if (V.yerelMi) return yerel('/sirket/' + t);
      const p = await sirketPaketi(t);
      if (p && p.detay) return p.detay;
      const h = await statik('harita.json');
      const n = h.noktalar.find(x => x.t === t);
      if (!n) { const e = new Error('bulunamadı'); e.kod = 404; throw e; }
      return { t: n.t, a: n.a, sektor: n.s, deger_turu: n.tur, eksik: true,
        fiyat: { son: n.f }, deger: { guvenlik: n.x, y: n.y, iskonto: n.i, sinyal: n.g } };
    },
    async finansal(t, siklik) {
      if (V.yerelMi) return yerel('/sirket/' + t + '/finansal?siklik=' + siklik);
      const p = await sirketPaketi(t); return p ? p[siklik] : null;
    },
    async segment(t, siklik) {
      if (V.yerelMi) return yerel('/sirket/' + t + '/segment?siklik=' + siklik);
      const p = await sirketPaketi(t); return p ? p['segment_' + siklik] : null;
    },
    async band(t) {
      if (V.yerelMi) return yerel('/sirket/' + t + '/band');
      const p = await sirketPaketi(t); return p ? p.band : null;
    },
    async isler() {
      if (V.yerelMi) return yerel('/isler');
      const d = await statik('durum.json');
      return { durum: d, turler: [], siradaki: [], calisan: d.su_an ? [d.su_an] : [], son: [], ilk_okuma: d.ilk_okuma || { yuzde: 0 } };
    },
    async sirketAI(t) {
      if (V.yerelMi) return yerel('/sirket/' + t + '/ai');
      const p = await sirketPaketi(t); return p ? p.ai : null;
    },
    async not(t) {
      if (V.yerelMi) return yerel('/sirket/' + t + '/not');
      const p = await sirketPaketi(t); return p && p.not ? p.not : { t, yok: true };
    },
    async raporlar() { return V.yerelMi ? yerel('/raporlar') : statik('raporlar.json'); },
    async ilkOkuma() { return V.yerelMi ? yerel('/ai/ilk-okuma') : (await V.isler()).ilk_okuma; },
    // --- yalnızca yerel ---
    notYaz: (t) => yerel('/sirket/' + t + '/not', { yontem: 'POST', govde: {} }),
    sebepAra: (t) => yerel('/sirket/' + t + '/sebep', { yontem: 'POST', govde: {} }),
    yenidenOku: (t) => yerel('/sirket/' + t + '/yeniden-oku', { yontem: 'POST', govde: {} }),
    olcum: () => yerel('/ai/olcum', { yontem: 'POST', govde: {} }),
    testSeti: () => yerel('/ai/test', { yontem: 'POST', govde: {} }),
    ilkOkumaBaslat: () => yerel('/ai/ilk-okuma', { yontem: 'POST', govde: {} }),
    sohbetGonder: (metin, oturum, ticker) => yerel('/sohbet', { yontem: 'POST', govde: { metin, oturum, ticker } }),
    sohbet: (oturum) => yerel('/sohbet/' + oturum),
    ayarlar: () => yerel('/ayarlar'),
    ayarlariKaydet: (a) => yerel('/ayarlar', { yontem: 'PUT', govde: a }),
    portfoy: () => yerel('/portfoy'),
    portfoyEkle: (g) => yerel('/portfoy', { yontem: 'POST', govde: g }),
    portfoySil: (id) => yerel('/portfoy/' + id, { yontem: 'DELETE' }),
    izleme: (t, cikar) => yerel('/izleme', { yontem: 'POST', govde: { ticker: t, cikar: !!cikar } }),
    model: (acik) => yerel('/model', { yontem: 'POST', govde: { acik } }),
    isci: (acik) => yerel('/isci', { yontem: 'POST', govde: { acik } }),
    oneAl: (id) => yerel('/isler/' + id + '/one-al', { yontem: 'POST', govde: {} }),
    isEkle: (tur, baslik) => yerel('/isler/ekle', { yontem: 'POST', govde: { tur, baslik } }),
    sirketYenile: (t) => yerel('/sirket_yenile', { yontem: 'POST', govde: { ticker: t } }),
    baslangic: (acik) => yerel('/baslangic', { yontem: 'POST', govde: { acik } }),
    async filtreler() {
      if (V.yerelMi) return yerel('/filtreler');
      try { return JSON.parse(localStorage.getItem('terazi_filtreler') || '[]'); } catch (e) { return []; }
    },
    async filtreKaydet(ad, secimler) {
      if (V.yerelMi) return yerel('/filtreler', { yontem: 'POST', govde: { ad, secimler } });
      try {
        const l = JSON.parse(localStorage.getItem('terazi_filtreler') || '[]');
        l.push({ id: String(Date.now()), ad, secimler }); localStorage.setItem('terazi_filtreler', JSON.stringify(l));
      } catch (e) {}
    },
    logoUrl(t, uz) { return 'veri/logo/' + t + '.' + (uz || 'png'); },
  };
  window.V = V;
})();

/* Küçük grafik yapıcıları (HTML/SVG, kütüphanesiz). Değerler çubuğun üzerine gelince görünür. */
(function () {
  const PALET = ['#7CC4FF', '#3DDC97', '#F5C04A', '#B9A4FF', '#FF9F7A', '#6FD3D3', '#E58BC0', '#A3B18A'];

  function olcek(degerler) {
    const mx = Math.max(0, ...degerler), mn = Math.min(0, ...degerler);
    const aralik = (mx - mn) || 1;
    return { mx, mn, aralik, sifir: mx / aralik };   // sifir: üstten oran
  }

  const G = {
    PALET,
    cubuk(veri, renk, birim, yukseklik = 96) {
      if (!veri || !veri.length) return `<div class="cubuklar" style="height:${yukseklik}px;align-items:center;justify-content:center;color:var(--muted);font-size:12px">veri yok</div>`;
      const o = olcek(veri.map(p => p.v));
      const cubuklar = veri.map(p => {
        const h = Math.abs(p.v) / o.aralik * 100;
        const ust = p.v >= 0 ? (o.sifir * 100 - h) : o.sifir * 100;
        const ip = `${p.d}: ${B.birimli(p.v, birim)}${p.t ? ' (türetilmiş)' : ''}`;
        return `<div style="position:relative;height:100%;background:none" title="${B.esc(ip)}">
          <div class="${p.t ? 'tur' : ''}" style="position:absolute;left:0;right:0;top:${ust.toFixed(2)}%;height:${Math.max(h, 0.6).toFixed(2)}%;
          background:${p.v < 0 ? 'var(--bad)' : renk};border-radius:${p.v < 0 ? '0 0 3px 3px' : '3px 3px 0 0'}"></div></div>`;
      }).join('');
      const sifirCizgi = o.mn < 0 ? `<div style="position:absolute;left:0;right:0;top:${(o.sifir * 100).toFixed(2)}%;height:1px;background:var(--line)"></div>` : '';
      return `<div class="cubuklar" style="height:${yukseklik}px;${o.mn < 0 ? 'border-bottom:0' : ''}">${sifirCizgi}${cubuklar}</div>`;
    },

    ikili(veri, ca, cb, aAd, bAd, birim, yukseklik = 110) {
      if (!veri || !veri.length) return `<div style="height:${yukseklik}px;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12px;border-bottom:1px solid var(--line)">Veri yok</div>`;
      const tum = veri.flatMap(p => [p.a, p.b]).filter(v => v != null);
      const o = olcek(tum);
      const parca = (v, c, ad, d) => {
        if (v == null) return `<div style="flex:1"></div>`;
        const h = Math.abs(v) / o.aralik * 100;
        const ust = v >= 0 ? (o.sifir * 100 - h) : o.sifir * 100;
        return `<div style="flex:1;position:relative;height:100%" title="${B.esc(ad + ' ' + d + ': ' + B.birimli(v, birim))}">
          <div style="position:absolute;left:0;right:0;top:${ust.toFixed(2)}%;height:${Math.max(h, 0.6).toFixed(2)}%;background:${v < 0 ? 'var(--bad)' : c};border-radius:2px 2px 0 0"></div></div>`;
      };
      return `<div style="position:relative;display:flex;align-items:stretch;gap:4px;height:${yukseklik}px;border-bottom:1px solid var(--line)">
        ${veri.map(p => `<div style="flex:1;min-width:0;display:flex;gap:1px">${parca(p.a, ca, aAd, p.d)}${parca(p.b, cb, bAd, p.d)}</div>`).join('')}</div>`;
    },

    yigin(donemler, kalemler, yukseklik = 220) {
      if (!donemler.length) return '<div class="bos">Segment verisi yok.</div>';
      const toplamlar = donemler.map(d => kalemler.reduce((t, k) => t + Math.max(0, k.degerler[d] || 0), 0));
      const mx = Math.max(...toplamlar) || 1;
      return `<div class="yigin" style="height:${yukseklik}px">${donemler.map((d, i) => {
        const tot = toplamlar[i] || 1;
        return `<div style="height:${(toplamlar[i] / mx * 100).toFixed(1)}%">${kalemler.map((k, j) => {
          const v = Math.max(0, k.degerler[d] || 0);
          return `<div title="${B.esc(k.ad + ' ' + d + ': ' + B.buyuk(v) + ' (%' + Math.round(v / tot * 100) + ')')}" style="height:${(v / tot * 100).toFixed(2)}%;background:${PALET[j % PALET.length]}"></div>`;
        }).join('')}</div>`;
      }).join('')}</div>`;
    },

    bant(fiyat, band, yukseklik = 110) {
      if (!band || band.length < 2 || !fiyat || fiyat.length < 2) return '<div class="bos" style="padding:20px 0">Fiyat geçmişi birikince görünecek.</div>';
      const t0 = new Date(band[0].d).getTime(), t1 = Date.now();
      const tum = band.flatMap(b => [b.kotu, b.iyi]).concat(fiyat.map(f => f.v)).filter(v => v != null);
      const mn = Math.min(...tum) * 0.95, mx = Math.max(...tum) * 1.05;
      const X = (d) => ((new Date(d).getTime() - t0) / (t1 - t0) * 300).toFixed(1);
      const Y = (v) => (yukseklik - (v - mn) / (mx - mn) * yukseklik).toFixed(1);
      const ust = band.map(b => `${X(b.d)},${Y(b.iyi)}`).join(' ');
      const alt = band.slice().reverse().map(b => `${X(b.d)},${Y(b.kotu)}`).join(' ');
      const baz = band.map(b => `${X(b.d)},${Y(b.baz)}`).join(' ');
      const f = fiyat.filter(p => new Date(p.d).getTime() >= t0).map(p => `${X(p.d)},${Y(p.v)}`).join(' ');
      return `<svg viewBox="0 0 300 ${yukseklik}" width="100%" height="${yukseklik}" role="img" aria-label="Son 2 yılda fiyat ve değer aralığı" preserveAspectRatio="none">
        <polygon points="${ust} ${alt}" fill="color-mix(in srgb, var(--good) 18%, transparent)"/>
        <polyline points="${baz}" fill="none" stroke="var(--good)" stroke-width="1" stroke-dasharray="3 3" vector-effect="non-scaling-stroke"/>
        <polyline points="${f}" fill="none" stroke="var(--text)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
    },
  };
  window.G = G;
})();

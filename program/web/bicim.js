/* Biçimlendirme ve küçük yardımcılar (Türkçe sayı biçimi) */
(function () {
  const nf = (d) => new Intl.NumberFormat('tr-TR', { minimumFractionDigits: d, maximumFractionDigits: d });
  const B = {
    esc(s) { return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); },
    sayi(v, d = 0) { return v == null || isNaN(v) ? '—' : nf(d).format(v); },
    isaretli(v, d = 2) { if (v == null || isNaN(v)) return '—'; return (v >= 0 ? '+' : '−') + nf(d).format(Math.abs(v)); },
    yuzde(v, d = 0, isaret = false) {
      if (v == null || isNaN(v)) return '—';
      const s = nf(d).format(Math.abs(v * 100));
      return (isaret ? (v > 0 ? '+%' : v < 0 ? '−%' : '%') : (v < 0 ? '−%' : '%')) + s;
    },
    dolar(v, d = 2) { return v == null || isNaN(v) ? '—' : '$' + nf(d).format(v); },
    buyuk(v, onek = '$') {
      if (v == null || isNaN(v)) return '—';
      const a = Math.abs(v), s = v < 0 ? '−' : '';
      if (a >= 1e12) return s + onek + nf(2).format(a / 1e12) + ' tn';
      if (a >= 1e9) return s + onek + nf(1).format(a / 1e9) + ' mr';
      if (a >= 1e6) return s + onek + nf(0).format(a / 1e6) + ' mn';
      if (a >= 1e3) return s + onek + nf(0).format(a / 1e3) + ' bin';
      return s + onek + nf(0).format(a);
    },
    birimli(v, birim) {
      if (birim === '%') return B.yuzde(v, 1);
      if (birim === '$/h') return B.dolar(v, 2);
      if (birim === 'adet') return B.buyuk(v, '');
      return B.buyuk(v);
    },
    tarih(s) {
      if (!s) return '—';
      const d = new Date(s.length <= 10 ? s + 'T12:00:00' : s);
      if (isNaN(d)) return s;
      return d.toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' });
    },
    saat(s) {
      if (!s) return '—';
      const d = new Date(s); if (isNaN(d)) return s;
      return d.toLocaleString('tr-TR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    },
    once(s) {
      if (!s) return '—';
      const d = (Date.now() - new Date(s).getTime()) / 1000;
      if (d < 90) return 'az önce';
      if (d < 3600) return Math.round(d / 60) + ' dk önce';
      if (d < 86400) return Math.round(d / 3600) + ' sa önce';
      return Math.round(d / 86400) + ' gün önce';
    },
    renk(v) { return v == null ? 'soluk' : v > 0 ? 'iyi-r' : v < 0 ? 'kotu-r' : ''; },
    bolgeRenk(x, y, t) { return (x > 0 && y > 0) ? t.good : (x < 0 && y < 0) ? t.bad : t.neutral; },
    sinyalCip(s) {
      if (s === 'AL') return '<span class="cip iyi vurgu">AL sinyali</span>';
      if (s === 'SAT') return '<span class="cip kotu vurgu">SAT sinyali</span>';
      return '<span class="cip">TUT</span>';
    },
    tema() {
      const st = getComputedStyle(document.documentElement);
      const g = (k) => st.getPropertyValue('--' + k).trim();
      return { bg: g('bg'), card: g('card'), soft: g('soft'), plot: g('plot'), line: g('line'), text: g('text'), muted: g('muted'),
        accent: g('accent'), good: g('good'), bad: g('bad'), warn: g('warn'), goodZone: g('goodZone'), badZone: g('badZone'), neutral: g('neutral') };
    },
    toast(m, sure = 3000) {
      const t = document.getElementById('toast'); t.textContent = m; t.hidden = false;
      clearTimeout(B._tt); B._tt = setTimeout(() => { t.hidden = true; }, sure);
    },
    ipucu(html, x, y) {
      const el = document.getElementById('ipucu');
      if (!html) { el.hidden = true; return; }
      el.innerHTML = html; el.hidden = false;
      const w = el.offsetWidth, h = el.offsetHeight;
      el.style.left = Math.min(window.innerWidth - w - 8, x + 14) + 'px';
      el.style.top = Math.max(8, Math.min(window.innerHeight - h - 8, y + 14)) + 'px';
    },
  };
  window.B = B;
})();

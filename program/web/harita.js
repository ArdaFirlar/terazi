/* Fırsat haritası: tek Canvas. Uzaktan nokta, yakından logo.
   Masaüstü: tekerlek + sürükleme, + ve − düğmeleri. Telefon: iki parmakla yakınlaştırma, tek parmakla kaydırma. */
(function () {
  const LOGO_ESIK = 2.4;      // bu yakınlaştırmanın üstünde logolar görünür
  const logolar = new Map();  // ticker -> Image | 'yok'

  function logoAl(n) {
    if (!n.lg) return null;
    let im = logolar.get(n.t);
    if (im === undefined) {
      im = new Image();
      im.onload = () => { im._hazir = true; };
      im.onerror = () => { logolar.set(n.t, 'yok'); };
      im.src = V.logoUrl(n.t, n.lg);
      logolar.set(n.t, im);
    }
    return im === 'yok' ? null : im;
  }

  class Harita {
    constructor(kap, secenek = {}) {
      this.kap = kap;
      this.s = Object.assign({ izler: true, buyuk: false, tik: (t) => { location.hash = '#/sirket/' + t; } }, secenek);
      this.noktalar = [];
      this.gorunen = [];
      this.k = 1; this.tx = 0; this.ty = 0;
      this.kap.innerHTML = `
        <canvas aria-label="Fırsat haritası: yatay eksen güvenlik, dikey eksen beklenen getiri" role="img"></canvas>
        <div class="etiket" style="right:16px;top:14px;font-weight:600;letter-spacing:.08em;color:var(--good)">ALIM BÖLGESİ</div>
        <div class="etiket" style="left:16px;bottom:14px;font-weight:600;letter-spacing:.08em;color:var(--bad)">KAÇINILACAKLAR</div>
        <div class="etiket" style="left:16px;top:14px;color:var(--muted)">Spekülatif</div>
        <div class="etiket" style="right:16px;bottom:14px;color:var(--muted)">Güvenli ama getirisiz</div>
        <div class="zoom"><button type="button" aria-label="Yakınlaş" data-z="1">+</button><button type="button" aria-label="Uzaklaş" data-z="-1">−</button></div>
        <div class="ipucu-z"></div>`;
      this.c = kap.querySelector('canvas');
      this.ctx = this.c.getContext('2d');
      this.ipucuZ = kap.querySelector('.ipucu-z');
      kap.querySelectorAll('.zoom button').forEach(b => b.addEventListener('click', () => {
        const r = this.c.getBoundingClientRect();
        this.yakinlas(b.dataset.z > 0 ? 1.6 : 1 / 1.6, r.width / 2, r.height / 2);
      }));
      this._olaylar();
      this._ro = new ResizeObserver(() => this.boyutla());
      this._ro.observe(kap);
      this.boyutla();
      this._dongu = () => { if (this._kirli) { this._kirli = false; this.ciz(); } this._raf = requestAnimationFrame(this._dongu); };
      this._raf = requestAnimationFrame(this._dongu);
    }

    yokEt() { cancelAnimationFrame(this._raf); this._ro.disconnect(); B.ipucu(null); }

    veri(noktalar) { this.noktalar = noktalar; this._kirli = true; }
    secenek(o) { Object.assign(this.s, o); this._kirli = true; }

    boyutla() {
      const r = this.kap.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      this.w = r.width; this.h = r.height;
      this.c.width = Math.round(r.width * dpr); this.c.height = Math.round(r.height * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this._kirli = true;
    }

    // dünya (−1..1) → ekran
    ex(x) { const p = 18; return ((x + 1) / 2 * (this.w - 2 * p) + p) * this.k + this.tx; }
    ey(y) { const p = 18; return ((1 - y) / 2 * (this.h - 2 * p) + p) * this.k + this.ty; }

    yakinlas(f, cx, cy) {
      const yeni = Math.max(1, Math.min(40, this.k * f));
      f = yeni / this.k;
      this.tx = cx - (cx - this.tx) * f; this.ty = cy - (cy - this.ty) * f;
      this.k = yeni;
      this._sinirla();
      this._kirli = true;
    }

    _sinirla() {
      const minx = this.w - this.w * this.k, miny = this.h - this.h * this.k;
      this.tx = Math.min(0, Math.max(minx, this.tx));
      this.ty = Math.min(0, Math.max(miny, this.ty));
      if (this.k === 1) { this.tx = 0; this.ty = 0; }
    }

    _olaylar() {
      const c = this.c;
      const isaretciler = new Map();
      let son = null, basla = null, surukledi = false, pinch = null;
      c.addEventListener('wheel', (e) => {
        e.preventDefault();
        const r = c.getBoundingClientRect();
        this.yakinlas(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
      }, { passive: false });
      c.addEventListener('pointerdown', (e) => {
        c.setPointerCapture(e.pointerId);
        isaretciler.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (isaretciler.size === 1) { son = { x: e.clientX, y: e.clientY }; basla = { ...son }; surukledi = false; c.classList.add('tutuyor'); }
        if (isaretciler.size === 2) {
          const [a, b] = [...isaretciler.values()];
          pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), k: this.k };
        }
      });
      c.addEventListener('pointermove', (e) => {
        const r = c.getBoundingClientRect();
        if (isaretciler.has(e.pointerId)) {
          isaretciler.set(e.pointerId, { x: e.clientX, y: e.clientY });
          if (isaretciler.size === 2 && pinch) {
            const [a, b] = [...isaretciler.values()];
            const d = Math.hypot(a.x - b.x, a.y - b.y);
            const mx = (a.x + b.x) / 2 - r.left, my = (a.y + b.y) / 2 - r.top;
            this.yakinlas((pinch.k * d / pinch.d) / this.k, mx, my);
            surukledi = true;
            return;
          }
          if (isaretciler.size === 1 && son) {
            const dx = e.clientX - son.x, dy = e.clientY - son.y;
            if (Math.abs(e.clientX - basla.x) + Math.abs(e.clientY - basla.y) > 4) surukledi = true;
            this.tx += dx; this.ty += dy; this._sinirla(); this._kirli = true;
            son = { x: e.clientX, y: e.clientY };
            B.ipucu(null);
            return;
          }
        }
        if (e.pointerType === 'mouse') this._uzerinde(e.clientX - r.left, e.clientY - r.top, e.clientX, e.clientY);
      });
      const birak = (e) => {
        const r = c.getBoundingClientRect();
        isaretciler.delete(e.pointerId);
        if (isaretciler.size < 2) pinch = null;
        if (isaretciler.size === 0) {
          c.classList.remove('tutuyor');
          if (!surukledi && e.type === 'pointerup') {
            const n = this._bul(e.clientX - r.left, e.clientY - r.top);
            if (n) {
              if (e.pointerType !== 'mouse' && this._dokunulan !== n) {
                this._dokunulan = n; this._uzerinde(e.clientX - r.left, e.clientY - r.top, e.clientX, e.clientY, true);
              } else { this.s.tik(n.t); }
            } else { B.ipucu(null); this._dokunulan = null; }
          }
          son = null;
        }
      };
      c.addEventListener('pointerup', birak);
      c.addEventListener('pointercancel', birak);
      c.addEventListener('pointerleave', () => { if (!isaretciler.size) B.ipucu(null); });
    }

    _bul(sx, sy) {
      let en = null, ed = 1e9;
      for (const g of this.gorunen) {
        const d = Math.hypot(g.sx - sx, g.sy - sy);
        if (d < Math.max(8, g.r + 3) && d < ed) { ed = d; en = g.n; }
      }
      return en;
    }

    _uzerinde(sx, sy, cx, cy, dokunma) {
      const n = this._bul(sx, sy);
      this.c.style.cursor = n ? 'pointer' : '';
      if (!n) { B.ipucu(null); return; }
      B.ipucu(`<b>${B.esc(n.t)}</b> <span class="soluk">${B.esc(n.a || '')}</span><br>
        <span class="num">Güvenlik ${B.isaretli(n.x)} · Getiri ${B.isaretli(n.y)}</span><br>
        <span class="soluk">${B.esc(n.s || '')} · ${B.buyuk(n.m)}${n.i != null ? ' · iskonto ' + B.yuzde(n.i) : ''}</span>
        ${n.k ? `<br><span class="kotu-r">${n.k} kırmızı bayrak</span>` : ''}
        ${dokunma ? '<br><span class="soluk">Detay için tekrar dokun</span>' : ''}`, cx, cy);
    }

    ciz() {
      const ctx = this.ctx, t = B.tema(), w = this.w, h = this.h;
      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = t.plot; ctx.fillRect(0, 0, w, h);
      const ox = this.ex(0), oy = this.ey(0);
      ctx.fillStyle = t.goodZone; ctx.fillRect(ox, this.ey(1.2), this.ex(1.2) - ox, oy - this.ey(1.2));
      ctx.fillStyle = t.badZone; ctx.fillRect(this.ex(-1.2), oy, ox - this.ex(-1.2), this.ey(-1.2) - oy);
      ctx.strokeStyle = t.line; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(Math.round(ox) + .5, 0); ctx.lineTo(Math.round(ox) + .5, h);
      ctx.moveTo(0, Math.round(oy) + .5); ctx.lineTo(w, Math.round(oy) + .5); ctx.stroke();
      if (this.k > 1.5) {   // ızgara
        ctx.strokeStyle = t.line; ctx.globalAlpha = .35; ctx.beginPath();
        for (let v = -1; v <= 1.001; v += 0.25) {
          ctx.moveTo(this.ex(v), 0); ctx.lineTo(this.ex(v), h); ctx.moveTo(0, this.ey(v)); ctx.lineTo(w, this.ey(v));
        }
        ctx.stroke(); ctx.globalAlpha = 1;
      }
      const logoModu = this.k >= LOGO_ESIK;
      this.ipucuZ.textContent = logoModu ? 'Yakın görünüm: logolar' : 'Yaklaşınca logolar görünür';
      const olcek = Math.sqrt(this.k) * Math.min(1, Math.sqrt(this.w / 900));
      this.gorunen = [];
      // hareket izleri
      if (this.s.izler) {
        ctx.setLineDash([3, 3]); ctx.lineWidth = 1;
        for (const n of this.noktalar) {
          if (!n.iz || n.iz.length < 2) continue;
          if (!(n.pf || n.g === 'AL' || n.m > 5e10)) continue;
          ctx.strokeStyle = B.bolgeRenk(n.x, n.y, t); ctx.globalAlpha = .7;
          ctx.beginPath();
          n.iz.forEach(([x, y], i) => { const X = this.ex(x), Y = this.ey(y); i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
          ctx.lineTo(this.ex(n.x), this.ey(n.y)); ctx.stroke();
        }
        ctx.setLineDash([]); ctx.globalAlpha = 1;
      }
      // noktalar (küçükten büyüğe değil, büyük önce: küçükler üstte kalsın)
      const sirali = this.noktalar.slice().sort((a, b) => (b.m || 0) - (a.m || 0));
      const logoAdaylari = [];
      for (const n of sirali) {
        if (n.x == null || n.y == null) continue;
        const sx = this.ex(n.x), sy = this.ey(n.y);
        if (sx < -20 || sy < -20 || sx > w + 20 || sy > h + 20) continue;
        const r = Math.max(1.8, Math.min(9, 1.8 + 1.5 * Math.log10(Math.max(1, (n.m || 5e7) / 5e7)))) * Math.min(olcek, 2.2);
        this.gorunen.push({ n, sx, sy, r: logoModu ? 15 : r });
        if (logoModu) { logoAdaylari.push({ n, sx, sy }); continue; }
        if (n.sp) {   // spekülatif: değer üretilemedi, içi boş halka
          ctx.strokeStyle = t.neutral; ctx.lineWidth = 1; ctx.globalAlpha = .6;
          ctx.beginPath(); ctx.arc(sx, sy, Math.max(2, r * .8), 0, Math.PI * 2); ctx.stroke(); ctx.globalAlpha = 1;
        } else {
          ctx.fillStyle = B.bolgeRenk(n.x, n.y, t); ctx.globalAlpha = .88;
          ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); ctx.fill(); ctx.globalAlpha = 1;
        }
        if (n.pf) {
          ctx.lineWidth = 1.5; ctx.strokeStyle = t.text;
          ctx.beginPath(); ctx.arc(sx, sy, r + 3, 0, Math.PI * 2); ctx.stroke();
        }
      }
      if (logoModu) {
        const R = 15;
        for (const { n, sx, sy } of logoAdaylari.slice(0, 400)) {
          const renk = B.bolgeRenk(n.x, n.y, t);
          ctx.fillStyle = '#FFFFFF';
          ctx.beginPath(); ctx.arc(sx, sy, R, 0, Math.PI * 2); ctx.fill();
          ctx.lineWidth = n.pf ? 3 : 2; ctx.strokeStyle = n.pf ? t.text : renk; ctx.stroke();
          const im = logoAl(n);
          if (im && im._hazir) {
            ctx.save(); ctx.beginPath(); ctx.arc(sx, sy, R - 3, 0, Math.PI * 2); ctx.clip();
            ctx.drawImage(im, sx - (R - 4), sy - (R - 4), 2 * (R - 4), 2 * (R - 4)); ctx.restore();
            if (!im._ciz) { im._ciz = true; }
          } else {
            if (im && !im._hazir) setTimeout(() => { this._kirli = true; }, 300);
            ctx.fillStyle = '#16181D'; ctx.font = '700 10px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
            ctx.fillText(n.t.slice(0, 4), sx, sy + 0.5);
          }
          if (this.k >= LOGO_ESIK * 1.6) {
            ctx.fillStyle = t.text; ctx.font = '600 11px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'top';
            ctx.fillText(n.t, sx, sy + R + 3);
          }
        }
      }
    }
  }
  window.Harita = Harita;
})();

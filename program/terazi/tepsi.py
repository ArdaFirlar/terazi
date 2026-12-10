"""Windows sistem tepsisi: Model ve İşçi anahtarları, bildirimler."""
from __future__ import annotations

import logging
import webbrowser

log = logging.getLogger("terazi.tepsi")


def _simge(renk=(124, 196, 255)):
    from PIL import Image, ImageDraw
    boyut = 64
    im = Image.new("RGBA", (boyut, boyut), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(11, 14, 20, 255))
    c = renk + (255,)
    d.line((32, 12, 32, 52), fill=c, width=4)
    d.line((18, 52, 46, 52), fill=c, width=4)
    d.line((12, 22, 52, 22), fill=c, width=4)
    d.polygon([(12, 22), (5, 38), (19, 38)], outline=c, width=3)
    d.polygon([(52, 22), (45, 38), (59, 38)], outline=c, width=3)
    return im


class Tepsi:
    def __init__(self, motor, arayuz_url: str, kapat_cb):
        import pystray
        self.m = motor
        self.url = arayuz_url
        self.kapat_cb = kapat_cb
        P = pystray
        menu = P.Menu(
            P.MenuItem("Arayüzü aç", lambda: webbrowser.open(self.url), default=True),
            P.Menu.SEPARATOR,
            P.MenuItem("İşçi", self._isci, checked=lambda _: self.m.isci_acik),
            P.MenuItem("Model", self._model, checked=lambda _: self.m.model_acik),
            P.Menu.SEPARATOR,
            P.MenuItem("Şimdi fiyat kontrolü", lambda: self._is("fiyat_gunluk", "Günlük fiyat kontrolü")),
            P.MenuItem("Siteyi yayınla", lambda: self._is("site_yayinla", "Siteyi yayınla")),
            P.Menu.SEPARATOR,
            P.MenuItem("Çıkış", self._cikis),
        )
        self.icon = P.Icon("Terazi", _simge(), "Terazi", menu)
        motor.bildirim_cb = self.bildir

    def _isci(self, icon, item):
        self.m.durum_yaz("isci_acik", not self.m.isci_acik)
        icon.update_menu()

    def _model(self, icon, item):
        try:
            if self.m.model_acik:
                self.m.model_kapat()
            else:
                self.m.model_ac()
        except Exception as e:
            self.bildir("Model açılamadı", str(e))
        icon.update_menu()

    def _is(self, tur, baslik):
        from . import kuyruk as kq
        self.m.q.ekle(tur, {}, kq.ONCELIK_KULLANICI, baslik, tekil=tur)
        self.bildir("Terazi", f"{baslik} kuyruğa eklendi")

    def _cikis(self, icon, item):
        icon.visible = False
        icon.stop()
        self.kapat_cb()

    def bildir(self, baslik: str, metin: str):
        try:
            self.icon.notify(metin[:250], baslik[:60])
        except Exception:
            log.exception("bildirim gönderilemedi")

    def calistir(self):
        self.icon.run()

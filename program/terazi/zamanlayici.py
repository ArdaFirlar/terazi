"""Düzenli işler: sabah fiyat kontrolü, SEC beyan kontrolü, haftalık/aylık güncellemeler."""
from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime

from . import kuyruk as kq
from .store import simdi

log = logging.getLogger("terazi.zamanlayici")


class Zamanlayici:
    def __init__(self, motor):
        self.m = motor
        self._dur = threading.Event()
        self._t = threading.Thread(target=self._dongu, name="zamanlayici", daemon=True)

    def baslat(self):
        self._t.start()

    def durdur(self):
        self._dur.set()

    def _bir_kez(self, anahtar: str, deger: str) -> bool:
        """anahtar için bu değer (gün/hafta/ay) daha önce işlendiyse False."""
        if self.m.durum_al(f"zaman:{anahtar}") == deger:
            return False
        self.m.durum_yaz(f"zaman:{anahtar}", deger)
        return True

    def _dongu(self):
        son_sec = 0.0
        son_saatlik = 0.0
        while not self._dur.wait(30):
            try:
                if not self.m.isci_acik or not self.m.durum_al("kurulum_planlandi"):
                    continue
                kurulum_bitti = self.m.durum_al("son_degerleme") is not None
                a = self.m.ayarlar()
                simdi_yerel = datetime.now()
                bugun = date.today().isoformat()
                saat, dakika = (int(x) for x in a["zamanlama"]["fiyat_saati"].split(":"))
                # 1) Sabah fiyat kontrolü (hafta içi ve hafta sonu; eksik günleri tamamlar)
                if kurulum_bitti and (simdi_yerel.hour, simdi_yerel.minute) >= (saat, dakika) \
                        and self._bir_kez("fiyat", bugun):
                    self.m.q.ekle("fiyat_gunluk", {"tam": True}, kq.ONCELIK_GUNLUK, "Günlük fiyat kontrolü",
                                  tekil="fiyat_gunluk")
                    self.m.q.ekle("altin", {}, kq.ONCELIK_GUNLUK, "Altın fiyatı", tekil="altin")
                # 2) SEC: yeni beyanlar
                aralik = max(15, int(a["zamanlama"]["sec_kontrol_dk"])) * 60
                if kurulum_bitti and time.monotonic() - son_sec > aralik:
                    son_sec = time.monotonic()
                    self.m.q.ekle("sec_gunluk", {}, kq.ONCELIK_GUNLUK, "SEC yeni beyan kontrolü", tekil="sec_gunluk")
                # 3) Haftalık: ticker listesi, FRED, temizlik (pazartesi)
                hafta = f"{date.today().isocalendar()[0]}-{date.today().isocalendar()[1]}"
                if kurulum_bitti and self._bir_kez("haftalik", hafta):
                    self.m.q.ekle("sec_tickers", {}, kq.ONCELIK_NORMAL, "SEC ticker listesi", tekil="sec_tickers")
                    self.m.q.ekle("fred", {}, kq.ONCELIK_NORMAL, "FRED makro verileri", tekil="fred")
                    self.m.q.ekle("temizle", {}, kq.ONCELIK_ARKA, "Eski işleri temizle", tekil="temizle")
                    if a.get("ai", {}).get("haber_acik", True):
                        self.m.q.ekle("ai_haber_planla", {}, kq.ONCELIK_NORMAL, "Adaylar için haber taraması",
                                      tekil="ai_haber_planla")
                # 4) Aylık: yeni segment dönemi
                ay = date.today().strftime("%Y-%m")
                if kurulum_bitti and date.today().day >= 3 and self._bir_kez("aylik", ay):
                    self.m.q.ekle("fsnds_hepsi", {}, kq.ONCELIK_ARKA, "Yeni segment dönemi kontrolü", tekil="fsnds_hepsi")
                    self.m.q.ekle("logo_hepsi", {}, kq.ONCELIK_ARKA + 5, "Eksik logolar", tekil="logo_hepsi")
                # 5) Saatlik: model hatırlatması
                if time.monotonic() - son_saatlik > 3600:
                    son_saatlik = time.monotonic()
                    self.m.model_hatirlatma()
                self.m.durum_yaz("isci_nabiz", simdi())
            except Exception:
                log.exception("zamanlayıcı hatası")

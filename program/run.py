"""Terazi başlatıcı. Gömülü Python ile çalışır:  python\\pythonw.exe program\\run.py

Seçenekler:
  --sessiz     tarayıcıyı açma (Windows açılışında)
  --tepsisiz   tepsi simgesi olmadan çalış (test)
"""
import logging
import logging.handlers
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from terazi import SURUM, ayar  # noqa: E402


def dusuk_oncelik():
    if os.name == "nt":
        try:
            import ctypes
            BELOW_NORMAL = 0x00004000
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BELOW_NORMAL)
        except Exception:
            pass


def log_kur():
    klasor = ayar.klasor("log")
    h = logging.handlers.RotatingFileHandler(klasor / "terazi.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    kok = logging.getLogger()
    kok.setLevel(logging.INFO)
    kok.addHandler(h)
    if sys.stdout and sys.stdout.isatty():
        kok.addHandler(logging.StreamHandler(sys.stdout))
    # pythonw'da stderr yok: yerel (C düzeyi) çökmeler ve yakalanmamış hatalar iz bırakmadan kapanıyordu.
    try:
        import faulthandler
        global _COKME
        _COKME = open(klasor / "cokme.log", "a", encoding="utf-8")
        _COKME.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} başladı (pid {os.getpid()}) ---\n")
        _COKME.flush()
        faulthandler.enable(_COKME, all_threads=True)
    except Exception:
        pass
    sys.excepthook = lambda t, v, tb: logging.getLogger("terazi").critical("yakalanmamış hata", exc_info=(t, v, tb))
    threading.excepthook = lambda a: logging.getLogger("terazi").critical(
        "iş parçacığında yakalanmamış hata (%s)", a.thread.name if a.thread else "?", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def port_mesgul(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    sessiz = "--sessiz" in sys.argv
    tepsisiz = "--tepsisiz" in sys.argv
    url = f"http://127.0.0.1:{ayar.YEREL_PORT}/"
    if port_mesgul(ayar.YEREL_PORT):
        # zaten çalışıyor: yalnızca arayüzü aç
        if not sessiz:
            webbrowser.open(url)
        return
    dusuk_oncelik()
    log_kur()
    log = logging.getLogger("terazi")
    log.info("Terazi %s başlıyor; veri klasörü: %s", SURUM, ayar.veri_klasoru())

    from terazi.api import Sunucu, _kisayol_ayarla, _kisayol_var
    from terazi.motor import Motor
    from terazi.zamanlayici import Zamanlayici

    m = Motor()
    sunucu = Sunucu(m)
    sunucu.baslat()
    m.baslat()
    z = Zamanlayici(m)
    z.baslat()

    # Windows açılışında başlatma (ilk çalıştırmada bir kez; Ayarlar'dan kapatılabilir)
    try:
        if os.name == "nt" and not m.durum_al("kisayol_ayarlandi"):
            if m.ayarlar().get("baslangicta_calis", True) and not _kisayol_var():
                _kisayol_ayarla(True)
            m.durum_yaz("kisayol_ayarlandi", True)
    except Exception:
        log.exception("başlangıç kısayolu oluşturulamadı")

    if not sessiz:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()

    bitti = threading.Event()

    def kapat():
        log.info("Terazi kapanıyor")
        z.durdur()
        m.durdur()
        sunucu.durdur()
        bitti.set()

    if not tepsisiz:
        try:
            from terazi.tepsi import Tepsi
            Tepsi(m, url, kapat).calistir()
            return
        except Exception:
            log.exception("tepsi simgesi açılamadı; tepsisiz devam ediliyor")
    try:
        while not bitti.is_set():
            time.sleep(1)
    except KeyboardInterrupt:
        kapat()


if __name__ == "__main__":
    main()

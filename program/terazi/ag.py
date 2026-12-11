"""HTTP yardımcıları: yeniden deneme, ana makine başına hız sınırı, devam ettirilebilir indirme.

Yalnızca standart kütüphane (urllib). Şirket proxy'si varsa Windows ayarlarından
otomatik okunur (urllib.request.getproxies). SSL, Windows sertifika deposunu kullanır.
"""
import json
import logging
import os
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .ayar import SEC_USER_AGENT

log = logging.getLogger("terazi.ag")

# Ana makine başına en az aralık (saniye). SEC: en fazla 10 istek/sn → güvenli tarafta 8/sn.
_ARALIK = {
    "www.sec.gov": 0.125,
    "data.sec.gov": 0.125,
    "api.massive.com": 12.5,       # ücretsiz plan: dakikada 5 istek
    "api.polygon.io": 12.5,
    "api.stlouisfed.org": 0.6,
    "api.gold-api.com": 1.0,
    "api.github.com": 0.25,
    "api.gdeltproject.org": 5.5,   # GDELT: 5 saniyede bir istek
}
_son_istek: dict[str, float] = {}
_kilit = threading.Lock()


def _ssl_baglami() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    try:
        ctx.load_default_certs()
    except Exception:
        pass
    return ctx


_SSL = _ssl_baglami()
_ACICI = urllib.request.build_opener(
    urllib.request.ProxyHandler(urllib.request.getproxies()),
    urllib.request.HTTPSHandler(context=_SSL),
)


def _bekle(host: str) -> None:
    aralik = _ARALIK.get(host, 0.2)
    with _kilit:
        simdi = time.monotonic()
        son = _son_istek.get(host, 0.0)
        bekle = son + aralik - simdi
        _son_istek[host] = max(simdi, son + aralik)
    if bekle > 0:
        time.sleep(bekle)


def _basliklar(url: str, ek: dict | None) -> dict:
    host = urllib.parse.urlparse(url).hostname or ""
    b = {"Accept-Encoding": "identity"}
    if host.endswith("sec.gov"):
        b["User-Agent"] = SEC_USER_AGENT
    else:
        b["User-Agent"] = "Terazi/1.0 (kisisel deger tarama araci)"
    if ek:
        b.update(ek)
    return b


class AgHatasi(Exception):
    def __init__(self, mesaj, kod=None, govde=""):
        super().__init__(mesaj)
        self.kod = kod
        self.govde = govde


def istek(url: str, yontem: str = "GET", veri: bytes | None = None, basliklar: dict | None = None,
          deneme: int = 4, zaman_asimi: int = 60) -> bytes:
    host = urllib.parse.urlparse(url).hostname or ""
    son_hata = None
    for i in range(deneme):
        _bekle(host)
        req = urllib.request.Request(url, data=veri, method=yontem, headers=_basliklar(url, basliklar))
        try:
            with _ACICI.open(req, timeout=zaman_asimi) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            govde = ""
            try:
                govde = e.read().decode("utf-8", "replace")[:2000]
            except Exception:
                pass
            son_hata = AgHatasi(f"HTTP {e.code} {host}", e.code, govde)
            if e.code in (400, 401, 403, 404, 409, 422):
                raise son_hata
            bekleme = 2 ** i * (10 if e.code == 429 else 2)
            log.warning("HTTP %s (%s), %ss sonra yeniden denenecek", e.code, host, bekleme)
            time.sleep(bekleme)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            son_hata = AgHatasi(f"Bağlantı hatası {host}: {e}")
            time.sleep(2 ** i * 2)
    raise son_hata or AgHatasi("bilinmeyen ağ hatası")


def json_al(url: str, **kw):
    return json.loads(istek(url, **kw).decode("utf-8"))


def metin_al(url: str, **kw) -> str:
    return istek(url, **kw).decode("utf-8", "replace")


def indir(url: str, hedef: Path, ilerleme=None, beklenen_boyut: int | None = None, deneme: int = 6) -> Path:
    """Büyük dosyayı .part dosyasına parça parça indirir; yarıda kalırsa kaldığı yerden devam eder."""
    hedef = Path(hedef)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    if hedef.exists() and hedef.stat().st_size > 0:
        return hedef  # daha önce tamamlanmış
    gecici = hedef.with_suffix(hedef.suffix + ".part")
    host = urllib.parse.urlparse(url).hostname or ""
    for i in range(deneme):
        mevcut = gecici.stat().st_size if gecici.exists() else 0
        ek = {"Range": f"bytes={mevcut}-"} if mevcut else {}
        _bekle(host)
        req = urllib.request.Request(url, headers=_basliklar(url, ek))
        try:
            with _ACICI.open(req, timeout=120) as r:
                durum = getattr(r, "status", 200)
                if mevcut and durum != 206:
                    mevcut = 0  # sunucu devamı desteklemiyor, baştan
                toplam = r.headers.get("Content-Length")
                toplam = (int(toplam) + mevcut) if toplam else beklenen_boyut
                with open(gecici, "ab" if mevcut else "wb") as f:
                    son_bildirim = 0.0
                    while True:
                        parca = r.read(1 << 20)
                        if not parca:
                            break
                        f.write(parca)
                        mevcut += len(parca)
                        if ilerleme and time.monotonic() - son_bildirim > 2:
                            son_bildirim = time.monotonic()
                            ilerleme(mevcut, toplam)
            if toplam and mevcut < toplam:
                raise AgHatasi(f"eksik indirme {mevcut}/{toplam}")
            os.replace(gecici, hedef)
            return hedef
        except urllib.error.HTTPError as e:
            if e.code == 416 and gecici.exists():  # zaten tamamı inmiş
                os.replace(gecici, hedef)
                return hedef
            if e.code in (403, 404):
                raise AgHatasi(f"HTTP {e.code} {url}", e.code)
            log.warning("indirme HTTP %s, yeniden deneniyor", e.code)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, AgHatasi) as e:
            log.warning("indirme kesildi (%s), kaldığı yerden devam edilecek", e)
        time.sleep(min(60, 2 ** i * 3))
    raise AgHatasi(f"indirilemedi: {url}")

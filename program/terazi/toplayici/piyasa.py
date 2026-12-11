"""Fiyatlar (Massive Grouped Daily), makro (FRED) ve altın (ücretsiz spot API)."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .. import ag, ayar
from ..store import Store

log = logging.getLogger("terazi.piyasa")

MASSIVE_URL = "https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/{gun}?adjusted=true&include_otc=false&apiKey={k}"
FRED_URL = "https://api.stlouisfed.org/fred/series/observations?series_id={s}&api_key={k}&file_type=json&observation_start={b}"
ALTIN_KAYNAKLARI = [
    "https://api.gold-api.com/price/XAU",
    "https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD",
]
GRAM_ONS = 31.1035

FRED_SERILERI = {
    "M2SL": "M2 para arzı",
    "GDPC1": "Reel GSYH",
    "CPIAUCSL": "TÜFE",
    "DGS10": "10 yıllık faiz",
    "T10YIE": "10 yıllık başabaş enflasyon",
    "PCEPILFE": "Çekirdek PCE",
}


# Yabancı ihraççıların raporlama para birimini dolara çevirmek için FRED aylık ortalama kurları (H.10).
# (seri, ters) — ters=True: seri "1 birim = X USD" (EUR, GBP, AUD, NZD); değilse "1 USD = X birim".
KUR_SERILERI = {
    "CNY": ("EXCHUS", False), "JPY": ("EXJPUS", False), "EUR": ("EXUSEU", True), "GBP": ("EXUSUK", True),
    "CAD": ("EXCAUS", False), "KRW": ("EXKOUS", False), "INR": ("EXINUS", False), "BRL": ("EXBZUS", False),
    "CHF": ("EXSZUS", False), "TWD": ("EXTAUS", False), "MXN": ("EXMXUS", False), "HKD": ("EXHKUS", False),
    "SEK": ("EXSDUS", False), "NOK": ("EXNOUS", False), "DKK": ("EXDNUS", False), "SGD": ("EXSIUS", False),
    "AUD": ("EXUSAL", True), "NZD": ("EXUSNZ", True), "ZAR": ("EXSFUS", False), "THB": ("EXTHUS", False),
    "MYR": ("EXMAUS", False),
    # H.10'da olmayanlar (karar 101): OECD Main Economic Indicators aylık ortalama kurları (FRED'de; 1 USD = X birim)
    "CLP": ("CCUSMA02CLM618N", False), "ILS": ("CCUSMA02ILM618N", False), "RUB": ("CCUSMA02RUM618N", False),
    "IDR": ("CCUSMA02IDM618N", False), "PLN": ("CCUSMA02PLM618N", False),
    "CZK": ("CCUSMA02CZM618N", False), "HUF": ("CCUSMA02HUM618N", False), "ISK": ("CCUSMA02ISM618N", False),
    "COP": ("COLCCUSMA02STM", False),
    # ARS ve TRY bilerek yok: yüksek enflasyon muhasebesi (IAS 29) rakamları dönem sonu alım gücüne göre yeniden
    # düzenler; aylık ortalama kurla çevirmek eski yılları kat kat şişirir. (FRED: ARGCCUSMA02STM, CCUSMA02TRM618N)
    # FRED'de hiç olmayanlar: BIS aylık ortalama dolar kurları (anahtarsız; erişilemezse yalnızca uyarı)
    "PEN": ("BIS:M.PE.PEN.A", False), "PHP": ("BIS:M.PH.PHP.A", False),
}
BIS_URL = "https://stats.bis.org/api/v1/data/WS_XRU/{s}?startPeriod={b}&format=csv"


def _bis_kur(seri: str, bas: str) -> list[dict]:
    """BIS WS_XRU CSV'si → makro satırları (tarih = ayın ilk günü)."""
    import csv
    import io
    metin = ag.metin_al(BIS_URL.format(s=seri[4:], b=bas[:7]))
    satirlar = []
    for r in csv.DictReader(io.StringIO(metin)):
        try:
            satirlar.append({"seri": seri, "tarih": r["TIME_PERIOD"][:7] + "-01", "deger": float(r["OBS_VALUE"])})
        except (KeyError, ValueError, TypeError):
            continue
    return satirlar


class AnahtarYok(Exception):
    pass


def fiyat_klasoru() -> Path:
    return ayar.klasor("fiyat", "gunluk")


def gun_dosyasi(gun: date) -> Path:
    return fiyat_klasoru() / f"{gun.isoformat()}.parquet"


def grouped_daily(gun: date) -> int | None:
    """Bir işlem gününün tüm hisse kapanışları → Parquet. Tatil/hafta sonu ise None."""
    import polars as pl
    k = ayar.gizli("MASSIVE_API_KEY")
    if not k:
        raise AnahtarYok("MASSIVE_API_KEY gizli/terazi.env içinde yok")
    try:
        d = ag.json_al(MASSIVE_URL.format(gun=gun.isoformat(), k=k))
    except ag.AgHatasi as e:
        if e.kod == 403 and "NOT_AUTHORIZED" in (e.govde or ""):
            # Ücretsiz plan 2 yıldan eski veriye izin vermez
            return None
        raise
    sonuclar = d.get("results") or []
    if not sonuclar:
        return None
    # Massive sınıf ayracı nokta (BRK.B), SEC tire (BRK-B) kullanır: SEC biçimine çevir
    df = pl.DataFrame([{"ticker": (r.get("T") or "").replace(".", "-"), "acilis": r.get("o"), "yuksek": r.get("h"), "dusuk": r.get("l"),
                        "kapanis": r.get("c"), "hacim": r.get("v"), "vwap": r.get("vw")} for r in sonuclar],
                      schema={"ticker": pl.Utf8, "acilis": pl.Float64, "yuksek": pl.Float64, "dusuk": pl.Float64,
                              "kapanis": pl.Float64, "hacim": pl.Float64, "vwap": pl.Float64})
    hedef = gun_dosyasi(gun)
    df.write_parquet(hedef.with_suffix(".tmp"), compression="zstd")
    hedef.with_suffix(".tmp").replace(hedef)
    return df.height


def islem_gunleri_geriye(baslangic: date, adet: int) -> list[date]:
    gunler = []
    g = baslangic
    while len(gunler) < adet:
        if g.weekday() < 5:
            gunler.append(g)
        g -= timedelta(days=1)
    return gunler


def mevcut_gunler() -> list[date]:
    sonuc = []
    for p in fiyat_klasoru().glob("*.parquet"):
        try:
            sonuc.append(date.fromisoformat(p.stem))
        except ValueError:
            pass
    return sorted(sonuc)


def son_beklenen_gun(simdi_utc: datetime | None = None) -> date:
    """Grouped Daily'nin hazır olması beklenen en son işlem günü (ET gece yarısından sonra)."""
    simdi_utc = simdi_utc or datetime.now(timezone.utc)
    et = simdi_utc - timedelta(hours=5)   # kabaca ET (yaz saatinde 1 saat fark önemsiz)
    g = et.date() - timedelta(days=1)
    while g.weekday() >= 5:
        g -= timedelta(days=1)
    return g


def fiyat_ozet_guncelle(s: Store) -> int:
    """Son kapanış, 1 hafta önceki kapanış, 1 yıllık zirve, 20 günlük ortalama dolar hacmi → fiyat_son."""
    import polars as pl
    gunler = mevcut_gunler()
    if not gunler:
        return 0
    son = gunler[-1]
    dosyalar = [gun_dosyasi(g) for g in gunler if g >= son - timedelta(days=372)]
    df = pl.concat([pl.read_parquet(p).with_columns(pl.lit(p.stem).alias("tarih")) for p in dosyalar])
    son_gunler = sorted({p.stem for p in dosyalar})
    hafta_gunu = son_gunler[-6] if len(son_gunler) >= 6 else son_gunler[0]
    son20 = set(son_gunler[-20:])
    df = df.sort("tarih")
    ozet = (df.group_by("ticker").agg([
        pl.col("kapanis").last().alias("kapanis"),
        pl.col("tarih").last().alias("tarih"),
        pl.col("hacim").last().alias("hacim"),
        pl.col("yuksek").max().alias("zirve_1y"),
        (pl.col("kapanis") * pl.col("hacim")).filter(pl.col("tarih").is_in(list(son20))).mean().alias("dolar_hacim"),
    ]))
    hafta = (df.filter(pl.col("tarih") <= hafta_gunu).group_by("ticker")
             .agg(pl.col("kapanis").last().alias("hafta_once")))
    ozet = ozet.join(hafta, on="ticker", how="left")
    satirlar = [{"ticker": r["ticker"], "tarih": r["tarih"], "kapanis": r["kapanis"], "hacim": r["hacim"],
                 "hafta_once": r["hafta_once"]} for r in ozet.iter_rows(named=True) if r["ticker"]]
    for i in range(0, len(satirlar), 5000):
        s.upsert_toplu("fiyat_son", satirlar[i:i + 5000], ["ticker"])
    # zirve ve hacim, skorda kullanılmak üzere durum tablosunda değil, ayrı bir Parquet'te
    ozet.select(["ticker", "zirve_1y", "dolar_hacim"]).write_parquet(ayar.alt("fiyat", "ozet.parquet"))
    return len(satirlar)


def fiyat_istatistik() -> dict[str, dict]:
    import polars as pl
    p = ayar.alt("fiyat", "ozet.parquet")
    if not p.exists():
        return {}
    return {r["ticker"]: r for r in pl.read_parquet(p).iter_rows(named=True)}


_GECMIS_KILIT = __import__("threading").Lock()
_GECMIS_ONBELLEK: dict = {}


def fiyat_gecmisi(ticker: str, gun_sayisi: int = 800) -> list[tuple[str, float]]:
    # Not (karar 108): çok dosyalı scan_parquet API iş parçacığında yerel çökme
    # (access violation) yaptı; dosyalar kilit altında tek tek okunur, sonuç önbelleğe alınır.
    import polars as pl
    gunler = [g for g in mevcut_gunler() if g >= date.today() - timedelta(days=gun_sayisi)]
    if not gunler:
        return []
    anahtar = (ticker, gun_sayisi, max(gunler))
    with _GECMIS_KILIT:
        if anahtar in _GECMIS_ONBELLEK:
            return _GECMIS_ONBELLEK[anahtar]
        sonuc = []
        for g in sorted(gunler):
            try:
                df = pl.read_parquet(gun_dosyasi(g), columns=["ticker", "kapanis"])
            except Exception:
                continue
            k = df.filter(pl.col("ticker") == ticker)["kapanis"]
            if len(k):
                sonuc.append((Path(gun_dosyasi(g)).stem, k[0]))
        if len(_GECMIS_ONBELLEK) > 200:
            _GECMIS_ONBELLEK.clear()
        _GECMIS_ONBELLEK[anahtar] = sonuc
        return sonuc


# ---------------------------------------------------------------------------
def fred_guncelle(s: Store) -> int:
    k = ayar.gizli("FRED_API_KEY")
    if not k:
        raise AnahtarYok("FRED_API_KEY gizli/terazi.env içinde yok")
    n = 0
    for seri in FRED_SERILERI:
        son = s.tek("SELECT MAX(tarih) t FROM makro WHERE seri=?", (seri,))
        bas = son["t"] if son and son["t"] else "2000-01-01"
        d = ag.json_al(FRED_URL.format(s=seri, k=k, b=bas))
        satirlar = []
        for o in d.get("observations", []):
            try:
                satirlar.append({"seri": seri, "tarih": o["date"], "deger": float(o["value"])})
            except (ValueError, KeyError):
                continue
        s.upsert_toplu("makro", satirlar, ["seri", "tarih"])
        n += len(satirlar)
    # Kurlar: biri alınamazsa (seri kaldırılmış vb.) diğerleri sürer; o para birimiyle raporlayanlar değerlenmez.
    for pb, (seri, _) in KUR_SERILERI.items():
        son = s.tek("SELECT MAX(tarih) t FROM makro WHERE seri=?", (seri,))
        bas = son["t"] if son and son["t"] else "2005-01-01"
        if seri.startswith("BIS:"):
            try:
                satirlar = _bis_kur(seri, bas)
            except Exception as e:                   # ağ engeli, biçim değişikliği: diğer kurlar sürer
                log.warning("BIS kuru alınamadı %s (%s): %s", seri, pb, e)
                continue
            s.upsert_toplu("makro", satirlar, ["seri", "tarih"])
            n += len(satirlar)
            continue
        try:
            d = ag.json_al(FRED_URL.format(s=seri, k=k, b=bas))
        except ag.AgHatasi as e:
            log.warning("kur serisi alınamadı %s (%s): %s", seri, pb, e)
            continue
        satirlar = []
        for o in d.get("observations", []):
            try:
                satirlar.append({"seri": seri, "tarih": o["date"], "deger": float(o["value"])})
            except (ValueError, KeyError):
                continue
        s.upsert_toplu("makro", satirlar, ["seri", "tarih"])
        n += len(satirlar)
    return n


def kur_tablosu(s: Store) -> dict[str, dict[str, float]]:
    """{para birimi: {"YYYY-MM": 1 birimin USD karşılığı}} (aylık ortalama)."""
    sonuc: dict[str, dict[str, float]] = {}
    for pb, (seri, ters) in KUR_SERILERI.items():
        aylar = {}
        for r in s.sorgu("SELECT tarih, deger FROM makro WHERE seri=?", (seri,)):
            v = r["deger"]
            if v and v > 0:
                aylar[r["tarih"][:7]] = v if ters else 1.0 / v
        if aylar:
            sonuc[pb] = aylar
    return sonuc


def enflasyon_varsayimi(s: Store, a: dict) -> tuple[float, str]:
    """Kullanıcının enflasyon varsayımı: varsayılan M2 büyümesi − reel büyüme.

    Pencere `enflasyon_yil` (varsayılan 10 yıl, yıllık bileşik): kısa dönem sapmaları
    (ör. 2022-23'teki M2 daralması) varsayımı %1 tabanına itmesin diye uzun ortalama.
    """
    d = a["degerleme"]
    if d["enflasyon_kaynagi"] == "elle":
        return d["enflasyon_elle"], "elle girildi"

    def cagr(seri, yil=5):
        rows = s.sorgu("SELECT tarih, deger FROM makro WHERE seri=? ORDER BY tarih", (seri,))
        if len(rows) < 2:
            return None
        son = rows[-1]
        hedef = f"{int(son['tarih'][:4]) - yil}{son['tarih'][4:]}"
        bas = next((r for r in rows if r["tarih"] >= hedef), None)
        if not bas or bas["deger"] <= 0:
            return None
        return (son["deger"] / bas["deger"]) ** (1 / yil) - 1
    yil = int(d.get("enflasyon_yil") or 10)
    m2, gdp = cagr("M2SL", yil), cagr("GDPC1", yil)
    if m2 is None or gdp is None:
        return d["enflasyon_elle"], "FRED verisi yok; elle değer kullanıldı"
    deger = max(0.01, min(0.08, m2 - gdp))
    return deger, f"{yil} yıllık ort.: M2 %{m2 * 100:.1f} − reel büyüme %{gdp * 100:.1f}"


def _altin_ons() -> float:
    """Ücretsiz spot altın kaynakları sırayla denenir (biri çökerse diğeri)."""
    hatalar = []
    for url in ALTIN_KAYNAKLARI:
        try:
            d = ag.json_al(url, deneme=2)
            if isinstance(d, dict) and d.get("price"):
                return float(d["price"])
            if isinstance(d, list) and d:   # Swissquote: bid/ask ortası
                p = d[0]["spreadProfilePrices"][0]
                return (float(p["bid"]) + float(p["ask"])) / 2
        except Exception as e:
            hatalar.append(f"{url.split('/')[2]}: {e}")
    raise ag.AgHatasi("altın fiyatı alınamadı: " + " | ".join(hatalar))


def altin_guncelle(s: Store) -> float:
    ons = _altin_ons()
    s.upsert("altin", {"tarih": date.today().isoformat(), "ons_usd": ons, "gram_usd": ons / GRAM_ONS}, ["tarih"])
    return ons

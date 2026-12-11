"""SEC EDGAR: ticker listesi, toplu ZIP (companyfacts + submissions), günlük artımlı güncelleme.

Erişim kuralları: en fazla 10 istek/sn (ag.py 8/sn uygular), User-Agent'ta ad ve e-posta.
"""
from __future__ import annotations

import json
import logging
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path

from .. import ag, ayar, metrik
from ..store import Store

log = logging.getLogger("terazi.sec")

TICKER_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
FACTS_ZIP_URL = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
SUB_ZIP_URL = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUB_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
GUNLUK_INDEX_URL = "https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/form.{ymd}.idx"

ILGILI_FORMLAR = {"10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A",
                  "8-K", "8-K/A", "NT 10-K", "NT 10-Q", "DEF 14A", "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A",
                  "SCHEDULE 13D", "SCHEDULE 13G"}
FINANSAL_FORMLAR = {"10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A"}


def facts_yolu(cik: int) -> Path:
    return ayar.alt("sec", "facts", f"{cik}.parquet")


def denetci_yolu(cik: int) -> Path:
    return ayar.alt("sec", "facts", f"{cik}_denetci.json")


def meta_yolu(cik: int) -> Path:
    return ayar.alt("sec", "facts", f"{cik}_meta.json")


def meta_oku(cik: int) -> dict:
    p = meta_yolu(cik)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def beyan_haritasi(s: Store, cik: int | None = None) -> dict[int, list[dict]]:
    """{cik: [{accn, form, filed}]} finansal beyanlar (companyfacts'te eksik olanları tamamlamak için)."""
    from .xbrl_ek import FINANSAL
    soru = ",".join("?" * len(FINANSAL))
    ek, arg = ("AND cik=?", [cik]) if cik is not None else ("", [])
    h: dict[int, list[dict]] = {}
    for r in s.sorgu(f"SELECT cik, accn, form, filed FROM beyan WHERE form IN ({soru}) {ek}", [*FINANSAL, *arg]):
        h.setdefault(r["cik"], []).append({"accn": r["accn"], "form": r["form"], "filed": r["filed"]})
    return h


def _tamamla(cik: int, cf: dict, beyanlar: dict[int, list[dict]]) -> dict:
    from . import xbrl_ek
    try:
        cf, n = xbrl_ek.tamamla(cik, cf, beyanlar.get(cik, []))
        if n:
            log.info("companyfacts'te eksik %d beyan XBRL örneğinden eklendi (CIK %s)", n, cik)
    except Exception:
        log.exception("XBRL tamamlama başarısız (CIK %s)", cik)
    return cf


def donusum(s: Store) -> tuple[dict, dict[int, float]]:
    """(kur tablosu, ADR oranları) — yabancı ihraççıların verisini dolara ve ADS'ye çevirmek için."""
    from .piyasa import kur_tablosu
    try:
        adr = {r["cik"]: r["adr_orani"] for r in s.sorgu("SELECT cik, adr_orani FROM yabanci WHERE adr_orani > 0")}
    except Exception:
        adr = {}
    return kur_tablosu(s), adr


# ---------------------------------------------------------------------------
def ticker_listesi_guncelle(s: Store) -> int:
    """company_tickers_exchange.json → sirket tablosu (CIK başına birincil ticker)."""
    d = ag.json_al(TICKER_URL)
    alanlar = d["fields"]
    i_cik, i_ad, i_t, i_b = (alanlar.index(k) for k in ("cik", "name", "ticker", "exchange"))
    gorulen: dict[int, dict] = {}
    for r in d["data"]:
        cik = int(r[i_cik])
        if cik in gorulen:
            continue  # ilk ticker birincil sayılır (ör. GOOGL)
        gorulen[cik] = {"cik": cik, "ad": r[i_ad], "ticker": (r[i_t] or "").upper(), "borsa": r[i_b] or ""}
    mevcut = {x["cik"] for x in s.sorgu("SELECT cik FROM sirket")}
    s.upsert_toplu("sirket", [{"cik": v["cik"], "ad": v["ad"], "ticker": v["ticker"], "borsa": v["borsa"], "durum": "aktif"}
                              for v in gorulen.values() if v["cik"] in mevcut], ["cik"])
    yeni = [{"cik": v["cik"], "ad": v["ad"], "ticker": v["ticker"], "borsa": v["borsa"], "durum": "aktif"}
            for v in gorulen.values() if v["cik"] not in mevcut]
    s.upsert_toplu("sirket", yeni, ["cik"])
    # listeden çıkanları işaretle
    s.calistir("UPDATE sirket SET durum='listeden_cikti' WHERE cik NOT IN (%s)" %
               ",".join(str(c) for c in gorulen) if gorulen else "SELECT 1")
    return len(gorulen)


def evren(s: Store, a: dict) -> list[dict]:
    """Taranan şirketler: izin verilen borsalarda listeli olanlar (OTC hariç)."""
    borsalar = a["filtre"]["borsalar"]
    soru = ",".join("?" * len(borsalar))
    return s.sorgu(f"SELECT * FROM sirket WHERE borsa IN ({soru}) AND durum != 'listeden_cikti'", borsalar)


# ---------------------------------------------------------------------------
def toplu_indir(hangisi: str, ilerleme=None) -> Path:
    url = FACTS_ZIP_URL if hangisi == "facts" else SUB_ZIP_URL
    hedef = ayar.alt("sec", "ham", f"{hangisi}.zip")
    return ag.indir(url, hedef, ilerleme=ilerleme)


def _submissions_satirlari(sub: dict, cik: int, kesim: str) -> tuple[dict, list[dict]]:
    bilgi = {
        "sic": sub.get("sic") or "", "website": sub.get("website") or sub.get("investorWebsite") or "",
        "fye": sub.get("fiscalYearEnd") or "", "kategori": sub.get("category") or "",
    }
    r = sub.get("filings", {}).get("recent", {})
    formlar = r.get("form", [])
    beyanlar = []
    son_fin = None
    for i, f in enumerate(formlar):
        filed = r["filingDate"][i]
        if f in FINANSAL_FORMLAR and (son_fin is None or filed > son_fin[0]):
            son_fin = (filed, f)
        if f not in ILGILI_FORMLAR or filed < kesim:
            continue
        beyanlar.append({"accn": r["accessionNumber"][i], "cik": cik, "form": f, "filed": filed,
                         "rapor_tarihi": (r.get("reportDate") or [""] * len(formlar))[i] or "",
                         "items": (r.get("items") or [""] * len(formlar))[i] or ""})
    if son_fin:
        bilgi["son_beyan_tarihi"], bilgi["son_beyan_formu"] = son_fin
    return bilgi, beyanlar


def submissions_isle(s: Store, cikler: set[int], ilerleme=None) -> int:
    zyol = ayar.alt("sec", "ham", "submissions.zip")
    kesim = (date.today() - timedelta(days=4 * 365)).isoformat()
    n = 0
    with zipfile.ZipFile(zyol) as z:
        adlar = {int(m.group(1)): ad for ad in z.namelist()
                 if (m := re.fullmatch(r"CIK(\d{10})\.json", ad))}
        hedef = [c for c in cikler if c in adlar]
        guncellemeler, tum_beyanlar = [], []
        for i, cik in enumerate(hedef):
            try:
                sub = json.loads(z.read(adlar[cik]))
            except Exception as e:
                log.warning("submissions okunamadı %s: %s", cik, e)
                continue
            bilgi, beyanlar = _submissions_satirlari(sub, cik, kesim)
            bilgi.update({"cik": cik, "sektor": ayar.sektor(bilgi["sic"]), "deger_turu": ayar.degerleme_turu(bilgi["sic"])})
            guncellemeler.append(bilgi)
            tum_beyanlar.extend(beyanlar)
            n += 1
            if len(guncellemeler) >= 500:
                _sirket_bilgi_yaz(s, guncellemeler)
                s.upsert_toplu("beyan", tum_beyanlar, ["accn"])
                guncellemeler, tum_beyanlar = [], []
                if ilerleme:
                    ilerleme(i / max(1, len(hedef)), f"submissions {i}/{len(hedef)}")
        _sirket_bilgi_yaz(s, guncellemeler)
        s.upsert_toplu("beyan", tum_beyanlar, ["accn"])
    return n


def _sirket_bilgi_yaz(s: Store, liste: list[dict]) -> None:
    if not liste:
        return
    kolonlar = ["sic", "website", "fye", "kategori", "sektor", "deger_turu", "son_beyan_tarihi", "son_beyan_formu"]
    for b in liste:
        for k in kolonlar:
            b.setdefault(k, None)
    s.toplu("UPDATE sirket SET " + ",".join(f"{k}=COALESCE(?, {k})" for k in kolonlar) + ", updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE cik=?",
            [[b[k] for k in kolonlar] + [b["cik"]] for b in liste])


def facts_isle(s: Store, cikler: set[int], ilerleme=None) -> list[int]:
    """companyfacts.zip → her şirket için Parquet (point-in-time uzun biçim)."""
    zyol = ayar.alt("sec", "ham", "facts.zip")
    islenen = []
    kur, adr = donusum(s)
    beyanlar = beyan_haritasi(s)
    with zipfile.ZipFile(zyol) as z:
        adlar = {int(m.group(1)): ad for ad in z.namelist()
                 if (m := re.fullmatch(r"CIK(\d{10})\.json", ad))}
        hedef = [c for c in cikler if c in adlar]
        for i, cik in enumerate(hedef):
            try:
                cf = _tamamla(cik, json.loads(z.read(adlar[cik])), beyanlar)
                _facts_kaydet(cik, cf, kur, adr.get(cik))
                islenen.append(cik)
            except Exception as e:
                log.warning("facts işlenemedi %s: %s", cik, e)
            if ilerleme and i % 100 == 0:
                ilerleme(i / max(1, len(hedef)), f"companyfacts {i}/{len(hedef)}")
    t = date.today().isoformat()
    s.toplu("UPDATE sirket SET facts_tarihi=? WHERE cik=?", [[t, c] for c in islenen])
    return islenen


def _facts_kaydet(cik: int, cf: dict, kur: dict | None = None, adr: float | None = None) -> None:
    satirlar, denetci, meta = metrik.facts_cikar(cf, kur, adr)
    metrik.parquet_yaz(satirlar, facts_yolu(cik))
    denetci_yolu(cik).write_text(json.dumps(denetci, ensure_ascii=False), encoding="utf-8")
    meta_yolu(cik).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def facts_yeniden(s: Store, cikler: set[int], ilerleme=None) -> tuple[int, int]:
    """Kavram listesi ya da çeviri kuralları değişince tüm şirketlerin Parquet'ini yeniden üretir: indirilmiş
    companyfacts.zip'ten; ZIP'ten sonra yeni finansal beyan vermiş olanlar API'den (ZIP onlar için eski).
    (ZIP'ten işlenen, API'den işlenen)"""
    zyol = ayar.alt("sec", "ham", "facts.zip")
    if not zyol.exists():
        raise FileNotFoundError("companyfacts.zip yok; önce toplu indirme çalışmalı")
    zip_gun = (date.fromtimestamp(zyol.stat().st_mtime) - timedelta(days=1)).isoformat()
    soru = ",".join("?" * len(FINANSAL_FORMLAR))
    yeni = {r["cik"] for r in s.sorgu(f"SELECT DISTINCT cik FROM beyan WHERE filed >= ? AND form IN ({soru})",
                                      [zip_gun, *FINANSAL_FORMLAR])} & cikler
    n_zip = len(facts_isle(s, cikler - yeni, (lambda o, m: ilerleme(o * 0.85, m)) if ilerleme else None))
    kur, adr = donusum(s)
    n_api = 0
    for i, cik in enumerate(sorted(yeni)):
        try:
            n_api += facts_api(s, cik, kur, adr.get(cik))
        except ag.AgHatasi as e:
            log.warning("companyfacts alınamadı %s: %s", cik, e)
        if ilerleme and i % 20 == 0:
            ilerleme(0.85 + 0.15 * i / max(1, len(yeni)), f"API'den {i}/{len(yeni)}")
    return n_zip, n_api


def facts_api(s: Store, cik: int, kur: dict | None = None, adr: float | None = None) -> bool:
    """Tek şirketin companyfacts'ini API'den çekip işler (404: XBRL'i yok)."""
    if kur is None:
        kur, adr_tum = donusum(s)
        adr = adr_tum.get(cik)
    try:
        cf = ag.json_al(FACTS_URL.format(cik=cik))
    except ag.AgHatasi as e:
        if e.kod != 404:
            raise
        return False
    cf = _tamamla(cik, cf, beyan_haritasi(s, cik))
    _facts_kaydet(cik, cf, kur, adr)
    s.calistir("UPDATE sirket SET facts_tarihi=? WHERE cik=?", (date.today().isoformat(), cik))
    return True


def sirket_guncelle(s: Store, cik: int) -> None:
    """Tek şirket: companyfacts + submissions API'den yeniden çekilir (yeni beyan geldiğinde)."""
    try:
        kur, adr = donusum(s)
        cf = ag.json_al(FACTS_URL.format(cik=cik))
        cf = _tamamla(cik, cf, beyan_haritasi(s, cik))
        _facts_kaydet(cik, cf, kur, adr.get(cik))
        s.calistir("UPDATE sirket SET facts_tarihi=? WHERE cik=?", (date.today().isoformat(), cik))
    except ag.AgHatasi as e:
        if e.kod != 404:
            raise
    sub = ag.json_al(SUB_URL.format(cik=cik))
    kesim = (date.today() - timedelta(days=4 * 365)).isoformat()
    bilgi, beyanlar = _submissions_satirlari(sub, cik, kesim)
    bilgi.update({"cik": cik, "sektor": ayar.sektor(bilgi["sic"]), "deger_turu": ayar.degerleme_turu(bilgi["sic"])})
    _sirket_bilgi_yaz(s, [bilgi])
    s.upsert_toplu("beyan", beyanlar, ["accn"])


def sirket_verisi(cik: int) -> tuple[list[dict], list[dict]]:
    satirlar = metrik.parquet_oku(facts_yolu(cik))
    dy = denetci_yolu(cik)
    denetci = json.loads(dy.read_text(encoding="utf-8")) if dy.exists() else []
    return satirlar, denetci


# ---------------------------------------------------------------------------
_SATIR_FORM = re.compile(r"^(?P<form>\S+(?: \S+)*?)\s{2,}(?P<ad>.+?)\s{2,}(?P<cik>\d+)\s+(?P<tarih>\d{8})\s+(?P<dosya>edgar/\S+)\s*$")
_SATIR_SIRKET = re.compile(r"^(?P<ad>.+?)\s{2,}(?P<form>\S+(?: \S+)*?)\s{2,}(?P<cik>\d+)\s+(?P<tarih>\d{8})\s+(?P<dosya>edgar/\S+)\s*$")


def gunluk_index(gun: date) -> list[dict] | None:
    """O günün beyan listesi (form.idx, yoksa company.idx). Henüz yayınlanmadıysa None."""
    q = (gun.month - 1) // 3 + 1
    kok = f"https://www.sec.gov/Archives/edgar/daily-index/{gun.year}/QTR{q}/"
    ymd = gun.strftime("%Y%m%d")
    for ad, desen in ((f"form.{ymd}.idx", _SATIR_FORM), (f"company.{ymd}.idx", _SATIR_SIRKET)):
        try:
            metin = ag.metin_al(kok + ad)
        except ag.AgHatasi as e:
            if e.kod in (403, 404):
                continue
            raise
        satirlar = []
        basladi = False
        for satir in metin.splitlines():
            if satir.startswith("-----"):
                basladi = True
                continue
            if not basladi:
                continue
            m = desen.match(satir)
            if m:
                satirlar.append({"form": m["form"], "cik": int(m["cik"]), "filed": m["tarih"], "dosya": m["dosya"]})
        return satirlar
    return None


FORM4_KOK = "https://www.sec.gov/Archives/"


def form4_isle(s: Store, dosya: str, evren_cikler: set[int]) -> int:
    """Form 4 tam metni → açık piyasa alım (P) / satım (S) işlemleri."""
    import xml.etree.ElementTree as ET
    metin = ag.metin_al(FORM4_KOK + dosya)
    m = re.search(r"<XML>\s*(.*?)\s*</XML>", metin, re.S)
    if not m:
        return 0
    try:
        kok = ET.fromstring(m.group(1).strip())
    except ET.ParseError:
        return 0

    def bul(el, yol):
        x = el.find(yol)
        return (x.text or "").strip() if x is not None and x.text else ""
    try:
        issuer = int(bul(kok, "issuer/issuerCik") or 0)
    except ValueError:
        return 0
    if issuer not in evren_cikler:
        return 0
    accn = re.search(r"(\d{10}-\d{2}-\d{6})", dosya)
    accn = accn.group(1) if accn else dosya
    kisi = bul(kok, "reportingOwner/reportingOwnerId/rptOwnerName")
    unvan = bul(kok, "reportingOwner/reportingOwnerRelationship/officerTitle")
    if not unvan and bul(kok, "reportingOwner/reportingOwnerRelationship/isDirector") in ("1", "true"):
        unvan = "Yönetim kurulu üyesi"
    satirlar = []
    for t in kok.findall("nonDerivativeTable/nonDerivativeTransaction"):  # noqa: E501
        kod = bul(t, "transactionCoding/transactionCode")
        if kod not in ("P", "S"):
            continue
        try:
            adet = float(bul(t, "transactionAmounts/transactionShares/value") or 0)
            fiyat = float(bul(t, "transactionAmounts/transactionPricePerShare/value") or 0)
        except ValueError:
            continue
        if fiyat > 100_000 or adet * fiyat > 2e9:   # yazım hatası olan beyanlar
            continue
        satirlar.append({"cik": issuer, "accn": accn, "tarih": bul(t, "transactionDate/value")[:10], "kisi": kisi,
                         "unvan": unvan, "kod": kod, "adet": adet, "fiyat": fiyat, "deger": adet * fiyat})
    if satirlar:
        s.upsert_toplu("insider_islem", satirlar, ["accn", "kisi", "tarih", "kod", "adet", "fiyat"])
    return len(satirlar)


def insider_ozet_guncelle(s: Store, cikler: list[int] | None = None) -> None:
    """Son 12 ayın açık piyasa insider işlemleri → insider tablosu."""
    kesim = (date.today() - timedelta(days=365)).isoformat()
    kosul = ""
    params: list = [kesim]
    if cikler:
        kosul = f" AND cik IN ({','.join(str(int(c)) for c in cikler)})"
    rows = s.sorgu(
        "SELECT cik, SUM(CASE WHEN kod='P' THEN deger ELSE 0 END) alim_usd, "
        "SUM(CASE WHEN kod='S' THEN deger ELSE 0 END) satim_usd, "
        "SUM(CASE WHEN kod='P' THEN 1 ELSE 0 END) alim_islem, SUM(CASE WHEN kod='S' THEN 1 ELSE 0 END) satim_islem, "
        "COUNT(DISTINCT CASE WHEN kod='P' THEN kisi END) alici_sayisi, MAX(tarih) son_islem "
        f"FROM insider_islem WHERE tarih >= ? AND fiyat <= 100000 AND deger <= 2e9{kosul} GROUP BY cik", params)
    s.upsert_toplu("insider", rows, ["cik"])

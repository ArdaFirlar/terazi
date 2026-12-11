"""SEC veri setleri:
- Financial Statement and Notes Data Sets → segment kırılımları (gelir ve segment faaliyet kârı)
- Insider Transactions Data Sets → Form 4 açık piyasa işlemleri (toplu başlangıç)

Liste sayfaları taranır; dosya adları/yolları SEC tarafından değişebildiği için sabit yazılmaz.
"""
from __future__ import annotations

import logging
import re
import shutil
import zipfile
from datetime import date, timedelta
from pathlib import Path

from .. import ag, ayar
from ..store import Store

log = logging.getLogger("terazi.veriseti")

NOTES_SAYFA = "https://www.sec.gov/data-research/sec-markets-data/financial-statement-notes-data-sets"
INSIDER_SAYFA = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"

GELIR_ETIKETLERI = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                    "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet"]
KAR_ETIKETLERI = ["OperatingIncomeLoss"]
EKSENLER = {"ProductOrService": "urun", "BusinessSegments": "faaliyet", "Geographical": "cografya",
            "StatementBusinessSegments": "faaliyet", "StatementGeographical": "cografya"}


def _liste(sayfa: str, desen: str) -> list[tuple[str, str]]:
    html = ag.metin_al(sayfa)
    sonuc = []
    for href in re.findall(r'href="([^"]+\.zip)"', html):
        m = re.search(desen, href)
        if m:
            url = href if href.startswith("http") else "https://www.sec.gov" + href
            sonuc.append((m.group(1), url))
    # tekrarları at, yeniden eskiye
    gor = {}
    for d, u in sonuc:
        gor.setdefault(d, u)
    return sorted(gor.items(), reverse=True)


def notes_listesi() -> list[tuple[str, str]]:
    """[(dönem, url)] ör. ('2026_10', ...), ('2015q1', ...)"""
    return _liste(NOTES_SAYFA, r"/(\d{4}(?:q\d|_\d{2}))_notes\.zip$")


def insider_listesi() -> list[tuple[str, str]]:
    return _liste(INSIDER_SAYFA, r"/(\d{4}q\d)_form345\.zip$")


def donem_yili(donem: str) -> int:
    return int(donem[:4])


def segment_klasoru() -> Path:
    return ayar.klasor("sec", "segment")


def notes_isle(donem: str, url: str, sakla: bool = False, ilerleme=None) -> int:
    """Bir notes dönemini indirir, segment satırlarını Parquet'e yazar, ham dosyayı siler."""
    import polars as pl
    hedef_parquet = segment_klasoru() / f"{donem}.parquet"
    zyol = ayar.alt("sec", "ham", "notes", f"{donem}_notes.zip")
    ag.indir(url, zyol, ilerleme=(lambda a, b: ilerleme(a / b if b else 0, f"{donem} indiriliyor")) if ilerleme else None)
    gecici = ayar.alt("sec", "ham", "notes", f"_{donem}")
    if gecici.exists():
        shutil.rmtree(gecici, ignore_errors=True)
    gecici.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zyol) as z:
            adlar = {Path(n).stem.lower(): n for n in z.namelist()}
            for k in ("sub", "num", "dim"):
                if k in adlar:
                    z.extract(adlar[k], gecici)
        def yol(k):
            return gecici / adlar[k] if k in adlar else None
        oku = dict(separator="\t", quote_char=None, infer_schema=False, encoding="utf8-lossy",
                   truncate_ragged_lines=True)
        sub = (pl.scan_csv(yol("sub"), **oku)
               .select(["adsh", "cik", "form", "fy", "fp", "period", "filed"])
               .filter(pl.col("form").is_in(["10-K", "10-Q", "10-K/A", "10-Q/A", "20-F", "40-F", "10-KT"])))
        num = pl.scan_csv(yol("num"), **oku)
        kolonlar = num.collect_schema().names()
        etiketler = GELIR_ETIKETLERI + KAR_ETIKETLERI
        temel = num.filter(pl.col("tag").is_in(etiketler) & (pl.col("uom") == "USD")
                           & pl.col("qtrs").is_in(["1", "4"]))
        if "coreg" in kolonlar:
            temel = temel.filter(pl.col("coreg").is_null() | (pl.col("coreg") == ""))
        if "dimh" in kolonlar and yol("dim") is not None:
            dim = pl.scan_csv(yol("dim"), **oku).select(["dimhash", "segments"])
            temel = (temel.filter(pl.col("dimn") == "1")
                     .join(dim, left_on="dimh", right_on="dimhash", how="inner"))
        elif "segments" in kolonlar:
            temel = temel.filter(pl.col("segments").is_not_null() & (pl.col("segments") != "")
                                 & ~pl.col("segments").str.contains(";.+;"))
        else:
            return 0
        df = (temel.join(sub, on="adsh", how="inner")
              .with_columns([
                  pl.col("segments").str.extract(r"^([^=]+)=", 1).alias("eksen_ham"),
                  pl.col("segments").str.extract(r"=([^;]+)", 1).alias("uye"),
                  pl.col("value").cast(pl.Float64, strict=False).alias("deger"),
                  pl.col("cik").cast(pl.Int64, strict=False),
              ])
              .with_columns(pl.col("eksen_ham").str.replace(r"^(srt|us-gaap):", "").str.replace(r"Axis$", "")
                            .alias("eksen_ham"))
              .filter(pl.col("eksen_ham").is_in(list(EKSENLER)))
              .with_columns(pl.col("eksen_ham").replace_strict(EKSENLER, default=None).alias("eksen"))
              .select(["cik", "adsh", "form", "fy", "fp", "filed", "tag", "ddate", "qtrs", "eksen", "uye", "deger"])
              .filter(pl.col("deger").is_not_null() & pl.col("uye").is_not_null())
              .collect())
        gecici_p = hedef_parquet.with_suffix(".tmp")
        df.write_parquet(gecici_p, compression="zstd")
        gecici_p.replace(hedef_parquet)
        return df.height
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
        if not sakla and zyol.exists():
            zyol.unlink()


def segment_oku(cik: int) -> list[dict]:
    import polars as pl
    klasor = segment_klasoru()
    dosyalar = sorted(klasor.glob("*.parquet"))
    if not dosyalar:
        return []
    df = pl.scan_parquet([str(d) for d in dosyalar]).filter(pl.col("cik") == cik).collect()
    return df.to_dicts()


def _uye_adi(uye: str) -> str:
    ad = re.sub(r"Member$", "", uye)
    ad = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z]{2})(?=[A-Z][a-z])", " ", ad)
    return ad.strip()


def segment_serisi(satirlar: list[dict], eksen: str, siklik: str) -> dict:
    """Segment satırları → {donemler: [...], kalemler: [{ad, degerler{donem: v}, marj{donem: m}}]}"""
    from ..metrik import _etiket_ceyrek, _etiket_yil
    qtrs = "4" if siklik == "yillik" else "1"
    gelir: dict[str, dict[str, tuple]] = {}   # uye -> donem -> (filed, deger)
    kar: dict[str, dict[str, tuple]] = {}
    for r in satirlar:
        if r["eksen"] != eksen or r["qtrs"] != qtrs:
            continue
        try:
            d = date(int(r["ddate"][:4]), int(r["ddate"][4:6]), int(r["ddate"][6:8]))
        except (ValueError, TypeError):
            continue
        donem = str(_etiket_yil(d)) if siklik == "yillik" else _etiket_ceyrek(d)
        hedef = kar if r["tag"] in KAR_ETIKETLERI else gelir
        # Etiket başına en son beyan (düzeltilmiş değer) tutulur
        mevcut = hedef.setdefault(r["uye"], {}).setdefault(donem, {}).get(r["tag"])
        if mevcut is None or (r["filed"] or "") > mevcut[0]:
            hedef[r["uye"]][donem][r["tag"]] = (r["filed"] or "", r["deger"])
    # Gelirde etiketler arasından en büyüğü (karar 97 ile aynı gerekçe: ASC 606 geliri REIT/sigorta segmentlerinde
    # kira/prim gelirini dışarıda bırakır; segmentin toplamı parçasından küçük olamaz). Faaliyet kârında tek etiket.
    for tablo in (gelir, kar):
        for uye, donemler_ in tablo.items():
            for d, etiketler in donemler_.items():
                degerler_ = [x[1] for x in etiketler.values() if x[1] is not None]
                donemler_[d] = (None, max(degerler_) if degerler_ else None)
    donemler = sorted({d for v in gelir.values() for d in v})
    kalemler = []
    for uye, v in gelir.items():
        degerler = {d: x[1] for d, x in v.items()}
        marj = {}
        for d, x in kar.get(uye, {}).items():
            if degerler.get(d):
                marj[d] = x[1] / degerler[d]
        kalemler.append({"kod": uye, "ad": _uye_adi(uye), "degerler": degerler, "marj": marj})
    # Toplam/eleme kalemlerini at (diğerlerinin toplamına eşit olanlar)
    kalemler = [k for k in kalemler if not re.search(r"(Elimination|Intersegment|Consolidat|Total)", k["kod"])]
    kalemler = _toplamlari_at(kalemler, donemler)
    kalemler.sort(key=lambda k: -max(k["degerler"].values() or [0]))
    return {"donemler": donemler, "kalemler": kalemler[:8]}


def _toplamlari_at(kalemler: list[dict], donemler: list[str]) -> list[dict]:
    """Aynı eksende hem toplam hem kırılım raporlanabilir (ör. Ürün/Hizmet + iPhone, Mac …).
    Diğerlerinin toplamına eşit olan tek kalemi ya da kalem çiftini çıkarır."""
    if len(kalemler) < 3 or not donemler:
        return kalemler
    son = donemler[-1]
    v = {k["kod"]: k["degerler"].get(son) for k in kalemler}
    v = {k: x for k, x in v.items() if x}
    toplam = sum(v.values())
    if toplam <= 0:
        return kalemler
    anahtarlar = list(v)
    # tek kalem = diğerlerinin toplamı
    for a in anahtarlar:
        if abs(v[a] - (toplam - v[a])) / toplam < 0.01:
            return [k for k in kalemler if k["kod"] != a]
    # iki kalem (ör. Ürün + Hizmet) = diğerlerinin toplamı
    for i, a in enumerate(anahtarlar):
        for b in anahtarlar[i + 1:]:
            cift = v[a] + v[b]
            if abs(cift - (toplam - cift)) / toplam < 0.01:
                return [k for k in kalemler if k["kod"] not in (a, b)]
    return kalemler


# ---------------------------------------------------------------------------
def insider_toplu(s: Store, evren_cikler: set[int], ceyrek_sayisi: int = 5, ilerleme=None) -> int:
    """Son çeyreklerin Insider Transactions veri setleri → insider_islem (yalnızca P/S, evrendekiler)."""
    import polars as pl
    liste = insider_listesi()[:ceyrek_sayisi]
    kesim = (date.today() - timedelta(days=400)).isoformat()
    toplam = 0
    for i, (donem, url) in enumerate(liste):
        zyol = ayar.alt("sec", "ham", "insider", f"{donem}_form345.zip")
        ag.indir(url, zyol)
        gecici = zyol.parent / f"_{donem}"
        shutil.rmtree(gecici, ignore_errors=True)
        gecici.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(zyol) as z:
                adlar = {Path(n).name.upper(): n for n in z.namelist()}
                for k in ("SUBMISSION.TSV", "NONDERIV_TRANS.TSV", "REPORTINGOWNER.TSV"):
                    z.extract(adlar[k], gecici)
            oku = dict(separator="\t", quote_char=None, infer_schema=False, encoding="utf8-lossy",
                       truncate_ragged_lines=True)
            sub = pl.read_csv(gecici / adlar["SUBMISSION.TSV"], **oku).select(["ACCESSION_NUMBER", "ISSUERCIK"])
            sahip = (pl.read_csv(gecici / adlar["REPORTINGOWNER.TSV"], **oku)
                     .select(["ACCESSION_NUMBER", "RPTOWNERNAME", "RPTOWNER_TITLE"])
                     .unique(subset=["ACCESSION_NUMBER"], keep="first"))
            tr = (pl.read_csv(gecici / adlar["NONDERIV_TRANS.TSV"], **oku)
                  .filter(pl.col("TRANS_CODE").is_in(["P", "S"]))
                  .select(["ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE"]))
            df = (tr.join(sub, on="ACCESSION_NUMBER").join(sahip, on="ACCESSION_NUMBER", how="left")
                  .with_columns([pl.col("ISSUERCIK").cast(pl.Int64, strict=False),
                                 pl.col("TRANS_SHARES").cast(pl.Float64, strict=False).fill_null(0),
                                 pl.col("TRANS_PRICEPERSHARE").cast(pl.Float64, strict=False).fill_null(0),
                                 pl.col("TRANS_DATE").str.strptime(pl.Date, "%d-%b-%Y", strict=False)
                                 .dt.strftime("%Y-%m-%d").alias("tarih")])
                  .filter(pl.col("ISSUERCIK").is_in(list(evren_cikler)) & (pl.col("tarih") >= kesim)
                          & (pl.col("TRANS_PRICEPERSHARE") <= 100_000)
                          & ((pl.col("TRANS_SHARES") * pl.col("TRANS_PRICEPERSHARE")) <= 2e9)))
            satirlar = [{"cik": r["ISSUERCIK"], "accn": r["ACCESSION_NUMBER"], "tarih": r["tarih"],
                         "kisi": r["RPTOWNERNAME"] or "", "unvan": r["RPTOWNER_TITLE"] or "", "kod": r["TRANS_CODE"],
                         "adet": r["TRANS_SHARES"], "fiyat": r["TRANS_PRICEPERSHARE"],
                         "deger": r["TRANS_SHARES"] * r["TRANS_PRICEPERSHARE"]} for r in df.iter_rows(named=True)]
            for j in range(0, len(satirlar), 5000):
                s.upsert_toplu("insider_islem", satirlar[j:j + 5000], ["accn", "kisi", "tarih", "kod", "adet", "fiyat"])
            toplam += len(satirlar)
        finally:
            shutil.rmtree(gecici, ignore_errors=True)
            if zyol.exists():
                zyol.unlink()
        if ilerleme:
            ilerleme((i + 1) / len(liste), f"insider {donem}")
    return toplam

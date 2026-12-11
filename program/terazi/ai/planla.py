"""Hangi şirketin hangi belgeleri okunacak?

- Herkes: son N yıl (varsayılan 3) 10-K, 10-Q ve sonuç bültenleri (8-K Madde 2.02).
- Yabancı ihraççılar: 20-F / 40-F (yıllık) ve son N yılın 6-K sonuç bültenleri (6-K'lar plan sırasında elenir:
  yalnızca dönem sonuç bülteni olanlar okunur; diğerleri 'elendi' olarak işaretlenir ve tekrar denetlenmez).
- Adaylar: ayrıca mevcut CEO'nun dönemi (en fazla 10 yıl) için 10-K ve sonuç bültenleri
  (eski 10-Q'lar okunmaz; söz tutma karnesi için yıllık hedefler ve bültenler yeterli).
- Sıra: önce adaylar, sonra piyasa değerine göre.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta

from .. import ag, ulid
from ..store import simdi

log = logging.getLogger("terazi.ai.planla")

SUB_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUB_EK_URL = "https://data.sec.gov/submissions/{ad}"
OKUNAN_FORMLAR = ("10-K", "10-Q", "10-KT", "20-F", "40-F")
YILLIK_FORMLAR = ("10-K", "10-KT", "20-F", "40-F")


def adaylar(m) -> set[int]:
    """Aday şirketler: haritanın sağ üst çeyreği (güvenlik > 0 ve beklenen getiri > 0, spekülatif değil),
    AL sinyali alanlar, portföy ve izleme listesi."""
    a = m.ayarlar().get("ai", {})
    x_min, y_min = a.get("aday_x_min", 0.0), a.get("aday_y_min", 0.0)
    cik = {r["cik"] for r in m.s.sorgu(
        "SELECT cik FROM degerleme WHERE spekulatif=0 AND ((x>=? AND y>=?) OR sinyal='AL')", (x_min, y_min))}
    tickerlar = set(m.portfoy_pozisyonlari()) | {r["ticker"] for r in m.s.sorgu("SELECT ticker FROM izleme")}
    if tickerlar:
        soru = ",".join("?" * len(tickerlar))
        cik |= {r["cik"] for r in m.s.sorgu(f"SELECT cik FROM sirket WHERE ticker IN ({soru})", list(tickerlar))}
    return cik


def _satirlar(blok: dict) -> list[dict]:
    n = len(blok.get("form", []))
    alan = lambda k: blok.get(k) or [""] * n  # noqa: E731
    f, fd, accn, doc, items, rd = (alan(k) for k in ("form", "filingDate", "accessionNumber", "primaryDocument",
                                                     "items", "reportDate"))
    return [{"form": f[i], "filed": fd[i], "accn": accn[i], "ana_belge": doc[i], "items": items[i] or "",
             "rapor_tarihi": rd[i]} for i in range(n)]


def beyan_listesi(cik: int, bas: str) -> list[dict]:
    """bas tarihinden bu yana tüm beyanlar (submissions + gerekirse eski sayfalar)."""
    sub = ag.json_al(SUB_URL.format(cik=cik))
    fil = sub.get("filings", {})
    liste = _satirlar(fil.get("recent", {}))
    for ek in fil.get("files", []) or []:
        if (ek.get("filingTo") or "") >= bas:
            try:
                liste += _satirlar(ag.json_al(SUB_EK_URL.format(ad=ek["name"])))
            except ag.AgHatasi as e:
                log.warning("eski beyan sayfası alınamadı %s: %s", ek.get("name"), e)
    return [r for r in liste if r["filed"] >= bas]


def okunacaklar(cik: int, yil: int, aday_yil: int = 0, tum: list[dict] | None = None) -> list[dict]:
    """Okunacak belgeler (eskiden yeniye) + risk karşılaştırması için pencere öncesindeki son 10-K.
    `tum` verilirse (önceden çekilmiş beyan listesi) SEC'e yeniden gidilmez."""
    bugun = date.today()
    kesim = (bugun - timedelta(days=int(365.25 * yil))).isoformat()
    kesim_aday = (bugun - timedelta(days=int(365.25 * aday_yil))).isoformat() if aday_yil > yil else kesim
    en_eski = min(kesim, kesim_aday)
    if tum is None:
        tum = beyan_listesi(cik, (date.fromisoformat(en_eski) - timedelta(days=400)).isoformat())
    sonuc, taban = [], None
    for r in sorted(tum, key=lambda x: x["filed"]):
        f = r["form"]
        bulten = (f == "8-K" and "2.02" in r["items"]) or f == "6-K"
        if f not in OKUNAN_FORMLAR and not bulten:
            continue
        if r["filed"] >= kesim:
            sonuc.append({**r, "kapsam": "son"})
        elif r["filed"] >= kesim_aday and f not in ("10-Q", "6-K"):     # CEO döneminde 6-K'lar okunmaz (karar 85)
            sonuc.append({**r, "kapsam": "ceo"})
        elif f in YILLIK_FORMLAR:
            taban = r
    if taban:
        sonuc.insert(0, {**taban, "kapsam": "taban"})   # yalnızca indirilir, okunmaz
    return sonuc


def alti_k_sec(s, cik: int, belgeler: list[dict], kontrol=None) -> list[dict]:
    """6-K'ları ayıklar: daha önce görülmemiş her 6-K'nın sonuç bülteni olup olmadığına bakılır (SEC dizini).
    Bülten olanın ana_belge'si okunacak dosya olur; olmayan 'elendi' kapsamıyla kaydedilir (tekrar bakılmaz)."""
    from . import belge
    gorulen = {r["accn"] for r in s.sorgu("SELECT accn FROM ai_belge WHERE cik=? AND form='6-K'", (cik,))}
    sonuc = []
    for b in belgeler:
        if b["form"] != "6-K":
            sonuc.append(b)
            continue
        if b["accn"] in gorulen:
            continue
        if kontrol:
            kontrol()
        try:
            dosya = belge.alti_k_bulteni(cik, b["accn"])
        except ag.AgHatasi as e:
            log.warning("6-K dizini alınamadı %s: %s", b["accn"], e)
            continue                                   # sonra yeniden denenir
        if dosya:
            sonuc.append({**b, "ana_belge": dosya})
        else:
            sonuc.append({**b, "kapsam": "elendi"})
    return sonuc


def kaydet(s, cik: int, ticker: str, belgeler: list[dict]) -> int:
    """ai_belge tablosuna ekler; daha önce eklenmiş/okunmuş belgelere dokunmaz."""
    t = simdi()
    yeni = 0
    for b in belgeler:
        if b["kapsam"] == "elendi":
            s.calistir("INSERT OR IGNORE INTO ai_belge (id,accn,cik,ticker,form,filed,rapor_tarihi,ana_belge,kapsam,durum,"
                       "mesaj,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (ulid.yeni(), b["accn"], cik, ticker, b["form"], b["filed"], b.get("rapor_tarihi"), b.get("ana_belge"),
                        "elendi", "elendi", "sonuç bülteni değil", t, t))
            continue
        n = s.calistir(
            "INSERT OR IGNORE INTO ai_belge (id,accn,cik,ticker,form,filed,rapor_tarihi,ana_belge,kapsam,durum,"
            "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (ulid.yeni(), b["accn"], cik, ticker, b["form"], b["filed"], b.get("rapor_tarihi"), b.get("ana_belge"),
             b["kapsam"], "taban" if b["kapsam"] == "taban" else "bekliyor", t, t))
        yeni += max(0, n)
        if not n and b["kapsam"] != "taban":   # önceden yalnızca karşılaştırma tabanıydı; artık okunacak
            s.calistir("UPDATE ai_belge SET kapsam=?, durum='bekliyor', updated_at=? WHERE accn=? AND durum='taban'",
                       (b["kapsam"], t, b["accn"]))
    return yeni


def tahmini_token(form: str, kapsam: str) -> int:
    """Belge indirilmeden önceki kaba tahmin (ölçümle düzeltilir)."""
    if form.startswith(("8-K", "6-K")):
        return 6000
    if form.startswith("10-Q"):
        return 9000
    return 16000


def ozet_json(d) -> str:
    return json.dumps(d, ensure_ascii=False)

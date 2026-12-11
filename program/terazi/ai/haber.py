"""GDELT DOC 2.0 haber araması (ücretsiz, anahtarsız). Yalnızca adaylar ve "Sebebini araştır" için.

Haber başlıkları doğrulanmamış üçüncü taraf içeriğidir: modele VERİ olarak gider.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.parse
from datetime import datetime, timezone

from .. import ag, ulid
from ..store import simdi

log = logging.getLogger("terazi.ai.haber")

GDELT = "https://api.gdeltproject.org/api/v2/doc/doc?{q}"
_EK = re.compile(r"[,.]?\s+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|holdings?|group|"
                 r"n\.?v|s\.?a|ag|se|lp|l\.?p|llc|trust|the)\.?$", re.I)


def arama_adi(ad: str) -> str:
    """'Apple Inc.' → 'Apple'; 'The Coca-Cola Company' → 'Coca-Cola'."""
    a = (ad or "").strip()
    a = re.sub(r"^the\s+", "", a, flags=re.I)
    a = re.sub(r"\s*/[A-Z]{2}/?$", "", a)            # SEC'teki '/DE/' gibi eyalet ekleri
    for _ in range(3):
        yeni = _EK.sub("", a).strip(" ,.")
        if yeni == a:
            break
        a = yeni
    return a


def ilgili_mi(ad: str, ticker: str, baslik: str) -> bool:
    """Başlıkta şirket adı (büyük/küçük harf duyarsız) ya da ticker (büyük harfle) geçiyor mu?"""
    isim = arama_adi(ad)
    if isim and re.search(r"\b" + re.escape(isim) + r"\b", baslik or "", re.I):
        return True
    return len(ticker or "") >= 3 and bool(re.search(r"\b" + re.escape(ticker) + r"\b", baslik or ""))


def ara(ad: str, ticker: str, gun: int = 7, en_fazla: int = 40) -> list[dict]:
    isim = arama_adi(ad)
    if len(isim) < 3:
        return []
    sorgu = f'"{isim}"'
    if len(isim) <= 5 or isim.lower() in ("target", "apple", "visa", "block", "gap", "match", "progressive"):
        sorgu += ' (stock OR shares OR earnings OR investors OR CEO)'
    q = urllib.parse.urlencode({"query": f"{sorgu} sourcelang:english", "mode": "artlist", "format": "json",
                                "maxrecords": str(en_fazla), "timespan": f"{gun}d", "sort": "hybridrel"})
    try:
        metin = ag.metin_al(GDELT.format(q=q))
    except ag.AgHatasi as e:
        log.warning("GDELT hatası %s: %s", ticker, e)
        return []
    try:
        d = json.loads(metin)
    except json.JSONDecodeError:
        return []                                      # GDELT hata mesajını düz metin döner
    sonuc, gorulen = [], set()
    # GDELT tam metinde arar; başlığında şirket adı ya da ticker'ı geçmeyen haberler çoğunlukla ilgisiz
    ad_re = re.compile(r"\b" + re.escape(isim) + r"\b", re.I)
    tk_re = re.compile(r"\b" + re.escape(ticker) + r"\b") if len(ticker) >= 3 else None   # ticker büyük harfle

    class ad_desen:  # noqa: N801 — iki desenden biri yeter
        @staticmethod
        def search(t):
            return ad_re.search(t) or (tk_re and tk_re.search(t))
    for a in d.get("articles") or []:
        baslik = (a.get("title") or "").strip()
        if not ad_desen.search(baslik):
            continue
        anahtar = re.sub(r"\W+", " ", baslik.lower())[:80]
        if not baslik or anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        tarih = a.get("seendate") or ""
        try:
            tarih = datetime.strptime(tarih, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            pass
        sonuc.append({"baslik": baslik, "url": a.get("url"), "kaynak": a.get("domain"), "tarih": tarih,
                      "dil": a.get("language")})
    return sonuc


def kaydet(s, cik: int, haberler: list[dict]) -> list[dict]:
    """Yeni haberleri ekler; eklenenleri (id ile) döner."""
    t = simdi()
    yeni = []
    for h in haberler:
        if not h.get("url"):
            continue
        i = ulid.yeni()
        n = s.calistir("INSERT OR IGNORE INTO haber (id,cik,tarih,baslik,url,kaynak,dil,created_at,updated_at) "
                       "VALUES (?,?,?,?,?,?,?,?,?)", (i, cik, h["tarih"], h["baslik"], h["url"], h["kaynak"], h.get("dil"), t, t))
        if n:
            yeni.append({**h, "id": i})
    return yeni

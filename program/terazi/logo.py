"""Logolar: şirketin kendi sitesinden bir kez çekilir, yerelde önbelleğe alınır.

SEC submissions'taki web sitesi adresi kullanılır; adresi olmayan şirketlerde arayüz
ticker baş harflerini gösterir.
"""
from __future__ import annotations

import logging
import re
import urllib.parse

from . import ag, ayar

log = logging.getLogger("terazi.logo")
EN_BUYUK = 300_000


def klasor():
    return ayar.klasor("logo")


def _alan(website: str) -> str | None:
    w = (website or "").strip()
    if not w:
        return None
    if not w.startswith("http"):
        w = "https://" + w
    host = urllib.parse.urlparse(w).hostname
    return host


def cek(ticker: str, website: str) -> bool:
    host = _alan(website)
    if not host:
        return False
    adaylar = []
    try:
        html = ag.istek(f"https://{host}/", deneme=1, zaman_asimi=15).decode("utf-8", "replace")[:300_000]
        for m in re.finditer(r"<link[^>]+>", html, re.I):
            etiket = m.group(0)
            rel = re.search(r'rel=["\']([^"\']+)["\']', etiket, re.I)
            href = re.search(r'href=["\']([^"\']+)["\']', etiket, re.I)
            if not rel or not href:
                continue
            r = rel.group(1).lower()
            if "apple-touch-icon" in r:
                adaylar.insert(0, href.group(1))
            elif "icon" in r:
                adaylar.append(href.group(1))
    except Exception:
        pass
    adaylar.append("/favicon.ico")
    for href in adaylar[:4]:
        url = urllib.parse.urljoin(f"https://{host}/", href)
        try:
            veri = ag.istek(url, deneme=1, zaman_asimi=15)
        except Exception:
            continue
        if not veri or len(veri) > EN_BUYUK or len(veri) < 100:
            continue
        uzanti = _uzanti(veri)
        if not uzanti:
            continue
        for eski in klasor().glob(f"{ticker}.*"):
            eski.unlink()
        (klasor() / f"{ticker}.{uzanti}").write_bytes(veri)
        return True
    return False


def _uzanti(veri: bytes) -> str | None:
    if veri[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if veri[:3] == b"\xff\xd8\xff":
        return "jpg"
    if veri[:4] == b"\x00\x00\x01\x00":
        return "ico"
    if veri[:4] == b"RIFF" and veri[8:12] == b"WEBP":
        return "webp"
    if veri[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None  # SVG güvenlik nedeniyle alınmaz


def yol(ticker: str):
    for p in klasor().glob(f"{ticker}.*"):
        return p
    return None


def hepsi(motor, il) -> str:
    rows = motor.s.sorgu("SELECT s.ticker, s.website FROM sirket s JOIN degerleme d ON d.cik=s.cik "
                         "WHERE s.website IS NOT NULL AND s.website != '' ORDER BY d.piyasa_degeri DESC")
    denenen = set(motor.durum_al("logo_denenen", []) or [])
    n = 0
    for i, r in enumerate(rows):
        if r["ticker"] in denenen or yol(r["ticker"]):
            continue
        try:
            if cek(r["ticker"], r["website"]):
                n += 1
        except Exception as e:
            log.debug("logo alınamadı %s: %s", r["ticker"], e)
        denenen.add(r["ticker"])
        if i % 25 == 0:
            il(i / max(1, len(rows)), f"logo {i}/{len(rows)}")
            motor.durum_yaz("logo_denenen", sorted(denenen))
    motor.durum_yaz("logo_denenen", sorted(denenen))
    return f"{n} logo"

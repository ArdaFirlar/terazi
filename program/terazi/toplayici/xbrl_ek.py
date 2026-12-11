"""companyfacts'te eksik kalan beyanları beyanın kendi XBRL'inden tamamlar.

SEC'in companyfacts API'si bazı beyanları içermiyor: özellikle yabancı ihraççıların 2026'da verdiği 2025 yıllık
raporları (yeni IFRS taksonomisi). Örnek: TSMC'nin 16 Nisan 2026 tarihli 20-F'i; companyfacts'te son yıl 2024 kalıyor
ve şirket "veri eski" diye değerlenmiyordu.

Yöntem: şirketin companyfacts'te görünen son beyan tarihinden sonra verdiği finansal beyanlar (beyan tablosu)
için beyan klasöründeki çıkarılmış XBRL örneği (`<ana belge>_htm.xml`) indirilir, boyutsuz (segment'siz)
olgular companyfacts biçimine çevrilir ve cf'ye eklenir. Ayrıştırılan olgular diske önbelleğe alınır
(`veri/sec/xbrl_ek/<accn>.json`), her beyan yalnızca bir kez indirilir.
"""
from __future__ import annotations

import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date

from .. import ag, ayar

log = logging.getLogger("terazi.xbrl_ek")

ARSIV = "https://www.sec.gov/Archives/edgar/data/{cik}/{klasor}/{dosya}"
FINANSAL = ("10-K", "10-Q", "10-KT", "20-F", "40-F", "10-K/A", "10-Q/A", "20-F/A", "40-F/A")
XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "http://xbrl.org/2006/xbrldi"


def _taksonomi(ns: str) -> str | None:
    if ns.rstrip("/").endswith("/ifrs-full"):
        return "ifrs-full"
    if "fasb.org/us-gaap" in ns:
        return "us-gaap"
    if "xbrl.sec.gov/dei" in ns:
        return "dei"
    return None


def _birim(u: ET.Element) -> str | None:
    def ad(el):
        t = (el.text or "").strip()
        t = t.split(":", 1)[-1]
        return t
    olc = u.findall(f"{XBRLI}measure")
    if olc:
        return ad(olc[0])
    bol = u.find(f"{XBRLI}divide")
    if bol is not None:
        pay = bol.find(f"{XBRLI}unitNumerator/{XBRLI}measure")
        payda = bol.find(f"{XBRLI}unitDenominator/{XBRLI}measure")
        if pay is not None and payda is not None:
            return f"{ad(pay)}/{ad(payda)}"
    return None


def ornegi_ayristir(xml_bayt: bytes, form: str, filed: str, accn: str) -> dict:
    """XBRL örneği → companyfacts 'facts' biçimi (yalnızca boyutsuz olgular)."""
    kok = ET.fromstring(xml_bayt)
    baglam: dict[str, tuple[str, str]] = {}
    for c in kok.iter(f"{XBRLI}context"):
        ent = c.find(f"{XBRLI}entity")
        if ent is not None and ent.find(f"{XBRLI}segment") is not None:
            continue                                   # boyutlu: segment, sınıf vb.
        p = c.find(f"{XBRLI}period")
        if p is None:
            continue
        an = p.findtext(f"{XBRLI}instant")
        if an:
            baglam[c.get("id")] = ("", an.strip()[:10])
        else:
            baglam[c.get("id")] = ((p.findtext(f"{XBRLI}startDate") or "").strip()[:10],
                                   (p.findtext(f"{XBRLI}endDate") or "").strip()[:10])
    birimler = {u.get("id"): _birim(u) for u in kok.iter(f"{XBRLI}unit")}
    facts: dict = {}
    for el in kok:
        if not el.tag.startswith("{") or el.get("contextRef") is None or el.get("unitRef") is None:
            continue
        ns, kavram = el.tag[1:].split("}", 1)
        taks = _taksonomi(ns)
        if not taks:
            continue
        b = baglam.get(el.get("contextRef"))
        birim = birimler.get(el.get("unitRef"))
        if not b or not birim or birim == "pure":
            continue
        try:
            v = float((el.text or "").strip())
        except ValueError:
            continue
        bas, bit = b
        try:
            gun = (date.fromisoformat(bit) - date.fromisoformat(bas)).days if bas else 0
        except ValueError:
            gun = 0
        kayit = {"end": bit, "val": v, "accn": accn, "fy": int(bit[:4]) if bit[:4].isdigit() else 0,
                 "fp": "FY" if gun > 300 else ("" if bas else ""), "form": form, "filed": filed, "frame": ""}
        if bas:
            kayit["start"] = bas
        facts.setdefault(taks, {}).setdefault(kavram, {"units": {}})["units"].setdefault(birim, []).append(kayit)
    return facts


def _ornek_dosyasi(cik: int, accn: str, ana_belge: str | None) -> str | None:
    klasor = accn.replace("-", "")
    if ana_belge and ana_belge.lower().endswith((".htm", ".html")):
        return re.sub(r"\.html?$", "_htm.xml", ana_belge, flags=re.I)
    try:
        j = ag.json_al(ARSIV.format(cik=cik, klasor=klasor, dosya="index.json"))
    except ag.AgHatasi:
        return None
    for it in j.get("directory", {}).get("item", []):
        ad = it.get("name", "")
        if ad.endswith("_htm.xml"):
            return ad
    for it in j.get("directory", {}).get("item", []):
        ad = it.get("name", "")
        if ad.endswith(".xml") and not re.search(r"_(cal|def|lab|pre)\.xml$|FilingSummary", ad):
            return ad
    return None


def beyan_olgulari(cik: int, accn: str, form: str, filed: str, ana_belge: str | None) -> dict | None:
    """Bir beyanın boyutsuz olguları (önbellekli). Örnek bulunamazsa None (o da önbelleğe yazılır)."""
    yol = ayar.alt("sec", "xbrl_ek", f"{accn}.json")
    if yol.exists():
        try:
            d = json.loads(yol.read_text(encoding="utf-8"))
            return d or None
        except (OSError, ValueError):
            pass
    dosya = _ornek_dosyasi(cik, accn, ana_belge)
    facts = {}
    if dosya:
        try:
            ham = ag.istek(ARSIV.format(cik=cik, klasor=accn.replace("-", ""), dosya=dosya))
            facts = ornegi_ayristir(ham, form, filed, accn)
        except ag.AgHatasi as e:
            if e.kod != 404:
                raise
        except ET.ParseError as e:
            log.warning("XBRL örneği ayrıştırılamadı %s %s: %s", cik, accn, e)
    yol.write_text(json.dumps(facts, ensure_ascii=False), encoding="utf-8")
    return facts or None


def son_beyan_tarihi(cf: dict) -> str:
    """companyfacts'teki finansal beyanların en yeni 'filed' tarihi."""
    son = ""
    for taks in ("us-gaap", "ifrs-full"):
        for k in cf.get("facts", {}).get(taks, {}).values():
            for kayitlar in k.get("units", {}).values():
                for f in kayitlar:
                    if f.get("form") in FINANSAL and (f.get("filed") or "") > son:
                        son = f["filed"]
    return son


def tamamla(cik: int, cf: dict, beyanlar: list[dict], en_cok: int = 4) -> tuple[dict, int]:
    """cf'de görünmeyen (son beyan tarihinden sonraki) finansal beyanları XBRL örneğinden ekler.
    beyanlar: [{accn, form, filed, ana_belge?}] (beyan tablosundan). (cf, eklenen beyan sayısı)"""
    son = son_beyan_tarihi(cf)
    if not son:
        return cf, 0
    eksik = sorted([b for b in beyanlar if b["form"] in FINANSAL and (b.get("filed") or "") > son],
                   key=lambda b: b["filed"])[-en_cok:]
    if not eksik:
        return cf, 0
    gorulen = {f.get("accn") for t in ("us-gaap", "ifrs-full") for k in cf.get("facts", {}).get(t, {}).values()
               for ks in k.get("units", {}).values() for f in ks}
    n = 0
    for b in eksik:
        if b["accn"] in gorulen:
            continue
        try:
            ek = beyan_olgulari(cik, b["accn"], b["form"], b["filed"], b.get("ana_belge"))
        except ag.AgHatasi as e:
            log.warning("XBRL örneği alınamadı %s %s: %s", cik, b["accn"], e)
            continue
        if not ek:
            continue
        hedef = cf.setdefault("facts", {})
        for taks, kavramlar in ek.items():
            for kavram, v in kavramlar.items():
                k = hedef.setdefault(taks, {}).setdefault(kavram, {"units": {}})
                for birim, kayitlar in v["units"].items():
                    k["units"].setdefault(birim, []).extend(kayitlar)
        n += 1
    return cf, n

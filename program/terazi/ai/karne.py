"""Söz tutma karnesi: yönetimin hedefi ↔ gerçekleşen (algoritma; model yalnızca hedefi okur).

Hedefin dönemi şirketin mali takviminden (SEC 'fiscalYearEnd', ör. "0926") takvim dönemine
çevrilir; gerçekleşen değer aynı dönemin XBRL verisinden alınır (metrik.seriler).
Sonuç: tuttu (aralıkta), aştı (üstünde), kaçırdı (altında; maliyet hedeflerinde tersi).
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

from .. import metrik

# hedef metrik -> (seri hesaplayıcı, tür) ; tür: "para" | "hisse" | "yuzde"
_TERS = {"yatirim_harcamasi"}           # yatırım harcaması hedefinde "altında kalmak" kötü sayılmaz
TOLERANS = 0.02                         # tek değerli hedeflerde ±%2 "tuttu" sayılır


def mali_donem_bitis(fye: str | None, mali_yil: int, ceyrek: int | None) -> date | None:
    """Mali yıl/çeyreğin yaklaşık bitiş tarihi. fye 'AAGG' (ör. '0926', '1231', '0131')."""
    try:
        ay = int((fye or "1231")[:2])
    except ValueError:
        ay = 12
    if not 1 <= ay <= 12:
        ay = 12
    # Mali yıl adı çoğunlukla bitiş yılıdır (Apple FY2026 = Eylül 2026; Walmart FY2026 = Ocak 2026)
    yil_sonu = date(mali_yil, ay, calendar.monthrange(mali_yil, ay)[1])
    if not ceyrek:
        return yil_sonu
    geri = (4 - int(ceyrek)) * 3
    a = ay - geri
    y = mali_yil
    while a <= 0:
        a += 12
        y -= 1
    return date(y, a, calendar.monthrange(y, a)[1])


def _nokta(seri: list[dict], bitis: date, gun: int = 25) -> dict | None:
    en_iyi = None
    for p in seri:
        try:
            b = date.fromisoformat(p["bitis"][:10])
        except (TypeError, ValueError):
            continue
        fark = abs((b - bitis).days)
        if fark <= gun and (en_iyi is None or fark < en_iyi[0]):
            en_iyi = (fark, p)
    return en_iyi[1] if en_iyi else None


def _onceki(seri: list[dict], p: dict) -> dict | None:
    try:
        b = date.fromisoformat(p["bitis"][:10])
    except (TypeError, ValueError):
        return None
    return _nokta(seri, b - timedelta(days=365), 25)


def gerceklesen(sr: dict, hedef: dict, bitis: date) -> tuple[float | None, str | None]:
    """(değer, dönem etiketi). Değer hedefin biriminde (yüzdeler 0-100)."""
    siklik = "ceyreklik" if hedef.get("ceyrek") else "yillik"
    m = hedef["metrik"]

    def s(ad):
        return sr.get(ad, {}).get(siklik, [])

    def deger(ad):
        p = _nokta(s(ad), bitis)
        return (p["deger"], p["donem"]) if p else (None, None)

    if m == "gelir":
        return deger("gelir")
    if m == "hisse_basi_kazanc":
        return deger("hbk")
    if m == "faaliyet_kari":
        return deger("faaliyet_kari")
    if m == "yatirim_harcamasi":
        return deger("yatirim_harcamasi")
    if m == "gelir_buyume":
        p = _nokta(s("gelir"), bitis)
        o = p and _onceki(s("gelir"), p)
        if p and o and o["deger"]:
            return (p["deger"] / o["deger"] - 1) * 100, p["donem"]
        return None, None
    if m in ("faaliyet_marji", "brut_marj"):
        g = _nokta(s("gelir"), bitis)
        if not g or not g["deger"]:
            return None, None
        if m == "faaliyet_marji":
            pay = _nokta(s("faaliyet_kari"), bitis)
        else:
            pay = _nokta(s("brut_kar"), bitis)
            if not pay:
                sm = _nokta(s("satis_maliyeti"), bitis)
                pay = sm and {"deger": g["deger"] - sm["deger"]}
        return ((pay["deger"] / g["deger"]) * 100, g["donem"]) if pay else (None, None)
    if m == "serbest_nakit_akisi":
        fn, yh = _nokta(s("faaliyet_nakdi"), bitis), _nokta(s("yatirim_harcamasi"), bitis)
        if fn and yh:
            return fn["deger"] - yh["deger"], fn["donem"]
    return None, None


def _olcek_duzelt(alt: float, ust: float, gercek: float, birim: str) -> tuple[float, float]:
    """Model 'milyon'u tam dolara çevirmeyi unutmuş olabilir: büyüklük sırası 10^3/10^6/10^9 kaymışsa düzelt."""
    if birim != "usd" or not gercek or not alt:
        return alt, ust
    oran = abs(gercek) / abs(alt)
    for k in (1e3, 1e6, 1e9):
        if 0.3 * k <= oran <= 3 * k:
            return alt * k, ust * k
    return alt, ust


_USD_ISARET = re.compile(r"US\$|USD|U\.S\. dollars?|\bdollars?\b")
_YEREL_ISARET = re.compile(r"(?i)RMB|renminbi|yuan|¥|yen|€|euros?|£|pounds? sterling|C\$|CAD|HK\$|NT\$|₩|\bwon\b|R\$|reais|"
                           r"\bCHF\b|francs?|kroner|kronor|S\$|A\$|₹|rupees?|baht|ringgit|pesos?|rand\b")


def _yerel_paraya_gore(hedef: dict, bitis: date, cevir: dict | None) -> tuple[float, float] | None | bool:
    """Yabancı ihraççının para hedefi yerel para birimindeyse (gerçekleşen seri dolara çevrildiği için) hedefi de
    dönemin ortalama kuruyla dolara çevirir. (alt, ust) | None (çevirmeye gerek yok) | False (ölçülemez)."""
    if not cevir or (cevir.get("pb") or "USD") == "USD" or hedef.get("birim") != "usd":
        return None
    a = hedef.get("alinti") or ""
    if _USD_ISARET.search(a) and not _YEREL_ISARET.search(a):
        return None                                          # hedef zaten dolar
    kurlar = cevir.get("kur")
    if not kurlar:
        return False
    bas = bitis - timedelta(days=88 if hedef.get("ceyrek") else 362)
    oran = metrik._kur(kurlar, bas.isoformat(), bitis.isoformat())
    if not oran:
        return False
    return hedef["alt"] * oran, hedef["ust"] * oran


def degerlendir(hedef: dict, sr: dict, fye: str | None, bugun: date | None = None, cevir: dict | None = None) -> dict:
    """Tek hedef → {donem, siklik, gerceklesen, sonuc, sapma}
    cevir: yabancı ihraççılarda {"pb", "kur", "adr"} — yerel para hedefleri dolara çevrilir; ADR'li ya da yerel
    paralı şirketlerde hisse başı kazanç hedefi (hisse mi ADS mi belirsiz) ölçülmez."""
    bugun = bugun or date.today()
    sonuc = {"donem": None, "siklik": "ceyreklik" if hedef.get("ceyrek") else "yillik",
             "gerceklesen": None, "sonuc": "olculemez", "sapma": None}
    if hedef.get("metrik") == "diger" or hedef.get("birim") == "diger" or not hedef.get("mali_yil"):
        return sonuc
    alt, ust = hedef.get("alt"), hedef.get("ust")
    if alt is None and ust is None:
        return sonuc
    alt = alt if alt is not None else ust
    ust = ust if ust is not None else alt
    if alt > ust:
        alt, ust = ust, alt
    bitis = mali_donem_bitis(fye, int(hedef["mali_yil"]), hedef.get("ceyrek"))
    if not bitis:
        return sonuc
    if cevir and hedef.get("metrik") == "hisse_basi_kazanc" and (
            (cevir.get("pb") or "USD") != "USD" or (cevir.get("adr") or 1) != 1):
        return sonuc
    if bitis + timedelta(days=100) > bugun:
        sonuc["sonuc"] = "bekliyor"            # dönem bitmemiş ya da beyan edilmemiş
        return sonuc
    g, donem = gerceklesen(sr, hedef, bitis)
    if g is None:
        return sonuc
    yerel = _yerel_paraya_gore({**hedef, "alt": alt, "ust": ust}, bitis, cevir)
    if yerel is False:
        return sonuc
    if yerel:
        alt, ust = yerel
    alt, ust = _olcek_duzelt(alt, ust, g, hedef.get("birim"))
    sonuc.update({"donem": donem, "gerceklesen": g})
    tol = TOLERANS * max(abs(alt), abs(ust), 1e-9) if alt == ust and hedef.get("birim") != "yuzde" else 0.0
    if hedef.get("birim") == "yuzde" and alt == ust:
        tol = 0.5                               # yüzde puanı
    if alt - tol <= g <= ust + tol:
        sonuc["sonuc"] = "tuttu"
    elif g > ust + tol:
        sonuc["sonuc"] = "kacirdi" if hedef["metrik"] in _TERS else "asti"
    else:
        sonuc["sonuc"] = "tuttu" if hedef["metrik"] in _TERS else "kacirdi"
    orta = (alt + ust) / 2
    sonuc["sapma"] = (g - orta) / abs(orta) if orta else None
    return sonuc


def karne_hesapla(hedefler: list[dict]) -> dict:
    """Şirket karnesi. skor −1..+1: tutturma/aşma oranı ile kaçırma oranının farkı, örnek azsa sıfıra çekilir."""
    olcul = [h for h in hedefler if h.get("sonuc") in ("tuttu", "asti", "kacirdi")]
    n = len(olcul)
    tutan = sum(1 for h in olcul if h["sonuc"] == "tuttu")
    asan = sum(1 for h in olcul if h["sonuc"] == "asti")
    kacan = sum(1 for h in olcul if h["sonuc"] == "kacirdi")
    if not n:
        return {"olculen": 0, "tutan": 0, "asan": 0, "kacan": 0, "oran": None, "skor": None,
                "ozet": "Ölçülebilir hedef yok"}
    oran = (tutan + asan) / n
    ham = (tutan + asan - kacan) / n
    guven = min(1.0, n / 8)                     # 8+ ölçülmüş hedefte tam ağırlık
    skor = ham * guven
    ozet = f"{n} hedefin {tutan + asan}'ini tuttu ya da aştı, {kacan}'ini kaçırdı"
    return {"olculen": n, "tutan": tutan, "asan": asan, "kacan": kacan, "oran": oran, "skor": skor, "ozet": ozet}


def seri_yukle(cik: int) -> dict:
    from ..toplayici import sec
    satirlar, _ = sec.sirket_verisi(cik)
    return metrik.seriler(satirlar) if satirlar else {}

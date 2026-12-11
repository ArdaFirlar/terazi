"""Yabancı ihraççılar (20-F / 40-F): ADR oranı ve raporlama para birimi.

- ADR oranı: 20-F kapak sayfasındaki "American depositary shares, each representing four ordinary shares"
  gibi ifadeden (bir ADS'nin karşılığı olan adi hisse sayısı). Kapakta ADS yoksa hisse doğrudan listelidir: oran 1.
- Değerleme hisse sayısını (adi hisse) bu orana böler: fiyat ADS başına olduğu için piyasa değeri ve hisse başı
  değer ADS cinsinden tutarlı olur.
"""
from __future__ import annotations

import re

_SAYI_KELIME = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
                "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "twenty-five": 25, "thirty": 30,
                "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60, "seventy-five": 75, "eighty": 80,
                "a hundred": 100, "one hundred": 100, "two hundred": 200}
_KESIR = {"half": 2, "third": 3, "fourth": 4, "quarter": 4, "fifth": 5, "tenth": 10, "twentieth": 20, "hundredth": 100}
_NUM = r"(\d+(?:\.\d+)?|" + "|".join(sorted(_SAYI_KELIME, key=len, reverse=True)) + r")"
_HISSE = r"(?:of\s+(?:our|its|the)\s+)?(?:\(\d+\)\s*)?(?:class\s+[a-z]\s+|series\s+[a-z]\s+|[a-z]\s+(?=shares?\b))?(?:ordinary|common|equity|registered|preferred|preference|non-voting|shares? of (?:our )?common)?\s*(?:shares?|stock)"
_ADS = r"(?:american\s+deposit[ao]ry\s+(?:shares?|receipts?)|adss?|adrs?)"


def _sayi(s: str) -> float | None:
    s = s.lower().strip()
    if s in _SAYI_KELIME:
        return float(_SAYI_KELIME[s])
    try:
        return float(s)
    except ValueError:
        return None


_DESENLER = [
    # "every three ADSs represent two Class A ordinary shares" / "3 ADSs represent 1 share"
    ("bolu", re.compile(r"(?:every|each)?\s*" + _NUM + r"\s+" + _ADS + r"\s*(?:\([^)]{0,30}\)\s*)?,?\s*(?:together\s+)?represents?\s+" + _NUM + r"\s+" + _HISSE)),
    # "American depositary shares, each three representing one Class A common share"
    ("bolu", re.compile(_ADS + r"[^.;]{0,40}?each\s+" + _NUM + r"\s+(?:of which\s+)?represent(?:s|ing)?\s+" + _NUM + r"\s+" + _HISSE)),
    # "representing one-fourth of one ordinary share"
    ("kesir", re.compile(_ADS + r"[^.;]{0,120}?represent(?:s|ing)?\s+(?:one|1)[- ](half|third|fourth|quarter|fifth|tenth|twentieth|hundredth)\s+of\s+(?:one|a|an)\b")),
    # "ADSs, each representing four Class A ordinary shares" / "each ADS represents 4 ordinary shares" /
    # "American depositary share, or ADS, represents one ordinary share"
    ("tek", re.compile(_ADS + r"[^.;]{0,160}?(?:represent(?:s|ing)?|is equal to|equal to|evidencing)\s+(?:the right to receive\s+)?" + _NUM + r"\s+" + _HISSE)),
]


def adr_orani(metin: str) -> tuple[float | None, str]:
    """(ADS başına adi hisse, alıntı). Kapakta ADS yoksa (1.0, 'doğrudan listeli'). Bulunamazsa (None, '')."""
    bas = re.sub(r"\s+", " ", metin[:1_500_000]).lower()
    kapak = bas[:60_000]
    for alan in (kapak, bas):
        for tur, d in _DESENLER:
            for m in d.finditer(alan):
                if tur == "bolu":
                    a, b = _sayi(m.group(1)), _sayi(m.group(2))
                    oran = (b / a) if a and b else None
                elif tur == "kesir":
                    oran = 1.0 / _KESIR[m.group(1)]
                else:
                    oran = _sayi(m.group(1))
                if oran and 0.001 <= oran <= 1000:
                    return oran, alan[max(0, m.start() - 20): m.end() + 10]
    if not re.search(r"american deposit[ao]ry", kapak):
        return 1.0, "kapakta ADS yok (hisse doğrudan listeli)"
    return None, ""


# ---------------------------------------------------------------------------
# Kapaktaki dolaşımdaki hisse sayısı (karar 99). 20-F/40-F kapağı her sınıfın dönem sonu hisse sayısını yazmak
# zorunda; çok sınıflı yabancılar (Baidu, Itaú, Bradesco, Televisa) dei kapak sayısını boyutsuz etiketlemiyor,
# IFRS hisse sayıları da kimi zaman ölçek hatalı (VALE'nin ağırlıklı ortalaması 1000'de bir).
_KAPAK_BAS = re.compile(r"(?i)number of (?:the )?outstanding shares of each (?:of the (?:issuer|registrant)['’]s )?class(?:es)?")
_KAPAK_SON = re.compile(r"(?i)indicate by check mark|well[- ]known seasoned issuer")
_BUYUK_SAYI = re.compile(r"(?<![\d.,])\d{1,3}(?:(?:,\d{3})+|(?:\.\d{3}){2,}|(?: \d{3})+)(?![\d,]\d)")
_TOPLAM_CUMLE = re.compile(r"(?i)represents? a total of[^.]*\.")


def _tam_sayi(s: str) -> float:
    return float(re.sub(r"[ ,.]", "", s))


def kapak_hisse(metin: str) -> tuple[float | None, str]:
    """(kapaktaki tüm sınıfların dolaşımdaki toplam adi hissesi, alıntı). Bulunamazsa (None, '').

    - Parantez içi notlar atılır ("including 355,369,125 shares in the form of ADSs").
    - Birim yapısında (FMX: "BD Units", "B Units") yalnızca birim sayıları toplanır; ADR oranı da birim cinsindendir.
    - Bir sayı diğerlerinin toplamına eşitse (toplam + kırılım birlikte yazılmışsa) yalnızca o alınır.
    - 1 milyonun altındaki sayılar (altın hisse, küçük imtiyazlılar) sayılmaz."""
    duz = re.sub(r"\s+", " ", metin[:200_000])
    m = _KAPAK_BAS.search(duz)
    if not m:
        return None, ""
    son = _KAPAK_SON.search(duz, m.end())
    bolum = duz[m.end(): son.start() if son and son.start() - m.end() < 1500 else m.end() + 900]
    alinti = bolum.strip()[:300]
    bolum = re.sub(r"\([^)]{0,200}\)", " ", bolum)
    birimli = re.search(r"(?i)\d\s+[a-z-]{0,6}\s*units?\b", bolum)
    if birimli:
        bolum = _TOPLAM_CUMLE.sub(" ", bolum)
    sayilar = []
    for s in _BUYUK_SAYI.finditer(bolum):
        v = _tam_sayi(s.group(0))
        if v < 1e6:
            continue
        sonrasi = bolum[s.end(): s.end() + 25].lower()
        if birimli and "unit" not in sonrasi:
            continue
        sayilar.append(v)
    if not sayilar:
        return None, ""
    en = max(sayilar)
    digerleri = sum(sayilar) - en
    if len(sayilar) > 2 and abs(digerleri - en) <= en * 0.005:
        return en, alinti
    return sum(sayilar), alinti


# ---------------------------------------------------------------------------
def yabancilar(s) -> list[dict]:
    """Son finansal beyanı 20-F ya da 40-F olan, taranan şirketler."""
    return s.sorgu("SELECT cik, ticker, son_beyan_formu FROM sirket WHERE durum != 'listeden_cikti' "
                   "AND son_beyan_formu IN ('20-F','20-F/A','40-F','40-F/A')")


def hazirla(m, il=None) -> str:
    """Yabancı ihraççıların son 20-F/40-F'ini indirir (metin önbelleğe girer; okuma ve profil de kullanır)
    ve kapaktan ADR oranını (yabanci tablosu) ve dolaşımdaki hisse sayısını (yabanci_kapak) çıkarır."""
    import logging
    from datetime import date, timedelta
    from . import ag
    from .ai import belge, planla
    log = logging.getLogger("terazi.yabanci")
    s = m.s
    evren = {r["cik"] for r in s.sorgu("SELECT cik FROM sirket WHERE borsa IN ('NYSE','Nasdaq')")}
    liste = [r for r in yabancilar(s) if r["cik"] in evren]
    bas = (date.today() - timedelta(days=800)).isoformat()
    n = bulunan = kapakli = 0
    for i, r in enumerate(liste):
        if getattr(m, "_dur", None) is not None and m._dur.is_set():
            break
        if il and i % 10 == 0:
            il(i / max(1, len(liste)), f"ADR oranı {i}/{len(liste)} ({r['ticker']})")
        try:
            tum = planla.beyan_listesi(r["cik"], bas)
            son = next((b for b in sorted(tum, key=lambda x: x["filed"], reverse=True)
                        if b["form"] in ("20-F", "40-F")), None)
            if not son:
                continue
            metin = belge.getir(r["cik"], son["accn"], son["form"], son["ana_belge"])
            oran, alinti = adr_orani(metin)
        except (ag.AgHatasi, ValueError) as e:
            log.warning("ADR oranı alınamadı %s: %s", r["ticker"], e)
            continue
        s.upsert("yabanci", {"cik": r["cik"], "form": son["form"], "accn": son["accn"], "filed": son["filed"],
                             "adr_orani": oran, "alinti": (alinti or "bulunamadı")[:400]}, ["cik"])
        hisse, h_alinti = kapak_hisse(metin)
        if hisse and son.get("rapor_tarihi"):
            s.upsert("yabanci_kapak", {"cik": r["cik"], "accn": son["accn"], "tarih": son["rapor_tarihi"],
                                       "hisse": hisse, "alinti": h_alinti[:400]}, ["cik"])
            kapakli += 1
        n += 1
        bulunan += oran is not None
    return f"{n} yabancı şirket; {bulunan} için ADR oranı, {kapakli} için kapak hisse sayısı belirlendi"

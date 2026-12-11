"""SEC belgelerini indirir, düz metne çevirir ve bölümlerine ayırır.

- 10-K: Madde 1 (iş), 1A (riskler), 3 (davalar), 7 (MD&A; ana belgede yoksa EX-13)
- 10-Q: Bölüm I Madde 2 (MD&A), Bölüm II Madde 1A (yeni riskler)
- 8-K (2.02): sonuç bülteni (EX-99.1); ek yoksa ana belgedeki Madde 2.02 metni (EOG'nin ara güncellemeleri)
- 20-F: Madde 4 (iş), 3.D (riskler), 5 (faaliyet ve finansal inceleme), 8.A.7 (davalar)
- 40-F: AIF eki (iş, riskler, davalar) + MD&A eki
- 6-K: dönem sonuç bülteni (plan sırasında seçilir)

Belge metni yalnızca VERİ olarak modele gider; içindeki talimatlar uygulanmaz.
İndirilen belgeler sıkıştırılmış düz metin olarak `veri/belge/<cik>/<accn>.txt.gz`
altında önbelleğe alınır (HTML'in ~%5'i kadar yer tutar).
"""
from __future__ import annotations

import gzip
import html
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path

from .. import ag, ayar

log = logging.getLogger("terazi.ai.belge")

ARSIV = "https://www.sec.gov/Archives/edgar/data/{cik}/{accn}/{dosya}"

_BLOK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article",
         "ul", "ol", "dd", "dt", "pre", "blockquote", "center", "hr", "title"}
_ATLA = {"script", "style", "head", "noscript", "svg"}


class _Metin(HTMLParser):
    """HTML → düz metin. Gizli (display:none) bloklar, ix:header ve betikler atlanır.
    Tablolar satır satır, hücreler " | " ile ayrılarak yazılır."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parcalar: list[str] = []
        self._atla = 0
        self._yigin: list[tuple[str, bool]] = []
        self._hucre_var = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = dict(attrs)
        gizli = tag in _ATLA or tag == "ix:header" or "display:none" in (a.get("style") or "").replace(" ", "").lower()
        if tag not in ("br", "hr", "img", "meta", "link", "input"):
            self._yigin.append((tag, gizli))
            if gizli:
                self._atla += 1
        if self._atla:
            return
        if tag in _BLOK:
            self.parcalar.append("\n")
            self._hucre_var = False
        elif tag in ("td", "th"):
            if self._hucre_var:
                self.parcalar.append(" | ")
            self._hucre_var = True

    def handle_endtag(self, tag):
        tag = tag.lower()
        # eşleşen açılışa kadar geri sar (HTML'de kapanmamış etiketler sık)
        for i in range(len(self._yigin) - 1, -1, -1):
            if self._yigin[i][0] == tag:
                for _, g in self._yigin[i:]:
                    if g:
                        self._atla -= 1
                del self._yigin[i:]
                break
        if not self._atla and tag in _BLOK:
            self.parcalar.append("\n")

    def handle_data(self, data):
        if not self._atla and data:
            self.parcalar.append(data)


def html_metin(h: str) -> str:
    p = _Metin()
    p.feed(h)
    p.close()
    m = "".join(p.parcalar)
    m = m.replace("\xa0", " ").replace("​", "").translate(_INCE_BOSLUK)
    m = re.sub(r"[ \t\r\f\v]+", " ", m)
    m = re.sub(r" *\n *", "\n", m)
    # yalnızca sayfa numarası / "Table of Contents" bağlantısı olan satırlar
    m = re.sub(r"\n(?:\d{1,3}|Table of Contents|[ivx]{1,4})\n", "\n", m, flags=re.I)
    m = re.sub(r"(?:\s*\|\s*){2,}", " | ", m)          # boş tablo hücreleri
    m = re.sub(r"\n\s*\|\s*", "\n", m)
    m = re.sub(r"\s*\|\s*\n", "\n", m)
    m = re.sub(r"\n{3,}", "\n\n", m)
    return m.strip()


# ---------------------------------------------------------------------------
# Bölümler
# Başlık: satır başında ya da tablo hücresi başında "Item 7." (+ başlık aynı hücrede, sonraki
# hücrede ya da sonraki satırda). Metin içi atıflar ("see Item 8 of Part II") başlık sayılmaz.
_MADDE = re.compile(r"(?im)(?:^|\|)[ \t]*(?:part\s+i{1,2}\s*[,|\-–—.]?\s*)?item[ \t]*(\d{1,2}[a-c]?)\b[ \t]*[.:\-–—]?"
                    r"[ \t]*(?:\|[ \t]*|\n[ \t]*)?([^|\n]{0,120})")

ONEK_10K = {
    "1": ("business",),
    "1a": ("risk factors",),
    "3": ("legal proceedings",),
    "7": ("management",),
}


def maddeler(metin: str) -> list[tuple[int, str, str]]:
    """(konum, madde no, başlık) — metindeki tüm 'Item X' başlıkları."""
    sonuc = []
    for m in _MADDE.finditer(metin):
        bas = m.group(2).strip().lower()
        if bas.startswith(("of ", "of\t")):      # "Item 7 of Part II" atfı
            continue
        sonuc.append((m.start(), m.group(1).lower(), bas))
    return sonuc


def bolum(metin: str, madde: str, baslik_icerir: tuple[str, ...] = (), sonra: int = 0) -> str:
    """Bir maddenin metni (bkz. bolum_konum)."""
    return bolum_konum(metin, madde, baslik_icerir, sonra)[0]


def bolum_konum(metin: str, madde: str, baslik_icerir: tuple[str, ...] = (), sonra: int = 0) -> tuple[str, int]:
    """Bir maddenin metni ve başlangıç konumu. İçindekiler tablosundaki kısa eşleşmeleri
    elemek için en uzun aday seçilir. `baslik_icerir` başlıkta geçmesi gereken sözcüklerdir
    (ör. 10-Q'da Bölüm I Madde 2 'management', Bölüm II Madde 2 değil). Sayfa üstlerinde
    tekrarlanan "PART II / Item 1A" başlıkları aynı maddenin devamı sayılır."""
    liste = maddeler(metin)
    en_iyi, en_iyi_kon = "", -1
    for i, (kon, no, bas) in enumerate(liste):
        if no != madde.lower() or kon < sonra:
            continue
        if baslik_icerir:
            # başlık hücre/satır sınırında bölünebilir ("Operating and | Financial Review"): devamına da bak
            ileri = bas if len(bas) >= 25 else re.sub(r"[\s|]+", " ", (bas + " " + metin[kon:kon + 300]).lower())
            if not any(k in ileri for k in baslik_icerir):
                continue
        son = len(metin)
        for kon2, no2, _ in liste[i + 1:]:
            if no2 != no:
                son = kon2
                break
        parca = metin[kon:son].strip()
        if len(parca) > len(en_iyi):
            en_iyi, en_iyi_kon = parca, kon
    return en_iyi, en_iyi_kon


_ATIF = re.compile(r"(?i)(?:appears?|included|set forth|contained|presented|incorporated)[^.]{0,120}?"
                   r"(?:on pages?|by reference|exhibit 13|annual report)")


def mdna_atif_mi(mdna: str) -> bool:
    """'Item 7' bölümü yalnızca atıf mı ("... appears on pages 46–160", "incorporated by reference to Exhibit 13")?"""
    return bool(mdna) and bool(_ATIF.search(mdna[:900]))


def _mdna_tamamla(mdna: str, metin: str) -> str:
    if mdna_atif_mi(mdna):
        yedek = _mdna_yedek(metin)
        return yedek if token_tahmini(yedek) >= 400 else mdna
    if token_tahmini(mdna) >= 400:
        return mdna
    yedek = _mdna_yedek(metin)
    return yedek if token_tahmini(yedek) > token_tahmini(mdna) else mdna


def _bolum_ii_baslangici(metin: str, sonra: int) -> int:
    """10-Q'da MD&A'dan sonra gelen ilk 'PART II' başlığının konumu (yoksa 0)."""
    for m in re.finditer(r"(?im)(?:^|\|)[ \t]*part\s+ii\b", metin):
        if m.start() > sonra:
            return m.start()
    return 0


_SAYI = re.compile(r"^[\(\-–—$€%]*[\d.,]+[)%x]*$|^[\-–—$%()]+$")


def tablo_ayikla(metin: str) -> str:
    """Rakam tablolarını atar: hücrelerinin çoğu sayı olan tablo satırları (rakamları algoritma XBRL'den
    zaten alıyor; model için gürültü ve token). Metin paragrafları ve sözel tablolar kalır."""
    sonuc = []
    for satir in metin.split("\n"):
        if " | " in satir or len(satir) < 60:
            kelimeler = satir.replace("|", " ").split()
            if kelimeler:
                sayi = sum(1 for k in kelimeler if _SAYI.match(k))
                if sayi / len(kelimeler) >= 0.4 or (" | " in satir and sayi >= 3):
                    continue
        sonuc.append(satir)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(sonuc))


# Sayfa üst bilgisiyle aynı satırda gelen başlıklar: "| December 2025 Form 10-K | Management’s Discussion ..."
_SAYFA_ONEKI = r"(?:^|\|)[ \t]*"
_MDNA_BASLIK = re.compile(r"(?im)" + _SAYFA_ONEKI + r"(?:item[ \t]*[27]\.?[ \t]*[|\-–—:.]?[ \t]*)?"
                          r"management.s discussion and analysis[^\n“”\"]{0,90}$")
_MDNA_SON = re.compile(r"(?im)" + _SAYFA_ONEKI + r"(?:item[ \t]*(?:7a|8|3|4)\b|quantitative and qualitative disclosures? about "
                       r"(?:market )?risk|report of independent registered public accounting firm|"
                       r"(?:consolidated )?financial statements and supplementary data|controls and procedures)")


def _metin_gibi(ileri: str) -> bool:
    """Başlığın ardından gerçek metin mi geliyor? İçindekiler tablosunda kısa satırlar ve '|' ile ayrılmış
    başlık listeleri olur; gerçek bölümde en az bir uzun düz paragraf."""
    return any(len(x) > 150 and x.count("|") < 3 for x in ileri.split("\n"))


def _mdna_yedek(metin: str) -> str:
    """'Item 7' başlığı bulunamazsa (ör. bankalar MD&A'yı raporun 'Financial Section' kısmına koyar, Morgan
    Stanley başlığı sayfa üst bilgisiyle aynı satıra yazar): tek başına duran 'Management's Discussion and
    Analysis' başlıklarından, içindekiler dışındaki ilkinden başlayıp 7A/8, risk açıklamaları ya da bağımsız
    denetçi raporuna kadar."""
    bas = None
    for m in _MDNA_BASLIK.finditer(metin):
        satir = m.group(0).lower()
        if "| page" in satir or "item 7a" in satir or m.start() < 3000:
            continue
        if mdna_atif_mi(metin[m.start(): m.start() + 900]):      # "Item 7 ... incorporated by reference" kalıbı
            continue
        if _metin_gibi(metin[m.end():m.end() + 1500]):
            bas = m.start()
            break
    if bas is None:
        m = re.search(r"(?i)the following (?:is|discussion)[^.\n]{0,40}management.s discussion and analysis", metin)
        if m:
            bas = m.start()
    if bas is None:
        # Wells Fargo gibi: MD&A'nın adı "Financial Review"
        for m in re.finditer(r"(?im)" + _SAYFA_ONEKI + r"financial review(?:[ \t]*\|[^\n|]{0,40})?[ \t]*$", metin):
            if m.start() > 3000 and _metin_gibi(metin[m.end():m.end() + 1500]):
                bas = m.start()
                break
    if bas is None:
        return ""
    son = _MDNA_SON.search(metin, bas + 2000)
    return metin[bas: son.start()] if son else metin[bas:]


def baslik_bolumu(metin: str, baslik: str, son: str, en_az: int = 2000, sonra: int = 0) -> str:
    """Madde numarası olmayan belgelerde (Morgan Stanley gibi çapraz atıflı 10-K'lar, 40-F ekleri) başlığa göre
    bölüm: satır başında ya da sayfa üst bilgisinden sonra ('| ... |') tek başına duran `baslik` satırından
    `son` başlıklarından birine kadar. İçindekiler tablosundaki eşleşmeler (kısa satırlar) atlanır."""
    bas_re = re.compile(r"(?im)" + _SAYFA_ONEKI + r"(?:item[ \t]*\d{1,2}[a-d]?\.?[ \t]*[|\-–—:.]?[ \t]*)?(?:" + baslik + r")[ \t]*$")
    son_re = re.compile(r"(?im)" + _SAYFA_ONEKI + r"(?:item[ \t]*\d{1,2}[a-d]?\.?[ \t]*[|\-–—:.]?[ \t]*)?(?:" + son + r")[ \t]*$")
    for m in bas_re.finditer(metin, sonra):
        if m.start() < 3000 or not _metin_gibi(metin[m.end():m.end() + 1500]):
            continue
        b = son_re.search(metin, m.end() + en_az)
        return metin[m.start(): b.start()] if b else metin[m.start(): m.start() + 200_000]
    return ""


_IS_SON = r"risk factors|information about (?:our )?executive officers|executive officers of the registrant"
_RISK_SON = r"cybersecurity|unresolved staff comments|properties|legal proceedings|management.s discussion and analysis[^\n]{0,90}"
_DAVA_SON = r"mine safety disclosures|market for (?:the )?registrant.s[^\n]{0,80}|properties|unregistered sales[^\n]{0,80}|other information|exhibits|risk factors"


def _yedekle(bol: dict, metin: str, form: str) -> dict:
    """Madde başlığıyla bulunamayan bölümleri başlık metninden bulmaya çalışır."""
    if token_tahmini(bol.get("riskler", "")) < 300:
        bol["riskler"] = baslik_bolumu(metin, "risk factors", _RISK_SON) or bol.get("riskler", "")
    if token_tahmini(bol.get("davalar", "")) < 50:
        bol["davalar"] = baslik_bolumu(metin, "legal proceedings", _DAVA_SON, en_az=200)[:8_000] or bol.get("davalar", "")
    if "is" in bol and token_tahmini(bol["is"]) < 400:
        bol["is"] = baslik_bolumu(metin, "business", _IS_SON) or bol["is"]
    if "is" in bol and token_tahmini(bol["is"]) < 400:     # yıllık rapor biçimi (Citi): "OVERVIEW"
        bol["is"] = baslik_bolumu(metin, "overview|business overview",
                                  _IS_SON + r"|management.s discussion and analysis[^\n]{0,90}|executive summary") or bol["is"]
    return bol


# Yapısal arama başarısız olursa (çapraz atıflı 20-F'ler: Petrobras, BP, Shell, Unilever, Rio Tinto…) bölüme özgü
# ifadelerin en yoğun olduğu pencere alınır (karar 100).
_YOGUN_MDNA = re.compile(r"(?i)\b(?:compared (?:to|with)|year[- ]on[- ]year|versus (?:the )?(?:prior|previous) year|"
                         r"(?:from|over) the (?:prior|previous) year)\b|\b(?:revenues?|sales|turnover|net income|net profit|"
                         r"operating (?:profit|income)|ebitda|margins?|cash flows?|production|volumes?)\b[^.\n]{0,60}?"
                         r"\b(?:increased|decreased|rose|fell|declined|grew|amounted to|totall?ed)\b")
_YOGUN_RISK = re.compile(r"(?i)\b(?:could|may|might)\b[^.\n]{0,140}?\b(?:adversely|materially|negatively|harm|adverse effect|"
                         r"reduce our|impair)\b")
_YOGUN_IS = re.compile(r"(?i)\bour (?:products|customers|strategy|business(?:es)?|operations|brands|services|segments?)\b|"
                       r"\bwe (?:operate|offer|provide|sell|manufacture|produce|serve|develop)\b|market share|competitors?\b")


def yogunluk_bolumu(metin: str, desen: re.Pattern, pencere: int = 40_000, adim: int = 4_000, en_az: int = 8,
                    ceza: re.Pattern | None = None) -> str:
    """Desenin en sık geçtiği `pencere` uzunluğundaki bölüm (paragraf sınırına hizalı). İlk %3 (kapak, içindekiler)
    atlanır; `ceza` deseninin eşleşmeleri yarım puan düşürür (MD&A ararken risk dili). En iyi pencerede `en_az`'dan
    az eşleşme varsa boş döner."""
    if not metin:
        return ""
    konumlar = [m.start() for m in desen.finditer(metin)]
    cezalar = [m.start() for m in ceza.finditer(metin)] if ceza else []
    if len(konumlar) < en_az:
        return ""
    import bisect
    bas0 = int(len(metin) * 0.03)
    en_iyi, en_iyi_bas = 0, None
    for bas in range(bas0, max(bas0 + 1, len(metin) - pencere // 2), adim):
        n = bisect.bisect_left(konumlar, bas + pencere) - bisect.bisect_left(konumlar, bas)
        if cezalar:
            n -= 0.5 * (bisect.bisect_left(cezalar, bas + pencere) - bisect.bisect_left(cezalar, bas))
        if n > en_iyi:
            en_iyi, en_iyi_bas = n, bas
    if en_iyi < en_az or en_iyi_bas is None:
        return ""
    # pencereyi ilk eşleşmenin olduğu paragrafın başına kaydır
    ilk = konumlar[bisect.bisect_left(konumlar, en_iyi_bas)]
    bas = metin.rfind("\n\n", max(0, ilk - 3_000), ilk)
    bas = bas + 2 if bas >= 0 else ilk
    return metin[bas: bas + pencere]


def _basarisiz(bolum_metni: str, en_az_token: int, metin: str) -> bool:
    """Bölüm bulunamamış (çok kısa), sonu bulunamayıp başlık aramasının tavanına (200 bin) dayanmış ya da belgenin
    yarısından fazlasını almış."""
    n = len(bolum_metni)
    return token_tahmini(bolum_metni) < en_az_token or n == 200_000 or (len(metin) > 400_000 and n > 0.5 * len(metin))


def _20f_bolumleri(metin: str) -> dict[str, str]:
    bol = _20f_yapisal(metin)
    for alan, en_az, desen, pencere, ceza in (("mdna", 2000, _YOGUN_MDNA, 40_000, _YOGUN_RISK),
                                               ("riskler", 300, _YOGUN_RISK, 60_000, None),
                                               ("is", 400, _YOGUN_IS, 48_000, _YOGUN_RISK)):
        if _basarisiz(bol[alan], en_az, metin):
            yedek = yogunluk_bolumu(metin, desen, pencere=pencere, ceza=ceza)
            if yedek:
                bol[alan] = yedek
            elif len(bol[alan]) == 200_000 or (len(metin) > 400_000 and len(bol[alan]) > 0.5 * len(metin)):
                bol[alan] = ""
    return bol


def _20f_yapisal(metin: str) -> dict[str, str]:
    """20-F: Madde 4 (şirket hakkında bilgi), 3.D (risk faktörleri), 5 (faaliyet ve finansal inceleme = MD&A),
    8.A.7 (davalar)."""
    madde3 = bolum(metin, "3", ("key information",))
    riskler = ""
    if madde3:
        m = re.search(r"(?im)^[ \t]*(?:d\.?|3\.?d\.?)?[ \t]*risk factors[ \t]*$", madde3)
        riskler = madde3[m.start():] if m else madde3
    if token_tahmini(riskler) < 300:
        riskler = baslik_bolumu(metin, r"(?:d\.[ \t]*)?risk factors", r"item[ \t]*4[^\n]{0,80}|(?:item[ \t]*4\.?[ \t]*)?information on the company")
    mdna = bolum(metin, "5", ("operating and financial review", "operating & financial review", "management"))
    if token_tahmini(mdna) < 400:
        mdna = baslik_bolumu(metin, r"operating and financial review and prospects|management.s discussion and analysis[^\n“”]{0,90}",
                             r"directors,? senior management and employees|quantitative and qualitative disclosures?[^\n]{0,60}") or mdna
    madde8 = bolum(metin, "8", ("financial information",))
    davalar = ""
    m = re.search(r"(?im)^[^\n]{0,20}legal (?:and arbitration )?proceedings[^\n]{0,20}$", madde8 or "")
    if m:
        davalar = madde8[m.start(): m.start() + 8_000]
    is_ = bolum(metin, "4", ("information on the company", "information on "))
    if token_tahmini(is_) < 400:
        is_ = baslik_bolumu(metin, r"information on the company", r"unresolved staff comments|operating and financial review and prospects") or is_
    if not davalar:
        davalar = baslik_bolumu(metin, r"legal (?:and arbitration )?proceedings", r"dividend policy|significant changes|"
                                r"item[ \t]*9[^\n]{0,60}|the offer and listing", en_az=200)[:8_000]
    return {"is": is_, "riskler": riskler, "davalar": davalar, "mdna": _mdna_tamamla(mdna, metin)}


_INCE_BOSLUK = str.maketrans({c: " " for c in "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f"})


def bolumler(metin: str, form: str) -> dict[str, str]:
    metin = metin.translate(_INCE_BOSLUK)          # "Item\u20095." gibi ince boşluklar (uzunluk değişmez)
    f = form.upper().split("/")[0]
    if f in ("10-K", "10-KT"):
        bol = _yedekle({
            "is": bolum(metin, "1", ONEK_10K["1"]),
            "riskler": bolum(metin, "1a", ONEK_10K["1a"]),
            "davalar": bolum(metin, "3", ONEK_10K["3"]),
            "mdna": _mdna_tamamla(bolum(metin, "7", ONEK_10K["7"]), metin),
        }, metin, f)
        # Yıllık rapor biçimindeki 10-K'lar (Citi: "Item 1" yok, iş tanımı "OVERVIEW" başlığıyla): karar 100
        for alan, en_az, desen, pencere in (("is", 400, _YOGUN_IS, 48_000), ("riskler", 300, _YOGUN_RISK, 60_000)):
            if _basarisiz(bol[alan], en_az, metin):
                yedek = yogunluk_bolumu(metin, desen, pencere=pencere, ceza=_YOGUN_RISK if alan == "is" else None)
                bol[alan] = yedek or (bol[alan] if len(bol[alan]) != 200_000 else "")
        return bol
    if f == "10-Q":
        mdna, kon = bolum_konum(metin, "2", ("management",))
        ii = _bolum_ii_baslangici(metin, max(kon, 0) + len(mdna) // 2) if mdna else 0
        bol = {
            "mdna": _mdna_tamamla(mdna, metin),
            "riskler": bolum(metin, "1a", ("risk",), sonra=ii) if ii else "",
            "davalar": bolum(metin, "1", ("legal",), sonra=ii) if ii else "",
        }
        if not ii:                                   # Bölüm II başlığı yoksa başlık metninden
            bol = _yedekle(bol, metin, f)
        return bol
    if f == "20-F":
        return _20f_bolumleri(metin)
    if f == "40-F":
        return _40f_bolumleri(metin)
    return {"tam": metin}


# ---------------------------------------------------------------------------
# İndirme ve önbellek
def _accn_klasor(accn: str) -> str:
    return accn.replace("-", "")


def onbellek_yolu(cik: int, accn: str) -> Path:
    return ayar.alt("belge", str(cik), f"{accn}.txt.gz")


def _onbellek_oku(cik, accn) -> str | None:
    p = onbellek_yolu(cik, accn)
    if p.exists():
        return gzip.decompress(p.read_bytes()).decode("utf-8")
    return None


def _onbellek_yaz(cik, accn, metin: str) -> None:
    p = onbellek_yolu(cik, accn)
    p.with_suffix(".tmp").write_bytes(gzip.compress(metin.encode("utf-8"), 6))
    p.with_suffix(".tmp").replace(p)


def dizin(cik: int, accn: str) -> list[dict]:
    """Beyanın dosya listesi: [{tur, aciklama, dosya}] (index.html'deki Description / Document / Type)."""
    url = ARSIV.format(cik=cik, accn=_accn_klasor(accn), dosya=f"{accn}-index.html")
    h = ag.metin_al(url)
    satirlar = []
    for satir in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S | re.I):
        hucre = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", satir, re.S | re.I)]
        link = re.search(r'href="([^"]+\.(?:html?|txt))"', satir, re.I)
        if len(hucre) >= 4 and link:
            satirlar.append({"tur": hucre[3].upper(), "aciklama": hucre[1], "dosya": link.group(1).rsplit("/", 1)[-1]})
    return satirlar


def _dosya_metni(cik: int, accn: str, dosya: str) -> str:
    return html_metin(ag.metin_al(ARSIV.format(cik=cik, accn=_accn_klasor(accn), dosya=dosya)))


def sonuc_bulteni_dosyasi(cik: int, accn: str) -> str | None:
    """8-K'nın EX-99.1 (basın bülteni) dosya adı. index.html'deki Type sütunundan bulunur."""
    adaylar = []
    for r in dizin(cik, accn):
        if r["tur"].startswith("EX-99") and r["dosya"].lower().endswith((".htm", ".html")):
            adaylar.append((0 if r["tur"] in ("EX-99.1", "EX-99") else 1, r["dosya"]))
    adaylar.sort()
    return adaylar[0][1] if adaylar else None


_MADDE_202 = re.compile(r"(?i)item\s*2\.02\.?\s*results\s+of\s+operations")
_MADDE_SONRAKI = re.compile(r"(?i)\bitem\s*[3-9]\.\d\d\b|\bsignatures?\b\s|forward[- ]looking statements\b(?=[^.]{0,40}(?:this|the) current report)")


def madde_202(metin: str, en_az: int = 800) -> str:
    """Ek (EX-99) yoksa 8-K ana belgesindeki Madde 2.02 metni. EOG gibi şirketler ara dönem güncellemelerini
    (vergi beklentisi, gerçekleşen fiyatlar, türev ödemeleri) doğrudan bu maddeye yazar. Madde yalnızca bir eke
    atıf yapıyorsa ya da çok kısaysa boş döner (belge atlanır)."""
    m = None
    for m in _MADDE_202.finditer(metin):
        pass                                         # son eşleşme: içindekiler/kapak tekrarlarını atla
    if not m:
        return ""
    govde = metin[m.end():]
    son = _MADDE_SONRAKI.search(govde, 50)
    govde = govde[:son.start()] if son else govde[:20_000]
    govde = govde.strip()
    if len(govde) < en_az:
        return ""
    return "Item 2.02 Results of Operations and Financial Condition\n" + govde


# 6-K: yabancı ihraççıların her türlü duyurusu bu formla gelir; yalnızca dönem sonuçları okunur.
_6K_OLUMSUZ = re.compile(r"(?i)transaction[s]? in own shares|share (?:re)?purchase|buy-?back|notice of|proxy|annual general meeting|"
                         r"\bagm\b|extraordinary general|voting|director(?:s|ate)? (?:change|dealing)|dealing|pdmr|form 8\.3|"
                         r"total voting rights|block listing|dividend (?:declaration|announcement)|change of auditor|board meeting|"
                         r"announcement of (?:the )?date|conference call|webcast|to (?:hold|announce|report)|will (?:report|announce)")
_6K_ACIKLAMA = re.compile(r"(?i)results?|earnings|quarter(?:ly)?|interim|half[- ]year|first half|\bq[1-4]\b|\b[1-4]q\b|"
                          r"\b(?:h1|h2)\b|trading update|financial (?:report|statements|highlights)")
_6K_ICERIK_DONEM = re.compile(r"(?i)(?:quarter|three months|six months|nine months|first half|half[- ]year|full[- ]year|fiscal year|"
                              r"twelve months)[^.\n]{0,80}(?:ended|results)|(?:first|second|third|fourth) quarter (?:20\d\d|of)|q[1-4] 20\d\d")
_6K_ICERIK_RAKAM = re.compile(r"(?i)\b(?:revenues?|net (?:income|profit|loss|sales)|total (?:revenues?|sales)|operating (?:income|profit))\b")


def alti_k_bulteni(cik: int, accn: str) -> str | None:
    """6-K bir dönem sonuç bülteniyse okunacak dosyanın adı, değilse None.
    Önce dosya açıklamalarına bakılır; açıklama belirsizse EX-99.1 (yoksa ana belge) içeriğinin başı denetlenir."""
    satirlar = [r for r in dizin(cik, accn) if r["dosya"].lower().endswith((".htm", ".html"))]
    adaylar = sorted([r for r in satirlar if r["tur"].startswith("EX-99") or r["tur"] == "6-K"],
                     key=lambda r: (0 if r["tur"] in ("EX-99.1", "EX-99") else 1 if r["tur"].startswith("EX-99") else 2))
    if not adaylar:
        return None
    for r in adaylar:
        acik = f"{r['aciklama']} {r['dosya']}"
        if _6K_OLUMSUZ.search(acik):
            continue
        if _6K_ACIKLAMA.search(acik):
            return r["dosya"]
    for r in adaylar[:2]:
        if _6K_OLUMSUZ.search(r["aciklama"]):
            continue
        bas = _dosya_metni(cik, accn, r["dosya"])[:6000]
        if _6K_OLUMSUZ.search(bas[:400]):
            continue
        if _6K_ICERIK_DONEM.search(bas) and _6K_ICERIK_RAKAM.search(bas):
            return r["dosya"]
    return None


def _ek_bul(cik: int, accn: str, aciklama_re: re.Pattern, icerik_re: re.Pattern, turler: tuple[str, ...]) -> tuple[str, str] | None:
    """Beyanın eklerinden aranan belge: (dosya, metin). Önce açıklama/dosya adı, sonra içerik başı."""
    satirlar = [r for r in dizin(cik, accn) if r["tur"].startswith(turler) and r["dosya"].lower().endswith((".htm", ".html", ".txt"))]
    for r in satirlar:
        if aciklama_re.search(f"{r['aciklama']} {r['dosya']}"):
            return r["dosya"], _dosya_metni(cik, accn, r["dosya"])
    # içerik başına bak: önce ekler (ana form sayfası diğer belgelerin adlarını sayar, yanıltır)
    for r in sorted(satirlar, key=lambda r: not r["tur"].startswith("EX-"))[:7]:
        m = _dosya_metni(cik, accn, r["dosya"])
        if icerik_re.search(m[:1500]):
            return r["dosya"], m
    return None


_EK_MDNA_ACIK = re.compile(r"(?i)md&a|\bmda\b|management.?s discussion|managements discussion|financial review")
_EK_MDNA_ICERIK = re.compile(r"(?i)management.s discussion and analysis")
_EK_AIF_ACIK = re.compile(r"(?i)annual information form|\baif\b")
_EK_AIF_ICERIK = re.compile(r"(?i)annual information form")
_EK13_ICERIK = re.compile(r"(?i)management.s discussion and analysis|annual report")


def ek13_gerekli(metin: str, form: str) -> bool:
    """10-K/10-Q'da MD&A ana belgede yoksa ya da 'Item 7/2' yalnızca atıfsa (Wells Fargo, JPMorgan): EX-13 gerekir."""
    f = form.upper()
    if not f.startswith(("10-K", "10-Q")) or "=== EK 13" in metin:
        return False
    fk = "10-K" if f.startswith("10-K") else "10-Q"
    m = metin.translate(_INCE_BOSLUK)
    ham = bolum(m, "7", ONEK_10K["7"]) if fk == "10-K" else bolum(m, "2", ("management",))
    mdna = bolumler(m, fk).get("mdna", "")
    return token_tahmini(mdna) < 400 or (mdna_atif_mi(ham) and mdna_atif_mi(mdna))


def ek13_ekle(cik: int, accn: str, metin: str) -> str:
    """10-K'da MD&A ana belgede değilse (ör. JPMorgan, yıllık rapor EX-13'te): EX-13 metnini sona ekler."""
    try:
        ekler = [r for r in dizin(cik, accn) if r["tur"].startswith("EX-13") and r["dosya"].lower().endswith((".htm", ".html"))]
        if not ekler:
            return metin
        parcalar = [_dosya_metni(cik, accn, r["dosya"]) for r in ekler[:4]]   # bazıları yıllık raporu EX-13.1, 13.2 diye böler
    except ag.AgHatasi:
        return metin
    return metin + "\n\n=== EK 13 (YILLIK RAPOR) ===\n" + "\n\n".join(parcalar)


def _40f_metni(cik: int, accn: str) -> str:
    """40-F (Kanada): asıl içerik eklerde. AIF (iş, riskler, davalar) ve MD&A eklerini birleştirir."""
    parcalar = []
    aif = _ek_bul(cik, accn, _EK_AIF_ACIK, _EK_AIF_ICERIK, ("EX-99", "EX-1", "40-F"))
    if aif:
        parcalar.append("=== EK: AIF ===\n" + aif[1])
    mdna = _ek_bul(cik, accn, _EK_MDNA_ACIK, _EK_MDNA_ICERIK, ("EX-99", "EX-1", "EX-13", "40-F"))
    if mdna:
        parcalar.append("=== EK: MD&A ===\n" + mdna[1])
    if not aif or not mdna:
        # Bazı şirketler (ör. Canadian Natural) AIF ve MD&A'yı ana 40-F belgesinin içine koyar
        ana = next((r for r in dizin(cik, accn) if r["tur"].startswith("40-F") and r["dosya"].lower().endswith((".htm", ".html"))), None)
        if ana:
            m = _dosya_metni(cik, accn, ana["dosya"])
            if not aif:
                parcalar.insert(0, "=== EK: AIF ===\n" + m)
            if not mdna:
                y = _mdna_yedek(m)
                if token_tahmini(y) >= 400:
                    parcalar.append("=== EK: MD&A ===\n" + y)
    if not any(p.startswith("=== EK: MD&A ===") for p in parcalar):
        y = _6k_mdna(cik, accn)
        if y:
            parcalar.append("=== EK: MD&A ===\n" + y)
    if not parcalar:
        raise ValueError("40-F içinde AIF ya da MD&A bulunamadı")
    return "\n\n".join(parcalar)


SUB_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"


def _6k_mdna(cik: int, accn: str, gun: int = 10) -> str:
    """40-F'te MD&A yoksa (Canadian National): 40-F'ten ±10 gün içinde verilen 6-K'ların eklerinde yıllık MD&A
    (karar 100). Açıklamasında 'annual' geçen ek önce gelir."""
    from datetime import date
    try:
        r = ag.json_al(SUB_URL.format(cik=cik)).get("filings", {}).get("recent", {})
        formlar, tarihler, accnler = r.get("form", []), r.get("filingDate", []), r.get("accessionNumber", [])
        t40 = next((tarihler[i] for i, a in enumerate(accnler) if a == accn), None)
        if not t40:
            return ""
        d40 = date.fromisoformat(t40)
        adaylar = sorted((abs((date.fromisoformat(tarihler[i]) - d40).days), accnler[i]) for i, f in enumerate(formlar)
                         if f == "6-K" and abs((date.fromisoformat(tarihler[i]) - d40).days) <= gun)
        for _, a in adaylar:
            ekler = [x for x in dizin(cik, a) if x["dosya"].lower().endswith((".htm", ".html", ".txt"))
                     and _EK_MDNA_ACIK.search(f"{x['aciklama']} {x['dosya']}")]
            ekler.sort(key=lambda x: "annual" not in x["aciklama"].lower())
            for x in ekler:
                m = _dosya_metni(cik, a, x["dosya"])
                if token_tahmini(m) >= 400:
                    return m
    except (ag.AgHatasi, ValueError) as e:
        log.warning("6-K MD&A aranamadı %s %s: %s", cik, accn, e)
    return ""


def belge_bos(m: str) -> bool:
    return token_tahmini(m or "") < 400


def _40f_bolumleri(metin: str) -> dict[str, str]:
    i_aif, i_mdna = metin.find("=== EK: AIF ==="), metin.find("=== EK: MD&A ===")
    aif = metin[i_aif: i_mdna if i_mdna > i_aif else len(metin)] if i_aif >= 0 else ""
    mdna = metin[i_mdna:] if i_mdna >= 0 else ""
    is_ = baslik_bolumu(aif, r"(?:general )?(?:development|description) of (?:the |our )?business|about [^\n|]{2,40}",
                        r"risk factors|dividends(?: and distributions)?|description of (?:share )?capital(?: structure)?") if aif else ""
    if aif and belge_bos(is_):
        i_risk = re.search(r"(?im)^[ \t]*risk factors[ \t]*$", aif[3000:])
        is_ = aif[: 3000 + i_risk.start()] if i_risk else aif[:48_000]
    riskler = baslik_bolumu(aif, "risk factors", r"dividends(?: and distributions)?|description of (?:share )?capital(?: structure)?|"
                                                 r"market for (?:the )?securities|legal proceedings[^\n]{0,40}") if aif else ""
    davalar = baslik_bolumu(aif, r"legal proceedings(?: and regulatory actions)?",
                            r"interests? of management[^\n]{0,80}|transfer agents?[^\n]{0,40}|material contracts|interests of experts",
                            en_az=200) if aif else ""
    return {"is": is_, "riskler": riskler, "davalar": davalar[:8_000], "mdna": mdna}


def getir(cik: int, accn: str, form: str, ana_belge: str | None) -> str:
    """Belgenin düz metni (önbellekten ya da SEC'ten). 8-K'da sonuç bülteni, 6-K'da plan sırasında seçilmiş
    sonuç dosyası (ana_belge), 40-F'de AIF + MD&A ekleri; MD&A'sı ana belgede olmayan 10-K'da EX-13 eklenir."""
    m = _onbellek_oku(cik, accn)
    f = form.upper()
    if m is not None and not (f.startswith("40-F") and "=== EK: MD&A ===" not in m):
        return m                                     # MD&A'sız önbelleklenmiş 40-F yeniden kurulur (karar 100)
    if f.startswith("8-K"):
        dosya = sonuc_bulteni_dosyasi(cik, accn)
        if dosya:
            metin = _dosya_metni(cik, accn, dosya)
        else:
            metin = madde_202(_dosya_metni(cik, accn, ana_belge)) if ana_belge else ""
            if not metin:
                raise ValueError("8-K içinde EX-99 sonuç bülteni yok")
    elif f.startswith("40-F"):
        metin = _40f_metni(cik, accn)
    else:
        if not ana_belge:
            raise ValueError("ana belge adı bilinmiyor")
        metin = _dosya_metni(cik, accn, ana_belge)
        if ek13_gerekli(metin, f):
            metin = ek13_ekle(cik, accn, metin)
    _onbellek_yaz(cik, accn, metin)
    return metin


def onbellek_guncelle(cik: int, accn: str, metin: str) -> None:
    _onbellek_yaz(cik, accn, metin)


def token_tahmini(metin: str) -> int:
    """Kaba token sayısı (İngilizce SEC metni için ~4 karakter/token)."""
    return len(metin) // 4


def parcala(metin: str, en_fazla_token: int) -> list[str]:
    """Metni paragraf sınırlarından, her biri en_fazla_token'ı aşmayacak parçalara böler."""
    sinir = en_fazla_token * 4
    if len(metin) <= sinir:
        return [metin] if metin else []
    parcalar, cari = [], []
    uzunluk = 0
    for p in metin.split("\n"):
        while len(p) > sinir:              # tek paragraf sınırdan uzunsa kes
            if cari:
                parcalar.append("\n".join(cari))
                cari, uzunluk = [], 0
            parcalar.append(p[:sinir])
            p = p[sinir:]
        if uzunluk + len(p) + 1 > sinir and cari:
            parcalar.append("\n".join(cari))
            cari, uzunluk = [], 0
        cari.append(p)
        uzunluk += len(p) + 1
    if cari:
        parcalar.append("\n".join(cari))
    return parcalar


def ozet_json(bol: dict[str, str]) -> str:
    return json.dumps({k: token_tahmini(v) for k, v in bol.items()}, ensure_ascii=False)

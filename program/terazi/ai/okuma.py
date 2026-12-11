"""Belge okuma hattı: belge → bölümler → (gerekirse parçalar) → model → doğrulanmış JSON.

- Riskler: önceki yıllık raporla karşılaştırılır, modele yalnızca yeni/değişen paragraflar gider.
- Uydurmaya karşı: her maddenin alıntısı belgede aranır; bulunamayan madde atılır.
- Hız: her çağrının girdi/çıktı token'ı ve süresi döner (İşler ekranındaki tahmin bunlardan).
"""
from __future__ import annotations

import hashlib
import logging
import re
import unicodedata

from . import belge, sema
from .model import GUVENLIK_NOTU, Istemci, belge_mesaji

log = logging.getLogger("terazi.ai.okuma")

# 32 768 bağlamda: sistem ~900 + çıktı ≤3000 + belge ≤ ~22 000 token (tahmin hatası payıyla)
PARCA_TOKEN = 22_000
OKUMA_CIKTI = 2000
MDNA_SINIR = 17_000            # MD&A ve bültenden okunan en çok token (tablolar ayıklandıktan sonra)
RISK_SINIR = 4_000             # yeni/değişen risk paragrafları için
PROFIL_CIKTI = 2500


# ---------------------------------------------------------------------------
# Alıntı doğrulama
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("—", "-").replace("–", "-")
    return re.sub(r"[^a-z0-9%$.]+", " ", s).strip()


def alinti_var(alinti: str, kaynak_norm: str) -> bool:
    """Alıntı kaynakta geçiyor mu? Model alıntıyı kısaltabilir: ilk ve son 6 kelimeyi ayrı arar."""
    a = _norm(alinti)
    if len(a) < 12:
        return False
    if a in kaynak_norm:
        return True
    k = a.split()
    if len(k) >= 10:
        return " ".join(k[:6]) in kaynak_norm and " ".join(k[-6:]) in kaynak_norm
    return False


_YABANCI = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0400-\u04ff]+")
_ILERI = re.compile(r"(?i)\b(expect\w*|anticipat\w*|guidance|guide[sd]?|outlook|forecast\w*|projected|projects?\b|target\w*|"
                    r"plans? to|planned|intend\w*|aim\w*|will (?:be|grow|increase|decrease|range|approximate)|should be|"
                    r"estimate[sd]? (?:to|at|that)|in the range|range of|between [^.]{1,40} and|full[- ]year [^.]{0,40}(?:to be|is expected))")


def _temizle(o):
    """Modelin Türkçe metne karıştırdığı başka alfabe harflerini atar."""
    if isinstance(o, str):
        return re.sub(r"\s{2,}", " ", _YABANCI.sub("", o)).strip()
    if isinstance(o, list):
        return [_temizle(x) for x in o]
    if isinstance(o, dict):
        return {k: (_temizle(v) if k != "alinti" else v) for k, v in o.items()}
    return o


_CARPAN = {"billion": 1e9, "milyar": 1e9, "million": 1e6, "milyon": 1e6, "trillion": 1e12, "thousand": 1e3}
_PARA = r"\$\s?([\d.,]+)\s*(billion|million|trillion|thousand)?"


def _f(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


_PARA_METRIK = {"gelir", "faaliyet_kari", "serbest_nakit_akisi", "yatirim_harcamasi"}
_YUZDE_METRIK = {"brut_marj", "faaliyet_marji", "gelir_buyume"}


def _birim_duzelt(h: dict) -> None:
    """Model sayıyı doğru verip birimi 'diger' bırakabiliyor: metrik ve büyüklükten birimi çıkar.
    Metrikle uyuşmayan büyüklükler (ör. marj diye etiketlenmiş milyar dolarlık gider) ölçülmez."""
    d = h.get("alt") if h.get("alt") is not None else h.get("ust")
    if d is None:
        return
    m, b = h.get("metrik"), h.get("birim")
    if m in _PARA_METRIK:
        if abs(d) >= 1e5:
            h["birim"] = "usd"
        elif b != "usd":
            h["birim"] = "diger"
    elif m == "hisse_basi_kazanc":
        h["birim"] = "hisse_basi_usd" if abs(d) < 1000 else "diger"
    elif m in _YUZDE_METRIK:
        h["birim"] = "yuzde" if abs(d) <= 100 else "diger"


_CAPEX = re.compile(r"(?i)capital expenditures?|\bcapex\b|capital (?:program|spending|investments?)|"
                    r"purchases? of property(?:,| and) (?:plant and )?equipment")
_FCF = re.compile(r"(?i)free cash flow")


def metrik_duzelt(h: dict) -> None:
    """Modelin karıştırdığı metrikleri alıntıya göre düzeltir: yatırım harcaması alıntısı 'serbest nakit akışı'
    diye etiketlenmişse (ör. Verizon'un 'capital program' beklentisi) ya da tersi."""
    a = h.get("alinti") or ""
    m = h.get("metrik")
    if m == "serbest_nakit_akisi" and _CAPEX.search(a) and not _FCF.search(a):
        h["metrik"] = "yatirim_harcamasi"
    elif m == "yatirim_harcamasi" and _FCF.search(a) and not _CAPEX.search(a):
        h["metrik"] = "serbest_nakit_akisi"


def sayilari_tamamla(h: dict) -> None:
    """Model aralığı boş bıraktıysa alıntıdan çıkarır: '$X to $Y billion', 'between $X and $Y',
    '$X billion, plus or minus N%', 'between 71.0% and 72.0%'. Mali yıl yoksa 'fiscal 2027' ya da '... quarter 2026'."""
    a = h.get("alinti") or ""
    if not h.get("mali_yil"):
        m = re.search(r"(?i)fiscal (?:year )?(20\d\d)|(?:first|second|third|fourth) quarter (?:of )?(?:fiscal )?(20\d\d)|(?:full[- ]year|year) (20\d\d)", a)
        if m:
            h["mali_yil"] = int(next(g for g in m.groups() if g))
        mq = re.search(r"(?i)\b(first|second|third|fourth) quarter", a)
        if mq and not h.get("ceyrek"):
            h["ceyrek"] = {"first": 1, "second": 2, "third": 3, "fourth": 4}[mq.group(1).lower()]
    if not h.get("mali_yil"):                      # modelin Türkçe açıklamasından: "Mali 2027 dördüncü çeyrek", "MY2027 Ç4"
        ac = h.get("aciklama") or ""
        my = re.search(r"(20\d\d)", ac)
        if my:
            h["mali_yil"] = int(my.group(1))
            mc = re.search(r"(?i)(birinci|ikinci|üçüncü|dördüncü) çeyrek|Ç\s?([1-4])|Q([1-4])", ac)
            if mc and not h.get("ceyrek"):
                h["ceyrek"] = {"birinci": 1, "ikinci": 2, "üçüncü": 3, "dördüncü": 4}.get((mc.group(1) or "").lower()) \
                    or int(mc.group(2) or mc.group(3))
    if h.get("alt") is not None or h.get("ust") is not None:
        _birim_duzelt(h)
        return
    if h.get("birim") == "yuzde" or h.get("metrik") in ("brut_marj", "faaliyet_marji", "gelir_buyume"):
        m = re.search(r"([\d.]+)\s?%\s*(?:to|and|-|–)\s*([\d.]+)\s?%", a)
        if m:
            h["alt"], h["ust"], h["birim"] = _f(m.group(1)), _f(m.group(2)), "yuzde"
        return
    paralar = re.findall(_PARA, a, re.I)
    if not paralar:
        return
    son_carpan = next((_CARPAN.get((c or "").lower()) for _, c in reversed(paralar) if c), 1)
    degerler = [(_f(v) or 0) * (_CARPAN.get((c or "").lower()) or son_carpan) for v, c in paralar]
    pm = re.search(r"(?i)plus or minus\s*([\d.]+)\s?%", a)
    if pm and degerler:
        d, p = degerler[0], (_f(pm.group(1)) or 0) / 100
        h["alt"], h["ust"] = d * (1 - p), d * (1 + p)
    elif len(degerler) >= 2 and re.search(r"(?i)between|to|range", a):
        h["alt"], h["ust"] = min(degerler[:2]), max(degerler[:2])
    else:
        h["alt"] = h["ust"] = degerler[0]
    if h.get("birim") in (None, "", "diger"):
        h["birim"] = "hisse_basi_usd" if h.get("metrik") == "hisse_basi_kazanc" else "usd"
    _birim_duzelt(h)


_UYARI = [
    ("sureklilik", re.compile(r"(?i)(?<!could )(?<!may )(?<!might )(?<!would )raises? substantial doubt about (?:our|the company.s|its) ability to continue as a going concern|there is substantial doubt about (?:our|the company.s|its) ability to continue as a going concern")),
    ("ic_kontrol", re.compile(r"(?i)(?:we|management) (?:have |has )?identified (?:a |two |several )?material weakness(?:es)?")),
    ("yeniden_duzenleme", re.compile(r"(?i)(?:we|the company) (?:have |has )?restated (?:our|its) (?:previously issued )?(?:consolidated )?financial statements")),
]
_UYARI_AD = {"sureklilik": "Süreklilik şüphesi (going concern) bildiriliyor", "ic_kontrol": "Şirket iç kontrolde önemli zayıflık tespit etti",
             "yeniden_duzenleme": "Geçmiş mali tablolar yeniden düzenlendi"}


def uyari_tara(sonuc: dict, kaynak: str) -> None:
    """Ciddi uyarıları modelden bağımsız olarak metinde arar (kaçırırsa eklenir; model ezberlemez)."""
    mevcut = {d.get("tur") for d in sonuc.get("dikkat") or []}
    for tur, desen in _UYARI:
        if tur in mevcut:
            continue
        m = desen.search(kaynak)
        if m:
            bas = kaynak.rfind(".", 0, m.start()) + 1
            son = kaynak.find(".", m.end())
            cumle = re.sub(r"\s+", " ", kaynak[bas: son + 1 if son > 0 else m.end()]).strip()
            sonuc.setdefault("dikkat", []).append({"tur": tur, "aciklama": _UYARI_AD[tur], "alinti": cumle[:400]})
    sonuc["dikkat"] = [d for d in sonuc.get("dikkat") or []
                       if not (d.get("tur") == "diger" and "forward-looking" in (d.get("alinti") or "").lower())]


def hedef_suzgec(sonuc: dict, filed: str, fye: str | None) -> tuple[dict, int]:
    """Hedefler listesinde kalanlar: ileriye dönük ifade içeren, dönemi belgenin tarihinden sonra biten,
    sayısal ve ölçülebilir olanlar. Sayısız ama ileriye dönük olanlar beyanlara taşınır; geri kalanı atılır."""
    from datetime import date, timedelta
    from .karne import mali_donem_bitis
    try:
        tarih = date.fromisoformat(filed[:10])
    except (TypeError, ValueError):
        tarih = None
    kalan, atilan = [], 0
    gorulen = set()
    for h in sonuc.get("hedefler") or []:
        metrik_duzelt(h)
        sayilari_tamamla(h)
        anahtar = (h.get("metrik"), h.get("mali_yil"), h.get("ceyrek"), h.get("alt"), h.get("ust"))
        if h.get("alt") is not None and anahtar in gorulen:      # aynı belgede aynı hedef iki kez (MD&A + outlook)
            atilan += 1
            continue
        gorulen.add(anahtar)
        ileri = bool(_ILERI.search(h.get("alinti") or ""))
        yil = h.get("mali_yil")
        olculur = (yil and h.get("metrik") != "diger" and h.get("birim") != "diger"
                   and (h.get("alt") is not None or h.get("ust") is not None))
        gecmis = False
        if yil and tarih:
            try:
                bitis = mali_donem_bitis(fye, int(yil), h.get("ceyrek"))
                gecmis = bool(bitis and bitis <= tarih)   # dönemi belge tarihinden önce bitmiş = sonuç, hedef değil
                if int(yil) > tarih.year + 5:
                    olculur = False          # uzun vadeli/aspirasyonel hedefler karneye girmez
            except (TypeError, ValueError):
                pass
        if ileri and olculur and not gecmis:
            kalan.append(h)
        elif ileri and not gecmis:
            h["_neden"] = "ölçülemez"
            sonuc.setdefault("_suzulen", []).append(h)
            sonuc.setdefault("beyanlar", []).append({"kim": "yonetim", "konu": "beklenti", "ifade": h.get("aciklama", ""),
                                                     "alinti": h.get("alinti", "")})
            atilan += 1
        else:
            h["_neden"] = "geçmiş" if gecmis else "ileriye dönük değil"
            sonuc.setdefault("_suzulen", []).append(h)
            atilan += 1
    sonuc["hedefler"] = kalan
    return sonuc, atilan


def _alinti_kisalt(sonuc: dict, en_fazla: int = 45) -> None:
    for alan in ("hedefler", "yeni_riskler", "beyanlar", "dikkat"):
        for x in sonuc.get(alan) or []:
            k = (x.get("alinti") or "").split()
            if len(k) > en_fazla:
                x["alinti"] = " ".join(k[:en_fazla]) + " …"


def dogrula(sonuc: dict, kaynak: str) -> tuple[dict, int]:
    """Alıntısı kaynakta bulunmayan maddeleri atar. (temiz sonuç, atılan sayısı)"""
    kn = _norm(kaynak)
    atilan = 0
    for alan in ("hedefler", "yeni_riskler", "beyanlar", "dikkat"):
        temiz = []
        for x in sonuc.get(alan) or []:
            if alinti_var(x.get("alinti", ""), kn):
                temiz.append(x)
            else:
                atilan += 1
        sonuc[alan] = temiz
    return sonuc, atilan


# ---------------------------------------------------------------------------
# Risk farkı (önceki rapora göre yeni paragraflar)
def _parmak_izleri(metin: str, n: int = 6) -> set[int]:
    k = _norm(metin).split()
    return {int(hashlib.blake2b(" ".join(k[i:i + n]).encode(), digest_size=6).hexdigest(), 16)
            for i in range(max(0, len(k) - n + 1))}


def yeni_paragraflar(simdiki: str, onceki: str, esik: float = 0.5, en_kisa: int = 200) -> str:
    """simdiki'de olup onceki'de olmayan (kelime 6'lılarının en az yarısı yeni) paragraflar."""
    if not onceki:
        return simdiki
    eski = _parmak_izleri(onceki)
    yeni = []
    for p in simdiki.split("\n"):
        if len(p) < en_kisa:
            # başlık satırları: bir sonraki yeni paragrafla birlikte anlam taşır
            if yeni and yeni[-1].startswith("§"):
                yeni.pop()
            if len(p) > 20:
                yeni.append("§" + p)
            continue
        iz = _parmak_izleri(p)
        if not iz:
            continue
        oran = len(iz - eski) / len(iz)
        if oran >= esik:
            yeni.append(p)
    if yeni and yeni[-1].startswith("§"):
        yeni.pop()
    return "\n".join(x[1:] if x.startswith("§") else x for x in yeni)


# ---------------------------------------------------------------------------
_BEKLENTI = re.compile(r"(?i)\b(guidance|outlook|we expect|is expected to|are expected to|we anticipate|we project|forecast)\b")


def kirp(metin: str, sinir_token: int, ek_token: int = 3000) -> str:
    """Uzun metni sınıra indirir: baştan (sınır − ek) token + kalan kısımdan beklenti/guidance içeren paragraflar
    (beklentiler çoğu zaman MD&A'nın ya da bültenin sonundaki 'Outlook' bölümündedir)."""
    if len(metin) <= sinir_token * 4:
        return metin
    bas = metin[:(sinir_token - ek_token) * 4]
    ek, uzunluk = [], 0
    for p in metin[len(bas):].split("\n"):
        if _BEKLENTI.search(p) and len(p) > 60:
            if uzunluk + len(p) > ek_token * 4:
                break
            ek.append(p)
            uzunluk += len(p)
    return bas + ("\n\n=== (BELGENİN DEVAMINDAN BEKLENTİ PARAGRAFLARI) ===\n" + "\n".join(ek) if ek else "")


def okunacak_metin(metin: str, form: str, onceki_riskler: str = "") -> tuple[str, dict]:
    """Modele gidecek metin ve bölüm boyutları. 10-K/10-Q'da MD&A + yeni riskler (+ 10-Q'da davalar)."""
    f = form.upper()
    if f.startswith(("8-K", "6-K")):
        bulten = belge.tablo_ayikla(metin)
        bulten = kirp(bulten, MDNA_SINIR)
        return bulten, {"bulten": belge.token_tahmini(metin), "bulten_okunan": belge.token_tahmini(bulten)}
    b = belge.bolumler(metin, form)
    mdna_tam = belge.tablo_ayikla(b.get("mdna", ""))
    mdna = kirp(mdna_tam, MDNA_SINIR)          # dev MD&A'larda (bankalar) baştaki özet + sondaki beklentiler okunur
    riskler = yeni_paragraflar(b.get("riskler", ""), onceki_riskler)[:RISK_SINIR * 4]
    parcalar = []
    if mdna:
        parcalar.append("=== YÖNETİMİN DEĞERLENDİRMESİ (MD&A) ===\n" + mdna)
    if riskler:
        parcalar.append("=== YENİ YA DA DEĞİŞEN RİSK PARAGRAFLARI (önceki rapora göre) ===\n" + riskler)
    if f.startswith(("10-Q", "20-F", "40-F")) and b.get("davalar") and len(b["davalar"]) > 400:
        parcalar.append("=== DAVALAR ===\n" + b["davalar"][:8_000])
    boyut = {"mdna": belge.token_tahmini(mdna), "mdna_tam": belge.token_tahmini(mdna_tam), "yeni_risk": belge.token_tahmini(riskler),
             "risk_toplam": belge.token_tahmini(b.get("riskler", ""))}
    return "\n\n".join(parcalar), boyut


def oku(ist: Istemci, metin: str, form: str, tarih: str, ticker: str, fye: str | None = None) -> tuple[dict, dict]:
    """Bir belgeyi okur. (sonuç, ölçüm) — sonuç: sema.OKUMA biçiminde, doğrulanmış."""
    ek = ""
    f = form.upper()
    if f.startswith(("8-K", "6-K")):
        ek = "- Bu bir sonuç bülteni (earnings release). Yönetimin beklentileri (outlook/guidance) ve CEO/CFO alıntıları burada olur."
    if f.startswith(("20-F", "40-F", "6-K")):
        ek += ("\n- Bu bir yabancı ihraççının belgesi. Para değerleri belgedeki para biriminde olabilir (RMB, €, ¥ vb.): "
               "sayıyı o para biriminde tam değer olarak yaz, birimi usd işaretle; alıntıda para birimi görünsün. "
               "20-F'de 'Operating and Financial Review and Prospects' bölümü MD&A'dır.")
    sistem = sema.SISTEM_OKUMA.format(form=form, tarih=tarih, ek=ek, guvenlik=GUVENLIK_NOTU)
    parcalar = belge.parcala(metin, PARCA_TOKEN)
    toplam = {"sure": 0.0, "girdi": 0, "cikti": 0, "onbellek": 0, "parca": len(parcalar), "atilan": 0}
    birlesik = {"ozet": "", "ton": "notr", "hedefler": [], "yeni_riskler": [], "beyanlar": [], "dikkat": []}
    tonlar = []
    for i, p in enumerate(parcalar):
        baslik = f"{ticker} {form} {tarih}" + (f" (parça {i + 1}/{len(parcalar)})" if len(parcalar) > 1 else "")
        kullanici = belge_mesaji(baslik, p, "Aşağıdaki belgeyi oku ve JSON alanlarını doldur.")
        sonuc, o = ist.json_iste(sistem, kullanici, sema.OKUMA, OKUMA_CIKTI)
        sonuc, atilan = dogrula(_temizle(sonuc), p)
        sonuc, suzulen = hedef_suzgec(sonuc, tarih, fye)
        uyari_tara(sonuc, p)
        toplam.setdefault("suzulen_ornek", []).extend(sonuc.pop("_suzulen", [])[:6])
        _alinti_kisalt(sonuc)
        toplam["suzulen"] = toplam.get("suzulen", 0) + suzulen
        for k in ("sure", "girdi", "cikti", "onbellek"):
            toplam[k] += o.get(k) or 0
        toplam["atilan"] += atilan
        toplam["girdi_hizi"], toplam["cikti_hizi"] = o.get("girdi_hizi"), o.get("cikti_hizi")
        birlesik["ozet"] = (birlesik["ozet"] + " " + (sonuc.get("ozet") or "")).strip()
        tonlar.append(sonuc.get("ton") or "notr")
        for alan in ("hedefler", "yeni_riskler", "beyanlar", "dikkat"):
            gorulen = {_norm(x.get("alinti", ""))[:80] for x in birlesik[alan]}
            for x in sonuc.get(alan) or []:
                if _norm(x.get("alinti", ""))[:80] not in gorulen:
                    birlesik[alan].append(x)
    if tonlar:
        sira = ["olumsuz", "temkinli", "notr", "olumlu"]
        birlesik["ton"] = min(tonlar, key=sira.index) if "olumsuz" in tonlar else max(set(tonlar), key=tonlar.count)
    return birlesik, toplam


def yoneticiler(metin: str) -> str:
    """10-K'daki 'Information about our Executive Officers' / 'Executive officers of the registrant' bölümü
    (CEO'nun göreve başlama yılı çoğu zaman burada). Bölüm vekâletnameye (DEF 14A) bırakılmışsa boş."""
    adaylar = [m.start() for m in re.finditer(
        r"(?im)^[^\n]{0,40}(?:information about (?:our )?executive officers|executive officers of the (?:registrant|company))", metin)]
    if not adaylar:
        return ""
    return metin[adaylar[-1]:adaylar[-1] + 8000]


def _ceo_cumlesi(kaynak: str, ad: str, yil: int | None) -> str:
    """CEO'nun görev başlangıcını anlatan cümle: soyadı ile 'Chief Executive'/'CEO' (ve varsa yıl) birlikte geçen
    ilk satır/cümle. Bulunamazsa boş."""
    soyad = re.sub(r"[^\w-]", "", (ad or "").split()[-1]) if ad else ""
    if len(soyad) < 2:
        return ""
    adaylar = []
    for satir in kaynak.split("\n"):
        for c in re.split(r"(?<=[.;])\s+(?=[A-Z])", satir):
            if soyad.lower() in c.lower() and re.search(r"(?i)chief executive|\bceo\b", c):
                puan = (2 if yil and str(yil) in c else 0) + (1 if re.search(r"(?i)\bsince\b|appointed|served as|became|named", c) else 0)
                adaylar.append((puan, c.strip()))
    if not adaylar:
        return ""
    puan, cumle = max(adaylar, key=lambda x: x[0])
    if yil and puan < 2:
        return ""
    k = cumle.split()
    return " ".join(k[:45]) + (" …" if len(k) > 45 else "")


def profil_cikar(ist: Istemci, metin_10k: str, ticker: str, tarih: str, form: str = "10-K") -> tuple[dict, dict]:
    b = belge.bolumler(metin_10k, form)
    is_ = b.get("is", "")
    riskler = b.get("riskler", "")
    davalar = b.get("davalar", "")
    # Bütçe: iş bölümü en çok 12k, riskler 8k, davalar 2k token
    metin = ("=== MADDE 1: İŞ ===\n" + is_[:48_000] + "\n\n=== MADDE 1A: RİSK FAKTÖRLERİ ===\n" + riskler[:32_000]
             + "\n\n=== MADDE 3: DAVALAR ===\n" + davalar[:8_000])
    yon = yoneticiler(metin_10k)
    if not yon and form.upper().startswith("20-F"):
        yon = belge.bolum(metin_10k, "6", ("directors",))[:8000]
    if yon:
        metin += "\n\n=== YÖNETİCİLER (Information about our Executive Officers) ===\n" + yon
    kullanici = belge_mesaji(f"{ticker} {form} {tarih}", metin, "Aşağıdaki yıllık rapor bölümlerinden şirket profilini çıkar.")
    sistem = sema.SISTEM_PROFIL.format(guvenlik=GUVENLIK_NOTU)
    sonuc, o = ist.json_iste(sistem, kullanici, sema.PROFIL, PROFIL_CIKTI)
    ceo = sonuc.get("ceo") or {}
    # Model alıntıyı bazen ilgisiz bir cümleden seçiyor: alıntıda CEO'nun soyadı ve (varsa) başlangıç yılı geçmeli.
    a, ad, yil = ceo.get("alinti") or "", ceo.get("ad") or "", ceo.get("baslangic_yili")
    soyad = (ad.split() or [""])[-1].lower()
    iyi = bool(a) and alinti_var(a, _norm(metin)) and soyad and soyad in a.lower() and (not yil or str(yil) in a)
    if ad and not iyi:
        yeni = _ceo_cumlesi((yon or "") + "\n" + metin, ad, yil)
        ceo["alinti"] = yeni
        if yil and not yeni:
            ceo["baslangic_yili_dogrulanmadi"] = True
    elif yil and not alinti_var(a, _norm(metin)):
        ceo["baslangic_yili_dogrulanmadi"] = True
    o["kaynak_token"] = belge.token_tahmini(metin)
    return sonuc, o

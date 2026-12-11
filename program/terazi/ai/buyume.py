"""Büyüme türü: gelir büyümesi fiyat geçişinden mi, hacimden mi? (karar 105)

İnce marjlı şirketlerde (medyan SNA ve net marj < eşik) DCF büyümesi gelir büyümesinden gelir; tüccarlarda bu çoğunlukla
fiyat geçişidir (Gold.com: metal fiyatları), dağıtıcılarda ise gerçek hacimdir (McKesson). Sayıyı algoritma belirler;
model yalnızca alıntılı bir etiket ve belgede açıkça yazıyorsa son yılın hacim değişimini verir.

Öncelik: modelin doğrulanmış etiketi > sektör kodu (SIC) varsayılanı > ince marj kuralı (büyüme ≤ enflasyon).
"""
from __future__ import annotations

import re

from . import belge
from .model import GUVENLIK_NOTU, Istemci, belge_mesaji
from .okuma import _norm, alinti_var

# Gelir büyümesi çoğunlukla fiyat geçişi olan sektörler: değerli metal, metal, kömür, tarım ürünü, akaryakıt
# toptancıları; emtia aracıları; rafineriler; navlun aracıları; kereste toptancıları.
SIC_FIYAT = {"5094", "5050", "5051", "5052", "5031", "5150", "5153", "5154", "5159", "5171", "5172", "2911", "2070",
             "6200", "6221", "4731"}
# Gelir büyümesi çoğunlukla hacim olan ince marjlı sektörler: ilaç, tıbbi malzeme, gıda, elektronik, bilgisayar,
# elektrik, makine, otomotiv parçası toptancıları; market, eczane ve otomobil bayileri; personel hizmetleri.
SIC_HACIM = {"5122", "5047", "5140", "5141", "5142", "5149", "5045", "5065", "5063", "5064", "5084", "5085", "5013",
             "5010", "5099", "5411", "5412", "5500", "5531", "5331", "5311", "5399", "5912", "7363"}

ETIKETLER = ("fiyat_gecisli", "hacim", "belirsiz")


def sic_turu(sic) -> str | None:
    s = str(sic or "").strip()
    if s in SIC_FIYAT:
        return "fiyat_gecisli"
    if s in SIC_HACIM:
        return "hacim"
    return None


SEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["etiket", "gerekce", "alinti", "hacim_degisimi", "hacim_alinti"],
    "properties": {
        "etiket": {"type": "string", "enum": list(ETIKETLER),
                   "description": "fiyat_gecisli: gelir artışı çoğunlukla sattığı malın piyasa fiyatından (metal, yakıt, "
                                  "tahıl, navlun fiyatı) geliyor, şirket fiyatı müşteriye yansıtıyor. hacim: gelir artışı "
                                  "çoğunlukla satılan miktar, müşteri, mağaza ya da ürün artışından geliyor. Belge yetmiyorsa belirsiz."},
        "gerekce": {"type": "string", "description": "Türkçe 1-2 cümle."},
        "alinti": {"type": "string", "description": "Etiketi destekleyen birebir İngilizce alıntı (8-30 kelime); yoksa boş."},
        "hacim_degisimi": {"type": ["number", "null"],
                           "description": "Belge son yılın satış HACMİNİN (adet, ons, varil, ton, sevkiyat) yüzde değişimini "
                                          "açıkça yazıyorsa ondalık olarak (ör. %4 artış = 0.04, %3 düşüş = -0.03); yoksa null. "
                                          "Gelir ya da fiyat değişimini buraya yazma."},
        "hacim_alinti": {"type": "string", "description": "Hacim değişimini içeren birebir alıntı; yoksa boş."},
    },
}

SISTEM = """Sen bir yatırım analistinin yardımcısısın. Bir şirketin yıllık raporundan (iş tanımı ve yönetim değerlendirmesi) gelir büyümesinin kaynağını belirleyeceksin.

Soru: Bu şirketin geliri son yıllarda arttıysa, artış çoğunlukla sattığı malın piyasa fiyatından mı (fiyat geçişi), yoksa satılan miktar, müşteri, ürün ya da pazar payı artışından mı (hacim) geliyor?

Kurallar:
- Yalnızca belgeye dayan. Yönetimin "fiyat/hacim" ayrımına (price, volume, mix, ounces, barrels, units) özellikle bak.
- Şirket emtia, metal, yakıt, tahıl ya da navlun alıp satıyor ve geliri bu fiyatlarla oynuyorsa fiyat_gecisli de.
- Kanıt zayıfsa ya da iki etki dengeliyse belirsiz de.
- Alıntılar belgeden kelimesi kelimesine olsun.
- JSON'u TEK SATIRDA yaz.
{guvenlik}"""

_YUZDE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent)")
_MIKTAR = re.compile(r"(?i)\b(?:volumes?|units?|ounces|oz|barrels|bbls?|tons?|tonnes|shipments|gallons|bushels|cases|"
                     r"deliveries|carloads|pounds|lbs|kilograms|mwh|subscribers|customers|transactions|prescriptions|"
                     r"same[- ]store|comparable sales|traffic)\b")


def kaynak_metin(metin: str, form: str) -> str:
    b = belge.bolumler(metin, form)
    is_ = b.get("is", "")[:24_000]
    mdna = belge.tablo_ayikla(b.get("mdna", ""))[:28_000]
    return "=== İŞ TANIMI ===\n" + is_ + "\n\n=== YÖNETİMİN DEĞERLENDİRMESİ (MD&A) ===\n" + mdna


def etiketle(ist: Istemci, metin: str, form: str, ticker: str, tarih: str) -> tuple[dict, dict]:
    """Model etiketini alır ve doğrular. Alıntı belgede bulunamazsa etiket 'belirsiz' olur; hacim değişimi yalnızca
    alıntısı belgede geçiyor, bir miktar sözcüğü içeriyor (gelir/fiyat değişimi hacim sayılmasın) ve alıntıdaki bir
    yüzdeyle uyuşuyorsa kalır."""
    kaynak = kaynak_metin(metin, form)
    kullanici = belge_mesaji(f"{ticker} {form} {tarih}", kaynak, "Aşağıdaki yıllık rapor bölümlerinden gelir büyümesinin kaynağını belirle.")
    sonuc, o = ist.json_iste(SISTEM.format(guvenlik=GUVENLIK_NOTU), kullanici, SEMA, 700)
    norm = _norm(kaynak)
    etiket = sonuc.get("etiket") if sonuc.get("etiket") in ETIKETLER else "belirsiz"
    if etiket != "belirsiz" and not alinti_var(sonuc.get("alinti") or "", norm):
        sonuc["_not"] = "alıntı belgede bulunamadı; etiket atıldı"
        etiket = "belirsiz"
    sonuc["etiket"] = etiket
    h, ha = sonuc.get("hacim_degisimi"), sonuc.get("hacim_alinti") or ""
    gecerli = False
    if isinstance(h, (int, float)) and abs(h) < 0.5 and ha and alinti_var(ha, norm) and _MIKTAR.search(ha):
        yuzdeler = [float(x) / 100 for x in _YUZDE.findall(ha)]
        gecerli = any(abs(abs(h) - y) < 0.006 for y in yuzdeler)
    if not gecerli:
        sonuc["hacim_degisimi"] = None
    o["kaynak_token"] = belge.token_tahmini(kaynak)
    return sonuc, o

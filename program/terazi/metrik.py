"""SEC XBRL (companyfacts) verisinden finansal seriler.

- `facts_cikar`: companyfacts JSON'undan gerekli kavramları uzun biçimde (her beyan ayrı satır,
  point-in-time) çıkarır. Sonuç Parquet'e yazılır: veri/sec/facts/<cik>.parquet
- `seriler`: yıllık/çeyreklik seriler (Ç4 = yıllık − ilk üç çeyrek, türetilenler işaretli).
- `turetilmis`: FAVÖK, serbest nakit akışı, ROIC gibi türetilmiş kalemler.
"""
from __future__ import annotations

import math
from datetime import date
from pathlib import Path

# metrik -> (tür, [(taksonomi, kavram), ...]) ; öncelik sırası soldan sağa
KAVRAMLAR: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "gelir": ("akis", [("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"), ("us-gaap", "Revenues"),
                       ("us-gaap", "SalesRevenueNet"), ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
                       ("us-gaap", "SalesRevenueGoodsNet"), ("us-gaap", "SalesRevenueServicesNet"),
                       ("us-gaap", "RevenuesNetOfInterestExpense"), ("us-gaap", "InterestAndDividendIncomeOperating")]),
    "satis_maliyeti": ("akis", [("us-gaap", "CostOfRevenue"), ("us-gaap", "CostOfGoodsAndServicesSold"),
                                ("us-gaap", "CostOfGoodsSold"), ("us-gaap", "CostOfServices")]),
    "brut_kar": ("akis", [("us-gaap", "GrossProfit")]),
    "faaliyet_kari": ("akis", [("us-gaap", "OperatingIncomeLoss")]),
    "net_kar": ("akis", [("us-gaap", "NetIncomeLoss"), ("us-gaap", "ProfitLoss"),
                         ("us-gaap", "NetIncomeLossAvailableToCommonStockholdersBasic")]),
    "vergi_oncesi": ("akis", [("us-gaap", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"),
                              ("us-gaap", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments")]),
    "vergi": ("akis", [("us-gaap", "IncomeTaxExpenseBenefit")]),
    "faiz_gideri": ("akis", [("us-gaap", "InterestExpense"), ("us-gaap", "InterestExpenseNonoperating"),
                             ("us-gaap", "InterestExpenseDebt"), ("us-gaap", "InterestPaidNet")]),
    "amortisman": ("akis", [("us-gaap", "DepreciationDepletionAndAmortization"), ("us-gaap", "DepreciationAndAmortization"),
                            ("us-gaap", "DepreciationAmortizationAndAccretionNet"), ("us-gaap", "Depreciation")]),
    "faaliyet_nakdi": ("akis", [("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
                                ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")]),
    "yatirim_harcamasi": ("akis", [("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
                                   ("us-gaap", "PaymentsToAcquireProductiveAssets"),
                                   ("us-gaap", "PaymentsForCapitalImprovements")]),
    "hisse_bazli_odeme": ("akis", [("us-gaap", "ShareBasedCompensation"), ("us-gaap", "AllocatedShareBasedCompensationExpense")]),
    "temettu": ("akis", [("us-gaap", "PaymentsOfDividends"), ("us-gaap", "PaymentsOfDividendsCommonStock")]),
    "geri_alim": ("akis", [("us-gaap", "PaymentsForRepurchaseOfCommonStock")]),
    "arge": ("akis", [("us-gaap", "ResearchAndDevelopmentExpense"),
                      ("us-gaap", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost")]),
    "satin_alma": ("akis", [("us-gaap", "PaymentsToAcquireBusinessesNetOfCashAcquired")]),
    "hbk": ("akis", [("us-gaap", "EarningsPerShareDiluted"), ("us-gaap", "EarningsPerShareBasicAndDiluted"),
                     ("us-gaap", "EarningsPerShareBasic")]),
    "hisse_sayisi": ("akis", [("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding"),
                              ("us-gaap", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"),
                              ("us-gaap", "WeightedAverageNumberOfSharesOutstandingBasic")]),
    # stok (bilanço) kalemleri
    "nakit": ("stok", [("us-gaap", "CashAndCashEquivalentsAtCarryingValue"),
                       ("us-gaap", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"), ("us-gaap", "Cash")]),
    "kisa_yatirim": ("stok", [("us-gaap", "ShortTermInvestments"), ("us-gaap", "MarketableSecuritiesCurrent"),
                              ("us-gaap", "AvailableForSaleSecuritiesDebtSecuritiesCurrent")]),
    "uzun_borc": ("stok", [("us-gaap", "LongTermDebt"), ("us-gaap", "LongTermDebtNoncurrent"),
                           ("us-gaap", "LongTermDebtAndCapitalLeaseObligations")]),
    "uzun_borc_kisa": ("stok", [("us-gaap", "LongTermDebtCurrent"), ("us-gaap", "LongTermDebtAndCapitalLeaseObligationsCurrent")]),
    "kisa_borc": ("stok", [("us-gaap", "ShortTermBorrowings"), ("us-gaap", "CommercialPaper"), ("us-gaap", "DebtCurrent")]),
    "ozkaynak": ("stok", [("us-gaap", "StockholdersEquity"),
                          ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")]),
    "varliklar": ("stok", [("us-gaap", "Assets")]),
    "yukumlulukler": ("stok", [("us-gaap", "Liabilities")]),
    "donen_varlik": ("stok", [("us-gaap", "AssetsCurrent")]),
    "kisa_yukumluluk": ("stok", [("us-gaap", "LiabilitiesCurrent")]),
    "alacaklar": ("stok", [("us-gaap", "AccountsReceivableNetCurrent"), ("us-gaap", "ReceivablesNetCurrent")]),
    "stoklar": ("stok", [("us-gaap", "InventoryNet")]),
    "dagitilmamis_kar": ("stok", [("us-gaap", "RetainedEarningsAccumulatedDeficit")]),
    "serefiye": ("stok", [("us-gaap", "Goodwill")]),
    "dolasimdaki_hisse": ("stok", [("dei", "EntityCommonStockSharesOutstanding")]),
}
DENETCI_KAVRAMI = ("dei", "AuditorName")
FORMLAR = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A"}


def _gun(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def facts_cikar(cf: dict) -> tuple[list[dict], list[dict]]:
    """companyfacts JSON → (uzun satırlar, denetçi kayıtları)."""
    satirlar: list[dict] = []
    facts = cf.get("facts", {})
    for metrik, (tur, liste) in KAVRAMLAR.items():
        for oncelik, (taks, kavram) in enumerate(liste):
            k = facts.get(taks, {}).get(kavram)
            if not k:
                continue
            for birim, kayitlar in k.get("units", {}).items():
                if birim not in ("USD", "USD/shares", "shares"):
                    continue
                for f in kayitlar:
                    if f.get("form") not in FORMLAR:
                        continue
                    v = f.get("val")
                    if v is None:
                        continue
                    satirlar.append({
                        "metrik": metrik, "kavram": kavram, "oncelik": oncelik,
                        "baslangic": f.get("start") or "", "bitis": f.get("end") or "",
                        "deger": float(v), "fy": f.get("fy") or 0, "fp": f.get("fp") or "",
                        "form": f.get("form") or "", "beyan": f.get("filed") or "", "accn": f.get("accn") or "",
                        "frame": f.get("frame") or "",
                    })
    denetci = []
    k = facts.get(DENETCI_KAVRAMI[0], {}).get(DENETCI_KAVRAMI[1])
    if k:
        for birim, kayitlar in k.get("units", {}).items():
            for f in kayitlar:
                denetci.append({"bitis": f.get("end"), "beyan": f.get("filed"), "ad": str(f.get("val"))})
    return satirlar, denetci


def parquet_yaz(satirlar: list[dict], yol: Path) -> None:
    import polars as pl
    yol.parent.mkdir(parents=True, exist_ok=True)
    if not satirlar:
        if yol.exists():
            yol.unlink()
        return
    df = pl.DataFrame(satirlar, schema={
        "metrik": pl.Utf8, "kavram": pl.Utf8, "oncelik": pl.Int32, "baslangic": pl.Utf8, "bitis": pl.Utf8,
        "deger": pl.Float64, "fy": pl.Int32, "fp": pl.Utf8, "form": pl.Utf8, "beyan": pl.Utf8, "accn": pl.Utf8,
        "frame": pl.Utf8})
    gecici = yol.with_suffix(".tmp")
    df.write_parquet(gecici, compression="zstd")
    gecici.replace(yol)


def parquet_oku(yol: Path) -> list[dict]:
    import polars as pl
    if not yol.exists():
        return []
    return pl.read_parquet(yol).to_dicts()


# ---------------------------------------------------------------------------
# Seriler
# ---------------------------------------------------------------------------
def _etiket_yil(bitis: date) -> int:
    return bitis.year - 1 if bitis.month == 1 else bitis.year


def _etiket_ceyrek(bitis: date) -> str:
    # Takvim çeyreği; ay sonundan birkaç gün sonra biten dönemler (52/53 hafta) önceki aya sayılır
    ay = bitis.month if bitis.day > 7 else (bitis.month - 1 or 12)
    yil = bitis.year if not (bitis.month == 1 and bitis.day <= 7) else bitis.year - 1
    return f"{yil} Ç{(ay - 1) // 3 + 1}"


def seriler(satirlar: list[dict], kesim: str | None = None) -> dict:
    """Uzun satırlardan {metrik: {"yillik": [...], "ceyreklik": [...]}} üretir.

    kesim: 'YYYY-MM-DD' verilirse yalnızca o tarihe kadar beyan edilmiş veriler (point-in-time).
    Her nokta: {"donem", "bitis", "deger", "turetilmis", "ilk_beyan"}
    """
    grup: dict[str, list[dict]] = {}
    for s in satirlar:
        if kesim and s["beyan"] > kesim:
            continue
        grup.setdefault(s["metrik"], []).append(s)
    sonuc = {}
    for metrik, liste in grup.items():
        tur = KAVRAMLAR.get(metrik, ("akis", []))[0]
        yillik: dict[str, dict] = {}
        ceyrek: dict[str, dict] = {}
        for s in liste:
            b = _gun(s["bitis"])
            if not b:
                continue
            if tur == "akis":
                bas = _gun(s["baslangic"])
                if not bas:
                    continue
                gun = (b - bas).days
                if 330 <= gun <= 400:
                    hedef, anahtar = yillik, str(_etiket_yil(b))
                elif 80 <= gun <= 100:
                    hedef, anahtar = ceyrek, _etiket_ceyrek(b)
                else:
                    continue
            else:
                ceyrek_anahtari = _etiket_ceyrek(b)
                _ekle(ceyrek, ceyrek_anahtari, s, b)
                if s["fp"] == "FY" or s["form"].startswith(("10-K", "20-F", "40-F")):
                    # yalnızca dönem sonu (beyan dönemine yakın) değerleri yıllığa al
                    _ekle(yillik, str(_etiket_yil(b)), s, b, yillik_stok=True)
                continue
            _ekle(hedef, anahtar, s, b)
        # Nakit akışı gibi kalemler 10-Q'larda yılbaşından itibaren (6/9 ay) raporlanır:
        # aynı başlangıçlı ardışık dönemlerin farkı çeyreği verir (türetilmiş olarak işaretlenir).
        if tur == "akis" and metrik not in ("hbk", "hisse_sayisi"):
            ytd: dict[tuple, dict] = {}
            for s in liste:
                b, bas = _gun(s["bitis"]), _gun(s["baslangic"])
                if not b or not bas:
                    continue
                anahtar = (s["oncelik"], s["baslangic"], s["bitis"])
                if anahtar not in ytd or s["beyan"] > ytd[anahtar]["beyan"]:
                    ytd[anahtar] = s
            gruplar: dict[tuple, list[dict]] = {}
            for (onc, bas, _), s in ytd.items():
                gruplar.setdefault((onc, bas), []).append(s)
            for (onc, bas), g in sorted(gruplar.items()):
                g.sort(key=lambda x: x["bitis"])
                for onceki, sonraki in zip(g, g[1:]):
                    fark = (_gun(sonraki["bitis"]) - _gun(onceki["bitis"])).days
                    if not 80 <= fark <= 100:
                        continue
                    q = _etiket_ceyrek(_gun(sonraki["bitis"]))
                    if q in ceyrek and ceyrek[q]["oncelik"] <= onc:
                        continue
                    ceyrek[q] = {"bitis": sonraki["bitis"], "baslangic": onceki["bitis"],
                                 "deger": sonraki["deger"] - onceki["deger"], "turetilmis": True,
                                 "ilk_beyan": sonraki["beyan"], "son_beyan": sonraki["beyan"], "oncelik": onc}
        # Ç4 türet: yıllık − (Ç1+Ç2+Ç3) (akış kalemleri; hisse başı ve hisse sayısı hariç)
        if tur == "akis" and metrik not in ("hbk", "hisse_sayisi"):
            for yil, y in yillik.items():
                b = _gun(y["bitis"])
                bas = _gun(y["baslangic"])
                if not b or not bas:
                    continue
                q4 = _etiket_ceyrek(b)
                if q4 in ceyrek:
                    continue
                icinde = [c for c in ceyrek.values()
                          if _gun(c["baslangic"]) and _gun(c["baslangic"]) >= bas - _td(10)
                          and _gun(c["bitis"]) <= b - _td(60)]
                if len(icinde) == 3:
                    ceyrek[q4] = {"bitis": y["bitis"], "baslangic": "", "deger": y["deger"] - sum(c["deger"] for c in icinde),
                                  "turetilmis": True, "ilk_beyan": y["ilk_beyan"], "oncelik": y["oncelik"]}
        sonuc[metrik] = {
            "yillik": _sirala(yillik),
            "ceyreklik": _sirala(ceyrek),
        }
    _bolunme_duzelt(sonuc)
    return sonuc


GUZEL_ORANLAR = [1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50]


def _bolunme_duzelt(sr: dict) -> None:
    """Hisse bölünmesi / birleşmesi: eski beyanlar geriye dönük düzeltilmemiş olabilir.

    Hisse sayısında "güzel" bir oranla (2:1, 3:2, 1:10 …) sıçrama varsa, sıçramadan önceki
    hisse sayıları çarpılır, hisse başı kazançlar bölünür."""
    for siklik in ("yillik", "ceyreklik"):
        seri = sr.get("hisse_sayisi", {}).get(siklik, [])
        if len(seri) < 2:
            continue
        carpanlar = []   # (sıçramanın olduğu bitiş tarihi, çarpan)
        for onceki, sonraki in zip(seri, seri[1:]):
            if onceki["deger"] <= 0 or sonraki["deger"] <= 0:
                continue
            r = sonraki["deger"] / onceki["deger"]
            ters = r < 1
            oran = 1 / r if ters else r
            if oran < 1.45:
                continue
            guzel = min(GUZEL_ORANLAR, key=lambda g: abs(g - oran) / g)
            tolerans = 0.08 if siklik == "yillik" else 0.04   # yıl içinde geri alım/ihraç da olur
            if abs(guzel - oran) / guzel <= tolerans:
                carpanlar.append((sonraki["bitis"], (1 / guzel) if ters else guzel))
        if not carpanlar:
            continue
        for bitis, f in carpanlar:
            for m, yon in (("hisse_sayisi", 1), ("dolasimdaki_hisse", 1), ("hbk", -1)):
                for p in sr.get(m, {}).get(siklik, []):
                    if p["bitis"] < bitis:
                        p["deger"] = p["deger"] * f if yon > 0 else p["deger"] / f
                        p["bolunme"] = True


def _td(g):
    from datetime import timedelta
    return timedelta(days=g)


def _ekle(hedef: dict, anahtar: str, s: dict, b: date, yillik_stok: bool = False) -> None:
    mevcut = hedef.get(anahtar)
    yeni = {"bitis": s["bitis"], "baslangic": s.get("baslangic", ""), "deger": s["deger"], "turetilmis": False,
            "ilk_beyan": s["beyan"], "son_beyan": s["beyan"], "oncelik": s["oncelik"]}
    if mevcut is None:
        hedef[anahtar] = yeni
        return
    # Daha öncelikli kavram kazanır; aynı kavramda en son beyan (düzeltilmiş değer) kazanır.
    # Yıllık stokta dönemin en geç bitiş tarihli değeri alınır.
    if yillik_stok and s["bitis"] != mevcut["bitis"]:
        if s["bitis"] > mevcut["bitis"]:
            hedef[anahtar] = yeni
        return
    ilk = min(mevcut["ilk_beyan"], s["beyan"])
    if (s["oncelik"], ) < (mevcut["oncelik"], ) or (s["oncelik"] == mevcut["oncelik"] and s["beyan"] > mevcut["son_beyan"]):
        yeni["ilk_beyan"] = ilk
        hedef[anahtar] = yeni
    else:
        mevcut["ilk_beyan"] = ilk


def _sirala(d: dict) -> list[dict]:
    liste = [{"donem": k, **v} for k, v in d.items()]
    liste.sort(key=lambda x: x["bitis"])
    return [{"donem": x["donem"], "bitis": x["bitis"], "deger": x["deger"],
             "turetilmis": x.get("turetilmis", False), "ilk_beyan": x.get("ilk_beyan", ""),
             "oncelik": x.get("oncelik", 0)} for x in liste]


# ---------------------------------------------------------------------------
# Türetilmiş kalemler
# ---------------------------------------------------------------------------
def _harita(seri: list[dict]) -> dict[str, float]:
    return {p["donem"]: p["deger"] for p in seri}


def turetilmis(sr: dict, siklik: str = "yillik") -> dict[str, list[dict]]:
    """Grafikler ve değerleme için türetilmiş seriler: {ad: [{donem, deger, turetilmis}]}"""
    def h(m):
        return _harita(sr.get(m, {}).get(siklik, []))

    def tur(m):
        return {p["donem"]: p["turetilmis"] for p in sr.get(m, {}).get(siklik, [])}

    gelir, net, fk, amort = h("gelir"), h("net_kar"), h("faaliyet_kari"), h("amortisman")
    fn, yh, hbo = h("faaliyet_nakdi"), h("yatirim_harcamasi"), h("hisse_bazli_odeme")
    tem, ga = h("temettu"), h("geri_alim")
    brut, sm = h("brut_kar"), h("satis_maliyeti")
    nakit, ky = h("nakit"), h("kisa_yatirim")
    ub, ubk, kb = h("uzun_borc"), h("uzun_borc_kisa"), h("kisa_borc")
    oz, vo, vg = h("ozkaynak"), h("vergi_oncesi"), h("vergi")
    gelir_t = tur("gelir")
    carpan = 4.0 if siklik == "ceyreklik" else 1.0

    donemler = sorted(set(gelir) | set(net) | set(fn), key=lambda d: d)

    ub_onc = {p["donem"]: p.get("oncelik", 0) for p in sr.get("uzun_borc", {}).get(siklik, [])}

    def borc(d):
        if d in ub:
            # LongTermDebt (öncelik 0) kısa vadeli kısmı içerir; Noncurrent kavramlarında kısa kısım eklenir
            toplam = ub[d] + (ubk.get(d, 0.0) if ub_onc.get(d, 0) > 0 else 0.0)
        else:
            toplam = ubk.get(d, 0.0)
        return toplam + kb.get(d, 0.0)

    sonuc: dict[str, list[dict]] = {k: [] for k in (
        "gelir", "favok", "sna", "hbk", "net_marj", "hisse_sayisi", "net_borc", "roic", "hissedara_donen",
        "net_kar", "hbo", "alacaklar", "yatirim_harcamasi", "amortisman", "dagitim", "brut_marj", "faaliyet_marji",
        "stoklar", "arge_orani", "net_kar_buyume", "hbk_buyume", "gelir_buyume")}
    hbk, hs, alac, stok, arge = h("hbk"), h("hisse_sayisi"), h("alacaklar"), h("stoklar"), h("arge")

    def ekle(ad, d, v, t=False):
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            return
        sonuc[ad].append({"donem": d, "deger": v, "turetilmis": t})

    for d in donemler:
        t = gelir_t.get(d, False)
        g = gelir.get(d)
        ekle("gelir", d, g, t)
        if d in fk:
            ekle("favok", d, fk[d] + amort.get(d, 0.0), t)
        if d in fn:
            ekle("sna", d, fn[d] - yh.get(d, 0.0), t)
        ekle("hbk", d, hbk.get(d))
        if g and d in net:
            ekle("net_marj", d, net[d] / g, t)
        ekle("hisse_sayisi", d, hs.get(d))
        if d in nakit or d in ub or d in kb:
            ekle("net_borc", d, borc(d) - nakit.get(d, 0.0) - ky.get(d, 0.0))
        if d in fk and d in oz:
            vo_d, vg_d = vo.get(d), vg.get(d)
            oran = (vg_d / vo_d) if (vo_d and vg_d is not None and vo_d > 0) else 0.21
            oran = min(max(oran, 0.0), 0.35)
            yatirilan = oz[d] + borc(d) - nakit.get(d, 0.0)
            if yatirilan > 0:
                ekle("roic", d, fk[d] * carpan * (1 - oran) / yatirilan)
        if d in tem or d in ga:
            ekle("hissedara_donen", d, tem.get(d, 0.0) + ga.get(d, 0.0))
            ekle("dagitim", d, tem.get(d, 0.0) + ga.get(d, 0.0))
        ekle("net_kar", d, net.get(d))
        ekle("hbo", d, hbo.get(d))
        ekle("alacaklar", d, alac.get(d))
        ekle("stoklar", d, stok.get(d))
        ekle("yatirim_harcamasi", d, yh.get(d))
        ekle("amortisman", d, amort.get(d))
        if g:
            b = brut.get(d)
            if b is None and d in sm:
                b = g - sm[d]
            if b is not None:
                ekle("brut_marj", d, b / g)
            if d in fk:
                ekle("faaliyet_marji", d, fk[d] / g)
            if d in arge:
                ekle("arge_orani", d, arge[d] / g)
    # büyüme serileri (yıllık: önceki yıla göre; çeyreklik: geçen yılın aynı çeyreğine göre)
    for kaynak, hedef in (("net_kar", "net_kar_buyume"), ("hbk", "hbk_buyume"), ("gelir", "gelir_buyume")):
        s = {p["donem"]: p["deger"] for p in sonuc[kaynak]}
        for d, v in s.items():
            onceki = _onceki_donem(d, siklik)
            if onceki in s and s[onceki] and s[onceki] > 0:
                ekle(hedef, d, v / s[onceki] - 1)
    return sonuc


def _onceki_donem(d: str, siklik: str) -> str:
    if siklik == "yillik":
        return str(int(d) - 1)
    yil, c = d.split(" Ç")
    return f"{int(yil) - 1} Ç{c}"


def ttm(sr: dict, metrik: str) -> float | None:
    """Son dört çeyreğin toplamı (yoksa son yıllık değer)."""
    q = sr.get(metrik, {}).get("ceyreklik", [])
    y = sr.get(metrik, {}).get("yillik", [])
    if len(q) >= 4:
        son4 = q[-4:]
        # ardışık mı? (bitişler ~1 yıla yayılmalı)
        b0, b3 = _gun(son4[0]["bitis"]), _gun(son4[-1]["bitis"])
        if b0 and b3 and 250 <= (b3 - b0).days <= 300:
            if not y or son4[-1]["bitis"] >= y[-1]["bitis"]:
                return sum(p["deger"] for p in son4)
    return y[-1]["deger"] if y else None


def son_stok(sr: dict, metrik: str) -> float | None:
    q = sr.get(metrik, {}).get("ceyreklik", [])
    y = sr.get(metrik, {}).get("yillik", [])
    adaylar = [p for p in q + y]
    if not adaylar:
        return None
    return max(adaylar, key=lambda p: p["bitis"])["deger"]

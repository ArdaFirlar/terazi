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
    # Gelirde öncelik dönem dönem `gelir_secici` ile yeniden verilir (karar 97): toplam niteliğindeki
    # kavramlardan, şirketin geçmişinde ikili karşılaştırmada büyük çıkan seçilir.
    "gelir": ("akis", [("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"), ("us-gaap", "Revenues"),
                       ("us-gaap", "SalesRevenueNet"), ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
                       ("us-gaap", "SalesRevenueGoodsNet"), ("us-gaap", "SalesRevenueServicesNet"),
                       ("us-gaap", "RevenuesNetOfInterestExpense"), ("us-gaap", "InterestAndDividendIncomeOperating")]),
    "satis_maliyeti": ("akis", [("us-gaap", "CostOfRevenue"), ("us-gaap", "CostOfGoodsAndServicesSold"),
                                ("us-gaap", "CostOfGoodsSold"), ("us-gaap", "CostOfServices")]),
    "brut_kar": ("akis", [("us-gaap", "GrossProfit")]),
    "faaliyet_kari": ("akis", [("us-gaap", "OperatingIncomeLoss")]),
    # Karar 108: ana ortaklığa düşen kâr önce; ProfitLoss azınlık paylarını içerir (IBKR gibi Up-C yapılarında
    # kârın ~%77'si azınlığa ait), yalnızca diğerleri yoksa kullanılır.
    "net_kar": ("akis", [("us-gaap", "NetIncomeLoss"), ("us-gaap", "NetIncomeLossAvailableToCommonStockholdersBasic"),
                         ("us-gaap", "ProfitLoss")]),
    # Azınlık payları dahil toplam kâr: ana ortaklık payını (net_kar / net_kar_toplam) bulmak için
    "net_kar_toplam": ("akis", [("us-gaap", "ProfitLoss")]),
    "vergi_oncesi": ("akis", [("us-gaap", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"),
                              ("us-gaap", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments")]),
    "vergi": ("akis", [("us-gaap", "IncomeTaxExpenseBenefit")]),
    "faiz_gideri": ("akis", [("us-gaap", "InterestExpense"), ("us-gaap", "InterestExpenseNonoperating"),
                             ("us-gaap", "InterestExpenseDebt"), ("us-gaap", "InterestPaidNet")]),
    "amortisman": ("akis", [("us-gaap", "DepreciationDepletionAndAmortization"), ("us-gaap", "DepreciationAndAmortization"),
                            ("us-gaap", "DepreciationAmortizationAndAccretionNet"), ("us-gaap", "Depreciation")]),
    "faaliyet_nakdi": ("akis", [("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
                                ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")]),
    # Üretim/altyapı yatırımları (kullanıcı kararı, karar 79). Gayrimenkul alımı, maddi olmayan varlık ve
    # kiralık ekipman alımı bilerek yok: büyüme/satın alma niteliğinde.
    "yatirim_harcamasi": ("akis", [("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
                                   ("us-gaap", "PaymentsToAcquireProductiveAssets"),
                                   ("us-gaap", "PaymentsForCapitalImprovements"),
                                   ("us-gaap", "PaymentsToAcquireOtherProductiveAssets"),
                                   ("us-gaap", "PaymentsToAcquireOtherPropertyPlantAndEquipment"),
                                   ("us-gaap", "PaymentsForProceedsFromProductiveAssets"),
                                   ("us-gaap", "PaymentsToAcquireOilAndGasPropertyAndEquipment"),
                                   ("us-gaap", "PaymentsToAcquireOilAndGasProperty"),
                                   ("us-gaap", "PaymentsToExploreAndDevelopOilAndGasProperties"),
                                   ("us-gaap", "PaymentsToAcquireMiningAssets"),
                                   ("us-gaap", "PaymentsForConstructionInProcess"),
                                   ("us-gaap", "PaymentsToAcquireWaterAndWasteWaterSystems")]),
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
# Yabancı ihraççıların IFRS (ifrs-full) karşılıkları. us-gaap'tan sonra denenir (aynı dönemde us-gaap kazanır).
IFRS_KAVRAMLAR: dict[str, list[str]] = {
    "gelir": ["Revenue", "RevenueFromContractsWithCustomers", "RevenueFromSaleOfGoods", "RevenueFromRenderingOfServices",
              "RevenueAndOperatingIncome"],
    "satis_maliyeti": ["CostOfSales"],
    "brut_kar": ["GrossProfit"],
    "faaliyet_kari": ["ProfitLossFromOperatingActivities"],
    "net_kar": ["ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "net_kar_toplam": ["ProfitLoss"],
    "vergi_oncesi": ["ProfitLossBeforeTax"],
    "vergi": ["IncomeTaxExpenseContinuingOperations"],
    "faiz_gideri": ["InterestExpense", "FinanceCosts"],
    "amortisman": ["DepreciationAndAmortisationExpense", "AdjustmentsForDepreciationAndAmortisationExpense"],
    "faaliyet_nakdi": ["CashFlowsFromUsedInOperatingActivities"],
    "yatirim_harcamasi": ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
                          "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets"],
    "hisse_bazli_odeme": ["AdjustmentsForSharebasedPayments", "ExpenseFromSharebasedPaymentTransactionsWithEmployees"],
    "temettu": ["DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities", "DividendsPaidClassifiedAsFinancingActivities",
                "DividendsPaid"],
    "geri_alim": ["PaymentsToAcquireOrRedeemEntitysShares", "PurchaseOfTreasuryShares"],
    "arge": ["ResearchAndDevelopmentExpense"],
    "satin_alma": ["CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities"],
    "hbk": ["DilutedEarningsLossPerShare", "BasicAndDilutedEarningsLossPerShare", "BasicEarningsLossPerShare"],
    "hisse_sayisi": ["AdjustedWeightedAverageShares", "WeightedAverageShares"],
    "nakit": ["CashAndCashEquivalents"],
    "kisa_yatirim": ["CurrentInvestments"],
    "uzun_borc": ["LongtermBorrowings"],
    "uzun_borc_kisa": ["CurrentPortionOfLongtermBorrowings"],
    "kisa_borc": ["ShorttermBorrowings"],
    "ozkaynak": ["EquityAttributableToOwnersOfParent", "Equity"],
    "varliklar": ["Assets"],
    "yukumlulukler": ["Liabilities"],
    "donen_varlik": ["CurrentAssets"],
    "kisa_yukumluluk": ["CurrentLiabilities"],
    "alacaklar": ["TradeAndOtherCurrentReceivables", "CurrentTradeReceivables"],
    "stoklar": ["Inventories"],
    "dagitilmamis_kar": ["RetainedEarnings"],
    "serefiye": ["Goodwill"],
}
for _m, _liste in IFRS_KAVRAMLAR.items():
    KAVRAMLAR[_m][1].extend(("ifrs-full", k) for k in _liste)

# Gelirde yalnızca son çare olan kavramlar: banka brüt faiz geliri ve IFRS'te "gelir + diğer faaliyet gelirleri".
# Bunlar sıralamaya girmez, hep listenin sonunda kalır.
GELIR_SON_CARE = {("us-gaap", "InterestAndDividendIncomeOperating"), ("ifrs-full", "RevenueAndOperatingIncome")}

DENETCI_KAVRAMI = ("dei", "AuditorName")
# 6-K: bazı yabancılar (Canadian National) finansal tablolarını XBRL'li 6-K ile verir; diğerlerinde çeyreklik veri
# ekler (karar 104)
FORMLAR = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A", "6-K", "6-K/A"}
_HISSE_METRIK = {"hisse_sayisi", "dolasimdaki_hisse"}


def _gun(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def para_birimi(facts: dict) -> str:
    """Raporlama para birimi: finansal kavramlarda en sık geçen 3 harfli para birimi. Yabancı ihraççılar
    yalnızca son yılın 'kolaylık çevirisini' USD olarak etiketler; yerel para birimi bunun yarısından
    sık geçiyorsa asıl para birimi odur."""
    say: dict[str, int] = {}
    for _, (tur, liste) in KAVRAMLAR.items():
        for taks, kavram in liste:
            for birim, kayitlar in (facts.get(taks, {}).get(kavram) or {}).get("units", {}).items():
                if len(birim) == 3 and birim.isalpha() and birim.isupper():
                    say[birim] = say.get(birim, 0) + sum(1 for f in kayitlar if f.get("form") in FORMLAR)
    if not say:
        return "USD"
    yerel = {k: v for k, v in say.items() if k != "USD"}
    if yerel:
        en = max(yerel, key=yerel.get)
        if yerel[en] >= 0.5 * say.get("USD", 0):
            return en
    return "USD"


def gelir_secici(facts: dict):
    """Şirkete özel gelir kavramı seçimi (karar 97). Dönüş: sec(kavramlar) -> o dönem kullanılacak kavram.

    ASC 606 geliri (RevenueFromContractWithCustomer…) çoğu şirkette toplam gelire eşittir, ama kira, faiz, prim ya
    da kiralama geliri olanlarda (REIT, sigorta, finans, ORIX) yalnızca bir parçadır; bankalarda komisyon gelirini,
    bazı IFRS'çilerde (argenx 2023) yalnızca işbirliği gelirini verir. Tersi de olur: NTAP 2024'ten sonra Revenues'u
    alt kalem için kullanıyor. Bu yüzden kavramlar şirketin tüm geçmişinde ikişer ikişer karşılaştırılır: aynı
    dönem için ikisi de raporlanmış ve değerleri ayrışmışsa büyük olan (toplam ≥ parça) o çifte bir puan alır. Bir
    dönemde, o dönem raporlanan kavramlar arasından çiftlerini en çok yenen seçilir; eşitlikte varsayılan sıra.
    Seçim yalnızca o dönemde hangi kavramların bulunduğuna bağlıdır, yani aynı kavram kümesinde hep aynıdır."""
    liste = KAVRAMLAR["gelir"][1]
    sira = {k: i for i, k in enumerate(liste)}
    # (birim, başlangıç, bitiş) -> {kavram: değer (en son beyan)}
    donemler: dict[tuple, dict] = {}
    for taks, kavram in liste:
        if (taks, kavram) in GELIR_SON_CARE:
            continue
        for birim, kayitlar in ((facts.get(taks, {}).get(kavram) or {}).get("units") or {}).items():
            son: dict[tuple, tuple] = {}
            for f in kayitlar:
                if f.get("form") not in FORMLAR or f.get("val") is None or not f.get("start"):
                    continue
                anahtar = (birim, f["start"], f.get("end") or "")
                beyan = f.get("filed") or ""
                if anahtar not in son or beyan >= son[anahtar][0]:
                    son[anahtar] = (beyan, float(f["val"]))
            for anahtar, (_, v) in son.items():
                donemler.setdefault(anahtar, {})[(taks, kavram)] = v
    net: dict[tuple, int] = {}                       # (A, B) -> A'nın B'den büyük çıktığı dönem − tersi
    for degerler in donemler.values():
        ogeler = list(degerler.items())
        for i, (a, va) in enumerate(ogeler):
            for b, vb in ogeler[i + 1:]:
                if va > vb * 1.001 and va > 0:
                    net[(a, b)] = net.get((a, b), 0) + 1
                    net[(b, a)] = net.get((b, a), 0) - 1
                elif vb > va * 1.001 and vb > 0:
                    net[(b, a)] = net.get((b, a), 0) + 1
                    net[(a, b)] = net.get((a, b), 0) - 1

    def sec(kavramlar):
        adaylar = [k for k in kavramlar if k not in GELIR_SON_CARE] or list(kavramlar)

        def puan(a):
            p = sum((net.get((a, b), 0) > 0) - (net.get((a, b), 0) < 0) for b in adaylar if b != a)
            return (-p, sira.get(a, 99))
        return min(adaylar, key=puan)
    return sec


def _aylar(bas: date, bit: date) -> list[str]:
    sonuc, y, a = [], bas.year, bas.month
    while (y, a) <= (bit.year, bit.month):
        sonuc.append(f"{y:04d}-{a:02d}")
        a += 1
        if a > 12:
            y, a = y + 1, 1
    return sonuc


def _kur(kurlar: dict[str, float], bas: str, bit: str) -> float | None:
    """Dönemin ortalama kuru (akış) ya da dönem sonu ayının kuru (stok). 1 birim = ? USD."""
    b = _gun(bit)
    if not b:
        return None
    a = _gun(bas)
    if a and a < b:
        aylar = _aylar(a, b)
        # dönem ayın son günlerinde başlıyorsa (ör. 2024-12-31 → 2025-12-31) ilk ayı sayma
        if a.day >= 25 and len(aylar) > 1:
            aylar = aylar[1:]
    else:
        aylar = [f"{b.year:04d}-{b.month:02d}"]
    degerler = [kurlar[x] for x in aylar if x in kurlar]
    if not degerler or len(degerler) < 0.75 * len(aylar):
        return None
    return sum(degerler) / len(degerler)


def _gelir_oncelik(satirlar: list[dict], facts: dict, meta: dict) -> None:
    """Gelir satırlarının önceliğini döneme göre yeniden verir: `gelir_secici`nin o dönem için seçtiği kavram 0,
    diğerleri varsayılan sıralarıyla 1+. Seriler her dönemde en düşük öncelikli kavramı aldığı için seçim böyle
    uygulanır."""
    gelir = [r for r in satirlar if r["metrik"] == "gelir"]
    if not gelir:
        return
    sec = gelir_secici(facts)
    taks = {k: t for t, k in KAVRAMLAR["gelir"][1]}
    donem: dict[tuple, set] = {}
    for r in gelir:
        donem.setdefault((r["baslangic"], r["bitis"]), set()).add((taks.get(r["kavram"], ""), r["kavram"]))
    secilen = {d: sec(sorted(k))[1] for d, k in donem.items()}
    for r in gelir:
        r["oncelik"] = 0 if r["kavram"] == secilen[(r["baslangic"], r["bitis"])] else r["oncelik"] + 1
    son = max(donem, key=lambda d: d[1])
    meta["gelir_kavrami"] = secilen[son]


def facts_cikar(cf: dict, kur: dict | None = None, adr: float | None = None) -> tuple[list[dict], list[dict], dict]:
    """companyfacts JSON → (uzun satırlar, denetçi kayıtları, meta).

    - Para birimi USD değilse (yabancı ihraççı) değerler FRED aylık kurlarıyla dolara çevrilir: akış kalemleri
      dönemin ortalama kuruyla, bilanço kalemleri dönem sonu ayının kuruyla. Kur yoksa parasal satır üretilmez.
    - adr: bir ADS'nin karşılığı adi hisse. Hisse sayıları ADS'ye çevrilir (÷ adr), hisse başı kazanç ADS başına
      olur (× adr); böylece fiyat (ADS başına) ile tutarlı olur.
    meta: {"pb": para birimi, "kur_yok": bool, "adr": oran, "cevrilen": n}"""
    satirlar: list[dict] = []
    facts = cf.get("facts", {})
    pb = para_birimi(facts)
    kurlar = (kur or {}).get(pb) if pb != "USD" else None
    meta = {"pb": pb, "kur_yok": bool(pb != "USD" and not kurlar), "adr": adr, "cevrilen": 0, "kur_eksik": 0}
    if pb == "USD":
        kabul = {"USD": "para", "USD/shares": "hbk", "shares": "hisse"}
    elif kurlar:
        # USD satırları da alınır ama yalnızca yerel para biriminde karşılığı olmayan dönemler için kalır:
        # raporlama para birimini dolara çeviren şirketler (Diageo 2024'te GBP→USD, argenx EUR→USD).
        kabul = {pb: "para", f"{pb}/shares": "hbk", "shares": "hisse", "USD": "para$", "USD/shares": "hbk$"}
    else:
        kabul = {}                                   # para birimi çevrilemiyor: şirket değerlenmez
    for metrik, (tur, liste) in KAVRAMLAR.items():
        for oncelik, (taks, kavram) in enumerate(liste):
            k = facts.get(taks, {}).get(kavram)
            if not k:
                continue
            for birim, kayitlar in k.get("units", {}).items():
                cins = kabul.get(birim)
                if not cins:
                    continue
                dolar = cins.endswith("$")
                cins = cins.rstrip("$")
                for f in kayitlar:
                    if f.get("form") not in FORMLAR:
                        continue
                    v = f.get("val")
                    if v is None:
                        continue
                    v = float(v)
                    if cins != "hisse" and kurlar and not dolar:
                        oran = _kur(kurlar, f.get("start") or "", f.get("end") or "")
                        if oran is None:
                            meta["kur_eksik"] += 1
                            continue
                        v *= oran
                        meta["cevrilen"] += 1
                    if adr and adr != 1:
                        if cins == "hisse" and metrik in _HISSE_METRIK:
                            v /= adr
                        elif cins == "hbk":
                            v *= adr
                    satirlar.append({
                        "metrik": metrik, "kavram": kavram, "oncelik": oncelik,
                        "baslangic": f.get("start") or "", "bitis": f.get("end") or "",
                        "deger": v, "fy": f.get("fy") or 0, "fp": f.get("fp") or "",
                        "form": f.get("form") or "", "beyan": f.get("filed") or "", "accn": f.get("accn") or "",
                        "frame": f.get("frame") or "",
                        **({"_usd": True} if dolar else {}),
                    })
    _gelir_oncelik(satirlar, facts, meta)
    if not kabul:
        satirlar = []
    elif kurlar:
        yerel = {(r["metrik"], r["baslangic"], r["bitis"]) for r in satirlar if not r.get("_usd")}
        satirlar = [r for r in satirlar if not r.get("_usd") or (r["metrik"], r["baslangic"], r["bitis"]) not in yerel]
        meta["dolar_donem"] = sum(1 for r in satirlar if r.get("_usd"))
        for r in satirlar:
            r.pop("_usd", None)
    denetci = []
    k = facts.get(DENETCI_KAVRAMI[0], {}).get(DENETCI_KAVRAMI[1])
    if k:
        for birim, kayitlar in k.get("units", {}).items():
            for f in kayitlar:
                denetci.append({"bitis": f.get("end"), "beyan": f.get("filed"), "ad": str(f.get("val"))})
    return satirlar, denetci, meta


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

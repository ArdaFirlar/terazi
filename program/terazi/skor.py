"""Güvenlik skoru (−1..+1), temel kırmızı bayraklar ve "Rakamlar birlikte ne söylüyor?" yorumları.

Yorum cümleleri kurallardan üretilir; AI üretmez.
"""
from __future__ import annotations

import math
import statistics as st
from datetime import date, timedelta

from . import metrik


def lin(v, kotu, iyi) -> float:
    """v'yi kötü→−1, iyi→+1 aralığına doğrusal eşler (kırpılmış)."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return 0.0
    if iyi == kotu:
        return 0.0
    t = (v - kotu) / (iyi - kotu)
    return max(-1.0, min(1.0, 2 * t - 1))


def _ort(liste):
    liste = [x for x in liste if x is not None]
    return sum(liste) / len(liste) if liste else 0.0


def _y(sr, m):
    return [p["deger"] for p in sr.get(m, {}).get("yillik", [])]


def _yh(sr, m):
    return {p["donem"]: p["deger"] for p in sr.get(m, {}).get("yillik", [])}


def bilesenler(sr: dict, dg: dict, insider: dict | None, fiyat_bilgi: dict | None) -> dict:
    """Altı bileşen: sağlamlık, kâr kalitesi, istikrar, yönetim, belirsizlik, piyasa."""
    tur = metrik.turetilmis(sr, "yillik")
    favok = metrik.ttm(sr, "faaliyet_kari")
    am = metrik.ttm(sr, "amortisman") or 0.0
    favok = (favok + am) if favok is not None else None
    net_borc = dg.get("borc", 0.0) - dg.get("nakit", 0.0)
    faiz = metrik.ttm(sr, "faiz_gideri")
    fk = metrik.ttm(sr, "faaliyet_kari")
    oz = metrik.son_stok(sr, "ozkaynak")
    dv, ky = metrik.son_stok(sr, "donen_varlik"), metrik.son_stok(sr, "kisa_yukumluluk")
    d: dict[str, dict] = {}
    if dg.get("deger_turu") == "Banka/sigorta":
        return _banka_bilesenleri(sr, dg, insider, fiyat_bilgi, d)

    # 1) Sağlamlık
    p = []
    if favok and favok > 0:
        p.append(lin(net_borc / favok, 4.0, 0.0))
    elif net_borc > 0:
        p.append(-1.0)
    else:
        p.append(0.5)
    if dv and ky:
        p.append(lin(dv / ky, 0.8, 2.0))
    if fk is not None and faiz and faiz > 0:
        p.append(lin(fk / faiz, 1.5, 12.0))
    elif net_borc <= 0:
        p.append(0.8)
    if oz is not None and oz < 0:
        p.append(-0.8)
    d["saglamlik"] = {"deger": _ort(p), "ad": "Finansal sağlamlık"}

    # 2) Kâr kalitesi
    p = []
    net5 = _y(sr, "net_kar")[-5:]
    sna5 = [x["deger"] for x in tur["sna"]][-5:]
    hbo5 = _y(sr, "hisse_bazli_odeme")[-5:]
    if net5 and sna5:
        ns = sum(net5)
        if ns > 0:
            p.append(lin(sum(sna5) / ns, 0.5, 1.1))
        else:
            p.append(-0.5)
    fn_ttm = metrik.ttm(sr, "faaliyet_nakdi")
    net_ttm = metrik.ttm(sr, "net_kar")
    varlik = metrik.son_stok(sr, "varliklar")
    if fn_ttm is not None and net_ttm is not None and varlik:
        p.append(lin((net_ttm - fn_ttm) / varlik, 0.10, -0.05))
    if fn_ttm and fn_ttm > 0 and hbo5:
        p.append(lin(hbo5[-1] / fn_ttm, 0.30, 0.03))
    d["kar_kalitesi"] = {"deger": _ort(p), "ad": "Kâr kalitesi"}

    # 3) İstikrar
    p = []
    gb = [x["deger"] for x in tur["gelir_buyume"]][-10:]
    if len(gb) >= 3:
        p.append(lin(st.pstdev(gb), 0.25, 0.03))
        p.append(lin(sum(1 for x in gb if x < 0), 5, 0))
    fm = [x["deger"] for x in tur["faaliyet_marji"]][-10:]
    if len(fm) >= 3:
        p.append(lin(st.pstdev(fm), 0.10, 0.01))
    n10 = _y(sr, "net_kar")[-10:]
    if n10:
        p.append(lin(sum(1 for x in n10 if x < 0) / len(n10) * 10, 5, 0))
    d["istikrar"] = {"deger": _ort(p), "ad": "İstikrar"}

    # 4) Yönetim (Aşama 1: sermaye tahsisi göstergeleri; söz tutma karnesi Aşama 2'de eklenir)
    p = []
    roic = [x["deger"] for x in tur["roic"]][-5:]
    if roic:
        p.append(lin(st.median(roic) - dg.get("r", 0.09), -0.05, 0.10))
    hs = _y(sr, "hisse_sayisi")[-6:]
    if len(hs) >= 3 and hs[0] > 0 and hs[-1] > 0:
        cagr = (hs[-1] / hs[0]) ** (1 / (len(hs) - 1)) - 1
        p.append(lin(cagr, 0.05, -0.02))
    if insider:
        pd_ = dg.get("piyasa_degeri") or 0
        net = (insider.get("alim_usd") or 0) - (insider.get("satim_usd") or 0)
        if insider.get("alim_islem", 0) >= 2 and net > 0:
            p.append(0.6)
        elif pd_ and net < -0.005 * pd_:
            p.append(-0.5)
    gw, va = metrik.son_stok(sr, "serefiye"), metrik.son_stok(sr, "varliklar")
    if gw and va:
        p.append(lin(gw / va, 0.5, 0.1))
    d["yonetim"] = {"deger": _ort(p), "ad": "Yönetim"}

    # 5) Belirsizlik (yüksek = belirsizlik az)
    p = []
    yil_sayisi = len(_y(sr, "gelir"))
    p.append(lin(yil_sayisi, 2, 10))
    if dg.get("baz") and dg.get("iyi") is not None and dg.get("kotu") is not None and dg["baz"] > 0:
        p.append(lin((dg["iyi"] - dg["kotu"]) / dg["baz"], 1.5, 0.4))
    g = dg.get("gelir_ttm")
    if g and g > 0:
        p.append(lin(math.log10(g), 7.5, 10.0))
    if dg.get("spekulatif"):
        p.append(-1.0)
    d["belirsizlik"] = {"deger": _ort(p), "ad": "Belirsizlik"}

    # 6) Piyasa
    p = []
    pd_ = dg.get("piyasa_degeri")
    if pd_ and pd_ > 0:
        p.append(lin(math.log10(pd_), 8.0, 11.0))
    if fiyat_bilgi:
        dvol = fiyat_bilgi.get("dolar_hacim")
        if dvol and dvol > 0:
            p.append(lin(math.log10(dvol), 5.5, 8.0))
        dd = fiyat_bilgi.get("zirveden_dusus")
        if dd is not None:
            p.append(lin(dd, 0.6, 0.1))
    d["piyasa"] = {"deger": _ort(p), "ad": "Piyasa"}
    return d


def _banka_bilesenleri(sr, dg, insider, fiyat_bilgi, d):
    """Bankalar: nakit akışı ve FAVÖK yerine özkaynak/varlık ve ROE istikrarı."""
    oz, va = metrik.son_stok(sr, "ozkaynak"), metrik.son_stok(sr, "varliklar")
    d["saglamlik"] = {"deger": lin(oz / va, 0.05, 0.12) if oz and va else 0.0, "ad": "Finansal sağlamlık"}
    ny = _y(sr, "net_kar")[-10:]
    oy = _y(sr, "ozkaynak")[-10:]
    roe = [a / b for a, b in zip(ny[-len(oy):], oy) if b and b > 0]
    d["kar_kalitesi"] = {"deger": lin(st.median(roe), 0.04, 0.15) if roe else 0.0, "ad": "Kâr kalitesi"}
    p = []
    if len(roe) >= 3:
        p.append(lin(st.pstdev(roe), 0.08, 0.01))
    if ny:
        p.append(lin(sum(1 for x in ny if x < 0), 3, 0))
    d["istikrar"] = {"deger": _ort(p), "ad": "İstikrar"}
    p = []
    hs = _y(sr, "hisse_sayisi")[-6:]
    if len(hs) >= 3 and hs[0] > 0 and hs[-1] > 0:
        p.append(lin((hs[-1] / hs[0]) ** (1 / (len(hs) - 1)) - 1, 0.05, -0.02))
    if insider and insider.get("alim_islem", 0) >= 2 and (insider.get("alim_usd") or 0) > (insider.get("satim_usd") or 0):
        p.append(0.6)
    d["yonetim"] = {"deger": _ort(p), "ad": "Yönetim"}
    p = [lin(len(_y(sr, "net_kar")), 2, 10)]
    if dg.get("spekulatif"):
        p.append(-1.0)
    d["belirsizlik"] = {"deger": _ort(p), "ad": "Belirsizlik"}
    p = []
    pd_ = dg.get("piyasa_degeri")
    if pd_ and pd_ > 0:
        p.append(lin(math.log10(pd_), 8.0, 11.0))
    if fiyat_bilgi and fiyat_bilgi.get("dolar_hacim"):
        p.append(lin(math.log10(fiyat_bilgi["dolar_hacim"]), 5.5, 8.0))
    if fiyat_bilgi and fiyat_bilgi.get("zirveden_dusus") is not None:
        p.append(lin(fiyat_bilgi["zirveden_dusus"], 0.6, 0.1))
    d["piyasa"] = {"deger": _ort(p), "ad": "Piyasa"}
    return d


def guvenlik(bil: dict, bayraklar: list[dict], ayar: dict) -> float:
    w = ayar["agirliklar"]
    toplam_w = sum(max(0.0, w.get(k, 0)) for k in bil)
    if toplam_w <= 0:
        return 0.0
    s = sum(bil[k]["deger"] * max(0.0, w.get(k, 0)) for k in bil) / toplam_w
    ceza = ayar["bayrak_cezasi"] * sum(1.0 if b["ciddiyet"] == "yuksek" else 0.5 for b in bayraklar)
    return max(-1.0, min(1.0, s - ceza))


# ---------------------------------------------------------------------------
# Kırmızı bayraklar
# ---------------------------------------------------------------------------
def bayraklar(sr: dict, beyanlar: list[dict], denetci: list[dict], dg: dict, bugun: date | None = None) -> list[dict]:
    bugun = bugun or date.today()
    finans = dg.get("deger_turu") == "Banka/sigorta"   # nakit akışı ve borç ölçüleri bankalarda anlamsız
    sonuc = []

    def ekle(kod, metin, ciddiyet="orta"):
        sonuc.append({"kod": kod, "metin": metin, "ciddiyet": ciddiyet})

    def yakin(tarih: str, gun: int) -> bool:
        try:
            return date.fromisoformat(tarih[:10]) >= bugun - timedelta(days=gun)
        except (ValueError, TypeError):
            return False

    # 8-K madde 4.01 (denetçi değişikliği), 4.02 (önceki tablolara güvenilmemeli), geç beyan bildirimleri
    for b in beyanlar:
        items = b.get("items") or ""
        if b.get("form", "").startswith("8-K") and "4.02" in items and yakin(b.get("filed", ""), 3 * 365):
            ekle("duzeltme", f"Finansal tablolara güvenilmemesi bildirimi (8-K 4.02, {b['filed']})", "yuksek")
            break
    for b in beyanlar:
        items = b.get("items") or ""
        if b.get("form", "").startswith("8-K") and "4.01" in items and yakin(b.get("filed", ""), 2 * 365):
            ekle("denetci", f"Denetçi değişikliği (8-K 4.01, {b['filed']})", "orta")
            break
    else:
        adlar = sorted({x["ad"] for x in denetci if yakin(x.get("beyan") or "", 2 * 365)})
        if len(adlar) > 1:
            ekle("denetci", "Son iki yılda denetçi değişmiş: " + " → ".join(adlar), "orta")
    for b in beyanlar:
        if b.get("form", "").startswith("NT ") and yakin(b.get("filed", ""), 2 * 365):
            ekle("gec_beyan", f"Geç beyan bildirimi ({b['form']}, {b['filed']})", "orta")
            break

    tur = metrik.turetilmis(sr, "yillik")
    gelir_b = {p["donem"]: p["deger"] for p in tur["gelir_buyume"]}
    alac = _yh(sr, "alacaklar")
    stok = _yh(sr, "stoklar")

    def buyume(h, y):
        o = str(int(y) - 1)
        return h[y] / h[o] - 1 if y in h and o in h and h[o] > 0 else None

    yillar = sorted(gelir_b)[-2:]
    if len(yillar) == 2 and not finans:
        farklar = [(buyume(alac, y) or 0) - gelir_b[y] for y in yillar if buyume(alac, y) is not None]
        if len(farklar) == 2 and farklar[-1] > 0.15 and farklar[0] > 0.10:
            ekle("alacak", "Ticari alacaklar iki yıldır satışlardan belirgin hızlı büyüyor", "orta")
        farklar = [(buyume(stok, y) or 0) - gelir_b[y] for y in yillar if buyume(stok, y) is not None]
        if len(farklar) == 2 and farklar[-1] > 0.20 and farklar[0] > 0.10:
            ekle("stok", "Stoklar iki yıldır satışlardan belirgin hızlı büyüyor", "orta")

    net = _yh(sr, "net_kar")
    fn = _yh(sr, "faaliyet_nakdi")
    son2 = sorted(set(net) & set(fn))[-2:]
    if len(son2) == 2 and not finans and all(net[y] > 0 and fn[y] < 0 for y in son2):
        ekle("nakit_kar", "Son iki yılda kâr var ama faaliyet nakdi negatif", "yuksek")

    hs = _y(sr, "hisse_sayisi")[-4:]
    if len(hs) == 4 and hs[0] > 0 and (hs[-1] / hs[0]) ** (1 / 3) - 1 > 0.07:
        ekle("seyrelme", "Hisse sayısı yılda %7'den hızlı artıyor (sulanma)", "orta")

    oz = metrik.son_stok(sr, "ozkaynak")
    net_ttm = metrik.ttm(sr, "net_kar")
    if oz is not None and oz < 0 and net_ttm is not None and net_ttm < 0:
        ekle("negatif_ozkaynak", "Özkaynak negatif ve şirket zarar ediyor", "yuksek")

    fk = metrik.ttm(sr, "faaliyet_kari")
    am = metrik.ttm(sr, "amortisman") or 0.0
    faiz = metrik.ttm(sr, "faiz_gideri")
    net_borc = dg.get("borc", 0.0) - dg.get("nakit", 0.0)
    if finans:
        pass
    elif fk is not None and fk + am > 0 and net_borc / (fk + am) > 5:
        ekle("borc", "Net borç / FAVÖK 5'in üzerinde", "orta")
    elif fk is not None and faiz and faiz > 0 and fk / faiz < 1.5:
        ekle("borc", "Faaliyet kârı faiz giderini zor karşılıyor (kapsama < 1,5)", "orta")
    return sonuc


# ---------------------------------------------------------------------------
# Karşılaştırmalı grafikler
# ---------------------------------------------------------------------------
IYI, IZLE, UYARI = "iyi", "izlenmeli", "uyari"


def karsilastirmalar(sr: dict, siklik: str, hurdle: float) -> list[dict]:
    t = metrik.turetilmis(sr, siklik)
    n = 10 if siklik == "yillik" else 12

    def seri(ad):
        return {p["donem"]: p["deger"] for p in t.get(ad, [])}

    def cift(a_ad, b_ad=None, b_sabit=None):
        a = seri(a_ad)
        b = seri(b_ad) if b_ad else None
        donemler = sorted(set(a) & set(b) if b is not None else set(a))[-n:]
        return [{"donem": d, "a": a[d], "b": (b[d] if b is not None else b_sabit)} for d in donemler]

    sonuc = []

    def ekle(soru, la, lb, veri, ton, cumle):
        sonuc.append({"soru": soru, "a_ad": la, "b_ad": lb, "veri": veri, "ton": ton, "yorum": cumle})

    # 1 Net kâr ↔ SNA
    v = cift("net_kar", "sna")
    if v:
        sn, ss = sum(x["a"] for x in v), sum(x["b"] for x in v)
        if sn <= 0:
            ton, c = UYARI, "Dönem toplamında şirket zarar ediyor; kâr kalitesi ölçülemiyor."
        elif ss / sn >= 0.9:
            ton, c = IYI, "Nakit, kârı karşılıyor: kâr kalitesi yüksek."
        elif ss / sn >= 0.6:
            ton, c = IZLE, f"Kârın yaklaşık %{round(ss / sn * 100)}'i nakde dönüyor: izlenmeli."
        else:
            ton, c = UYARI, f"Kârın yalnızca %{max(0, round(ss / sn * 100))}'i nakde dönüyor: kâr kalitesi zayıf."
        ekle("Kâr gerçekten nakde dönüyor mu?", "Net kâr", "Serbest nakit akışı", v, ton, c)

    # 2 Net kâr büyümesi ↔ HBK büyümesi
    v = cift("net_kar_buyume", "hbk_buyume")
    if len(v) >= 3:
        son = v[-5:]
        fark = _ort([x["b"] for x in son]) - _ort([x["a"] for x in son])
        if fark > 0.03:
            ton, c = IZLE, "HBK, kârdan hızlı büyüyor: farkın kaynağı hisse geri alımı, işin kendisi değil."
        elif fark < -0.03:
            ton, c = UYARI, "HBK, kârdan yavaş büyüyor: yeni hisse ihracı ortakları sulandırıyor."
        else:
            ton, c = IYI, "HBK ile kâr birlikte büyüyor: büyüme işin kendisinden geliyor."
        ekle("Hisse başı büyüme gerçek mi?", "Net kâr büyümesi", "HBK büyümesi", v, ton, c)

    # 3 ROIC ↔ çıta
    v = cift("roic", b_sabit=hurdle)
    if v:
        ust = sum(1 for x in v if x["a"] > hurdle)
        oran = ust / len(v)
        if oran >= 0.8:
            ton, c = IYI, "Sermaye getirisi çoğu dönem çıtanın üstünde: şirket büyüdükçe değer yaratıyor."
        elif oran >= 0.5:
            ton, c = IZLE, f"Getiri {len(v)} dönemin {ust}'inde çıtanın üstünde: değer yaratımı istikrarsız."
        else:
            ton, c = UYARI, "Sermaye getirisi çoğunlukla çıtanın altında: büyüme değer yaratmıyor olabilir."
        ekle("Sermayeyi verimli kullanıyor mu?", "ROIC", "Senin çıtan (iskonto)", v, ton, c)

    # 4 SNA ↔ hisse bazlı ödeme
    v = cift("sna", "hbo")
    if v:
        ss, sh = sum(x["a"] for x in v[-3:]), sum(x["b"] for x in v[-3:])
        if ss <= 0:
            ton, c = UYARI, "Serbest nakit akışı negatif; hisse bazlı ödemeler nakit yerine hisseyle yapılıyor."
        else:
            o = sh / ss
            if o < 0.15:
                ton, c = IYI, f"Hisse bazlı ödemeler nakdin yaklaşık %{round(o * 100)}'i: makul."
            elif o < 0.35:
                ton, c = IZLE, f"Hisse bazlı ödemeler nakdin %{round(o * 100)}'ine denk: gerçek maliyet olarak izlenmeli."
            else:
                ton, c = UYARI, f"Hisse bazlı ödemeler nakdin %{round(o * 100)}'i: serbest nakit akışı olduğundan iyi görünüyor."
        ekle("Hisse bazlı ödemeler nakdi ne kadar yiyor?", "Serbest nakit akışı", "Hisse bazlı ödemeler", v, ton, c)

    # 5 Gelir ↔ alacaklar
    v = cift("gelir", "alacaklar")
    if len(v) >= 3:
        a0, a1 = v[-3], v[-1]
        if a0["a"] > 0 and a0["b"] > 0:
            gg = (a1["a"] / a0["a"]) - 1
            ag = (a1["b"] / a0["b"]) - 1
            if ag - gg > 0.15:
                ton, c = UYARI, "Son dönemlerde alacaklar satıştan hızlı arttı: tahsilat yavaşlıyor olabilir, izlenmeli."
            elif ag - gg > 0.05:
                ton, c = IZLE, "Alacaklar satıştan biraz hızlı büyüyor."
            else:
                ton, c = IYI, "Alacaklar satışla uyumlu büyüyor: kanal doldurma işareti yok."
            ekle("Alacaklar satıştan hızlı mı büyüyor?", "Gelir", "Ticari alacaklar", v, ton, c)

    # 6 Yatırım harcaması ↔ amortisman
    v = cift("yatirim_harcamasi", "amortisman")
    if v:
        sa, sb = sum(x["a"] for x in v[-3:]), sum(x["b"] for x in v[-3:])
        if sb > 0:
            o = sa / sb
            if o > 1.3:
                ton, c = IYI, "Harcama amortismanın belirgin üstünde: büyümeye yatırım yapıyor."
            elif o >= 0.8:
                ton, c = IYI, "Harcama amortisman düzeyinde: varlık tabanını koruyor (bakım ağırlıklı)."
            else:
                ton, c = UYARI, "Harcama amortismanın altında: varlık tabanı eriyor olabilir."
            ekle("Büyümeye mi yatırım yapıyor, bakıma mı?", "Yatırım harcaması", "Amortisman", v, ton, c)

    # 7 SNA ↔ temettü + geri alım
    v = cift("sna", "dagitim")
    if v:
        ss, sd = sum(x["a"] for x in v[-3:]), sum(x["b"] for x in v[-3:])
        if sd <= 0:
            ton, c = IYI, "Nakit dağıtımı yok ya da çok az; nakit şirkette kalıyor."
        elif ss <= 0:
            ton, c = UYARI, "Serbest nakit akışı negatifken nakit dağıtılıyor: borçla ya da birikmiş nakitle ödeniyor."
        else:
            o = sd / ss
            if o < 0.8:
                ton, c = IYI, f"Ürettiği nakdin yaklaşık %{round(o * 100)}'ini dağıtıyor; borçlanmadan karşılanabilir."
            elif o <= 1.2:
                ton, c = IZLE, "Ürettiği nakdin neredeyse tamamını dağıtıyor: tampon az."
            else:
                ton, c = UYARI, "Ürettiğinden fazlasını dağıtıyor: sürdürülebilir değil."
        ekle("Dağıttığı nakit sürdürülebilir mi?", "Serbest nakit akışı", "Temettü + geri alım", v, ton, c)

    # 8 Brüt marj ↔ faaliyet marjı
    v = cift("brut_marj", "faaliyet_marji")
    if len(v) >= 3:
        k = min(5, len(v))
        db = v[-1]["a"] - v[-k]["a"]
        df = v[-1]["b"] - v[-k]["b"]
        if df > 0.01 and df >= db:
            ton, c = IYI, "Faaliyet marjı brüt marjdan hızlı genişliyor: büyüdükçe maliyetleri daha iyi yönetiyor."
        elif db > 0.01:
            ton, c = IYI, "Brüt marj genişliyor: fiyatlama gücü işareti."
        elif db < -0.02 or df < -0.02:
            ton, c = UYARI, "Marjlar daralıyor: fiyatlama gücü ya da maliyet disiplini zayıflıyor."
        else:
            ton, c = IYI, "Marjlar istikrarlı."
        ekle("Fiyatlama gücü var mı?", "Brüt marj", "Faaliyet marjı", v, ton, c)

    # 9 Yönetimin gelir hedefi ↔ gerçekleşen (Aşama 2)
    ekle("Yönetim söylediğini yaptı mı?", "Yönetimin gelir hedefi", "Gerçekleşen gelir", [], IZLE,
         "Yerel model yönetimin hedeflerini okuduğunda dolacak (Aşama 2).")
    return sonuc

"""Değerleme: DCF (kötü/baz/iyi), ters DCF, çarpanlar; harita koordinatı ve sinyal.

Tüm sayılar algoritmayla hesaplanır. Varsayımlar Ayarlar'dan gelir.
"""
from __future__ import annotations

import math
import statistics as st
from datetime import date

from . import metrik


def _yuzdelik(degerler: list[float], p: float) -> float:
    d = sorted(degerler)
    if not d:
        return float("nan")
    k = (len(d) - 1) * p
    a, b = math.floor(k), math.ceil(k)
    return d[a] + (d[b] - d[a]) * (k - a)


def _yillik_harita(sr, m):
    return {p["donem"]: p["deger"] for p in sr.get(m, {}).get("yillik", [])}


def hisse_sayisi(sr: dict) -> float | None:
    """Dolaşımdaki hisse sayısı.

    Adaylar: kapak sayfası (dei), seyreltilmiş ağırlıklı ortalama, net kâr / HBK.
    18 aydan eski sayılar kullanılmaz. Çok sınıflı hisselerde (ör. Visa) kapak sayısı tek
    sınıfı gösterebilir; net kâr / HBK ile %30'dan fazla ayrışırsa ima edilen sayı seçilir."""
    from datetime import date as _d, timedelta as _td
    sinir = (_d.today() - _td(days=548)).isoformat()

    def son(m):
        noktalar = sr.get(m, {}).get("ceyreklik", []) + sr.get(m, {}).get("yillik", [])
        noktalar = [p for p in noktalar if p["bitis"] >= sinir and p["deger"] > 0]
        return max(noktalar, key=lambda p: p["bitis"])["deger"] if noktalar else None
    kapak, ort = son("dolasimdaki_hisse"), son("hisse_sayisi")
    ima = None
    net, hbk = metrik.ttm(sr, "net_kar"), metrik.ttm(sr, "hbk")
    # HBK serisi eskiyse (ör. yalnızca 2010'a kadar etiketlenmiş) ima edilen sayı anlamsızdır
    hbk_son = max((p["bitis"] for p in sr.get("hbk", {}).get("yillik", []) + sr.get("hbk", {}).get("ceyreklik", [])), default="")
    if hbk_son < sinir:
        hbk = None
    if net and hbk and net > 0 and hbk > 0:
        ima = net / hbk
    secim = kapak or ort or ima
    if secim and ima and abs(secim / ima - 1) > 0.30:
        secim = ima
    return secim


def ana_ortak_payi(sr: dict) -> float | None:
    """Son 5 yılın medyan (ana ortaklık kârı / azınlık dahil toplam kâr). Belirgin değilse None."""
    ana, top = _yillik_harita(sr, "net_kar"), _yillik_harita(sr, "net_kar_toplam")
    oranlar = [ana[y] / top[y] for y in sorted(top)[-5:] if y in ana and top[y] > 0 and ana[y] > 0
               and ana[y] <= top[y] * 1.02]
    if len(oranlar) < 2:
        return None
    p = st.median(oranlar)
    return p if 0.05 <= p < 0.97 else None


def _gun_farki(a: str, b: str) -> int:
    try:
        return abs((date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days)
    except ValueError:
        return 0


def dcf(fcf0: float, g: float, r: float, g_t: float, yil: int = 10) -> float:
    """Büyüme g'den terminal g_t'ye doğrusal söner. Bugünkü değer (şirket değeri)."""
    if r <= g_t:
        g_t = r - 0.01
    deger = 0.0
    fcf = fcf0
    for t in range(1, yil + 1):
        gt = g + (g_t - g) * (t - 1) / max(1, yil - 1)
        fcf *= (1 + gt)
        deger += fcf / (1 + r) ** t
    terminal = fcf * (1 + g_t) / (r - g_t)
    return deger + terminal / (1 + r) ** yil


def hesapla(sr: dict, fiyat: float | None, ayar: dict, enflasyon: float, deger_turu: str = "Normal",
            sektor_medyan: dict | None = None, buyume_bilgi: dict | None = None) -> dict:
    """Bir şirketin değer aralığı ve ilgili göstergeleri."""
    d = ayar["degerleme"]
    r = enflasyon + d["hedef_reel_getiri"]
    g_t = min(enflasyon, d["terminal_buyume_tavan"], r - 0.02)
    sonuc: dict = {"r": r, "g_t": g_t, "enflasyon": enflasyon, "deger_turu": deger_turu, "spekulatif": 0,
                   "kotu": None, "baz": None, "iyi": None, "ima_buyume": None, "aciklama": []}

    hisse = hisse_sayisi(sr)
    sonuc["hisse"] = hisse
    gelir_ttm = metrik.ttm(sr, "gelir")
    nakit = (metrik.son_stok(sr, "nakit") or 0.0) + (metrik.son_stok(sr, "kisa_yatirim") or 0.0)
    borc = _borc(sr)
    sonuc.update({"gelir_ttm": gelir_ttm, "nakit": nakit, "borc": borc})
    if fiyat and hisse:
        sonuc["piyasa_degeri"] = fiyat * hisse
    else:
        sonuc["piyasa_degeri"] = None

    # --- yıllık serbest nakit akışı (sahip FCF: faaliyet nakdi − yatırım − hisse bazlı ödeme) ---
    fn, yh, hbo, gelir = (_yillik_harita(sr, m) for m in ("faaliyet_nakdi", "yatirim_harcamasi",
                                                           "hisse_bazli_odeme", "gelir"))
    yillar = sorted(y for y in fn if y in gelir and gelir[y] > 0)
    n = 10 if deger_turu == "Emtia" else d["normal_fcf_yil"]
    son_yillar = yillar[-n:]
    marjlar = [(fn[y] - yh.get(y, 0.0) - hbo.get(y, 0.0)) / gelir[y] for y in son_yillar]
    sonuc["fcf_marjlari"] = marjlar
    fcf_ttm = None
    fn_ttm = metrik.ttm(sr, "faaliyet_nakdi")
    if fn_ttm is not None:
        fcf_ttm = fn_ttm - (metrik.ttm(sr, "yatirim_harcamasi") or 0.0) - (metrik.ttm(sr, "hisse_bazli_odeme") or 0.0)
    # Ana ortaklık payı (karar 108): nakit akışı tablosu azınlık paylarını da kapsar; hisse sayısı yalnızca ana
    # ortaklığın hisseleri. Pay belirginse (%97 altı) SNA bu oranla küçültülür (IBKR: ~%23).
    pay = ana_ortak_payi(sr)
    if pay is not None:
        marjlar = [m * pay for m in marjlar]
        sonuc["fcf_marjlari"] = marjlar
        if fcf_ttm is not None:
            fcf_ttm *= pay
        sonuc["ana_ortak_payi"] = pay
        sonuc["aciklama"].append(f"Azınlık payı var: nakit akışının ana ortaklığa düşen kısmı %{pay * 100:.0f} alındı.")
    sonuc["fcf_ttm"] = fcf_ttm

    # --- büyüme: gelirin 5 yıllık bileşik büyümesi ---
    g0 = None
    gy = sorted(gelir)
    if len(gy) >= 3:
        bas, son = gy[-min(6, len(gy))], gy[-1]
        yil_sayisi = int(son) - int(bas)
        if gelir[bas] > 0 and gelir[son] > 0 and yil_sayisi > 0:
            g0 = (gelir[son] / gelir[bas]) ** (1 / yil_sayisi) - 1
    if g0 is None:
        g0 = 0.03
        sonuc["aciklama"].append("Gelir geçmişi kısa: büyüme %3 varsayıldı.")
    g0 = max(d["buyume_taban"], min(d["buyume_tavan"], g0))
    if deger_turu in ("REIT", "Emtia"):
        g0 = min(g0, enflasyon)
    sonuc["buyume"] = g0

    if deger_turu == "Banka/sigorta":
        return _banka(sr, fiyat, hisse, r, g_t, sonuc)

    if len(marjlar) < 3 or not gelir_ttm or gelir_ttm <= 0:
        sonuc["spekulatif"] = 1
        sonuc["aciklama"].append("Yeterli nakit akışı geçmişi yok.")
        return _carpanlar(sr, fiyat, hisse, sonuc, sektor_medyan)
    m_baz = st.median(marjlar)
    m_kotu = _yuzdelik(marjlar, 0.25)
    m_iyi = _yuzdelik(marjlar, 0.75)
    if m_baz <= 0:
        net_ttm = metrik.ttm(sr, "net_kar")
        net_y = [p["deger"] for p in sr.get("net_kar", {}).get("yillik", [])][-5:]
        if net_ttm and net_ttm > 0 and sum(1 for x in net_y if x > 0) >= max(3, len(net_y) - 1):
            # Kârlı ama yoğun yatırım döneminde: serbest nakit negatif. Değer sektör çarpanlarından.
            _carpanlar(sr, fiyat, hisse, sonuc, sektor_medyan)
            cd = sonuc.get("carpan_degeri") or _carpan_degeri_fiyatsiz(sr, hisse, sektor_medyan, sonuc)
            if cd:
                sonuc.update({"kotu": cd * 0.75, "baz": cd, "iyi": cd * 1.25, "yatirim_donemi": 1})
                sonuc["aciklama"].append("Kârlı ama serbest nakit akışı yoğun yatırım nedeniyle negatif: değer sektör çarpanlarından.")
                return sonuc
        sonuc["spekulatif"] = 1
        sonuc["aciklama"].append("Normalleştirilmiş serbest nakit akışı negatif: spekülatif.")
        return _carpanlar(sr, fiyat, hisse, sonuc, sektor_medyan)

    # İnce marjlı aracılar/tüccarlar (karar 102, 105): medyan SNA marjı ve net marj eşiğin altındaysa gelir büyümesinin
    # kaynağına bakılır. buyume_bilgi = {"tur": fiyat_gecisli|hacim|None, "kaynak": model|sektör, "hacim": son yılın
    # hacim değişimi ya da None, "alinti": ...}. Hacim → kural uygulanmaz; fiyat geçişi → büyüme ≤ enflasyon (+ belgede
    # yazıyorsa son yılın hacim artışı); bilgi yoksa → büyüme ≤ enflasyon (Gold.com: metal fiyatları geliri 3,4 kat artırdı).
    # Ölçüt hisse bazlı ödeme ÖNCESİ SNA marjı (karar 106): SBC'si yüksek yazılımcılar (Atlassian, Zscaler) ince marjlı
    # görünmesin; ince marj, tüccar/dağıtıcıların düşük brüt marjından gelir, hisse bazlı ödemeden değil.
    esik = d.get("ince_marj_esik", 0.0) or 0.0
    if esik > 0 and g0 > enflasyon:
        net_y = _yillik_harita(sr, "net_kar")
        net_marj = [net_y[y] / gelir[y] for y in son_yillar if y in net_y and gelir[y] > 0]
        sbc_oncesi = st.median([(fn[y] - yh.get(y, 0.0)) / gelir[y] for y in son_yillar])
        if net_marj and sbc_oncesi < esik and st.median(net_marj) < esik:
            sonuc["ince_marj"] = 1
            bb = buyume_bilgi or {}
            tur, kaynak = bb.get("tur"), bb.get("kaynak") or ""
            marj_metni = f"İnce marjlı (medyan SNA marjı %{sbc_oncesi * 100:.1f}, net marj %{st.median(net_marj) * 100:.1f})"
            alinti = f' Belge: "{bb["alinti"][:160]}"' if bb.get("alinti") else ""
            if tur == "hacim":
                sonuc["aciklama"].append(f"{marj_metni}, ama gelir büyümesi hacim kaynaklı ({kaynak}): büyüme "
                                         f"%{g0 * 100:.0f} korundu.{alinti}")
            else:
                ust = enflasyon
                h = bb.get("hacim") if tur == "fiyat_gecisli" else None
                if h is not None and h > 0:
                    ust = enflasyon + h
                yeni_g = min(g0, ust)
                neden = (f"gelir büyümesi fiyat geçişi ({kaynak})" if tur == "fiyat_gecisli"
                         else "büyüme kaynağı bilinmiyor (sektör/model bilgisi yok), fiyat geçişi sayıldı")
                ek = f" + son yılın hacim artışı %{h * 100:.1f}" if h is not None and h > 0 else ""
                sonuc["aciklama"].append(f"{marj_metni}: {neden}; büyüme %{g0 * 100:.0f} yerine enflasyonla"
                                         f"{ek} (%{yeni_g * 100:.1f}) sınırlandı.{alinti}")
                g0 = yeni_g
                sonuc["buyume"] = g0
    g_kotu = g0 * d["kotu_carpan"] - d["kotu_eksi"]
    g_iyi = g0 * d["iyi_carpan"] if g0 > 0 else g0 * 0.5 + 0.02
    yil = d["dcf_yil"]

    def hisse_basi(marj, g):
        ev = dcf(gelir_ttm * max(marj, 0.0), g, r, g_t, yil)
        k = pay if pay is not None else 1.0   # bilanço da konsolide: nakit/borcun ana ortaklık payı
        return (ev + (nakit - borc) * k) / hisse if hisse else None

    if not hisse:
        sonuc["aciklama"].append("Hisse sayısı bulunamadı.")
        return sonuc
    kotu = hisse_basi(m_kotu, g_kotu)
    baz = hisse_basi(m_baz, g0)
    iyi = hisse_basi(m_iyi, g_iyi)
    sonuc.update({"kotu": max(kotu, 0.0), "baz": max(baz, 0.0), "iyi": max(iyi, 0.0),
                  "fcf_marji": m_baz, "fcf_norm": gelir_ttm * m_baz})

    # --- ters DCF: fiyatın ima ettiği büyüme ---
    if fiyat and fiyat > 0:
        lo, hi = -0.30, 0.60
        f_lo, f_hi = hisse_basi(m_baz, lo) - fiyat, hisse_basi(m_baz, hi) - fiyat
        if f_lo * f_hi < 0:
            for _ in range(60):
                orta = (lo + hi) / 2
                f = hisse_basi(m_baz, orta) - fiyat
                if f * f_lo > 0:
                    lo, f_lo = orta, f
                else:
                    hi = orta
            sonuc["ima_buyume"] = (lo + hi) / 2
        else:
            sonuc["ima_buyume"] = hi if f_hi < 0 else lo
    _carpanlar(sr, fiyat, hisse, sonuc, sektor_medyan)
    w = d.get("carpan_agirligi", 0.0)
    if w and sonuc.get("carpan_degeri"):
        sonuc["baz"] = (1 - w) * sonuc["baz"] + w * sonuc["carpan_degeri"]
    return sonuc


def _borc(sr: dict) -> float:
    ub = sr.get("uzun_borc", {})
    noktalar = ub.get("ceyreklik", []) + ub.get("yillik", [])
    toplam = 0.0
    if noktalar:
        son = max(noktalar, key=lambda p: p["bitis"])
        toplam += son["deger"]
        if son.get("oncelik", 0) > 0:
            toplam += metrik.son_stok(sr, "uzun_borc_kisa") or 0.0
    else:
        toplam += metrik.son_stok(sr, "uzun_borc_kisa") or 0.0
    toplam += metrik.son_stok(sr, "kisa_borc") or 0.0
    return toplam


def _banka(sr, fiyat, hisse, r, g_t, sonuc):
    """Banka/sigorta: ROE'ye dayalı gerekçeli PD/DD = (ROE − g) / (r − g)."""
    oz = metrik.son_stok(sr, "ozkaynak")
    net = metrik.ttm(sr, "net_kar")
    if not oz or oz <= 0 or not hisse or net is None:
        sonuc["spekulatif"] = 1
        sonuc["aciklama"].append("Özkaynak ya da kâr verisi eksik.")
        return sonuc
    ny = [p["deger"] for p in sr.get("net_kar", {}).get("yillik", [])][-5:]
    oy = [p["deger"] for p in sr.get("ozkaynak", {}).get("yillik", [])][-5:]
    roe_list = [a / b for a, b in zip(ny, oy) if b and b > 0]
    roe = st.median(roe_list) if roe_list else net / oz
    dd_hisse = oz / hisse
    g = min(g_t, r - 0.02)

    def deger(roe_):
        pddd = max(0.0, (roe_ - g) / (r - g))
        return dd_hisse * pddd
    sonuc.update({"kotu": deger(roe - 0.03), "baz": deger(roe), "iyi": deger(roe + 0.02), "roe": roe,
                  "aciklama": sonuc["aciklama"] + ["Banka/sigorta: ROE'ye dayalı PD/DD (basit model)."]})
    return sonuc


def _carpanlar(sr, fiyat, hisse, sonuc, sektor_medyan):
    """F/K, F/SNA, FD/FAVÖK, FD/Satış, PD/DD ve sektör medyanına göre ima edilen değer."""
    c = {}
    if not fiyat or not hisse:
        sonuc["carpanlar"] = c
        return sonuc
    pd_ = fiyat * hisse
    fd = pd_ + sonuc.get("borc", 0.0) - sonuc.get("nakit", 0.0)
    net = metrik.ttm(sr, "net_kar")
    fk = metrik.ttm(sr, "faaliyet_kari")
    am = metrik.ttm(sr, "amortisman") or 0.0
    gelir = sonuc.get("gelir_ttm")
    oz = metrik.son_stok(sr, "ozkaynak")
    fcf = sonuc.get("fcf_ttm")
    if net and net > 0:
        c["fk"] = pd_ / net
    if fcf and fcf > 0:
        c["f_sna"] = pd_ / fcf
    if fk is not None and fk + am > 0:
        c["fd_favok"] = fd / (fk + am)
    if gelir and gelir > 0:
        c["fd_satis"] = fd / gelir
    if oz and oz > 0:
        c["pd_dd"] = pd_ / oz
    sonuc["carpanlar"] = c
    if sektor_medyan:
        ima = []
        if "fk" in sektor_medyan and net and net > 0:
            ima.append(sektor_medyan["fk"] * net / hisse)
        if "f_sna" in sektor_medyan and fcf and fcf > 0:
            ima.append(sektor_medyan["f_sna"] * fcf / hisse)
        if "fd_favok" in sektor_medyan and fk is not None and fk + am > 0:
            ima.append((sektor_medyan["fd_favok"] * (fk + am) - sonuc.get("borc", 0.0) + sonuc.get("nakit", 0.0)) / hisse)
        ima = [v for v in ima if v > 0]
        if ima:
            sonuc["carpan_degeri"] = st.median(ima)
    return sonuc


def _carpan_degeri_fiyatsiz(sr, hisse, sektor_medyan, sonuc):
    """Fiyat olmadan (point-in-time hesaplarda) F/K ve FD/FAVÖK medyanlarından ima edilen değer."""
    if not sektor_medyan or not hisse:
        return None
    net = metrik.ttm(sr, "net_kar")
    fk = metrik.ttm(sr, "faaliyet_kari")
    am = metrik.ttm(sr, "amortisman") or 0.0
    ima = []
    if "fk" in sektor_medyan and net and net > 0:
        ima.append(sektor_medyan["fk"] * net / hisse)
    if "fd_favok" in sektor_medyan and fk is not None and fk + am > 0:
        ima.append((sektor_medyan["fd_favok"] * (fk + am) - sonuc.get("borc", 0.0) + sonuc.get("nakit", 0.0)) / hisse)
    ima = [v for v in ima if v > 0]
    return st.median(ima) if ima else None


def tutarlilik(sonuc: dict, sr: dict, fiyat: float | None) -> str | None:
    """Hisse sınıfı/birim uyuşmazlığı gibi veri hatalarını yakalar (ör. çok sınıflı hisseler)."""
    pd_ = sonuc.get("piyasa_degeri")
    if not pd_ or not fiyat:
        return None
    gelir = sonuc.get("gelir_ttm")
    net = metrik.ttm(sr, "net_kar")
    if gelir and gelir > 0 and not (0.005 < pd_ / gelir < 800):
        return "veri tutarsız (piyasa değeri / satış)"
    if net and net > 0 and not (0.8 < pd_ / net < 3000):
        return "veri tutarsız (hisse sınıfı ya da birim)"
    if sonuc.get("baz") and not (0.02 < sonuc["baz"] / fiyat < 50):
        return "veri tutarsız (değer / fiyat)"
    return None


def harita_y(fiyat: float | None, baz: float | None, r: float, enflasyon: float, ayar: dict) -> tuple:
    """Beklenen yıllık reel getiri ve −1..+1 dikey eksen değeri.

    Varsayım: fiyat ufuk sonunda baz değere yaklaşır; değerinde fiyatlanan şirket r kadar getirir.
    """
    if not fiyat or not baz or fiyat <= 0 or baz <= 0:
        return None, 0.0
    ufuk = ayar["degerleme"]["ufuk_yil"]
    nominal = (1 + r) * (baz / fiyat) ** (1 / ufuk) - 1
    reel = nominal - enflasyon
    y = math.tanh((reel - ayar["degerleme"]["hedef_reel_getiri"]) / ayar["harita_olcek"])
    return reel, y


def sinyal(guvenlik: float, iskonto: float | None, fiyat: float | None, iyi: float | None, y: float,
           spekulatif: int, ciddi_bayrak: bool, ayar: dict) -> str:
    e = ayar["esikler"]
    if fiyat and iyi and fiyat > iyi * 1.05:
        return "SAT"
    if guvenlik < 0 and y < 0:
        return "SAT"
    if (not spekulatif and not ciddi_bayrak and iskonto is not None
            and guvenlik >= e["guvenlik_min"] and iskonto >= e["iskonto_min"]):
        return "AL"
    return "TUT"

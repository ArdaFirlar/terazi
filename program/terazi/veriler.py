"""Arayüz için JSON yükleri. Hem yerel API hem GitHub Pages dışa aktarımı bunları kullanır.

`site=True` iken kişisel veri (portföy, izleme listesi, kayıtlı filtreler) asla eklenmez.
"""
from __future__ import annotations

import json
import math
from datetime import date, timedelta

from . import degerleme, logo, metrik, skor
from .toplayici import piyasa, sec, veri_setleri


def _j(s, v=None):
    try:
        return json.loads(s) if s else v
    except Exception:
        return v


def _yuvarla(v, n=4):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    return round(v, n)


def durum(m, site=False) -> dict:
    s = m.s
    kuyruk = {r["durum"]: r["n"] for r in s.sorgu("SELECT durum, COUNT(*) n FROM is_kuyrugu GROUP BY durum")}
    d = {
        "isci_acik": m.isci_acik,
        "model_acik": m.model_acik,
        "model_durum": m.durum_al("model_durum") or {},
        "kuyruk_bekleyen": kuyruk.get("bekliyor", 0),
        "kuyruk_calisan": kuyruk.get("calisiyor", 0),
        "kuyruk_hata": kuyruk.get("hata", 0),
        "son_fiyat_kontrol": m.durum_al("son_fiyat_kontrol"),
        "son_sec_kontrol": m.durum_al("son_sec_kontrol"),
        "son_degerleme": m.durum_al("son_degerleme"),
        "son_yayin": m.durum_al("son_yayin"),
        "isci_nabiz": m.durum_al("isci_nabiz"),
        "enflasyon": m.durum_al("enflasyon"),
        "sirket_sayisi": s.tek("SELECT COUNT(*) n FROM degerleme")["n"],
        "alim_bolgesi": s.tek("SELECT COUNT(*) n FROM degerleme WHERE x > 0 AND y > 0 AND spekulatif = 0")["n"],
        "evren_sayisi": s.tek("SELECT COUNT(*) n FROM sirket WHERE borsa IN ('NYSE','Nasdaq')")["n"],
        "su_an": m.su_an,
        "anahtarlar": {} if site else {
            k: bool(__import__("terazi.ayar", fromlist=["x"]).gizli(k)) for k in ("MASSIVE_API_KEY", "FRED_API_KEY", "GITHUB_TOKEN")},
    }
    return d


def harita(m, site=False) -> dict:
    s = m.s
    rows = s.sorgu(
        "SELECT d.*, s.ad, s.sektor, s.website, s.son_beyan_tarihi, i.alim_usd, i.satim_usd "
        "FROM degerleme d JOIN sirket s ON s.cik=d.cik LEFT JOIN insider i ON i.cik=d.cik")
    # hareket izleri: son 120 günde haftalık noktalar
    kesim = (date.today() - timedelta(days=120)).isoformat()
    izler: dict[int, list] = {}
    for r in s.sorgu("SELECT cik, tarih, x, y FROM degerleme_gecmis WHERE tarih >= ? ORDER BY tarih", (kesim,)):
        izler.setdefault(r["cik"], []).append((r["tarih"], r["x"], r["y"]))
    yeni_firsat = {r["cik"] for r in s.sorgu(
        "SELECT DISTINCT cik FROM degerleme_gecmis WHERE sinyal='AL' AND tarih >= ?",
        ((date.today() - timedelta(days=7)).isoformat(),))}
    onceden_al = {r["cik"] for r in s.sorgu(
        "SELECT DISTINCT cik FROM degerleme_gecmis WHERE sinyal='AL' AND tarih < ? AND tarih >= ?",
        ((date.today() - timedelta(days=7)).isoformat(), (date.today() - timedelta(days=60)).isoformat()))}
    pf = set() if site else set(m.portfoy_pozisyonlari())
    izleme = set() if site else {r["ticker"] for r in s.sorgu("SELECT ticker FROM izleme")}
    otuz = (date.today() - timedelta(days=30)).isoformat()
    ai = ai_isaretler(m)
    noktalar = []
    for r in rows:
        bay = _j(r["bayraklar"], [])
        iz = izler.get(r["cik"], [])
        haftalik = [p for i, p in enumerate(iz) if i % 5 == 0 or i == len(iz) - 1]
        net_ins = (r["alim_usd"] or 0) - (r["satim_usd"] or 0)
        n = {
            "t": r["ticker"], "a": r["ad"], "s": r["sektor"] or "Diğer", "x": _yuvarla(r["x"], 3), "y": _yuvarla(r["y"], 3),
            "m": _yuvarla(r["piyasa_degeri"], 0), "g": r["sinyal"], "k": len(bay), "tur": r["deger_turu"],
            "sp": r["spekulatif"], "i": _yuvarla(r["iskonto"], 3), "f": _yuvarla(r["fiyat"], 2),
            "ins": 1 if net_ins > 0 else (-1 if net_ins < 0 else 0),
            "b30": 1 if (r["son_beyan_tarihi"] or "") >= otuz else 0,
            "f7": 1 if (r["cik"] in yeni_firsat and r["cik"] not in onceden_al) else 0,
            "lg": _logo_uzanti(r["ticker"]),
            "iz": [[_yuvarla(x, 3), _yuvarla(y, 3)] for _, x, y in haftalik[-12:]] if len(haftalik) > 1 else [],
            "dt": 1 if _temettu_var(r) else 0,
            **ai.get(r["cik"], {}),          # mo: moat, kr: karne kovası, r: tanıtım notu var
        }
        if not site:
            n["pf"] = 1 if r["ticker"] in pf else 0
            n["iz_l"] = 1 if r["ticker"] in izleme else 0
        noktalar.append(n)
    return {"tarih": m.durum_al("son_degerleme"), "fiyat_tarihi": m.durum_al("son_fiyat_kontrol"),
            "noktalar": noktalar, "hedef_reel": m.ayarlar()["degerleme"]["hedef_reel_getiri"]}


def _logo_uzanti(t) -> str:
    p = logo.yol(t)
    return p.suffix.lstrip(".") if p else ""


def _temettu_var(r) -> bool:
    c = _j(r["carpanlar"], {})
    return bool(c.get("dagitim"))


def firsatlar(m, tur="firsat", limit=100, site=False) -> list[dict]:
    if tur == "firsat":
        sql = ("SELECT d.*, s.ad, s.sektor FROM degerleme d JOIN sirket s ON s.cik=d.cik "
               "WHERE d.x > 0 AND d.y > 0 AND d.spekulatif=0 ORDER BY (d.x + d.y) DESC LIMIT ?")
    else:
        sql = ("SELECT d.*, s.ad, s.sektor FROM degerleme d JOIN sirket s ON s.cik=d.cik "
               "WHERE d.x < 0 OR d.sinyal='SAT' ORDER BY (d.x + d.y) ASC LIMIT ?")
    sonuc = []
    for i, r in enumerate(m.s.sorgu(sql, (limit,))):
        sonuc.append({"sira": i + 1, "t": r["ticker"], "a": r["ad"], "s": r["sektor"], "x": _yuvarla(r["x"], 3),
                      "y": _yuvarla(r["y"], 3), "skor": _yuvarla((r["x"] + r["y"]) / 2, 3), "g": r["sinyal"],
                      "i": _yuvarla(r["iskonto"], 3), "f": r["fiyat"], "baz": _yuvarla(r["baz"], 2),
                      "bayrak": [b["metin"] for b in _j(r["bayraklar"], [])]})
    return sonuc


def bildirimler(m, gun=3, site=False) -> list[dict]:
    kesim = (date.today() - timedelta(days=gun)).isoformat()
    kosul = " AND tur != 'portfoy'" if site else ""
    return m.s.sorgu(f"SELECT tarih, tur, baslik, metin, ticker FROM bildirim WHERE tarih >= ?{kosul} "
                     "ORDER BY tarih DESC LIMIT 50", (kesim,))


def ara(m, q: str) -> list[dict]:
    q = (q or "").strip().upper()
    if not q:
        return []
    return m.s.sorgu("SELECT s.ticker t, s.ad a, s.sektor s, d.sinyal g FROM sirket s LEFT JOIN degerleme d ON d.cik=s.cik "
                     "WHERE s.borsa IN ('NYSE','Nasdaq') AND (s.ticker LIKE ? OR UPPER(s.ad) LIKE ?) "
                     "ORDER BY (s.ticker = ?) DESC, d.piyasa_degeri DESC LIMIT 15", (q + "%", "%" + q + "%", q))


# ---------------------------------------------------------------------------
def _sirket(m, ticker):
    return m.s.tek("SELECT * FROM sirket WHERE ticker=?", (ticker.upper(),))


def sirket_detay(m, ticker: str, site=False) -> dict | None:
    srk = _sirket(m, ticker)
    if not srk:
        return None
    d = m.s.tek("SELECT * FROM degerleme WHERE cik=?", (srk["cik"],))
    satirlar, denetci = sec.sirket_verisi(srk["cik"])
    sr = metrik.seriler(satirlar) if satirlar else {}
    fiyat_son = m.s.tek("SELECT * FROM fiyat_son WHERE ticker=?", (srk["ticker"],))
    sonuc = {
        "t": srk["ticker"], "a": srk["ad"], "borsa": srk["borsa"], "sektor": srk["sektor"], "sic": srk["sic"],
        "deger_turu": srk["deger_turu"], "website": srk["website"], "son_beyan": srk["son_beyan_tarihi"],
        "son_beyan_formu": srk["son_beyan_formu"], "filtre_neden": srk["filtre_neden"], "cik": srk["cik"],
        "logo": _logo_uzanti(srk["ticker"]),
    }
    if fiyat_son:
        h = (fiyat_son["kapanis"] / fiyat_son["hafta_once"] - 1) if fiyat_son.get("hafta_once") else None
        sonuc["fiyat"] = {"son": fiyat_son["kapanis"], "tarih": fiyat_son["tarih"], "haftalik": _yuvarla(h)}
    if d:
        ac = _j(d["aciklama"], {})
        bil = _j(d["bilesenler"], {})
        adlar = {"saglamlik": "Finansal sağlamlık", "kar_kalitesi": "Kâr kalitesi", "istikrar": "İstikrar",
                 "yonetim": "Yönetim", "belirsizlik": "Belirsizlik", "piyasa": "Piyasa"}
        sonuc["deger"] = {
            "kotu": _yuvarla(d["kotu"], 2), "baz": _yuvarla(d["baz"], 2), "iyi": _yuvarla(d["iyi"], 2),
            "iskonto": _yuvarla(d["iskonto"]), "beklenen_reel": _yuvarla(d["beklenen_reel"]), "y": _yuvarla(d["y"], 3),
            "guvenlik": _yuvarla(d["guvenlik"], 3), "ima_buyume": _yuvarla(d["ima_buyume"]), "sinyal": d["sinyal"],
            "spekulatif": d["spekulatif"], "piyasa_degeri": d["piyasa_degeri"], "veri_tarihi": d["veri_tarihi"],
            "varsayim": {k: _yuvarla(ac.get(k)) for k in ("buyume", "fcf_marji", "r", "g_t", "enflasyon")},
            "carpan_degeri": _yuvarla(ac.get("carpan_degeri"), 2), "notlar": ac.get("notlar", []),
        }
        sonuc["skor"] = [{"kod": k, "ad": adlar.get(k, k), "deger": _yuvarla(v, 3)} for k, v in bil.items()]
        sonuc["bayraklar"] = _j(d["bayraklar"], [])
        sonuc["carpanlar"] = _j(d["carpanlar"], {})
    if sr and d:
        sonuc["donemsel"] = donemsel_degisim(m, srk, sr, d)
    ins = m.s.tek("SELECT * FROM insider WHERE cik=?", (srk["cik"],))
    sonuc["insider"] = ins and {k: ins[k] for k in ("alim_usd", "satim_usd", "alim_islem", "satim_islem", "alici_sayisi", "son_islem")}
    sonuc["insider_islemler"] = m.s.sorgu(
        "SELECT tarih, kisi, unvan, kod, adet, fiyat, deger FROM insider_islem WHERE cik=? ORDER BY tarih DESC LIMIT 12",
        (srk["cik"],))
    sonuc["beyanlar"] = m.s.sorgu(
        "SELECT form, filed, items, accn FROM beyan WHERE cik=? AND form NOT LIKE 'SC%' ORDER BY filed DESC LIMIT 10",
        (srk["cik"],))
    if not site:
        sonuc["portfoyde"] = srk["ticker"] in m.portfoy_pozisyonlari()
        sonuc["izlemede"] = bool(m.s.tek("SELECT 1 FROM izleme WHERE ticker=?", (srk["ticker"],)))
    return sonuc


DONEMLER = [("1 hafta", 7), ("1 ay", 30), ("3 ay", 91), ("6 ay", 182), ("1 yıl", 365), ("3 yıl", 1095), ("5 yıl", 1826)]


def donemsel_degisim(m, srk, sr, d) -> list[dict]:
    """Fiyat değişimi ile değer tahminindeki değişim yan yana (değer: point-in-time yeniden hesap)."""
    a = m.ayarlar()
    enf = (m.durum_al("enflasyon") or {}).get("deger", a["degerleme"]["enflasyon_elle"])
    gecmis = piyasa.fiyat_gecmisi(srk["ticker"], 1900)
    satirlar, _ = sec.sirket_verisi(srk["cik"])
    sonuc = []
    for ad, gun in DONEMLER:
        hedef = (date.today() - timedelta(days=gun)).isoformat()
        p_eski = next((p for t, p in reversed(gecmis) if t <= hedef), None) if gecmis else None
        fiyat_deg = (d["fiyat"] / p_eski - 1) if (p_eski and d["fiyat"]) else None
        if gecmis and gecmis[0][0] > hedef:
            fiyat_deg = None
        sr_eski = metrik.seriler(satirlar, kesim=hedef)
        dg_eski = degerleme.hesapla(sr_eski, None, a, enf, d["deger_turu"] or "Normal") if sr_eski else {}
        baz_eski = dg_eski.get("baz")
        deger_deg = (d["baz"] / baz_eski - 1) if (baz_eski and d["baz"]) else None
        sonuc.append({"ad": ad, "fiyat": _yuvarla(fiyat_deg), "deger": _yuvarla(deger_deg)})
    return sonuc


def finansal(m, ticker: str, siklik="yillik") -> dict | None:
    srk = _sirket(m, ticker)
    if not srk:
        return None
    satirlar, _ = sec.sirket_verisi(srk["cik"])
    if not satirlar:
        return {"grafikler": [], "karsilastirmalar": []}
    sr = metrik.seriler(satirlar)
    t = metrik.turetilmis(sr, siklik)
    tanim = [("gelir", "Gelir", "$"), ("favok", "FAVÖK", "$"), ("sna", "Serbest nakit akışı", "$"),
             ("hbk", "Hisse başı kazanç", "$/h"), ("net_marj", "Net marj", "%"), ("hisse_sayisi", "Hisse sayısı", "adet"),
             ("net_borc", "Net borç", "$"), ("roic", "ROIC", "%"), ("hissedara_donen", "Hissedara dönen nakit", "$")]
    grafikler = [{"kod": k, "ad": ad, "birim": b,
                  "veri": [{"d": p["donem"], "v": _yuvarla(p["deger"], 6), "t": p["turetilmis"]} for p in t.get(k, [])]}
                 for k, ad, b in tanim]
    d = m.s.tek("SELECT aciklama FROM degerleme WHERE cik=?", (srk["cik"],))
    r = (_j(d["aciklama"], {}) if d else {}).get("r") or 0.09
    kars = skor.karsilastirmalar(sr, siklik, r)
    for k in kars:
        k["veri"] = [{"d": x["donem"], "a": _yuvarla(x["a"], 6), "b": _yuvarla(x["b"], 6)} for x in k["veri"]]
    return {"grafikler": grafikler, "karsilastirmalar": kars, "siklik": siklik}


def segment(m, ticker: str, siklik="yillik", eksen="urun") -> dict | None:
    srk = _sirket(m, ticker)
    if not srk:
        return None
    satirlar = veri_setleri.segment_oku(srk["cik"])
    sonuc = {"eksenler": {}}
    for e in ("urun", "faaliyet", "cografya"):
        s = veri_setleri.segment_serisi(satirlar, e, siklik)
        sonuc["eksenler"][e] = s
    s = sonuc["eksenler"].get(eksen) or {"donemler": [], "kalemler": []}
    sonuc["yorum"] = segment_yorumu(s, siklik)
    return sonuc


def segment_yorumu(s: dict, siklik: str) -> str:
    """Algoritmanın tek cümlelik yorumu: hangi kalemin payı büyüyor?"""
    don = s["donemler"]
    if len(don) < 2 or not s["kalemler"]:
        return "Segment verisi henüz yok ya da tek dönemlik (segment verisi arka planda indiriliyor)."
    son = don[-1]
    ilk = don[max(0, len(don) - (6 if siklik == "yillik" else 9))]

    def pay(d):
        toplam = sum(k["degerler"].get(d, 0) for k in s["kalemler"])
        return {k["ad"]: (k["degerler"].get(d, 0) / toplam if toplam else 0) for k in s["kalemler"]}
    p0, p1 = pay(ilk), pay(son)
    fark = sorted(((p1[a] - p0.get(a, 0), a) for a in p1), reverse=True)
    if not fark or abs(fark[0][0]) < 0.03:
        return f"{ilk}–{son} arasında gelir karışımı büyük ölçüde aynı kaldı."
    art, ad = fark[0]
    marj = next((k["marj"] for k in s["kalemler"] if k["ad"] == ad), {})
    ek = ""
    if marj.get(son) is not None:
        diger = [k["marj"].get(son) for k in s["kalemler"] if k["ad"] != ad and k["marj"].get(son) is not None]
        if diger and marj[son] > max(diger):
            ek = ": gelir karışımı daha kârlı tarafa kayıyor"
    return f"{ad} kaleminin payı {ilk}'den {son}'e %{round(p0.get(ad, 0) * 100)}'ten %{round(p1[ad] * 100)}'e çıktı{ek}."


def fiyat_deger_bandi(m, ticker: str) -> dict | None:
    """Son 2 yıl: fiyat çizgisi ve point-in-time değer aralığı (ayda bir)."""
    srk = _sirket(m, ticker)
    if not srk:
        return None
    d = m.s.tek("SELECT * FROM degerleme WHERE cik=?", (srk["cik"],))
    gecmis = piyasa.fiyat_gecmisi(srk["ticker"], 760)
    satirlar, _ = sec.sirket_verisi(srk["cik"])
    a = m.ayarlar()
    enf = (m.durum_al("enflasyon") or {}).get("deger", a["degerleme"]["enflasyon_elle"])
    band = []
    for ay in range(24, -1, -1):
        t = (date.today() - timedelta(days=ay * 30.4)).isoformat()
        sr = metrik.seriler(satirlar, kesim=t) if satirlar else {}
        if not sr:
            continue
        dg = degerleme.hesapla(sr, None, a, enf, (d or {}).get("deger_turu") or "Normal")
        if dg.get("baz"):
            band.append({"d": t, "kotu": _yuvarla(dg["kotu"], 2), "baz": _yuvarla(dg["baz"], 2), "iyi": _yuvarla(dg["iyi"], 2)})
    fiyat = [{"d": t, "v": p} for t, p in gecmis[::3]]
    yorum = ""
    if band and fiyat:
        son_f = fiyat[-1]["v"]
        b = band[-1]
        if son_f < b["kotu"]:
            yorum = "Fiyat, değer aralığının altında."
        elif son_f > b["iyi"]:
            yorum = "Fiyat, değer aralığının üstünde."
        else:
            yorum = "Fiyat, değer aralığının içinde."
        if len(band) > 6 and band[0]["baz"]:
            yon = band[-1]["baz"] / band[0]["baz"] - 1
            yorum += f" Değer tahmini 2 yılda %{round(yon * 100)} {'yükseldi' if yon >= 0 else 'düştü'}."
    return {"fiyat": fiyat, "band": band, "yorum": yorum}


def makro(m) -> dict:
    sonuc = {}
    for seri, ad in piyasa.FRED_SERILERI.items():
        rows = m.s.sorgu("SELECT tarih, deger FROM makro WHERE seri=? ORDER BY tarih DESC LIMIT 1", (seri,))
        if rows:
            sonuc[seri] = {"ad": ad, **rows[0]}
    alt = m.s.tek("SELECT * FROM altin ORDER BY tarih DESC LIMIT 1")
    sonuc["altin"] = alt and {"tarih": alt["tarih"], "ons": alt["ons_usd"], "gram": alt["gram_usd"]}
    sonuc["enflasyon"] = m.durum_al("enflasyon")
    return sonuc


def isler(m) -> dict:
    s = m.s
    turler = s.sorgu("SELECT tur, baslik, durum, COUNT(*) n FROM is_kuyrugu GROUP BY tur, durum")
    ozet: dict[str, dict] = {}
    for r in turler:
        o = ozet.setdefault(r["tur"], {"tur": r["tur"], "bitti": 0, "toplam": 0, "hata": 0})
        o["toplam"] += r["n"]
        if r["durum"] == "bitti":
            o["bitti"] += r["n"]
        if r["durum"] == "hata":
            o["hata"] += r["n"]
    siradaki = s.sorgu("SELECT id, tur, baslik, oncelik, model_gerekli, created_at FROM is_kuyrugu "
                       "WHERE durum='bekliyor' ORDER BY oncelik, id LIMIT 25")
    calisan = s.sorgu("SELECT id, tur, baslik, ilerleme, mesaj, basladi FROM is_kuyrugu WHERE durum='calisiyor'")
    son = s.sorgu("SELECT tur, baslik, durum, mesaj, bitti FROM is_kuyrugu WHERE durum IN ('bitti','hata') "
                  "ORDER BY bitti DESC LIMIT 20")
    return {"durum": durum(m), "turler": sorted(ozet.values(), key=lambda x: x["tur"]),
            "siradaki": siradaki, "calisan": calisan, "son": son,
            "ilk_okuma": ilk_okuma(m)}


# ---------------------------------------------------------------------------
def portfoy(m) -> dict:
    """Yalnızca yerel. USD ve gram altın bazında."""
    s = m.s
    islemler = s.sorgu("SELECT * FROM portfoy_islem ORDER BY tarih DESC, created_at DESC")
    poz: dict[str, dict] = {}
    altin_son = s.tek("SELECT gram_usd FROM altin ORDER BY tarih DESC LIMIT 1")
    gram = altin_son["gram_usd"] if altin_son else None
    for r in sorted(islemler, key=lambda x: (x["tarih"], x["created_at"])):
        p = poz.setdefault(r["ticker"], {"ticker": r["ticker"], "adet": 0.0, "maliyet": 0.0, "maliyet_gram": 0.0})
        if r["tur"] == "al":
            p["adet"] += r["adet"]
            p["maliyet"] += r["adet"] * r["fiyat_usd"]
            if r["gram_altin_usd"]:
                p["maliyet_gram"] += r["adet"] * r["fiyat_usd"] / r["gram_altin_usd"]
        else:
            if p["adet"] > 0:
                oran = min(1.0, r["adet"] / p["adet"])
                p["maliyet"] *= (1 - oran)
                p["maliyet_gram"] *= (1 - oran)
            p["adet"] -= r["adet"]
    satirlar = []
    toplam, toplam_maliyet, toplam_maliyet_g = 0.0, 0.0, 0.0
    for t, p in poz.items():
        if p["adet"] <= 1e-9:
            continue
        f = s.tek("SELECT kapanis FROM fiyat_son WHERE ticker=?", (t,))
        d = s.tek("SELECT sinyal, guvenlik, iskonto, baz FROM degerleme WHERE ticker=?", (t,))
        deger = p["adet"] * f["kapanis"] if f else None
        satirlar.append({**p, "fiyat": f and f["kapanis"], "deger": deger, "sinyal": d and d["sinyal"],
                         "guvenlik": d and d["guvenlik"], "iskonto": d and d["iskonto"], "baz": d and d["baz"],
                         "deger_gram": (deger / gram) if (deger and gram) else None})
        if deger:
            toplam += deger
            toplam_maliyet += p["maliyet"]
            toplam_maliyet_g += p["maliyet_gram"]
    return {"pozisyonlar": satirlar, "islemler": islemler, "toplam_usd": toplam, "maliyet_usd": toplam_maliyet,
            "gram_altin_usd": gram, "toplam_gram": (toplam / gram) if gram else None, "maliyet_gram": toplam_maliyet_g}


# ---------------------------------------------------------------------------
# Aşama 2: yerel AI
def _ai_tablo_var(m) -> bool:
    return bool(m.s.tek("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_belge'"))


ORT_BELGE_SIRKET = 22          # ölçüm gelene kadar: 3 yılda ~3 10-K + 9 10-Q + 10 bülten


def ilk_okuma(m) -> dict:
    """İlk geriye dönük okumanın ilerlemesi, hızı ve tahmini bitişi."""
    if not _ai_tablo_var(m):
        return {"durum": "hazır değil"}
    s = m.s
    plan = m.durum_al("ai_ilk_okuma") or {}
    belge = {r["durum"]: r["n"] for r in s.sorgu("SELECT durum, COUNT(*) n FROM ai_belge GROUP BY durum")}
    okundu, bekleyen = belge.get("okundu", 0), belge.get("bekliyor", 0)
    biten_sirket = s.tek("SELECT COUNT(*) n FROM ai_profil p WHERE NOT EXISTS "
                         "(SELECT 1 FROM ai_belge b WHERE b.cik=p.cik AND b.durum='bekliyor')")["n"]
    planli_sirket = s.tek("SELECT COUNT(DISTINCT cik) n FROM ai_belge")["n"]
    # Hareket göstergesi (karar 106): sayaçlar yalnızca belge okununca değişir; profil ve büyüme türü işleri sayılmaz
    from datetime import datetime as _dt, timedelta as _tdl, timezone as _tz
    bir_saat = (_dt.now(_tz.utc) - _tdl(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    son_saat_belge = s.tek("SELECT COUNT(*) n FROM ai_belge WHERE durum='okundu' AND okundu_at >= ?", (bir_saat,))["n"]
    son_belge_at = (s.tek("SELECT MAX(okundu_at) t FROM ai_belge WHERE durum='okundu'") or {}).get("t")
    toplam_sirket = plan.get("sirket") or s.tek("SELECT COUNT(*) n FROM degerleme")["n"]
    son = s.sorgu("SELECT sure, girdi_token, cikti_token FROM ai_belge WHERE durum='okundu' AND sure > 0 "
                  "ORDER BY okundu_at DESC LIMIT 300")
    olcum = m.durum_al("ai_olcum_son") or {}
    if son:
        sn_belge = sum(r["sure"] for r in son) / len(son)
        tok_sn = sum((r["girdi_token"] or 0) + (r["cikti_token"] or 0) for r in son) / max(1e-9, sum(r["sure"] for r in son))
        kaynak = f"son {len(son)} belgenin ölçümü"
    elif olcum.get("notlar"):
        n = json.loads(olcum["notlar"])
        # ölçüm 10-Q'su (~10k token); ortalama belge ~9k token varsayılır
        sn_belge = n.get("belge_sure") or 0
        tok_sn = olcum.get("toplam_hiz") or 0
        kaynak = "hız ölçümü (AAPL 10-Q)"
    else:
        sn_belge, tok_sn, kaynak = None, None, "henüz ölçüm yok"
    profiller = m.durum_al("ai_profil_sureler") or []
    sn_profil = (sum(profiller) / len(profiller)) if profiller else (sn_belge * 1.6 if sn_belge else None)
    belge_sirket = ((okundu + belge.get("atlandi", 0) + bekleyen) / planli_sirket) if planli_sirket >= 20 else ORT_BELGE_SIRKET
    planlanmamis = max(0, toplam_sirket - planli_sirket)
    kalan_belge = bekleyen + planlanmamis * belge_sirket
    kalan_profil = max(0, toplam_sirket - s.tek("SELECT COUNT(*) n FROM ai_profil")["n"])
    kalan_sn = (kalan_belge * sn_belge + kalan_profil * (sn_profil or 0)) if sn_belge else None
    toplam_belge = okundu + belge.get("atlandi", 0) + kalan_belge
    su_an = getattr(getattr(m, "ai", None), "su_an", None)
    return {
        "planlandi": plan.get("planlandi"), "toplam_sirket": toplam_sirket, "biten_sirket": biten_sirket,
        "baslanan_sirket": planli_sirket, "son_saat_belge": son_saat_belge, "son_belge_at": son_belge_at,
        "aday": plan.get("aday"), "belge": belge, "okundu": okundu, "kalan_belge": round(kalan_belge),
        "yuzde": (okundu + belge.get("atlandi", 0)) / toplam_belge if toplam_belge else 0,
        "sn_belge": _yuvarla(sn_belge, 1), "token_sn": _yuvarla(tok_sn, 1), "hiz_kaynagi": kaynak,
        "kalan_saat": _yuvarla(kalan_sn / 3600, 1) if kalan_sn else None,
        "belge_saat": _yuvarla(3600 / sn_belge, 1) if sn_belge else None,
        "su_an": su_an, "olcum": olcum or None, "model_acik": m.model_acik,
        "test": m.durum_al("ai_test_son"),
    }


def _karne_kovasi(oran):
    if oran is None:
        return None
    return "iyi" if oran >= 0.7 else ("orta" if oran >= 0.45 else "zayif")


def ai_isaretler(m) -> dict[int, dict]:
    """Harita filtreleri için: moat, karne kovası, tanıtım notu var mı."""
    if not _ai_tablo_var(m):
        return {}
    d: dict[int, dict] = {}
    for r in m.s.sorgu("SELECT cik, moat FROM ai_profil"):
        d.setdefault(r["cik"], {})["mo"] = r["moat"]
    for r in m.s.sorgu("SELECT cik, oran FROM ai_karne WHERE olculen >= 3"):
        d.setdefault(r["cik"], {})["kr"] = _karne_kovasi(r["oran"])
    for r in m.s.sorgu("SELECT cik FROM ai_not"):
        d.setdefault(r["cik"], {})["r"] = 1
    return d


def sirket_ai(m, ticker: str) -> dict | None:
    """Şirket detayındaki AI bölümleri: model notu, yönetim karnesi, profil, haberler, 'Sebebini araştır'."""
    srk = _sirket(m, ticker)
    if not srk or not _ai_tablo_var(m):
        return None
    s, cik = m.s, srk["cik"]
    prof = s.tek("SELECT accn, filed, moat, ceo, ceo_baslangic, sonuc FROM ai_profil WHERE cik=?", (cik,))
    karne = s.tek("SELECT olculen, tutan, asan, kacan, oran, skor, ozet, updated_at FROM ai_karne WHERE cik=?", (cik,))
    hedefler = s.sorgu("SELECT filed, metrik, aciklama, mali_yil, ceyrek, alt, ust, birim, alinti, donem, gerceklesen, sonuc, sapma "
                       "FROM ai_hedef WHERE cik=? ORDER BY filed DESC LIMIT 60", (cik,))
    okumalar = []
    for r in s.sorgu("SELECT accn, form, filed, ton, sonuc FROM ai_okuma WHERE cik=? ORDER BY filed DESC LIMIT 8", (cik,)):
        o = _j(r["sonuc"], {})
        okumalar.append({"accn": r["accn"], "form": r["form"], "filed": r["filed"], "ton": r["ton"], "ozet": o.get("ozet"),
                         "hedefler": o.get("hedefler", []), "yeni_riskler": o.get("yeni_riskler", []),
                         "beyanlar": o.get("beyanlar", []), "dikkat": o.get("dikkat", [])})
    belgeler = {r["durum"]: r["n"] for r in s.sorgu("SELECT durum, COUNT(*) n FROM ai_belge WHERE cik=? GROUP BY durum", (cik,))}
    from .ai.haber import ilgili_mi
    haberler = [h for h in s.sorgu("SELECT tarih, baslik, url, kaynak, onem, ton, ozet FROM haber WHERE cik=? "
                                   "AND (ilgili IS NULL OR ilgili=1) ORDER BY tarih DESC LIMIT 60", (cik,))
                if ilgili_mi(srk["ad"], srk["ticker"], h["baslik"])][:12]
    notu = s.tek("SELECT kelime, updated_at FROM ai_not WHERE cik=?", (cik,))
    bekleyen = {r["tur"]: r["durum"] for r in s.sorgu(
        "SELECT tur, durum FROM is_kuyrugu WHERE durum IN ('bekliyor','calisiyor') AND tur IN ('ai_not','ai_sebep','ai_sirket') "
        "AND yuk LIKE ?", (f'%"cik": {cik}%',))}
    return {
        "cik": cik, "profil": prof and {**{k: prof[k] for k in ("filed", "moat", "ceo", "ceo_baslangic")}, **_j(prof["sonuc"], {})},
        "karne": karne, "hedefler": hedefler, "okumalar": okumalar, "belgeler": belgeler, "haberler": haberler,
        "haber_ozet": m.durum_al(f"haber_ozet:{cik}"), "sebep": m.durum_al(f"sebep:{cik}"),
        "not": notu, "bekleyen": bekleyen, "model_acik": m.model_acik,
    }


def tanitim_notu(m, ticker: str) -> dict | None:
    srk = _sirket(m, ticker)
    if not srk or not _ai_tablo_var(m):
        return None
    r = m.s.tek("SELECT ticker, metin, kaynaklar, kelime, model, sure, updated_at FROM ai_not WHERE cik=?", (srk["cik"],))
    if not r:
        return {"t": srk["ticker"], "a": srk["ad"], "yok": True}
    return {"t": srk["ticker"], "a": srk["ad"], "sektor": srk["sektor"], "metin": r["metin"],
            "kaynaklar": _j(r["kaynaklar"], []), "kelime": r["kelime"], "model": r["model"], "tarih": r["updated_at"]}


def sohbet(m, oturum: str) -> dict:
    mesajlar = m.s.sorgu("SELECT rol, metin, ticker, created_at FROM ai_sohbet WHERE oturum=? ORDER BY created_at, id", (oturum,))
    bekliyor = bool(m.s.tek("SELECT 1 FROM is_kuyrugu WHERE tur='ai_sohbet' AND durum IN ('bekliyor','calisiyor') AND yuk LIKE ?",
                            (f'%"{oturum}"%',)))
    return {"oturum": oturum, "mesajlar": mesajlar, "bekliyor": bekliyor, "model_acik": m.model_acik}


def raporlar(m) -> list[dict]:
    if not _ai_tablo_var(m):
        return []
    return m.s.sorgu("SELECT n.ticker t, s.ad a, s.sektor s, n.kelime, n.updated_at tarih FROM ai_not n "
                     "JOIN sirket s ON s.cik=n.cik ORDER BY n.updated_at DESC LIMIT 500")


# ---------------------------------------------------------------------------
# Kaynak (karar 107): her seri değerinin XBRL kavramı, beyanı ve SEC doğrulama bağlantıları. MCP'nin doğrulama
# araçları bunu kullanır.
def kaynak(m, ticker: str, metrik_adi: str, siklik: str = "yillik", son: int = 12) -> dict | None:
    srk = _sirket(m, ticker)
    if not srk:
        return None
    if metrik_adi not in metrik.KAVRAMLAR:
        return {"hata": "bilinmeyen metrik", "metrikler": list(metrik.KAVRAMLAR)}
    cik = srk["cik"]
    satirlar, _ = sec.sirket_verisi(cik)
    meta = {}
    try:
        mp = sec.meta_yolu(cik)
        if mp.exists():
            meta = json.loads(mp.read_text(encoding="utf-8"))
    except Exception:
        meta = {}
    taks = {k: t for t, k in metrik.KAVRAMLAR[metrik_adi][1]}
    for k in metrik.IFRS_KAVRAMLAR.get(metrik_adi, []):
        taks.setdefault(k, "ifrs-full")
    sr = metrik.seriler(satirlar)
    seri = (sr.get(metrik_adi) or {}).get(siklik) or []
    aday = [r for r in satirlar if r["metrik"] == metrik_adi]
    noktalar = []
    for p in seri[-son:]:
        es = [r for r in aday if r["bitis"] == p["bitis"] and abs((r["deger"] or 0) - p["deger"]) <= 1e-6 * max(1.0, abs(p["deger"]))]
        es.sort(key=lambda r: (r["oncelik"], r["beyan"]), reverse=False)
        secilen = None
        if es:
            en_iyi = min(r["oncelik"] for r in es)
            secilen = max((r for r in es if r["oncelik"] == en_iyi), key=lambda r: r["beyan"])
        n = {"donem": p["donem"], "bitis": p["bitis"], "deger": p["deger"], "turetilmis": p.get("turetilmis", False),
             "ilk_beyan": p.get("ilk_beyan")}
        if secilen:
            accn = secilen["accn"]
            t = taks.get(secilen["kavram"], "us-gaap" if secilen["kavram"] not in ("EntityCommonStockSharesOutstanding",) else "dei")
            n.update({"kavram": secilen["kavram"], "taksonomi": t, "accn": accn, "form": secilen["form"],
                      "beyan": secilen["beyan"], "baslangic": secilen.get("baslangic"), "fy": secilen.get("fy"),
                      "fp": secilen.get("fp"), "frame": secilen.get("frame"),
                      "beyan_url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{accn}-index.htm" if accn else None,
                      "kavram_url": f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/{t}/{secilen['kavram']}.json"})
        elif p.get("turetilmis"):
            n["not"] = "türetilmiş değer (ör. Ç4 = yıllık − ilk üç çeyrek); doğrudan bir beyanda yok"
        noktalar.append(n)
    return {"ticker": srk["ticker"], "cik": cik, "metrik": metrik_adi, "siklik": siklik,
            "para_birimi": meta.get("pb") or "USD", "adr_orani": meta.get("adr"),
            "gelir_kavrami": meta.get("gelir_kavrami"), "meta": {k: v for k, v in meta.items() if k not in ("kavramlar",)},
            "not": ("Değerler dolara çevrilmiş olabilir (para_birimi USD değilse SEC'teki ham değer yerel para birimindedir); "
                    "hisse sayıları ve HBK ADR oranına göre düzeltilmiş olabilir."),
            "noktalar": noktalar}

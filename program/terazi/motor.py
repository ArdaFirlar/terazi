"""İşçinin çekirdeği: iş türleri, değerleme turu, bildirimler, model anahtarı.

Tek bir arka plan iş parçacığı kuyruktan iş alır (öncelik sırasıyla). Zamanlayıcı
düzenli işleri kuyruğa ekler. API ve tepsi simgesi bu sınıfın durumunu okur.
"""
from __future__ import annotations

import json
import logging
import os
import re
import statistics as st
import subprocess
import threading
import time
import traceback
from datetime import date, datetime, timedelta, timezone

from . import ag, ayar, degerleme, kuyruk as kq, metrik, skor, ulid
from .store import LocalStore, simdi
from .toplayici import piyasa, sec, veri_setleri

log = logging.getLogger("terazi.motor")

KURULUM_ADIMLARI = [
    ("sec_tickers", "SEC ticker listesi"),
    ("sec_toplu_submissions", "SEC toplu indirme: submissions (~1,6 GB)"),
    ("sec_toplu_facts", "SEC toplu indirme: companyfacts (~1,4 GB)"),
    ("fred", "FRED makro verileri"),
    ("altin", "Altın fiyatı"),
    ("fiyat_gunluk", "Son işlem gününün fiyatları"),
    ("degerle_hepsi", "Tüm şirketleri değerle"),
    ("site_yayinla", "GitHub Pages yayını"),
    ("insider_toplu", "Form 4: son 12 ayın insider işlemleri"),
    ("fiyat_gecmis", "2 yıllık fiyat geçmişi (Massive, dakikada 5 istek)"),
    ("fsnds_hepsi", "Segment verisi: 2009'dan bugüne (~30 GB indirme)"),
    ("logo_hepsi", "Logolar (şirket sitelerinden)"),
]


class Motor:
    def __init__(self):
        self.veri = ayar.veri_klasoru()
        self.s = LocalStore(ayar.alt("terazi.sqlite"))
        self.q = kq.SqliteQueue(self.s)
        self.bildirim_cb = None          # tepsi: (baslik, metin) -> None
        self._dur = threading.Event()
        self._is_parcacigi = None
        self.su_an: dict | None = None
        self.model_proc: subprocess.Popen | None = None
        self._ctx_onbellek = None

    # ------------------------------------------------------------------ ayarlar
    def ayarlar(self) -> dict:
        kayitli = self.s.kv_al("ayar", "kullanici", {}) or {}
        return ayar.birlestir(ayar.VARSAYILAN, kayitli)

    def ayarlari_yaz(self, yeni: dict) -> dict:
        birlesik = ayar.birlestir(self.ayarlar(), yeni)
        self.s.kv_yaz("ayar", "kullanici", birlesik)
        return birlesik

    def durum_al(self, k, v=None):
        return self.s.kv_al("durum", k, v)

    def durum_yaz(self, k, v):
        self.s.kv_yaz("durum", k, v)

    @property
    def isci_acik(self) -> bool:
        return bool(self.durum_al("isci_acik", True))

    @property
    def model_acik(self) -> bool:
        return self.model_proc is not None and self.model_proc.poll() is None

    # ------------------------------------------------------------------ yaşam döngüsü
    def baslat(self):
        if not self.durum_al("kurulum_planlandi"):
            self.kurulum_planla()
        self._is_parcacigi = threading.Thread(target=self._dongu, name="isci", daemon=True)
        self._is_parcacigi.start()

    def durdur(self):
        self._dur.set()
        self.model_kapat()

    def kurulum_planla(self):
        for i, (tur, baslik) in enumerate(KURULUM_ADIMLARI):
            oncelik = 20 + i if tur not in ("fsnds_hepsi", "logo_hepsi", "fiyat_gecmis", "insider_toplu") else 60 + i
            self.q.ekle(tur, {}, oncelik, baslik, tekil=f"kurulum:{tur}")
        self.durum_yaz("kurulum_planlandi", simdi())

    def _dongu(self):
        while not self._dur.is_set():
            if not self.isci_acik:
                time.sleep(2)
                continue
            try:
                is_ = self.q.al(self.model_acik)
            except Exception:
                log.exception("kuyruk okunamadı")
                time.sleep(5)
                continue
            if not is_:
                time.sleep(3)
                continue
            self.su_an = {"id": is_["id"], "tur": is_["tur"], "baslik": is_["baslik"], "basladi": time.time()}
            log.info("iş başladı: %s %s", is_["tur"], is_["yuk"])
            try:
                mesaj = self.is_calistir(is_) or ""
                self.q.bitir(is_["id"], mesaj)
                log.info("iş bitti: %s %s", is_["tur"], mesaj)
            except piyasa.AnahtarYok as e:
                self.q.hata(is_["id"], str(e), tekrar=False)
                self.bildir("sistem", "Anahtar eksik", str(e) + " — gizli\\terazi.env dosyasına ekleyin.", tekrar_engel=str(e))
            except Exception as e:
                log.error("iş hatası %s: %s\n%s", is_["tur"], e, traceback.format_exc())
                self.q.hata(is_["id"], f"{type(e).__name__}: {e}")
            finally:
                self.su_an = None

    def ilerleme_fn(self, is_id):
        def f(oran, mesaj=""):
            self.q.ilerleme(is_id, oran, mesaj)
        return f

    # ------------------------------------------------------------------ işler
    def is_calistir(self, is_: dict) -> str:
        t = is_["tur"]
        y = is_["yuk"] or {}
        il = self.ilerleme_fn(is_["id"])
        a = self.ayarlar()
        if t == "sec_tickers":
            return f"{sec.ticker_listesi_guncelle(self.s)} şirket"
        if t == "sec_toplu_submissions":
            sec.toplu_indir("submissions", lambda x, top: il((x / top) * 0.7 if top else 0, f"indiriliyor {x >> 20} MB"))
            n = sec.submissions_isle(self.s, {r["cik"] for r in sec.evren(self.s, a)},
                                     lambda o, m: il(0.7 + o * 0.3, m))
            return f"{n} şirket bilgisi"
        if t == "sec_toplu_facts":
            sec.toplu_indir("facts", lambda x, top: il((x / top) * 0.6 if top else 0, f"indiriliyor {x >> 20} MB"))
            n = sec.facts_isle(self.s, {r["cik"] for r in sec.evren(self.s, a)}, lambda o, m: il(0.6 + o * 0.4, m))
            self.durum_yaz("son_toplu_facts", simdi())
            return f"{len(n)} şirketin finansalları"
        if t == "sec_gunluk":
            return self.sec_gunluk(il)
        if t == "sec_sirket":
            sec.sirket_guncelle(self.s, int(y["cik"]))
            self.q.ekle("degerle", {"cik": int(y["cik"])}, kq.ONCELIK_GUNLUK, f"Yeniden değerle {y.get('ticker', '')}",
                        tekil=f"degerle:{y['cik']}")
            return "güncellendi"
        if t == "fred":
            return f"{piyasa.fred_guncelle(self.s)} gözlem"
        if t == "altin":
            return f"ons ${piyasa.altin_guncelle(self.s):,.2f}"
        if t == "fiyat_gunluk":
            return self.fiyat_gunluk(il, y.get("tam", True))
        if t == "fiyat_gecmis":
            return self.fiyat_gecmis(il)
        if t == "degerle_hepsi":
            n = self.degerle_hepsi(il)
            return f"{n} şirket değerlendi"
        if t == "degerle":
            self.degerle_tek(int(y["cik"]))
            return "tamam"
        if t == "bildirim_uret":
            return self.bildirim_uret()
        if t == "insider_toplu":
            cikler = {r["cik"] for r in sec.evren(self.s, a)}
            n = veri_setleri.insider_toplu(self.s, cikler, ilerleme=il)
            sec.insider_ozet_guncelle(self.s)
            return f"{n} işlem"
        if t == "fsnds_hepsi":
            return self.fsnds_planla(a)
        if t == "fsnds_donem":
            n = veri_setleri.notes_isle(y["donem"], y["url"], ilerleme=il)
            islenen = set(self.durum_al("fsnds_islenen", []) or [])
            islenen.add(y["donem"])
            self.durum_yaz("fsnds_islenen", sorted(islenen))
            return f"{n} segment satırı"
        if t == "site_yayinla":
            from . import yayin
            return yayin.yayinla(self, il)
        if t == "kod_yayinla":
            from . import yayin
            return yayin.kod_yayinla(self, il)
        if t == "logo_hepsi":
            from . import logo
            return logo.hepsi(self, il)
        if t == "temizle":
            self.q.temizle()
            return "eski işler silindi"
        raise ValueError(f"bilinmeyen iş türü: {t}")

    # ------------------------------------------------------------------ SEC günlük
    def sec_gunluk(self, il) -> str:
        a = self.ayarlar()
        evren = {r["cik"]: r for r in sec.evren(self.s, a)}
        son = self.durum_al("sec_son_gun") or (date.today() - timedelta(days=3)).isoformat()
        gun = date.fromisoformat(son) + timedelta(days=1)
        islenen_gun, guncellenecek, f4 = 0, set(), 0
        while gun <= date.today():
            satirlar = sec.gunluk_index(gun)
            if satirlar is None:
                if gun < date.today() - timedelta(days=4):
                    self.durum_yaz("sec_son_gun", gun.isoformat())  # tatil/hafta sonu
                gun += timedelta(days=1)
                continue
            form4ler = []
            for r in satirlar:
                if r["cik"] not in evren:
                    continue
                if r["form"] in sec.FINANSAL_FORMLAR or r["form"].startswith(("8-K", "NT 10")):
                    guncellenecek.add(r["cik"])
                elif r["form"] == "4":
                    form4ler.append(r)
            for i, r in enumerate(form4ler):
                try:
                    f4 += sec.form4_isle(self.s, r["dosya"], set(evren))
                except Exception as e:
                    log.warning("Form 4 işlenemedi %s: %s", r["dosya"], e)
                if i % 50 == 0:
                    il(0.5, f"{gun} Form 4 {i}/{len(form4ler)}")
            if gun < date.today():
                self.durum_yaz("sec_son_gun", gun.isoformat())
            islenen_gun += 1
            gun += timedelta(days=1)
        for cik in guncellenecek:
            self.q.ekle("sec_sirket", {"cik": cik, "ticker": evren[cik]["ticker"]}, kq.ONCELIK_GUNLUK,
                        f"Yeni beyan: {evren[cik]['ticker']}", tekil=f"sec_sirket:{cik}")
        if f4:
            sec.insider_ozet_guncelle(self.s)
        self.durum_yaz("son_sec_kontrol", simdi())
        return f"{islenen_gun} gün, {len(guncellenecek)} şirkette yeni beyan, {f4} insider işlemi"

    # ------------------------------------------------------------------ fiyatlar
    def fiyat_gunluk(self, il, tam=True) -> str:
        hedef = piyasa.son_beklenen_gun()
        mevcut = set(piyasa.mevcut_gunler())
        eksik = [g for g in piyasa.islem_gunleri_geriye(hedef, 10) if g not in mevcut]
        yeni = 0
        for i, g in enumerate(sorted(eksik)):
            il(i / max(1, len(eksik)) * 0.5, f"fiyatlar {g}")
            if piyasa.grouped_daily(g):
                yeni += 1
        n = piyasa.fiyat_ozet_guncelle(self.s)
        self.durum_yaz("son_fiyat_kontrol", simdi())
        if tam:
            il(0.5, "değerleme")
            self.degerle_hepsi(lambda o, m="": il(0.5 + o * 0.45, m))
            self.bildirim_uret()
            if self.ayarlar()["yayin"]["acik"]:
                self.q.ekle("site_yayinla", {}, kq.ONCELIK_GUNLUK, "Siteyi yayınla", tekil="site_yayinla")
        return f"{yeni} yeni gün, {n} ticker"

    def fiyat_gecmis(self, il) -> str:
        mevcut = set(piyasa.mevcut_gunler())
        hedef = piyasa.son_beklenen_gun()
        gunler = [g for g in piyasa.islem_gunleri_geriye(hedef, 520) if g not in mevcut]
        n = 0
        for i, g in enumerate(gunler):
            if self._dur.is_set() or not self.isci_acik:
                break
            try:
                if piyasa.grouped_daily(g):
                    n += 1
            except ag.AgHatasi as e:
                log.warning("fiyat günü atlandı %s: %s", g, e)
            if i % 5 == 0:
                il(i / max(1, len(gunler)), f"{g} ({i}/{len(gunler)})")
        piyasa.fiyat_ozet_guncelle(self.s)
        self.q.ekle("degerle_hepsi", {}, kq.ONCELIK_NORMAL, "Tüm şirketleri değerle", tekil="degerle_hepsi")
        return f"{n} gün indirildi"

    # ------------------------------------------------------------------ segment
    def fsnds_planla(self, a) -> str:
        islenen = set(self.durum_al("fsnds_islenen", []) or [])
        liste = veri_setleri.notes_listesi()
        bas = a.get("segment_baslangic_yili", 2009)
        n = 0
        for donem, url in liste:  # yeniden eskiye
            if donem in islenen or veri_setleri.donem_yili(donem) < bas:
                continue
            self.q.ekle("fsnds_donem", {"donem": donem, "url": url}, 80 + (2030 - veri_setleri.donem_yili(donem)) // 10,
                        f"Segment verisi {donem}", tekil=f"fsnds:{donem}")
            n += 1
        return f"{n} dönem kuyruğa eklendi"

    # ------------------------------------------------------------------ değerleme
    def _baglam(self) -> dict:
        a = self.ayarlar()
        enf, enf_aciklama = piyasa.enflasyon_varsayimi(self.s, a)
        fiyatlar = {r["ticker"]: r for r in self.s.sorgu("SELECT * FROM fiyat_son")}
        return {
            "a": a, "enflasyon": enf, "enflasyon_aciklama": enf_aciklama, "fiyatlar": fiyatlar,
            "fiyat_ist": piyasa.fiyat_istatistik(),
            "insider": {r["cik"]: r for r in self.s.sorgu("SELECT * FROM insider")},
            "sektor_medyan": self.durum_al("sektor_medyan", {}) or {},
            "bugun": date.today().isoformat(),
        }

    def degerle_sirket(self, sirket: dict, ctx: dict) -> dict | None:
        cik, ticker = sirket["cik"], sirket["ticker"]
        a = ctx["a"]
        satirlar, denetci = sec.sirket_verisi(cik)
        if not satirlar:
            return None
        sr = metrik.seriler(satirlar)
        f = ctx["fiyatlar"].get(ticker)
        fiyat = f["kapanis"] if f else None
        tur = sirket.get("deger_turu") or "Normal"
        dg = degerleme.hesapla(sr, fiyat, a, ctx["enflasyon"], tur, ctx["sektor_medyan"].get(sirket.get("sektor") or ""))
        # filtre: penny / küçük şirket
        neden = None
        if not fiyat:
            neden = "fiyat yok"
        elif fiyat < a["filtre"]["min_fiyat"]:
            neden = f"fiyat < {a['filtre']['min_fiyat']} $"
        elif dg.get("piyasa_degeri") is not None and dg["piyasa_degeri"] < a["filtre"]["min_piyasa_degeri"]:
            neden = "piyasa değeri < 50 milyon $"
        elif not dg.get("hisse"):
            neden = "hisse sayısı yok"
        else:
            neden = degerleme.tutarlilik(dg, sr, fiyat)
        if neden:
            return {"_filtre": neden}
        beyanlar = self.s.sorgu("SELECT form, filed, items FROM beyan WHERE cik=? ORDER BY filed DESC LIMIT 400", (cik,))
        fi = ctx["fiyat_ist"].get(ticker) or {}
        fiyat_bilgi = {"dolar_hacim": fi.get("dolar_hacim"),
                       "zirveden_dusus": (1 - fiyat / fi["zirve_1y"]) if fi.get("zirve_1y") else None}
        bil = skor.bilesenler(sr, dg, ctx["insider"].get(cik), fiyat_bilgi)
        bay = skor.bayraklar(sr, beyanlar, denetci, dg)
        g = skor.guvenlik(bil, bay, a)
        reel, y = degerleme.harita_y(fiyat, dg.get("baz"), dg["r"], ctx["enflasyon"], a)
        iskonto = (1 - fiyat / dg["baz"]) if dg.get("baz") else None
        ciddi = any(b["ciddiyet"] == "yuksek" for b in bay)
        sinyal = degerleme.sinyal(g, iskonto, fiyat, dg.get("iyi"), y, dg.get("spekulatif", 0), ciddi, a)
        son_beyan = max((r["beyan"] for r in satirlar), default="")
        return {
            "cik": cik, "ticker": ticker, "hesap_tarihi": simdi(), "veri_tarihi": son_beyan,
            "fiyat": fiyat, "fiyat_tarihi": f["tarih"] if f else None, "piyasa_degeri": dg.get("piyasa_degeri"),
            "kotu": dg.get("kotu"), "baz": dg.get("baz"), "iyi": dg.get("iyi"), "iskonto": iskonto,
            "beklenen_reel": reel, "ima_buyume": dg.get("ima_buyume"), "x": g, "y": y, "guvenlik": g,
            "bilesenler": json.dumps({k: round(v["deger"], 4) for k, v in bil.items()}),
            "bayraklar": json.dumps(bay, ensure_ascii=False),
            "carpanlar": json.dumps({**{k: round(v, 3) for k, v in (dg.get("carpanlar") or {}).items()},
                                     "dagitim": 1 if ((metrik.ttm(sr, "temettu") or 0) + (metrik.ttm(sr, "geri_alim") or 0)) > 0 else 0}),
            "sinyal": sinyal, "deger_turu": tur, "spekulatif": int(dg.get("spekulatif", 0)),
            "aciklama": json.dumps({"notlar": dg.get("aciklama", []), "buyume": dg.get("buyume"),
                                    "fcf_marji": dg.get("fcf_marji"), "r": dg.get("r"), "g_t": dg.get("g_t"),
                                    "enflasyon": ctx["enflasyon"], "carpan_degeri": dg.get("carpan_degeri"),
                                    "hisse": dg.get("hisse"), "gelir_ttm": dg.get("gelir_ttm"),
                                    "borc": dg.get("borc"), "nakit": dg.get("nakit")}, ensure_ascii=False),
        }

    def degerle_hepsi(self, il=None) -> int:
        ctx = self._baglam()
        sirketler = sec.evren(self.s, ctx["a"])
        satirlar, filtre, gecmis = [], [], []
        bugun = ctx["bugun"]
        for i, srk in enumerate(sirketler):
            if self._dur.is_set():
                break
            try:
                r = self.degerle_sirket(srk, ctx)
            except Exception as e:
                log.warning("değerleme hatası %s: %s", srk["ticker"], e)
                continue
            if r is None:
                continue
            if "_filtre" in r:
                filtre.append((r["_filtre"], srk["cik"]))
                continue
            satirlar.append(r)
            gecmis.append({"cik": r["cik"], "tarih": bugun, "fiyat": r["fiyat"], "kotu": r["kotu"], "baz": r["baz"],
                           "iyi": r["iyi"], "x": r["x"], "y": r["y"], "guvenlik": r["guvenlik"], "sinyal": r["sinyal"],
                           "veri_tarihi": r["veri_tarihi"]})
            if il and i % 100 == 0:
                il(i / max(1, len(sirketler)), f"değerleme {i}/{len(sirketler)}")
        # yaz
        self.s.calistir("DELETE FROM degerleme")
        for j in range(0, len(satirlar), 1000):
            self.s.upsert_toplu("degerleme", satirlar[j:j + 1000], ["cik"])
            self.s.upsert_toplu("degerleme_gecmis", gecmis[j:j + 1000], ["cik", "tarih"])
        self.s.toplu("UPDATE sirket SET filtre_neden=? WHERE cik=?", filtre)
        gecerli = {r["cik"] for r in satirlar}
        self.s.toplu("UPDATE sirket SET filtre_neden=NULL WHERE cik=?", [[c] for c in gecerli])
        self._sektor_medyan_guncelle(satirlar)
        self.durum_yaz("son_degerleme", simdi())
        self.durum_yaz("enflasyon", {"deger": ctx["enflasyon"], "aciklama": ctx["enflasyon_aciklama"]})
        return len(satirlar)

    def degerle_tek(self, cik: int):
        srk = self.s.tek("SELECT * FROM sirket WHERE cik=?", (cik,))
        if not srk:
            return
        ctx = self._baglam()
        r = self.degerle_sirket(srk, ctx)
        if not r:
            return
        if "_filtre" in r:
            self.s.calistir("UPDATE sirket SET filtre_neden=? WHERE cik=?", (r["_filtre"], cik))
            self.s.calistir("DELETE FROM degerleme WHERE cik=?", (cik,))
            return
        self.s.upsert("degerleme", r, ["cik"])

    def _sektor_medyan_guncelle(self, satirlar):
        sektor = {r["cik"]: r["sektor"] for r in self.s.sorgu("SELECT cik, sektor FROM sirket")}
        toplu: dict[str, dict[str, list]] = {}
        for r in satirlar:
            c = json.loads(r["carpanlar"] or "{}")
            sk = sektor.get(r["cik"]) or "Diğer"
            for k in ("fk", "f_sna", "fd_favok"):
                v = c.get(k)
                if v and 0 < v < 200:
                    toplu.setdefault(sk, {}).setdefault(k, []).append(v)
        medyan = {sk: {k: st.median(v) for k, v in d.items() if len(v) >= 5} for sk, d in toplu.items()}
        self.durum_yaz("sektor_medyan", medyan)

    # ------------------------------------------------------------------ bildirimler
    def bildir(self, tur: str, baslik: str, metin: str, ticker: str | None = None, os_bildirimi: bool = True,
               tekrar_engel: str | None = None):
        if tekrar_engel:
            anahtar = f"bildirim_engel:{tekrar_engel}"
            son = self.durum_al(anahtar)
            if son and son > (datetime.now(timezone.utc) - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ"):
                return
            self.durum_yaz(anahtar, simdi())
        self.s.calistir("INSERT INTO bildirim (id,tarih,tur,baslik,metin,ticker,okundu,created_at,updated_at) "
                        "VALUES (?,?,?,?,?,?,0,?,?)", (ulid.yeni(), simdi(), tur, baslik, metin, ticker, simdi(), simdi()))
        if os_bildirimi and self.bildirim_cb and self.ayarlar()["bildirim"]["acik"]:
            try:
                self.bildirim_cb(baslik, metin)
            except Exception:
                log.exception("Windows bildirimi gönderilemedi")

    def portfoy_pozisyonlari(self) -> dict[str, float]:
        poz: dict[str, float] = {}
        for r in self.s.sorgu("SELECT ticker, tur, adet FROM portfoy_islem"):
            poz[r["ticker"]] = poz.get(r["ticker"], 0.0) + (r["adet"] if r["tur"] == "al" else -r["adet"])
        return {k: v for k, v in poz.items() if v > 1e-9}

    def bildirim_uret(self) -> str:
        a = self.ayarlar()
        e = a["esikler"]
        onceki = {r["cik"]: r for r in self.s.sorgu(
            "SELECT g.cik, g.sinyal, g.x FROM degerleme_gecmis g JOIN (SELECT cik, MAX(tarih) t FROM degerleme_gecmis "
            "WHERE tarih < ? GROUP BY cik) m ON g.cik=m.cik AND g.tarih=m.t", (date.today().isoformat(),))}
        fiyat_son = {r["ticker"]: r for r in self.s.sorgu("SELECT ticker, kapanis, hafta_once FROM fiyat_son")}
        poz = self.portfoy_pozisyonlari()
        if not onceki:
            return "ilk değerleme: karşılaştırılacak geçmiş yok, bildirim üretilmedi"
        firsat, portfoy = [], []
        for r in self.s.sorgu("SELECT * FROM degerleme"):
            fs = fiyat_son.get(r["ticker"]) or {}
            haftalik = (fs["kapanis"] / fs["hafta_once"] - 1) if fs.get("hafta_once") else None
            onc = onceki.get(r["cik"])
            if (r["guvenlik"] >= e["guvenlik_min"] and (r["iskonto"] or 0) >= e["iskonto_min"]
                    and not r["spekulatif"]):
                yeni_giris = not onc or onc["sinyal"] != "AL"
                sert_dusus = haftalik is not None and haftalik <= -e["haftalik_dusus"]
                if yeni_giris or sert_dusus:
                    firsat.append((r, haftalik, "yeni" if yeni_giris else "dusus"))
            if r["ticker"] in poz:
                tehlike = r["guvenlik"] < e["tehlike_guvenlik"] or r["sinyal"] == "SAT"
                dusus = haftalik is not None and haftalik <= -e["haftalik_dusus"]
                if (tehlike and (not onc or onc["sinyal"] != "SAT")) or dusus:
                    portfoy.append((r, haftalik, tehlike))
        for r, h, neden in firsat[:50]:
            metin = (f"Güvenlik {_isaretli(r['guvenlik'])} · iskonto %{round((r['iskonto'] or 0) * 100)}"
                     + (f" · haftada {_yuzde(h)}" if h is not None else ""))
            if neden == "dusus":
                metin += ". Düşüşün sebebi bilançoya yansımamış olabilir."
            self.bildir("firsat", f"{r['ticker']} {'fırsat bölgesine girdi' if neden == 'yeni' else 'ucuzladı'}",
                        metin, r["ticker"], os_bildirimi=False)
        for r, h, tehlike in portfoy:
            metin = f"Güvenlik {_isaretli(r['guvenlik'])} · sinyal {r['sinyal']}" + (
                f" · haftada {_yuzde(h)}" if h is not None else "")
            self.bildir("portfoy", f"{r['ticker']} {'tehlike bölgesinde' if tehlike else 'sert düştü'}", metin,
                        r["ticker"], os_bildirimi=True)
        if firsat and self.bildirim_cb and a["bildirim"]["acik"]:
            ilk = ", ".join(x[0]["ticker"] for x in firsat[:4])
            self._os("Terazi: yeni fırsatlar", f"{len(firsat)} şirket: {ilk}" + ("…" if len(firsat) > 4 else ""))
        return f"{len(firsat)} fırsat, {len(portfoy)} portföy bildirimi"

    def _os(self, baslik, metin):
        try:
            self.bildirim_cb(baslik, metin)
        except Exception:
            log.exception("Windows bildirimi gönderilemedi")

    # ------------------------------------------------------------------ model anahtarı
    def model_ac(self) -> str:
        if self.model_acik:
            return "zaten açık"
        m = self.ayarlar()["model"]
        if not os.path.exists(m["llama_server"]) or not os.path.exists(m["model"]):
            raise FileNotFoundError("llama-server ya da model dosyası bulunamadı (Ayarlar > Model)")
        arg = [m["llama_server"], "-m", m["model"], "--host", "127.0.0.1", "--port", str(m["port"])]
        arg += [x for x in re.split(r"\s+", m.get("ek_argumanlar", "").strip()) if x]
        log_dosyasi = open(ayar.alt("log", "llama-server.log"), "ab")
        bayrak = 0x08000000 | 0x00004000 if os.name == "nt" else 0  # CREATE_NO_WINDOW | BELOW_NORMAL
        self.model_proc = subprocess.Popen(arg, stdout=log_dosyasi, stderr=subprocess.STDOUT, creationflags=bayrak)
        self.durum_yaz("model_durum", {"acik": True, "zaman": simdi()})
        return "açıldı"

    def model_kapat(self) -> str:
        if self.model_proc and self.model_proc.poll() is None:
            self.model_proc.terminate()
            try:
                self.model_proc.wait(15)
            except subprocess.TimeoutExpired:
                self.model_proc.kill()
        self.model_proc = None
        self.durum_yaz("model_durum", {"acik": False, "zaman": simdi()})
        return "kapatıldı"

    def model_hatirlatma(self):
        d = self.durum_al("model_durum") or {}
        if self.model_acik or not d.get("zaman"):
            return
        saat = self.ayarlar()["bildirim"]["model_hatirlatma_saat"]
        if not saat:
            return
        kapali = datetime.now(timezone.utc) - datetime.strptime(d["zaman"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if kapali > timedelta(hours=saat):
            bekleyen = self.s.tek("SELECT COUNT(*) n FROM is_kuyrugu WHERE durum='bekliyor' AND model_gerekli=1")["n"]
            self.bildir("hatirlatma", f"Model {int(kapali.total_seconds() // 3600)} saattir kapalı",
                        f"{bekleyen} AI işi bekliyor.", os_bildirimi=True, tekrar_engel="model_kapali")


def _yuzde(v):
    return ("−%" if v < 0 else "+%") + str(abs(round(v * 100)))


def _isaretli(v):
    if v is None:
        return "—"
    return ("+" if v >= 0 else "−") + f"{abs(v):.2f}".replace(".", ",")

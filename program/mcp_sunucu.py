"""Terazi MCP sunucusu (stdio, yalnızca standart kütüphane). Karar 107.

Claude masaüstü uygulaması bu dosyayı Terazi'nin gömülü Python'uyla çalıştırır:
    F:\\Terazi_Project\\python\\python.exe F:\\Terazi_Project\\program\\mcp_sunucu.py

- Terazi'nin yerel API'sini (127.0.0.1:8765) sarar; anahtarı arayüz sayfasından alır.
- Veritabanını yalnızca SALT OKUNUR açar (doğrulama ve sorgu için); yazma işleri API üzerinden yapılır.
- Doğrulama: seri değerlerini SEC'teki ham XBRL olgularıyla, AI alıntılarını önbellekteki belge metniyle karşılaştırır.
- gizli\\terazi.env dosyasını asla okumaz.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import sqlite3
import subprocess
import sys
import time
import traceback
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SURUM = "1.0"
PROTOKOL = "2025-06-18"
PROGRAM = Path(__file__).resolve().parent
KOK = PROGRAM.parent
PYTHON = KOK / "python"
API = "http://127.0.0.1:8765"
SEC_UA = "Terazi Arda Firlar ardafirlar@gmail.com"


def veri_klasoru() -> Path:
    try:
        d = json.loads((KOK / "terazi-yerel.json").read_text(encoding="utf-8"))
        if d.get("veri_klasoru"):
            return Path(d["veri_klasoru"])
    except Exception:
        pass
    return KOK / "veri"


VERI = veri_klasoru()
DB = VERI / "terazi.sqlite"
(VERI / "log").mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=str(VERI / "log" / "mcp.log"), level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
log = logging.getLogger("mcp")


class Hata(Exception):
    pass


# ---------------------------------------------------------------------------
# Terazi API
_anahtar: str | None = None


def _anahtar_al(yenile: bool = False) -> str:
    global _anahtar
    if _anahtar and not yenile:
        return _anahtar
    try:
        with urllib.request.urlopen(API + "/", timeout=10) as r:
            m = re.search(r'TERAZI_ANAHTAR="([^"]+)"', r.read().decode("utf-8", "replace"))
            if m:
                _anahtar = m.group(1)
                return _anahtar
    except Exception:
        pass
    try:  # Terazi kapalıysa: veritabanındaki anahtar (salt okunur)
        r = _db_tek("SELECT deger FROM durum WHERE anahtar='api_anahtari'")
        if r:
            _anahtar = json.loads(r["deger"])
            return _anahtar
    except Exception:
        pass
    raise Hata("Terazi'ye ulaşılamadı (127.0.0.1:8765). Kapalı olabilir: terazi(eylem='baslat') ile başlatılabilir.")


def api(yontem: str, yol: str, govde: dict | None = None, sorgu: dict | None = None, zaman: int = 60):
    url = API + yol + ("?" + urllib.parse.urlencode({k: v for k, v in (sorgu or {}).items() if v is not None}) if sorgu else "")
    for deneme in range(2):
        veri = json.dumps(govde).encode() if govde is not None else None
        istek = urllib.request.Request(url, data=veri, method=yontem,
                                       headers={"X-Terazi-Anahtar": _anahtar_al(deneme > 0), "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(istek, timeout=zaman) as r:
                return json.loads(r.read().decode("utf-8") or "null")
        except urllib.error.HTTPError as e:
            if e.code == 401 and deneme == 0:
                continue
            try:
                govde_ = json.loads(e.read().decode("utf-8"))
            except Exception:
                govde_ = {"hata": str(e)}
            raise Hata(f"API {e.code}: {govde_.get('hata', govde_)}")
        except urllib.error.URLError as e:
            raise Hata(f"Terazi'ye ulaşılamadı: {e.reason}. terazi(eylem='baslat') ile başlatılabilir.")
    raise Hata("API anahtarı reddedildi")


def calisiyor_mu() -> bool:
    try:
        with urllib.request.urlopen(API + "/", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Veritabanı (salt okunur)
def _db():
    if not DB.exists():
        raise Hata(f"veritabanı yok: {DB}")
    b = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True, timeout=15)
    b.row_factory = sqlite3.Row
    return b


def _db_sorgu(q: str, p: tuple = ()) -> list[dict]:
    b = _db()
    try:
        return [dict(r) for r in b.execute(q, p).fetchall()]
    finally:
        b.close()


def _db_tek(q: str, p: tuple = ()) -> dict | None:
    r = _db_sorgu(q, p)
    return r[0] if r else None


def _cik(ticker: str) -> dict:
    r = _db_tek("SELECT cik, ticker, ad, sic, sektor, borsa, deger_turu, filtre_neden FROM sirket WHERE ticker=?",
                (ticker.upper().strip(),))
    if not r:
        raise Hata(f"{ticker} Terazi evreninde yok")
    return r


# ---------------------------------------------------------------------------
# SEC (doğrulama)
_sec_son = 0.0
_sec_onbellek: dict[str, dict] = {}


def sec_json(url: str) -> dict:
    global _sec_son
    if url in _sec_onbellek:
        return _sec_onbellek[url]
    bekle = 0.12 - (time.time() - _sec_son)
    if bekle > 0:
        time.sleep(bekle)
    istek = urllib.request.Request(url, headers={"User-Agent": SEC_UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(istek, timeout=40) as r:
        ham = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            ham = gzip.decompress(ham)
    _sec_son = time.time()
    d = json.loads(ham.decode("utf-8"))
    _sec_onbellek[url] = d
    return d


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", re.sub(r"[^\w%$.,'\"-]+", " ", s)).strip()


def _belge_metni(cik: int, accn: str) -> str | None:
    p = VERI / "belge" / str(cik) / f"{accn}.txt.gz"
    if not p.exists():
        return None
    try:
        return gzip.decompress(p.read_bytes()).decode("utf-8", "replace")
    except Exception:
        return None


def _alinti_var(alinti: str, norm_metin: str) -> str:
    a = _norm(alinti)
    if not a:
        return "alıntı yok"
    if a in norm_metin:
        return "birebir bulundu"
    k = a.split()
    if len(k) >= 8:  # kısmi: ilk ve son 6 kelime
        if " ".join(k[:6]) in norm_metin and " ".join(k[-6:]) in norm_metin:
            return "parçalı bulundu"
    return "BULUNAMADI"


# ---------------------------------------------------------------------------
# Araçlar
def t_durum(a):
    if not calisiyor_mu():
        return {"terazi": "KAPALI", "not": "terazi(eylem='baslat') ile başlatılabilir."}
    j = api("GET", "/api/isler")
    d, io = j.get("durum", {}), j.get("ilk_okuma", {})
    return {
        "terazi": "açık", "model_acik": d.get("model_acik"), "isci_acik": d.get("isci_acik"),
        "isci_nabiz": d.get("isci_nabiz"), "kuyruk": {"bekleyen": d.get("kuyruk_bekleyen"), "calisan": d.get("kuyruk_calisan"),
                                                     "hata": d.get("kuyruk_hata")},
        "son_fiyat_kontrol": d.get("son_fiyat_kontrol"), "son_sec_kontrol": d.get("son_sec_kontrol"),
        "son_degerleme": d.get("son_degerleme"), "son_yayin": d.get("son_yayin"),
        "sirket_sayisi": d.get("sirket_sayisi"), "alim_bolgesi": d.get("alim_bolgesi"), "enflasyon": d.get("enflasyon"),
        "calisan_isler": j.get("calisan"),
        "ilk_okuma": {k: io.get(k) for k in ("yuzde", "okundu", "kalan_belge", "belge", "biten_sirket", "baslanan_sirket",
                                             "son_saat_belge", "son_belge_at", "sn_belge", "kalan_saat", "su_an", "test")},
        "son_isler": (j.get("son") or [])[:10],
    }


def t_isler(a):
    kosul, p = [], []
    if a.get("durum"):
        kosul.append("durum=?"); p.append(a["durum"])
    if a.get("tur"):
        kosul.append("tur=?"); p.append(a["tur"])
    if a.get("ara"):
        kosul.append("(baslik LIKE ? OR mesaj LIKE ?)"); p += [f"%{a['ara']}%"] * 2
    w = (" WHERE " + " AND ".join(kosul)) if kosul else ""
    sira = "ORDER BY oncelik, created_at" if a.get("durum") == "bekliyor" else "ORDER BY updated_at DESC"
    lim = min(int(a.get("limit") or 30), 300)
    satir = _db_sorgu(f"SELECT id, tur, baslik, oncelik, durum, model_gerekli, ilerleme, mesaj, deneme, basladi, bitti, "
                      f"created_at FROM is_kuyrugu{w} {sira} LIMIT ?", (*p, lim))
    ozet = _db_sorgu("SELECT durum, tur, COUNT(*) n FROM is_kuyrugu WHERE durum IN ('bekliyor','calisiyor','hata') "
                     "GROUP BY durum, tur ORDER BY n DESC")
    return {"isler": satir, "acik_ozet": ozet}


def t_log(a):
    dosya = {"terazi": "terazi.log", "cokme": "cokme.log", "mcp": "mcp.log"}.get(a.get("dosya") or "terazi", "terazi.log")
    p = VERI / "log" / dosya
    if not p.exists():
        return {"hata": f"{dosya} yok"}
    satirlar = p.read_text(encoding="utf-8", errors="replace").splitlines()
    if a.get("seviye"):
        satirlar = [s for s in satirlar if f" {a['seviye'].upper()} " in s]
    if a.get("filtre"):
        satirlar = [s for s in satirlar if a["filtre"].lower() in s.lower()]
    n = min(int(a.get("satir") or 80), 500)
    return {"dosya": str(p), "satirlar": satirlar[-n:]}


def t_model(a):
    return api("POST", "/api/model", {"acik": bool(a.get("acik"))}, zaman=120)


def t_isci(a):
    return api("POST", "/api/isci", {"acik": bool(a.get("acik", True))})


def t_is_ekle(a):
    return api("POST", "/api/isler/ekle", {"tur": a["tur"], "baslik": a.get("baslik"), "yuk": a.get("yuk") or {}})


def t_is_one_al(a):
    return api("POST", f"/api/isler/{a['is_id']}/one-al", {})


def _ps(komut: str, zaman: int = 60) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", komut],
                       capture_output=True, text=True, timeout=zaman, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (r.stdout + r.stderr).strip()


def _durdur() -> str:
    """Yalnızca Terazi'nin run.py sürecini ve model sunucusunu (8766) durdurur; MCP sunucusunun kendisine dokunmaz."""
    py = str(PYTHON).replace("'", "''")
    out = _ps(
        f"$k='{py}'; Get-CimInstance Win32_Process | Where-Object {{ $_.ExecutablePath -and $_.ExecutablePath.StartsWith($k) "
        f"-and $_.CommandLine -like '*run.py*' -and $_.ProcessId -ne {os.getpid()} }} | ForEach-Object {{ Stop-Process -Id $_.ProcessId "
        f"-Force; Write-Output ('Terazi durduruldu: ' + $_.ProcessId) }}; "
        "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'llama-server.exe' -and $_.CommandLine -like "
        "'*--host 127.0.0.1 --port 8766*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; "
        "Write-Output ('Model durduruldu: ' + $_.ProcessId) }")
    for _ in range(30):
        if not calisiyor_mu():
            break
        time.sleep(1)
    return out or "çalışan Terazi süreci yoktu"


def _baslat() -> str:
    """WMI ile başlatır: süreç MCP sunucusunun (ve Claude uygulamasının) alt süreci olmaz, onlar kapanınca yaşamaya devam eder."""
    if calisiyor_mu():
        return "zaten çalışıyor"
    pyw = str(PYTHON / "pythonw.exe")
    run = str(PROGRAM / "run.py")
    komut = f'"{pyw}" "{run}" --sessiz'.replace("'", "''")
    cwd = str(KOK).replace("'", "''")
    out = _ps(f"$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine='{komut}'; "
              f"CurrentDirectory='{cwd}'}}; Write-Output ('pid ' + $r.ProcessId + ' sonuç ' + $r.ReturnValue)")
    for _ in range(90):
        if calisiyor_mu():
            return out + " · API açıldı"
        time.sleep(1)
    return out + " · API 90 sn içinde açılmadı (log_oku ile bak)"


def t_terazi(a):
    global _anahtar
    eylem = a.get("eylem") or "yeniden_baslat"
    sonuc = {}
    if eylem in ("durdur", "yeniden_baslat"):
        sonuc["durdur"] = _durdur()
    if eylem in ("baslat", "yeniden_baslat"):
        _anahtar = None
        sonuc["baslat"] = _baslat()
        if a.get("model_ac", True) and calisiyor_mu():
            try:
                sonuc["model"] = api("POST", "/api/model", {"acik": True}, zaman=120)
            except Hata as e:
                sonuc["model"] = str(e)
    return sonuc


def t_model_bakim(a):
    e = a["eylem"]
    yol = {"test": "/api/ai/test", "hiz_olc": "/api/ai/olcum", "ilk_okuma_planla": "/api/ai/ilk-okuma"}.get(e)
    if yol:
        return api("POST", yol, {})
    if e == "haber_planla":
        return api("POST", "/api/isler/ekle", {"tur": "ai_haber_planla"})
    raise Hata("eylem: test | hiz_olc | ilk_okuma_planla | haber_planla")


def t_ara(a):
    return api("GET", "/api/ara", sorgu={"q": a["sorgu"]})


def t_sirket(a):
    return api("GET", f"/api/sirket/{a['ticker'].upper()}")


def t_finansal(a):
    d = api("GET", f"/api/sirket/{a['ticker'].upper()}/finansal", sorgu={"siklik": a.get("siklik") or "yillik"})
    son = int(a.get("son") or 10)
    for g in d.get("grafikler", []):
        g["veri"] = g["veri"][-son:]
    for k in d.get("karsilastirmalar", []):
        k["veri"] = k["veri"][-son:]
    if a.get("metrikler"):
        d["grafikler"] = [g for g in d["grafikler"] if g["kod"] in a["metrikler"]]
    return d


def t_segment(a):
    return api("GET", f"/api/sirket/{a['ticker'].upper()}/segment",
               sorgu={"siklik": a.get("siklik") or "yillik", "eksen": a.get("eksen") or "urun"})


def t_sirket_ai(a):
    t = a["ticker"].upper()
    d = {"ai": api("GET", f"/api/sirket/{t}/ai")}
    try:
        d["tanitim_notu"] = api("GET", f"/api/sirket/{t}/not")
    except Hata:
        d["tanitim_notu"] = None
    return d


def t_tara(a):
    h = api("GET", "/api/harita")
    n = h.get("noktalar", [])
    if a.get("sektor"):
        n = [x for x in n if (x.get("s") or "").lower() == a["sektor"].lower()]
    if a.get("sinyal"):
        n = [x for x in n if x.get("g") == a["sinyal"].upper()]
    if a.get("tur"):
        n = [x for x in n if x.get("tur") == a["tur"]]
    if a.get("spekulatif_haric", True):
        n = [x for x in n if not x.get("sp")]
    for alan, anahtar in (("min_guvenlik", "x"), ("min_getiri", "y"), ("min_iskonto", "i")):
        if a.get(alan) is not None:
            n = [x for x in n if x.get(anahtar) is not None and x[anahtar] >= a[alan]]
    if a.get("min_piyasa_degeri") is not None:
        n = [x for x in n if (x.get("m") or 0) >= a["min_piyasa_degeri"]]
    if a.get("portfoy"):
        n = [x for x in n if x.get("pf")]
    sira = a.get("siralama") or "getiri"
    k = {"getiri": "y", "guvenlik": "x", "iskonto": "i", "piyasa_degeri": "m"}.get(sira, "y")
    n.sort(key=lambda x: x.get(k) if x.get(k) is not None else -9e99, reverse=True)
    lim = min(int(a.get("limit") or 30), 300)
    alanlar = {"t": "ticker", "a": "ad", "s": "sektor", "x": "guvenlik", "y": "getiri_ekseni", "i": "iskonto",
               "m": "piyasa_degeri", "g": "sinyal", "tur": "deger_turu", "f": "fiyat", "ins": "insider", "pf": "portfoyde"}
    return {"tarih": h.get("tarih"), "toplam": len(n),
            "sirketler": [{v: x.get(k2) for k2, v in alanlar.items()} for x in n[:lim]],
            "aciklama": "guvenlik ve getiri_ekseni −1..+1 (sağ üst = alımlık); iskonto = baz değere göre fiyat iskontosu."}


def t_firsatlar(a):
    return api("GET", "/api/firsatlar", sorgu={"tur": a.get("tur") or "firsat", "limit": a.get("limit") or 30})


def t_bildirimler(a):
    return api("GET", "/api/bildirimler", sorgu={"gun": a.get("gun") or 3})


def t_makro(a):
    return api("GET", "/api/makro")


def t_portfoy(a):
    return {"portfoy": api("GET", "/api/portfoy"), "izleme": api("GET", "/api/izleme")}


def t_portfoy_islem(a):
    e = a["eylem"]
    if e == "ekle":
        return api("POST", "/api/portfoy", {k: a.get(k) for k in ("ticker", "tur", "adet", "fiyat_usd", "tarih", "notlar", "duygu")})
    if e == "sil":
        if not a.get("onay"):
            raise Hata("silme için onay=true gerekir (kullanıcı açıkça istemeli)")
        return api("DELETE", f"/api/portfoy/{a['islem_id']}")
    raise Hata("eylem: ekle | sil")


def t_izleme(a):
    return api("POST", "/api/izleme", {"ticker": a["ticker"].upper(), "cikar": bool(a.get("cikar"))})


def t_ayarlar(a):
    d = api("GET", "/api/ayarlar")
    return {"ayarlar": d.get("ayarlar"), "yerel": d.get("yerel"), "baslangic_kisayolu": d.get("baslangic_kisayolu")}


def t_ayar_degistir(a):
    parcalar = a["yol"].split(".")
    mevcut = api("GET", "/api/ayarlar")["ayarlar"]
    eski = mevcut
    for p in parcalar:
        if not isinstance(eski, dict) or p not in eski:
            raise Hata(f"ayar yolu yok: {a['yol']}")
        eski = eski[p]
    yama: dict = {}
    d = yama
    for p in parcalar[:-1]:
        d = d.setdefault(p, {})
    d[parcalar[-1]] = a["deger"]
    api("PUT", "/api/ayarlar", yama)
    return {"yol": a["yol"], "eski": eski, "yeni": a["deger"], "not": "Terazi tüm şirketleri yeniden değerlemeyi kuyruğa ekledi."}


def t_karsilastir(a):
    out = []
    for t in a["tickerlar"][:8]:
        try:
            s = api("GET", f"/api/sirket/{t.upper()}")
        except Hata as e:
            out.append({"ticker": t, "hata": str(e)}); continue
        d = s.get("deger") or {}
        out.append({"ticker": s.get("t"), "ad": s.get("a"), "sektor": s.get("sektor"), "tur": s.get("deger_turu"),
                    "fiyat": (s.get("fiyat") or {}).get("son"), "kotu": d.get("kotu"), "baz": d.get("baz"), "iyi": d.get("iyi"),
                    "iskonto": d.get("iskonto"), "beklenen_reel": d.get("beklenen_reel"), "guvenlik": d.get("guvenlik"),
                    "sinyal": d.get("sinyal"), "ima_buyume": d.get("ima_buyume"), "varsayim": d.get("varsayim"),
                    "carpanlar": s.get("carpanlar"), "bayraklar": s.get("bayraklar"), "veri_tarihi": d.get("veri_tarihi"),
                    "filtre_neden": s.get("filtre_neden")})
    return out


_SQL_IZIN = re.compile(r"^\s*(select|with|pragma\s+table_info)\b", re.I)


def t_sql(a):
    q = a["sorgu"].strip().rstrip(";")
    if not _SQL_IZIN.match(q) or ";" in q:
        raise Hata("yalnızca tek bir SELECT / WITH / PRAGMA table_info sorgusu")
    lim = min(int(a.get("limit") or 200), 2000)
    b = _db()
    try:
        cur = b.execute(q)
        satir = [dict(r) for r in cur.fetchmany(lim)]
    finally:
        b.close()
    return {"satir_sayisi": len(satir), "satirlar": satir}


def t_tablolar(a):
    t = _db_sorgu("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name")
    return [{"tablo": r["name"], "sema": r["sql"]} for r in t]


def t_karar_kaydi(a):
    p = KOK / "docs" / "karar-kaydi.md"
    metin = p.read_text(encoding="utf-8")
    if a.get("numara"):
        m = re.search(rf"(?ms)^{int(a['numara'])}\.\s.*?(?=^\d+\.\s|^## |\Z)", metin)
        return {"madde": m.group(0).strip() if m else None}
    if a.get("ara"):
        maddeler = re.findall(r"(?ms)^\d+\.\s.*?(?=^\d+\.\s|^## |\Z)", metin)
        return {"bulunan": [x.strip()[:1500] for x in maddeler if a["ara"].lower() in x.lower()][:15]}
    return {"son_maddeler": re.findall(r"(?m)^(\d+\.\s\*\*[^*]+\*\*)", metin)[-15:], "yol": str(p)}


def t_sirket_islem(a):
    t, e = a["ticker"].upper(), a["eylem"]
    if e == "yeniden_oku":
        return api("POST", f"/api/sirket/{t}/yeniden-oku", {})
    if e == "sec_yenile":
        return api("POST", "/api/sirket_yenile", {"ticker": t})
    if e == "tanitim_notu":
        return api("POST", f"/api/sirket/{t}/not", {})
    if e == "sebep_arastir":
        return api("POST", f"/api/sirket/{t}/sebep", {})
    raise Hata("eylem: yeniden_oku | sec_yenile | tanitim_notu | sebep_arastir")


def t_sohbet(a):
    if a.get("metin"):
        r = api("POST", "/api/sohbet", {"metin": a["metin"], "oturum": a.get("oturum"), "ticker": a.get("ticker")})
        return {**r, "not": "Yanıt yerel modelde kuyruğa girdi; birkaç saniye sonra sohbet(oturum=...) ile oku."}
    if a.get("oturum"):
        return api("GET", f"/api/sohbet/{a['oturum']}")
    raise Hata("metin (göndermek için) ya da oturum (okumak için) gerekli")


def t_kaynak(a):
    return api("GET", f"/api/sirket/{a['ticker'].upper()}/kaynak",
               sorgu={"metrik": a.get("metrik") or "gelir", "siklik": a.get("siklik") or "yillik", "son": a.get("son") or 8})


_ANA_METRIKLER = ["gelir", "net_kar", "faaliyet_nakdi", "yatirim_harcamasi", "hisse_bazli_odeme", "dolasimdaki_hisse", "nakit", "uzun_borc"]


def t_sec_dogrula(a):
    """Terazi'deki değerleri SEC'teki ham XBRL olgusuyla karşılaştırır (aynı beyan, aynı dönem)."""
    t = a["ticker"].upper()
    metrikler = a.get("metrikler") or _ANA_METRIKLER
    sonuc, ozet = {}, {"eslesti": 0, "farkli": 0, "bulunamadi": 0, "turetilmis": 0}
    for mt in metrikler:
        try:
            k = t_kaynak({"ticker": t, "metrik": mt, "siklik": a.get("siklik") or "yillik", "son": a.get("son") or 4})
        except Hata as e:
            sonuc[mt] = {"hata": str(e)}; continue
        if k.get("hata"):
            sonuc[mt] = k; continue
        pb, adr = k.get("para_birimi") or "USD", k.get("adr_orani")
        satirlar = []
        for n in k.get("noktalar", []):
            if not n.get("kavram_url"):
                ozet["turetilmis"] += 1
                satirlar.append({"donem": n["donem"], "terazi": n["deger"], "durum": "türetilmiş (beyanda doğrudan yok)"}); continue
            try:
                cc = sec_json(n["kavram_url"])
            except Exception as e:
                satirlar.append({"donem": n["donem"], "terazi": n["deger"], "durum": f"SEC'e ulaşılamadı: {e}"}); continue
            bulunan = None
            for birim, olgular in (cc.get("units") or {}).items():
                for f in olgular:
                    if f.get("accn") == n.get("accn") and f.get("end") == n["bitis"] and (f.get("start") or "") == (n.get("baslangic") or ""):
                        bulunan = (birim, f["val"]); break
                if bulunan:
                    break
            if not bulunan:
                ozet["bulunamadi"] += 1
                satirlar.append({"donem": n["donem"], "terazi": n["deger"], "durum": "SEC'te aynı beyan/dönem bulunamadı",
                                 "kavram": n["kavram"], "accn": n["accn"]}); continue
            birim, ham = bulunan
            s = {"donem": n["donem"], "terazi": n["deger"], "sec_ham": ham, "sec_birim": birim, "kavram": n["kavram"],
                 "accn": n["accn"], "form": n.get("form"), "beyan_url": n.get("beyan_url")}
            beklenen = ham
            if adr and adr != 1 and mt in ("hisse_sayisi", "dolasimdaki_hisse"):
                beklenen = ham / adr
            if birim.upper().startswith("USD") or birim == "shares" or birim == "pure":
                fark = abs(n["deger"] - beklenen) / max(1.0, abs(beklenen))
                s["durum"] = "eşleşti" if fark <= 0.001 else f"FARKLI (%{fark * 100:.2f})"
                ozet["eslesti" if fark <= 0.001 else "farkli"] += 1
            else:
                s["durum"] = f"çevrilmiş: ham {birim}, Terazi USD; ima edilen kur {ham / n['deger']:.4f} {birim}/USD" if n["deger"] else "çevrilmiş"
                ozet["eslesti"] += 1
            satirlar.append(s)
        sonuc[mt] = {"para_birimi": pb, "adr_orani": adr, "kavram_ozeti": sorted({x.get("kavram") for x in satirlar if x.get("kavram")}),
                     "noktalar": satirlar}
    return {"ticker": t, "ozet": ozet, "metrikler": sonuc,
            "not": "eşleşti = Terazi değeri, aynı beyandaki SEC olgusuyla aynı. Çevrilmiş değerlerde kuru kontrol et."}


def t_ai_alintilar(a):
    """AI çıktılarındaki alıntıları önbellekteki belge metninde arar."""
    s = _cik(a["ticker"])
    cik = s["cik"]
    lim = min(int(a.get("limit") or 40), 200)
    kayit = []
    hedefler = _db_sorgu("SELECT accn, filed, metrik, aciklama, mali_yil, ceyrek, alt, ust, birim, alinti, sonuc, gerceklesen "
                         "FROM ai_hedef WHERE cik=? ORDER BY filed DESC LIMIT ?", (cik, lim))
    for h in hedefler:
        kayit.append({"tur": "hedef", **h})
    try:
        b = _db_tek("SELECT accn, filed, etiket, gerekce, alinti, hacim_degisimi, hacim_alinti FROM ai_buyume WHERE cik=?", (cik,))
        if b:
            kayit.append({"tur": "buyume_turu", **b})
    except sqlite3.Error:
        pass
    prof = _db_tek("SELECT accn, filed, moat, ceo, ceo_baslangic, sonuc FROM ai_profil WHERE cik=?", (cik,))
    if prof:
        try:
            ps = json.loads(prof.get("sonuc") or "{}")
        except Exception:
            ps = {}
        for k, v in (ps.items() if isinstance(ps, dict) else []):
            if isinstance(v, str) and k.endswith("alinti"):
                kayit.append({"tur": f"profil.{k}", "accn": prof["accn"], "filed": prof["filed"], "alinti": v})
            if isinstance(v, list):
                for x in v:
                    if isinstance(x, dict) and x.get("alinti"):
                        kayit.append({"tur": f"profil.{k}", "accn": prof["accn"], "filed": prof["filed"], "alinti": x["alinti"],
                                      "icerik": {kk: vv for kk, vv in x.items() if kk != "alinti"}})
    if a.get("dogrula", True):
        metinler: dict[str, str | None] = {}
        for k in kayit:
            for alan in ("alinti", "hacim_alinti"):
                if not k.get(alan):
                    continue
                accn = k.get("accn")
                if accn not in metinler:
                    m = _belge_metni(cik, accn) if accn else None
                    metinler[accn] = _norm(m) if m else None
                if metinler[accn] is None:
                    k[f"{alan}_dogrulama"] = "belge önbellekte yok"
                else:
                    k[f"{alan}_dogrulama"] = _alinti_var(k[alan], metinler[accn])
            if k.get("accn"):
                k["beyan_url"] = f"https://www.sec.gov/Archives/edgar/data/{cik}/{k['accn'].replace('-', '')}/{k['accn']}-index.htm"
    sayac: dict[str, int] = {}
    for k in kayit:
        for alan in ("alinti_dogrulama", "hacim_alinti_dogrulama"):
            if k.get(alan):
                sayac[k[alan]] = sayac.get(k[alan], 0) + 1
    return {"ticker": s["ticker"], "ozet": sayac, "kayitlar": kayit}


def t_sirket_dosyasi(a):
    """Analiz öncesi doğrulanmış şirket dosyası: değerleme, girdiler, SEC karşılaştırması, AI alıntıları, uyarılar."""
    t = a["ticker"].upper()
    s = api("GET", f"/api/sirket/{t}")
    d = s.get("deger") or {}
    dosya = {"ticker": t, "ad": s.get("a"), "sektor": s.get("sektor"), "sic": s.get("sic"), "borsa": s.get("borsa"),
             "deger_turu": s.get("deger_turu"), "filtre_neden": s.get("filtre_neden"), "fiyat": s.get("fiyat"),
             "deger": d, "skor": s.get("skor"), "bayraklar": s.get("bayraklar"), "carpanlar": s.get("carpanlar"),
             "donemsel": s.get("donemsel"), "insider": s.get("insider"), "son_beyan": s.get("son_beyan"),
             "son_beyan_formu": s.get("son_beyan_formu")}
    uyarilar = []
    if a.get("dogrula", True):
        sd = t_sec_dogrula({"ticker": t, "son": a.get("son") or 4})
        dosya["sec_dogrulama"] = sd
        o = sd["ozet"]
        if o["farkli"]:
            uyarilar.append(f"{o['farkli']} değer SEC'teki ham olgudan farklı: sec_dogrulama'ya bak.")
        if o["bulunamadi"]:
            uyarilar.append(f"{o['bulunamadi']} değer SEC'te aynı beyan/dönemle bulunamadı.")
        try:
            al = t_ai_alintilar({"ticker": t, "dogrula": True, "limit": 30})
            dosya["ai_alintilar"] = al
            if al["ozet"].get("BULUNAMADI"):
                uyarilar.append(f"{al['ozet']['BULUNAMADI']} AI alıntısı belgede bulunamadı: o çıkarımlara güvenme.")
        except Hata as e:
            dosya["ai_alintilar"] = {"hata": str(e)}
    try:
        dosya["ai"] = api("GET", f"/api/sirket/{t}/ai")
    except Hata:
        dosya["ai"] = None
    vt = d.get("veri_tarihi")
    if vt and vt < time.strftime("%Y-%m-%d", time.gmtime(time.time() - 200 * 86400)):
        uyarilar.append(f"Son finansal dönem {vt}: 200 günden eski.")
    for n in d.get("notlar") or []:
        uyarilar.append("Terazi notu: " + n)
    dosya["uyarilar"] = uyarilar
    dosya["analiz_kurali"] = ("Önce uyarıları ve doğrulamayı oku. Doğrulanamayan rakamı analizde 'doğrulanmadı' diye işaretle. "
                              "Güncel olaylar için web'de araştır; Terazi'nin değerlemesi algoritmiktir, tavsiye değildir.")
    return dosya


# ---------------------------------------------------------------------------
def _s(**ozellik):
    gerekli = [k for k, v in ozellik.items() if v.pop("_gerekli", False)]
    return {"type": "object", "properties": ozellik, "required": gerekli, "additionalProperties": False}


TICKER = {"type": "string", "description": "Hisse kodu (ör. AAPL)", "_gerekli": True}

ARACLAR = [
    ("durum", "Terazi'nin genel durumu: açık mı, model/işçi, kuyruk, ilk okuma ilerlemesi, çalışan ve son işler.", _s(), t_durum, False),
    ("isler", "İş kuyruğu (veritabanından): durum/tür/metin filtresiyle; açık işlerin türlere göre özeti.",
     _s(durum={"type": "string", "enum": ["bekliyor", "calisiyor", "bitti", "hata"]}, tur={"type": "string"},
        ara={"type": "string"}, limit={"type": "integer"}), t_isler, False),
    ("log_oku", "Terazi günlükleri: terazi.log, cokme.log, mcp.log; seviye (ERROR, WARNING) ve metin filtresi.",
     _s(dosya={"type": "string", "enum": ["terazi", "cokme", "mcp"]}, satir={"type": "integer"},
        seviye={"type": "string"}, filtre={"type": "string"}), t_log, False),
    ("model", "Yerel modeli (llama-server) açar ya da kapatır. Kapalıyken AI işleri kuyrukta bekler.",
     _s(acik={"type": "boolean", "_gerekli": True}), t_model, True),
    ("isci", "İşçiyi (tüm arka plan işleri) duraklatır ya da başlatır.", _s(acik={"type": "boolean", "_gerekli": True}), t_isci, True),
    ("is_ekle", "Kuyruğa kullanıcı öncelikli iş ekler. tur: fiyat_gunluk, sec_gunluk, degerle_hepsi, site_yayinla, kod_yayinla, "
                "fred, altin, sec_tickers, logo_hepsi, fsnds_hepsi, insider_toplu, fiyat_gecmis, ai_ilk_okuma_planla, ai_haber_planla.",
     _s(tur={"type": "string", "_gerekli": True}, baslik={"type": "string"}, yuk={"type": "object"}), t_is_ekle, True),
    ("is_one_al", "Kuyruktaki bir işi öne alır (is_id: isler aracından).", _s(is_id={"type": "string", "_gerekli": True}), t_is_one_al, True),
    ("terazi", "Terazi'yi başlatır, durdurur ya da yeniden başlatır (yalnızca run.py ve model sunucusu; tarayıcı açmaz). "
               "Başlatınca model varsayılan olarak açılır.",
     _s(eylem={"type": "string", "enum": ["baslat", "durdur", "yeniden_baslat"], "_gerekli": True}, model_ac={"type": "boolean"}),
     t_terazi, True),
    ("model_bakim", "Model test seti, hız ölçümü, ilk okumayı planla, haber taraması planla.",
     _s(eylem={"type": "string", "enum": ["test", "hiz_olc", "ilk_okuma_planla", "haber_planla"], "_gerekli": True}), t_model_bakim, True),
    ("ara", "Şirket ara (ad ya da kod).", _s(sorgu={"type": "string", "_gerekli": True}), t_ara, False),
    ("sirket", "Şirket detayı: fiyat, değer aralığı (kötü/baz/iyi), varsayımlar, skor, bayraklar, çarpanlar, dönemsel değişim, insider.",
     _s(ticker=dict(TICKER)), t_sirket, False),
    ("finansal", "Finansal seriler (gelir, FAVÖK, SNA, HBK, net marj, hisse sayısı, net borç, ROIC, hissedara dönen) ve karşılaştırmalı grafikler.",
     _s(ticker=dict(TICKER), siklik={"type": "string", "enum": ["yillik", "ceyreklik"]}, son={"type": "integer"},
        metrikler={"type": "array", "items": {"type": "string"}}), t_finansal, False),
    ("segment", "Gelir kaynakları: ürün/hizmet, faaliyet segmenti ya da coğrafya.",
     _s(ticker=dict(TICKER), siklik={"type": "string", "enum": ["yillik", "ceyreklik"]},
        eksen={"type": "string", "enum": ["urun", "segment", "cografya"]}), t_segment, False),
    ("sirket_ai", "Yerel modelin şirket çıktıları: profil, yönetim karnesi, hedefler, haberler, model notu ve tanıtım notu.",
     _s(ticker=dict(TICKER)), t_sirket_ai, False),
    ("tara", "Haritadaki değerlenmiş şirketleri süz ve sırala (sektör, sinyal, güvenlik, getiri ekseni, iskonto, piyasa değeri).",
     _s(sektor={"type": "string"}, sinyal={"type": "string", "enum": ["AL", "SAT", "TUT"]}, tur={"type": "string"},
        min_guvenlik={"type": "number"}, min_getiri={"type": "number"}, min_iskonto={"type": "number"},
        min_piyasa_degeri={"type": "number"}, spekulatif_haric={"type": "boolean"}, portfoy={"type": "boolean"},
        siralama={"type": "string", "enum": ["getiri", "guvenlik", "iskonto", "piyasa_degeri"]}, limit={"type": "integer"}),
     t_tara, False),
    ("firsatlar", "Fırsatlar ya da tehlikeler listesi.", _s(tur={"type": "string", "enum": ["firsat", "tehlike"]}, limit={"type": "integer"}),
     t_firsatlar, False),
    ("bildirimler", "Son günlerin bildirimleri (fırsat, düşüş, portföy).", _s(gun={"type": "integer"}), t_bildirimler, False),
    ("makro", "Makro veriler: M2, faiz, enflasyon varsayımı, altın.", _s(), t_makro, False),
    ("portfoy", "Portföy (işlemler, pozisyonlar, USD ve gram altın getirisi) ve izleme listesi.", _s(), t_portfoy, False),
    ("portfoy_islem", "Portföye işlem ekler ya da siler. Silme yalnızca kullanıcı açıkça isterse ve onay=true ile.",
     _s(eylem={"type": "string", "enum": ["ekle", "sil"], "_gerekli": True}, ticker={"type": "string"},
        tur={"type": "string", "enum": ["al", "sat"]}, adet={"type": "number"}, fiyat_usd={"type": "number"},
        tarih={"type": "string"}, notlar={"type": "string"}, duygu={"type": "string"}, islem_id={"type": "string"},
        onay={"type": "boolean"}), t_portfoy_islem, True),
    ("izleme", "İzleme listesine ekler ya da çıkarır.", _s(ticker=dict(TICKER), cikar={"type": "boolean"}), t_izleme, True),
    ("ayarlar", "Tüm ayarlar (eşikler, ağırlıklar, varsayımlar, AI).", _s(), t_ayarlar, False),
    ("ayar_degistir", "Tek bir ayarı değiştirir (yol: 'degerleme.ince_marj_esik' gibi). Terazi ardından tümünü yeniden değerler.",
     _s(yol={"type": "string", "_gerekli": True}, deger={"_gerekli": True}), t_ayar_degistir, True),
    ("karsilastir", "En fazla 8 şirketi değer, varsayım ve çarpanlarla yan yana koyar.",
     _s(tickerlar={"type": "array", "items": {"type": "string"}, "_gerekli": True}), t_karsilastir, False),
    ("sql", "Terazi veritabanında salt okunur tek SELECT/WITH sorgusu (tablolar aracıyla şemaya bak).",
     _s(sorgu={"type": "string", "_gerekli": True}, limit={"type": "integer"}), t_sql, False),
    ("tablolar", "Veritabanı tabloları ve şemaları.", _s(), t_tablolar, False),
    ("karar_kaydi", "docs/karar-kaydi.md: madde numarasıyla, metin aramasıyla ya da son maddeler.",
     _s(numara={"type": "integer"}, ara={"type": "string"}), t_karar_kaydi, False),
    ("sirket_islem", "Şirket işlemi kuyruğa: yeniden_oku (AI belgeleri), sec_yenile (finansalları SEC'ten yenile), "
                     "tanitim_notu (yerel model yazar), sebep_arastir.",
     _s(ticker=dict(TICKER), eylem={"type": "string", "enum": ["yeniden_oku", "sec_yenile", "tanitim_notu", "sebep_arastir"],
                                    "_gerekli": True}), t_sirket_islem, True),
    ("sohbet", "Yerel modelle sohbet: metin ile gönder (oturum döner), oturum ile yanıtları oku.",
     _s(metin={"type": "string"}, oturum={"type": "string"}, ticker={"type": "string"}), t_sohbet, True),
    ("kaynak", "Bir metrik serisinin kaynağı: her değer için XBRL kavramı, beyan (accession, form, tarih), para birimi ve SEC bağlantıları.",
     _s(ticker=dict(TICKER), metrik={"type": "string"}, siklik={"type": "string", "enum": ["yillik", "ceyreklik"]},
        son={"type": "integer"}), t_kaynak, False),
    ("sec_dogrula", "DOĞRULAMA: Terazi'deki değerleri SEC'teki ham XBRL olgusuyla (aynı beyan, aynı dönem) karşılaştırır. "
                    "Varsayılan: gelir, net kâr, faaliyet nakdi, yatırım harcaması, hisse bazlı ödeme, dolaşımdaki hisse, nakit, uzun borç.",
     _s(ticker=dict(TICKER), metrikler={"type": "array", "items": {"type": "string"}},
        siklik={"type": "string", "enum": ["yillik", "ceyreklik"]}, son={"type": "integer"}), t_sec_dogrula, False),
    ("ai_alintilar", "DOĞRULAMA: yerel modelin hedef, profil ve büyüme türü alıntılarını önbellekteki belge metninde arar.",
     _s(ticker=dict(TICKER), dogrula={"type": "boolean"}, limit={"type": "integer"}), t_ai_alintilar, False),
    ("sirket_dosyasi", "ANALİZDEN ÖNCE BUNU ÇAĞIR: doğrulanmış şirket dosyası. Değerleme ve girdileri, SEC karşılaştırması, "
                       "AI alıntı doğrulaması, model çıktıları ve uyarılar.",
     _s(ticker=dict(TICKER), dogrula={"type": "boolean"}, son={"type": "integer"}), t_sirket_dosyasi, False),
]
TABLO = {ad: (fn, yazar) for ad, _, _, fn, yazar in ARACLAR}

TALIMAT = """Terazi: Arda'nın kişisel hisse değer tarama aracı (şirket PC'si, yerel). Sayıları algoritma hesaplar; yerel model metin okur.
Kurallar:
1. Analizden önce doğrula: sirket_dosyasi (ya da sec_dogrula + ai_alintilar). SEC'le eşleşmeyen ya da alıntısı bulunamayan bilgiyi analizde "doğrulanmadı" diye işaretle; güncel olaylar için web'de araştır.
2. Değişiklik yapan araçlar (model, isci, is_ekle, is_one_al, terazi, model_bakim, ayar_degistir, sirket_islem, portfoy_islem, izleme, sohbet) kullanıcının isteğiyle kullanılır; portföy silme yalnızca açık onayla.
3. Değerleme algoritmiktir; tavsiye değildir, karar kullanıcınındır.
4. gizli\\terazi.env okunmaz."""

ISTEMLER = {
    "dogrulanmis_analiz": {
        "description": "Bir şirketi önce Terazi verisini doğrulayıp sonra analiz et.",
        "arguments": [{"name": "ticker", "description": "Hisse kodu", "required": True}],
        "metin": ("{ticker} için: 1) sirket_dosyasi(ticker='{ticker}', dogrula=true) çağır. 2) Uyarıları ve SEC/alıntı "
                  "doğrulamasını özetle; tutarsızlık varsa kaynak aracıyla incele. 3) Güncel haberleri web'de araştır. "
                  "4) Ancak sonra analiz et: iş modeli, değer aralığı ve varsayımlar, riskler, ilk bakışta görünmeyenler, "
                  "izlenecek 3 konu. Doğrulanmamış rakamları işaretle; tavsiye verme."),
    },
    "sistem_saglik": {
        "description": "Terazi'nin sağlık kontrolü.",
        "arguments": [],
        "metin": ("durum, isler(durum='hata'), log_oku(seviye='ERROR', satir=50) ve log_oku(dosya='cokme', satir=30) çağır; "
                  "model kapalıysa söyle; sorunları ve önerilen adımları özetle."),
    },
}


# ---------------------------------------------------------------------------
def _yaz(mesaj: dict) -> None:
    sys.stdout.buffer.write((json.dumps(mesaj, ensure_ascii=False) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _sonuc_metni(veri) -> str:
    m = json.dumps(veri, ensure_ascii=False, default=str)
    if len(m) > 90_000:
        m = m[:90_000] + ' …[kısaltıldı: daha dar bir sorgu kullan]'
    return m


def isle(mesaj: dict) -> dict | None:
    yontem, kimlik, p = mesaj.get("method"), mesaj.get("id"), mesaj.get("params") or {}
    if kimlik is None:  # bildirim
        return None
    if yontem == "initialize":
        return {"protocolVersion": p.get("protocolVersion") or PROTOKOL,
                "capabilities": {"tools": {"listChanged": False}, "prompts": {"listChanged": False}},
                "serverInfo": {"name": "terazi", "title": "Terazi", "version": SURUM}, "instructions": TALIMAT}
    if yontem == "ping":
        return {}
    if yontem == "tools/list":
        return {"tools": [{"name": ad, "description": acik, "inputSchema": sema,
                           "annotations": {"readOnlyHint": not yazar, "destructiveHint": ad in ("terazi", "portfoy_islem"),
                                           "openWorldHint": ad in ("sec_dogrula", "sirket_dosyasi")}}
                          for ad, acik, sema, _, yazar in ARACLAR]}
    if yontem == "tools/call":
        ad, arg = p.get("name"), p.get("arguments") or {}
        if ad not in TABLO:
            raise LookupError(f"bilinmeyen araç: {ad}")
        fn, yazar = TABLO[ad]
        t0 = time.time()
        try:
            veri = fn(arg)
            log.info("araç %s %s (%.1f sn)%s", ad, json.dumps(arg, ensure_ascii=False)[:200], time.time() - t0, " [yazma]" if yazar else "")
            return {"content": [{"type": "text", "text": _sonuc_metni(veri)}], "isError": False}
        except Hata as e:
            log.warning("araç %s hata: %s", ad, e)
            return {"content": [{"type": "text", "text": f"Hata: {e}"}], "isError": True}
        except Exception as e:
            log.error("araç %s beklenmeyen hata: %s\n%s", ad, e, traceback.format_exc())
            return {"content": [{"type": "text", "text": f"Beklenmeyen hata: {type(e).__name__}: {e}"}], "isError": True}
    if yontem == "prompts/list":
        return {"prompts": [{"name": ad, "description": v["description"], "arguments": v["arguments"]} for ad, v in ISTEMLER.items()]}
    if yontem == "prompts/get":
        v = ISTEMLER.get(p.get("name"))
        if not v:
            raise LookupError("bilinmeyen istem")
        metin = v["metin"].format(**{k: str(x) for k, x in (p.get("arguments") or {}).items()}) if v["arguments"] else v["metin"]
        return {"description": v["description"], "messages": [{"role": "user", "content": {"type": "text", "text": metin}}]}
    if yontem in ("resources/list", "resources/templates/list"):
        return {"resources": []} if yontem == "resources/list" else {"resourceTemplates": []}
    raise NotImplementedError(yontem)


def main():
    log.info("MCP sunucusu başladı (pid %s, sürüm %s, veri %s)", os.getpid(), SURUM, VERI)
    for satir in sys.stdin.buffer:
        satir = satir.strip()
        if not satir:
            continue
        try:
            mesaj = json.loads(satir.decode("utf-8"))
        except Exception:
            _yaz({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "ayrıştırılamadı"}})
            continue
        kimlik = mesaj.get("id")
        try:
            sonuc = isle(mesaj)
            if sonuc is not None:
                _yaz({"jsonrpc": "2.0", "id": kimlik, "result": sonuc})
        except NotImplementedError as e:
            _yaz({"jsonrpc": "2.0", "id": kimlik, "error": {"code": -32601, "message": f"yöntem yok: {e}"}})
        except LookupError as e:
            _yaz({"jsonrpc": "2.0", "id": kimlik, "error": {"code": -32602, "message": str(e)}})
        except Exception as e:
            log.error("istek hatası: %s\n%s", e, traceback.format_exc())
            _yaz({"jsonrpc": "2.0", "id": kimlik, "error": {"code": -32603, "message": str(e)}})


if __name__ == "__main__":
    main()

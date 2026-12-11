"""Yerel web sunucusu: 127.0.0.1 üzerinde arayüz dosyaları + JSON API.

Her /api/ isteği `X-Terazi-Anahtar` başlığı ister (yerel bile olsa). Arayüz, anahtarı
sunucunun index.html'e gömdüğü değerden alır. Sözleşme: /api/openapi.json
"""
from __future__ import annotations

import json
import logging
import mimetypes
import re
import secrets
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import SURUM, ayar, kuyruk as kq, logo, ulid, veriler
from .store import simdi

log = logging.getLogger("terazi.api")

OPENAPI = {
    "openapi": "3.1.0",
    "info": {"title": "Terazi yerel API", "version": SURUM,
             "description": "Yerel (127.0.0.1) ve ileride bulut (Cloudflare) sürümünün ortak sözleşmesi."},
    "servers": [{"url": "http://127.0.0.1:8765"}],
    "components": {"securitySchemes": {"anahtar": {"type": "apiKey", "in": "header", "name": "X-Terazi-Anahtar"}}},
    "security": [{"anahtar": []}],
    "paths": {
        "/api/durum": {"get": {"summary": "İşçi, model ve kuyruk durumu"}},
        "/api/harita": {"get": {"summary": "Haritadaki tüm şirketler (x: güvenlik, y: beklenen getiri, −1..+1)"}},
        "/api/firsatlar": {"get": {"summary": "Fırsatlar ya da tehlikeler", "parameters": [
            {"name": "tur", "in": "query", "schema": {"type": "string", "enum": ["firsat", "tehlike"]}},
            {"name": "limit", "in": "query", "schema": {"type": "integer"}}]}},
        "/api/bildirimler": {"get": {"summary": "Son bildirimler"}},
        "/api/ara": {"get": {"summary": "Şirket ara", "parameters": [{"name": "q", "in": "query", "schema": {"type": "string"}}]}},
        "/api/sirket/{ticker}": {"get": {"summary": "Şirket detayı"}},
        "/api/sirket/{ticker}/finansal": {"get": {"summary": "Finansal grafikler ve karşılaştırmalar", "parameters": [
            {"name": "siklik", "in": "query", "schema": {"type": "string", "enum": ["yillik", "ceyreklik"]}}]}},
        "/api/sirket/{ticker}/segment": {"get": {"summary": "Gelir kaynakları (segment)", "parameters": [
            {"name": "siklik", "in": "query", "schema": {"type": "string"}},
            {"name": "eksen", "in": "query", "schema": {"type": "string", "enum": ["urun", "faaliyet", "cografya"]}}]}},
        "/api/sirket/{ticker}/band": {"get": {"summary": "Son 2 yıl fiyat ve değer aralığı"}},
        "/api/makro": {"get": {"summary": "Makro göstergeler, altın, enflasyon varsayımı"}},
        "/api/isler": {"get": {"summary": "İş kuyruğu"}},
        "/api/isler/{id}/one-al": {"post": {"summary": "İşi öne al"}},
        "/api/isler/ekle": {"post": {"summary": "Elle iş ekle (fiyat_gunluk, sec_gunluk, degerle_hepsi, site_yayinla…)"}},
        "/api/model": {"post": {"summary": "Modeli aç/kapat", "requestBody": {"content": {"application/json": {
            "schema": {"type": "object", "properties": {"acik": {"type": "boolean"}}}}}}}},
        "/api/isci": {"post": {"summary": "İşçiyi duraklat/devam ettir"}},
        "/api/ayarlar": {"get": {"summary": "Tüm eşik, ağırlık ve varsayımlar"}, "put": {"summary": "Ayarları değiştir"}},
        "/api/portfoy": {"get": {"summary": "Portföy (yalnızca yerel)"}, "post": {"summary": "İşlem ekle"}},
        "/api/portfoy/{id}": {"delete": {"summary": "İşlemi sil"}},
        "/api/izleme": {"get": {"summary": "İzleme listesi"}, "post": {"summary": "Ekle/çıkar"}},
        "/api/filtreler": {"get": {"summary": "Kayıtlı filtre setleri"}, "post": {"summary": "Filtre seti kaydet"}},
        "/api/ai/ilk-okuma": {"get": {"summary": "İlk geriye dönük okumanın ilerlemesi, hızı, tahmini bitişi"},
                              "post": {"summary": "İlk okumayı planla (önce adaylar, sonra piyasa değeri)"}},
        "/api/ai/olcum": {"post": {"summary": "Model hız ölçümünü kuyruğa ekle"}},
        "/api/ai/test": {"post": {"summary": "Model test setini kuyruğa ekle (okuma kalitesi)"}},
        "/api/sirket/{ticker}/ai": {"get": {"summary": "Model notu, yönetim karnesi, profil, haberler, 'Sebebini araştır' sonucu"}},
        "/api/sirket/{ticker}/not": {"get": {"summary": "Şirket tanıtım notu (Markdown)"},
                                     "post": {"summary": "Tanıtım notu yazdır (kuyruğa, öncelikli)"}},
        "/api/sirket/{ticker}/sebep": {"post": {"summary": "Fiyat hareketinin sebebini araştır (kuyruğa, öncelikli)"}},
        "/api/sirket/{ticker}/yeniden-oku": {"post": {"summary": "Şirketin tüm belgelerini ve profilini yeniden okut (kuyruğa)"}},
        "/api/raporlar": {"get": {"summary": "Yazılmış tanıtım notlarının listesi"}},
        "/api/sohbet": {"post": {"summary": "Sohbete mesaj gönder {oturum?, metin, ticker?}"}},
        "/api/sohbet/{oturum}": {"get": {"summary": "Sohbet geçmişi ve yanıt bekleniyor mu"}},
    },
}


class Sunucu:
    def __init__(self, motor, port: int = ayar.YEREL_PORT):
        self.m = motor
        self.port = port
        anahtar = motor.durum_al("api_anahtari")
        if not anahtar:
            anahtar = secrets.token_urlsafe(24)
            motor.durum_yaz("api_anahtari", anahtar)
        self.anahtar = anahtar
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), self._isleyici())
        self.httpd.daemon_threads = True

    def baslat(self):
        threading.Thread(target=self.httpd.serve_forever, name="api", daemon=True).start()
        log.info("yerel arayüz: http://127.0.0.1:%s/", self.port)

    def durdur(self):
        self.httpd.shutdown()

    def _isleyici(self):
        sunucu = self

        class Isleyici(BaseHTTPRequestHandler):
            server_version = "Terazi/" + SURUM

            def log_message(self, fmt, *args):
                log.debug("%s - %s", self.address_string(), fmt % args)

            # ---------------------------------------------------------- yardımcılar
            def _gonder(self, kod, govde: bytes, tur="application/json; charset=utf-8", onbellek=False):
                self.send_response(kod)
                self.send_header("Content-Type", tur)
                self.send_header("Content-Length", str(len(govde)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "max-age=3600" if onbellek else "no-store")
                self.end_headers()
                self.wfile.write(govde)

            def _json(self, o, kod=200):
                self._gonder(kod, json.dumps(o, ensure_ascii=False, default=str).encode("utf-8"))

            def _govde(self):
                n = int(self.headers.get("Content-Length") or 0)
                if n <= 0:
                    return {}
                return json.loads(self.rfile.read(min(n, 2_000_000)).decode("utf-8") or "{}")

            def _yetkili(self):
                return secrets.compare_digest(self.headers.get("X-Terazi-Anahtar", ""), sunucu.anahtar)

            # ---------------------------------------------------------- yöntemler
            def do_GET(self):
                self._yonlendir("GET")

            def do_POST(self):
                self._yonlendir("POST")

            def do_PUT(self):
                self._yonlendir("PUT")

            def do_DELETE(self):
                self._yonlendir("DELETE")

            def _yonlendir(self, yontem):
                u = urllib.parse.urlparse(self.path)
                yol = urllib.parse.unquote(u.path)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                try:
                    if yol.startswith("/api/"):
                        if yol == "/api/openapi.json":
                            return self._json(OPENAPI)
                        if not self._yetkili():
                            return self._json({"hata": "X-Terazi-Anahtar başlığı gerekli"}, 401)
                        return self._api(yontem, yol, q)
                    if yontem != "GET":
                        return self._json({"hata": "yöntem yok"}, 405)
                    return self._statik(yol)
                except Exception as e:
                    log.exception("istek hatası %s", yol)
                    return self._json({"hata": f"{type(e).__name__}: {e}"}, 500)

            def _statik(self, yol):
                m = re.fullmatch(r"/veri/logo/([A-Za-z0-9.\-]+)\.(png|jpg|ico|webp|gif)", yol)
                if m:
                    p = logo.yol(m.group(1))
                    if not p:
                        return self._gonder(404, b"")
                    return self._gonder(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "image/png", True)
                if yol in ("", "/"):
                    yol = "/index.html"
                hedef = (ayar.WEB_KLASORU / yol.lstrip("/")).resolve()
                if ayar.WEB_KLASORU.resolve() not in hedef.parents or not hedef.is_file():
                    hedef = ayar.WEB_KLASORU / "index.html"   # tek sayfa uygulaması
                icerik = hedef.read_bytes()
                if hedef.name == "index.html":
                    gom = (f'<script>window.TERAZI_MOD="yerel";window.TERAZI_ANAHTAR="{sunucu.anahtar}";</script>').encode()
                    icerik = icerik.replace(b"<!--TERAZI_MOD-->", gom)
                tur = mimetypes.guess_type(hedef.name)[0] or "application/octet-stream"
                if tur.startswith("text/") or tur in ("application/javascript",):
                    tur += "; charset=utf-8"
                self._gonder(200, icerik, tur)

            def _api(self, yontem, yol, q):
                m = sunucu.m
                parca = yol.strip("/").split("/")[1:]
                if yontem == "GET":
                    if parca == ["durum"]:
                        return self._json(veriler.durum(m))
                    if parca == ["harita"]:
                        return self._json(veriler.harita(m))
                    if parca == ["firsatlar"]:
                        return self._json(veriler.firsatlar(m, q.get("tur", "firsat"), int(q.get("limit", 100))))
                    if parca == ["bildirimler"]:
                        return self._json(veriler.bildirimler(m, int(q.get("gun", 3))))
                    if parca == ["ara"]:
                        return self._json(veriler.ara(m, q.get("q", "")))
                    if parca == ["makro"]:
                        return self._json(veriler.makro(m))
                    if parca == ["isler"]:
                        return self._json(veriler.isler(m))
                    if parca == ["ai", "ilk-okuma"]:
                        return self._json(veriler.ilk_okuma(m))
                    if parca == ["raporlar"]:
                        return self._json(veriler.raporlar(m))
                    if len(parca) == 2 and parca[0] == "sohbet":
                        return self._json(veriler.sohbet(m, parca[1]))
                    if parca == ["ayarlar"]:
                        return self._json({"ayarlar": m.ayarlar(), "varsayilan": ayar.VARSAYILAN,
                                           "sektorler": ayar.SEKTORLER, "yerel": ayar.yerel_ayar(),
                                           "baslangic_kisayolu": _kisayol_var()})
                    if parca == ["portfoy"]:
                        return self._json(veriler.portfoy(m))
                    if parca == ["izleme"]:
                        return self._json(m.s.sorgu("SELECT ticker FROM izleme ORDER BY ticker"))
                    if parca == ["filtreler"]:
                        return self._json([{**r, "secimler": json.loads(r["secimler"] or "{}")}
                                           for r in m.s.sorgu("SELECT id, ad, secimler FROM filtre_seti ORDER BY ad")])
                    if len(parca) >= 2 and parca[0] == "sirket":
                        t = parca[1].upper()
                        if len(parca) == 2:
                            d = veriler.sirket_detay(m, t)
                        elif parca[2] == "finansal":
                            d = veriler.finansal(m, t, q.get("siklik", "yillik"))
                        elif parca[2] == "segment":
                            d = veriler.segment(m, t, q.get("siklik", "yillik"), q.get("eksen", "urun"))
                        elif parca[2] == "band":
                            d = veriler.fiyat_deger_bandi(m, t)
                        elif parca[2] == "ai":
                            d = veriler.sirket_ai(m, t)
                        elif parca[2] == "not":
                            d = veriler.tanitim_notu(m, t)
                        elif parca[2] == "kaynak":
                            d = veriler.kaynak(m, t, q.get("metrik", "gelir"), q.get("siklik", "yillik"),
                                               int(q.get("son", 12)))
                        else:
                            d = None
                        return self._json(d) if d is not None else self._json({"hata": "bulunamadı"}, 404)
                if yontem == "POST":
                    g = self._govde()
                    if parca == ["ai", "olcum"]:
                        i = m.q.ekle("ai_olcum", {}, kq.ONCELIK_KULLANICI, "Model hız ölçümü", model_gerekli=True,
                                     tekil="ai_olcum")
                        return self._json({"id": i})
                    if parca == ["ai", "test"]:
                        i = m.q.ekle("ai_test", {}, kq.ONCELIK_KULLANICI, "Model test seti", model_gerekli=True, tekil="ai_test")
                        return self._json({"id": i})
                    if parca == ["ai", "ilk-okuma"]:
                        i = m.q.ekle("ai_ilk_okuma_planla", {}, kq.ONCELIK_KULLANICI, "İlk okumayı planla",
                                     tekil="ai_ilk_okuma_planla")
                        return self._json({"id": i})
                    if len(parca) == 3 and parca[0] == "sirket" and parca[2] in ("not", "sebep"):
                        srk = m.s.tek("SELECT cik, ticker FROM sirket WHERE ticker=?", (parca[1].upper(),))
                        if not srk:
                            return self._json({"hata": "bulunamadı"}, 404)
                        tur = "ai_" + parca[2]
                        baslik = ("Tanıtım notu: " if parca[2] == "not" else "Sebebini araştır: ") + srk["ticker"]
                        i = m.q.ekle(tur, {"cik": srk["cik"], "ticker": srk["ticker"]}, kq.ONCELIK_KULLANICI, baslik,
                                     model_gerekli=True, tekil=f"{tur}:{srk['cik']}")
                        return self._json({"id": i, "model_acik": m.model_acik})
                    if len(parca) == 3 and parca[0] == "sirket" and parca[2] == "yeniden-oku":
                        srk = m.s.tek("SELECT cik FROM sirket WHERE ticker=?", (parca[1].upper(),))
                        if not srk:
                            return self._json({"hata": "bulunamadı"}, 404)
                        from .ai import isci as ai_isci
                        return self._json({"sonuc": ai_isci.yeniden_oku(m, srk["cik"]), "model_acik": m.model_acik})
                    if parca == ["sohbet"]:
                        metin = str(g.get("metin") or "").strip()[:4000]
                        if not metin:
                            return self._json({"hata": "boş mesaj"}, 400)
                        oturum = str(g.get("oturum") or ulid.yeni())[:40]
                        ticker = (str(g.get("ticker") or "").upper()[:12]) or None
                        t0 = simdi()
                        m.s.calistir("INSERT INTO ai_sohbet (id,oturum,rol,metin,ticker,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                                     (ulid.yeni(), oturum, "kullanici", metin, ticker, t0, t0))
                        m.q.ekle("ai_sohbet", {"oturum": oturum, "ticker": ticker}, kq.ONCELIK_KULLANICI - 1, "Sohbet yanıtı",
                                 model_gerekli=True)
                        return self._json({"oturum": oturum, "model_acik": m.model_acik})
                    if parca == ["model"]:
                        return self._json({"sonuc": m.model_ac() if g.get("acik") else m.model_kapat()})
                    if parca == ["isci"]:
                        m.durum_yaz("isci_acik", bool(g.get("acik", True)))
                        return self._json({"isci_acik": m.isci_acik})
                    if len(parca) == 3 and parca[0] == "isler" and parca[2] == "one-al":
                        m.q.one_al(parca[1])
                        return self._json({"tamam": True})
                    if parca == ["isler", "ekle"]:
                        izinli = {"fiyat_gunluk", "sec_gunluk", "degerle_hepsi", "site_yayinla", "kod_yayinla",
                                  "fred", "altin", "sec_tickers", "logo_hepsi", "fsnds_hepsi", "insider_toplu",
                                  "fiyat_gecmis", "ai_ilk_okuma_planla", "ai_haber_planla"}
                        tur = g.get("tur")
                        if tur not in izinli:
                            return self._json({"hata": "izin verilmeyen iş"}, 400)
                        i = m.q.ekle(tur, g.get("yuk") or {}, kq.ONCELIK_KULLANICI, g.get("baslik") or tur, tekil=tur)
                        return self._json({"id": i})
                    if parca == ["sirket_yenile"]:
                        srk = m.s.tek("SELECT cik, ticker FROM sirket WHERE ticker=?", (str(g.get("ticker", "")).upper(),))
                        if not srk:
                            return self._json({"hata": "bulunamadı"}, 404)
                        i = m.q.ekle("sec_sirket", {"cik": srk["cik"], "ticker": srk["ticker"]}, kq.ONCELIK_KULLANICI,
                                     f"Yenile: {srk['ticker']}", tekil=f"sec_sirket:{srk['cik']}")
                        return self._json({"id": i})
                    if parca == ["portfoy"]:
                        return self._json(_portfoy_ekle(m, g))
                    if parca == ["izleme"]:
                        t = str(g.get("ticker", "")).upper()
                        if g.get("cikar"):
                            m.s.calistir("DELETE FROM izleme WHERE ticker=?", (t,))
                        else:
                            m.s.upsert("izleme", {"ticker": t}, ["ticker"])
                        return self._json({"tamam": True})
                    if parca == ["filtreler"]:
                        i = g.get("id") or ulid.yeni()
                        m.s.upsert("filtre_seti", {"id": i, "ad": g.get("ad") or "Filtre",
                                                   "secimler": json.dumps(g.get("secimler") or {}, ensure_ascii=False)}, ["id"])
                        return self._json({"id": i})
                    if parca == ["baslangic"]:
                        return self._json({"acik": _kisayol_ayarla(bool(g.get("acik")))})
                if yontem == "PUT" and parca == ["ayarlar"]:
                    yeni = self._govde()
                    a = m.ayarlari_yaz(yeni)
                    m.q.ekle("degerle_hepsi", {}, kq.ONCELIK_KULLANICI, "Ayarlar değişti: yeniden değerle",
                             tekil="degerle_hepsi")
                    return self._json({"ayarlar": a})
                if yontem == "DELETE":
                    if len(parca) == 2 and parca[0] == "portfoy":
                        m.s.calistir("DELETE FROM portfoy_islem WHERE id=?", (parca[1],))
                        return self._json({"tamam": True})
                    if len(parca) == 2 and parca[0] == "filtreler":
                        m.s.calistir("DELETE FROM filtre_seti WHERE id=?", (parca[1],))
                        return self._json({"tamam": True})
                return self._json({"hata": "uç nokta yok"}, 404)

        return Isleyici


def _portfoy_ekle(m, g) -> dict:
    t = str(g.get("ticker", "")).upper().strip()
    tur = g.get("tur", "al")
    adet = float(g.get("adet") or 0)
    fiyat = float(g.get("fiyat_usd") or 0)
    if not t or tur not in ("al", "sat") or adet <= 0 or fiyat <= 0:
        raise ValueError("ticker, tür (al/sat), adet ve fiyat gerekli")
    tarih = g.get("tarih") or simdi()[:10]
    altin = m.s.tek("SELECT gram_usd FROM altin WHERE tarih<=? ORDER BY tarih DESC LIMIT 1", (tarih,)) \
        or m.s.tek("SELECT gram_usd FROM altin ORDER BY tarih ASC LIMIT 1")
    i = ulid.yeni()
    m.s.calistir("INSERT INTO portfoy_islem (id,tarih,ticker,tur,adet,fiyat_usd,gram_altin_usd,notlar,duygu,created_at,updated_at) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (i, tarih, t, tur, adet, fiyat, altin and altin["gram_usd"], g.get("notlar") or "", g.get("duygu") or "",
                  simdi(), simdi()))
    return {"id": i}


# ---------------------------------------------------------------------------
# Windows açılışında başlatma (kullanıcının Başlangıç klasörüne kısayol; admin gerekmez)
def _kisayol_yolu():
    import os
    from pathlib import Path
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Terazi.lnk"


def _kisayol_var() -> bool:
    p = _kisayol_yolu()
    return bool(p and p.exists())


def _kisayol_ayarla(acik: bool) -> bool:
    import subprocess
    p = _kisayol_yolu()
    if not p:
        return False
    if not acik:
        if p.exists():
            p.unlink()
        return False
    hedef = ayar.KOK / "python" / "pythonw.exe"
    betik = ayar.PROGRAM_KLASORU / "run.py"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{p}');"
          f"$s.TargetPath='{hedef}';$s.Arguments='\"{betik}\" --sessiz';"
          f"$s.WorkingDirectory='{ayar.KOK}';$s.Description='Terazi';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   capture_output=True, timeout=30, creationflags=0x08000000)
    return p.exists()

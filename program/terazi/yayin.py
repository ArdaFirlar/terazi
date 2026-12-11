"""GitHub Pages yayını (git kurulumu olmadan, yalnızca dışa doğru HTTPS ile GitHub API).

- Site: `gh-pages` dalına salt okunur kopya. Portföy, izleme listesi, ayarlar ve anahtarlar ASLA girmez.
- Kod: `main` dalına program kodu (gizli/, veri/, python/, kurulum/*.zip hariç).
Token: gizli/terazi.env → GITHUB_TOKEN (yalnızca bu depoya yazma yetkili, ince ayarlı).
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import time
from datetime import date, datetime, timezone

from . import ag, ayar, logo, veriler

log = logging.getLogger("terazi.yayin")
API = "https://api.github.com"
EN_FAZLA_BLOB = 400          # GitHub ikincil hız sınırına takılmamak için tur başına
BLOB_ARALIGI = 0.8           # saniye (dakikada ~75 içerik isteği)


class Github:
    def __init__(self, depo: str, token: str):
        self.depo = depo
        self.token = token

    def _b(self):
        return {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def cagir(self, yontem, yol, govde=None):
        veri = json.dumps(govde).encode() if govde is not None else None
        b = self._b()
        if veri is not None:
            b["Content-Type"] = "application/json"
        r = ag.istek(f"{API}/repos/{self.depo}{yol}", yontem=yontem, veri=veri, basliklar=b, deneme=3)
        return json.loads(r) if r else {}

    def dal_sha(self, dal) -> str | None:
        try:
            return self.cagir("GET", f"/git/ref/heads/{dal}")["object"]["sha"]
        except ag.AgHatasi as e:
            if e.kod in (404, 409):
                return None
            raise

    def agac(self, commit_sha) -> dict[str, str]:
        c = self.cagir("GET", f"/git/commits/{commit_sha}")
        t = self.cagir("GET", f"/git/trees/{c['tree']['sha']}?recursive=1")
        return {x["path"]: x["sha"] for x in t.get("tree", []) if x["type"] == "blob"}

    def bos_mu(self) -> bool:
        try:
            self.cagir("GET", "/git/refs")
            return False
        except ag.AgHatasi as e:
            if e.kod == 409:   # "Git Repository is empty."
                return True
            if e.kod == 404:
                return True
            raise

    def ilk_commit(self, dal: str):
        """Boş depoda Git Data API çalışmaz; Contents API ile ilk dosya oluşturulur."""
        icerik = base64.b64encode("# Terazi\n\nKişisel değer tarama aracı.\n".encode()).decode()
        self.cagir("PUT", "/contents/README.md", {"message": "Depoyu başlat", "content": icerik, "branch": dal})

    def gonder(self, dal: str, dosyalar: dict[str, bytes], mesaj: str, sil_digerleri: bool,
               ilerleme=None, en_fazla_blob: int = EN_FAZLA_BLOB) -> tuple[int, int]:
        """dosyalar: {yol: içerik}. Yalnızca değişenler için blob oluşturur. (yüklenen, kalan) döner."""
        ana = self.dal_sha(dal)
        mevcut = self.agac(ana) if ana else {}
        yeni_agac = {}
        if not sil_digerleri:
            yeni_agac.update(mevcut)
        bekleyen = []
        for yol, icerik in dosyalar.items():
            sha = git_sha(icerik)
            if mevcut.get(yol) == sha:
                yeni_agac[yol] = sha
            else:
                bekleyen.append((yol, icerik, sha))
        yuklenen = 0
        kalan = 0
        for i, (yol, icerik, sha) in enumerate(bekleyen):
            if yuklenen >= en_fazla_blob:
                kalan += 1
                if yol in mevcut:
                    yeni_agac[yol] = mevcut[yol]   # eski sürüm kalsın, sonraki turda güncellenir
                continue
            r = self.cagir("POST", "/git/blobs", {"content": base64.b64encode(icerik).decode(), "encoding": "base64"})
            yeni_agac[yol] = r["sha"]
            yuklenen += 1
            time.sleep(BLOB_ARALIGI)
            if ilerleme and i % 10 == 0:
                ilerleme(i / max(1, len(bekleyen)), f"{dal}: {i}/{len(bekleyen)} dosya")
        if not bekleyen and ana and set(yeni_agac) == set(mevcut):
            return 0, 0
        agac = [{"path": p, "mode": "100644", "type": "blob", "sha": s} for p, s in sorted(yeni_agac.items())]
        t = self.cagir("POST", "/git/trees", {"tree": agac})
        c = self.cagir("POST", "/git/commits", {"message": mesaj, "tree": t["sha"], "parents": [ana] if ana else []})
        if ana:
            self.cagir("PATCH", f"/git/refs/heads/{dal}", {"sha": c["sha"], "force": False})
        else:
            self.cagir("POST", "/git/refs", {"ref": f"refs/heads/{dal}", "sha": c["sha"]})
        return yuklenen, kalan

    def pages_ac(self, dal: str):
        try:
            self.cagir("GET", "/pages")
            return "zaten açık"
        except ag.AgHatasi as e:
            if e.kod != 404:
                raise
        self.cagir("POST", "/pages", {"source": {"branch": dal, "path": "/"}})
        return "açıldı"


def git_sha(icerik: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(icerik) + icerik).hexdigest()


def _js(o) -> bytes:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")


def _github(m):
    token = ayar.gizli("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN gizli/terazi.env içinde yok")
    return Github(m.ayarlar()["yayin"]["depo"], token)


# ---------------------------------------------------------------------------
def site_dosyalari(m, ilerleme=None) -> dict[str, bytes]:
    """Sitenin tüm dosyaları. Kişisel veri içermez."""
    a = m.ayarlar()
    d: dict[str, bytes] = {}
    web = ayar.WEB_KLASORU
    for p in web.rglob("*"):
        if p.is_file() and p.suffix in (".html", ".js", ".css", ".svg", ".png", ".ico", ".json", ".webmanifest"):
            icerik = p.read_bytes()
            if p.name == "index.html":
                icerik = icerik.replace(b"<!--TERAZI_MOD-->",
                                        b'<meta name="robots" content="noindex,nofollow">'
                                        b'<script>window.TERAZI_MOD="site";</script>')
            d[str(p.relative_to(web)).replace("\\", "/")] = icerik
    d["robots.txt"] = b"User-agent: *\nDisallow: /\n"
    d[".nojekyll"] = b""
    hrt = veriler.harita(m, site=True)
    d["veri/harita.json"] = _js(hrt)
    d["veri/durum.json"] = _js({**veriler.durum(m, site=True), "yayin_zamani": datetime.now().isoformat(timespec="minutes"),
                                "ilk_okuma": veriler.ilk_okuma(m)})
    d["veri/raporlar.json"] = _js(veriler.raporlar(m))
    d["veri/firsatlar.json"] = _js(veriler.firsatlar(m, "firsat", 150, site=True))
    d["veri/tehlikeler.json"] = _js(veriler.firsatlar(m, "tehlike", 150, site=True))
    d["veri/bildirimler.json"] = _js(veriler.bildirimler(m, 3, site=True))
    d["veri/makro.json"] = _js(veriler.makro(m))
    # Şirket detayları: en iyi fırsatlar + en büyükler + tehlikedekiler
    n = a["yayin"]["sirket_sayisi"]
    secim = [r["ticker"] for r in m.s.sorgu(
        "SELECT ticker FROM degerleme WHERE spekulatif=0 ORDER BY (x + y) DESC LIMIT ?", (n // 2,))]
    secim += [r["ticker"] for r in m.s.sorgu("SELECT ticker FROM degerleme ORDER BY piyasa_degeri DESC LIMIT ?", (n // 4,))]
    secim += [r["ticker"] for r in m.s.sorgu("SELECT ticker FROM degerleme ORDER BY (x + y) ASC LIMIT ?", (n // 4,))]
    secim += [r["t"] for r in veriler.raporlar(m)]          # tanıtım notu olanlar sitede de okunabilsin
    secim = list(dict.fromkeys(secim))
    onbellek = ayar.klasor("site_onbellek")
    for i, t in enumerate(secim):
        yol = onbellek / f"{t}.json"
        srk = m.s.tek("SELECT facts_tarihi FROM sirket WHERE ticker=?", (t,))
        taze = yol.exists() and (datetime.now().timestamp() - yol.stat().st_mtime < 6 * 86400) \
            and srk and srk["facts_tarihi"] and srk["facts_tarihi"] <= date.fromtimestamp(yol.stat().st_mtime).isoformat()
        if taze and _ai_degisti(m, t, yol.stat().st_mtime):
            taze = False
        if not taze:
            try:
                paket = {
                    "detay": veriler.sirket_detay(m, t, site=True),
                    "yillik": veriler.finansal(m, t, "yillik"),
                    "ceyreklik": veriler.finansal(m, t, "ceyreklik"),
                    "segment_yillik": veriler.segment(m, t, "yillik"),
                    "segment_ceyreklik": veriler.segment(m, t, "ceyreklik"),
                    "band": veriler.fiyat_deger_bandi(m, t),
                    "ai": veriler.sirket_ai(m, t),
                    "not": veriler.tanitim_notu(m, t),
                }
                yol.write_bytes(_js(paket))
            except Exception as e:
                log.warning("site paketi hazırlanamadı %s: %s", t, e)
                continue
        d[f"veri/sirket/{t}.json"] = yol.read_bytes()
        lp = logo.yol(t)
        if lp:
            d[f"veri/logo/{lp.name}"] = lp.read_bytes()
        if ilerleme and i % 20 == 0:
            ilerleme(0.5 * i / max(1, len(secim)), f"site paketi {i}/{len(secim)}")
    d["veri/sirketler.json"] = _js(secim)
    # Güvenlik: kişisel veri sızmadığını son kez denetle
    for yol, icerik in d.items():
        if yol.startswith("veri/") and (b'"pf"' in icerik or b"portfoy_islem" in icerik):
            raise RuntimeError(f"site dosyasında kişisel veri izi: {yol}")
    return d


def _ai_degisti(m, ticker: str, mtime: float) -> bool:
    """Önbellekteki paketten sonra modelin bu şirket için yeni bir şey yazıp yazmadığı."""
    try:
        r = m.s.tek("SELECT MAX(u) u FROM (SELECT MAX(o.updated_at) u FROM ai_okuma o JOIN sirket s ON s.cik=o.cik WHERE s.ticker=? "
                    "UNION ALL SELECT MAX(n.updated_at) FROM ai_not n WHERE n.ticker=? "
                    "UNION ALL SELECT MAX(k.updated_at) FROM ai_karne k JOIN sirket s ON s.cik=k.cik WHERE s.ticker=?)",
                    (ticker, ticker, ticker))
    except Exception:
        return False
    if not r or not r["u"]:
        return False
    return r["u"] > datetime.fromtimestamp(mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def yayinla(m, ilerleme=None) -> str:
    a = m.ayarlar()["yayin"]
    if not a["acik"]:
        return "yayın kapalı"
    gh = _github(m)
    if gh.bos_mu():
        gh.ilk_commit(a["kod_dali"])
    kod_notu = ""
    if kod_ozeti() != m.durum_al("kod_ozeti"):
        kod_notu = "; " + kod_yayinla(m, ilerleme)    # kod değiştiyse main dalını da güncelle
    dosyalar = site_dosyalari(m, ilerleme)
    yuk, kalan = gh.gonder(a["site_dali"], dosyalar, f"Site güncellemesi {date.today().isoformat()}", True,
                           (lambda o, ms: ilerleme(0.5 + o * 0.5, ms)) if ilerleme else None)
    kullanici = a["depo"].split("/")[0].lower()
    depo = a["depo"].split("/")[1]
    adres = f"https://{kullanici}.github.io/{depo}/"
    sonuc = pages_durumu(gh, a["site_dali"], adres)
    if sonuc.startswith("kapalı"):
        m.bildir("sistem", "GitHub Pages kapalı görünüyor", sonuc, tekrar_engel="pages_ac")
    m.durum_yaz("son_yayin", datetime.now().isoformat(timespec="minutes"))
    m.durum_yaz("site_adresi", adres)
    return f"{yuk} dosya yüklendi, {kalan} sonraki tura kaldı; site {sonuc}{kod_notu}"


def pages_durumu(gh, dal: str, adres: str) -> str:
    """Önce sitenin kendisine bakılır: yanıt veriyorsa Pages açıktır (token'ın Pages izni olmasa da).
    Site yanıt vermiyorsa Pages API ile açmayı dener; izin yoksa (403) elle açma tarifi döner."""
    try:
        ag.metin_al(adres + "robots.txt")
        return "yayında"
    except ag.AgHatasi:
        pass
    try:
        return "Pages " + gh.pages_ac(dal)
    except ag.AgHatasi as e:
        return (f"kapalı ya da henüz hazır değil (Pages API HTTP {e.kod}); gerekirse GitHub > Settings > Pages > "
                f"Branch: {dal} seçin")


KOD_HARIC = ("gizli", "veri", "python", "kurulum", "__pycache__", ".git")


def kod_dosyalari() -> dict[str, bytes]:
    kok = ayar.KOK
    d: dict[str, bytes] = {}
    for p in kok.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(kok)
        parcalar = rel.parts
        if parcalar[0] in KOD_HARIC or any(x == "__pycache__" for x in parcalar):
            continue
        if p.name in ("terazi-yerel.json",) or p.suffix in (".env", ".log", ".sqlite", ".zip", ".part", ".pyc", ".parquet"):
            continue
        if p.stat().st_size > 2_000_000:
            continue
        d[str(rel).replace("\\", "/")] = p.read_bytes()
    # kurulum klasörünün yalnızca açıklama dosyaları
    for p in (kok / "kurulum").glob("*"):
        if p.is_file() and p.suffix in (".md", ".txt", "._pth", ".ps1"):
            d[f"kurulum/{p.name}"] = p.read_bytes()
    # Güvenlik: gizli anahtar değerleri hiçbir dosyada geçmemeli
    gizliler = [v.encode() for v in ayar.gizli_oku().values() if len(v) >= 8]
    for yol, icerik in d.items():
        for g in gizliler:
            if g in icerik:
                raise RuntimeError(f"gizli anahtar kod dosyasında bulundu: {yol} — yayın durduruldu")
    return d


def kod_yayinla(m, ilerleme=None) -> str:
    a = m.ayarlar()["yayin"]
    gh = _github(m)
    if gh.bos_mu():
        gh.ilk_commit(a["kod_dali"])
    dosyalar = kod_dosyalari()
    yuk, kalan = gh.gonder(a["kod_dali"], dosyalar, f"Kod güncellemesi {date.today().isoformat()}", True, ilerleme)
    m.durum_yaz("kod_yayinlandi", datetime.now().isoformat(timespec="minutes"))
    m.durum_yaz("kod_ozeti", _ozet(dosyalar))
    return f"kod: {yuk} dosya"


def _ozet(dosyalar: dict[str, bytes]) -> str:
    h = hashlib.sha1()
    for yol in sorted(dosyalar):
        h.update(yol.encode() + b"\0" + git_sha(dosyalar[yol]).encode())
    return h.hexdigest()


def kod_ozeti() -> str:
    """Yayınlanacak kod dosyalarının özeti; değişince main dalı yeniden yayınlanır."""
    return _ozet(kod_dosyalari())

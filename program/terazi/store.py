"""Depo erişimi: Store arayüzü + LocalStore (SQLite).

Kural: kod veritabanına yalnızca Store üzerinden erişir. Şema Cloudflare D1 ile
uyumludur (yalnızca TEXT/INTEGER/REAL, ISO-8601 UTC zamanlar, ULID kimlikler).
İleride CloudStore aynı arayüzü D1'in HTTP sorgu API'si üzerinden uygular.
"""
import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from . import ulid

SEMA_SURUMU = 1

SEMA = """
CREATE TABLE IF NOT EXISTS sirket (
  id TEXT PRIMARY KEY, cik INTEGER NOT NULL UNIQUE, ticker TEXT, ad TEXT, borsa TEXT,
  sic TEXT, sektor TEXT, deger_turu TEXT, website TEXT, fye TEXT, kategori TEXT,
  durum TEXT DEFAULT 'aktif', filtre_neden TEXT, son_beyan_tarihi TEXT, son_beyan_formu TEXT,
  facts_tarihi TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sirket_ticker ON sirket(ticker);

CREATE TABLE IF NOT EXISTS fiyat_son (
  id TEXT NOT NULL, ticker TEXT PRIMARY KEY, tarih TEXT, kapanis REAL, hacim REAL,
  hafta_once REAL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS degerleme (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, ticker TEXT, hesap_tarihi TEXT, veri_tarihi TEXT,
  fiyat REAL, fiyat_tarihi TEXT, piyasa_degeri REAL, kotu REAL, baz REAL, iyi REAL,
  iskonto REAL, beklenen_reel REAL, ima_buyume REAL, x REAL, y REAL, guvenlik REAL,
  bilesenler TEXT, bayraklar TEXT, carpanlar TEXT, sinyal TEXT, deger_turu TEXT,
  spekulatif INTEGER DEFAULT 0, aciklama TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_degerleme_ticker ON degerleme(ticker);

CREATE TABLE IF NOT EXISTS degerleme_gecmis (
  id TEXT PRIMARY KEY, cik INTEGER NOT NULL, tarih TEXT NOT NULL, fiyat REAL, kotu REAL,
  baz REAL, iyi REAL, x REAL, y REAL, guvenlik REAL, sinyal TEXT, veri_tarihi TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(cik, tarih)
);

CREATE TABLE IF NOT EXISTS bildirim (
  id TEXT PRIMARY KEY, tarih TEXT NOT NULL, tur TEXT, baslik TEXT, metin TEXT, ticker TEXT,
  okundu INTEGER DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_bildirim_tarih ON bildirim(tarih);

CREATE TABLE IF NOT EXISTS ayar (
  id TEXT NOT NULL, anahtar TEXT PRIMARY KEY, deger TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS durum (
  id TEXT NOT NULL, anahtar TEXT PRIMARY KEY, deger TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS portfoy_islem (
  id TEXT PRIMARY KEY, tarih TEXT NOT NULL, ticker TEXT NOT NULL, tur TEXT NOT NULL,
  adet REAL NOT NULL, fiyat_usd REAL NOT NULL, gram_altin_usd REAL, notlar TEXT, duygu TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS izleme (
  id TEXT NOT NULL, ticker TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS filtre_seti (
  id TEXT PRIMARY KEY, ad TEXT NOT NULL, secimler TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS is_kuyrugu (
  id TEXT PRIMARY KEY, tur TEXT NOT NULL, baslik TEXT, yuk TEXT, oncelik INTEGER DEFAULT 50,
  durum TEXT DEFAULT 'bekliyor', model_gerekli INTEGER DEFAULT 0, ilerleme REAL DEFAULT 0,
  mesaj TEXT, deneme INTEGER DEFAULT 0, tekil TEXT, basladi TEXT, bitti TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_is_durum ON is_kuyrugu(durum, oncelik);
CREATE INDEX IF NOT EXISTS ix_is_tekil ON is_kuyrugu(tekil);

CREATE TABLE IF NOT EXISTS insider (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, alim_usd REAL DEFAULT 0, satim_usd REAL DEFAULT 0,
  alim_islem INTEGER DEFAULT 0, satim_islem INTEGER DEFAULT 0, alici_sayisi INTEGER DEFAULT 0,
  son_islem TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS insider_islem (
  id TEXT PRIMARY KEY, cik INTEGER NOT NULL, accn TEXT, tarih TEXT, kisi TEXT, unvan TEXT,
  kod TEXT, adet REAL, fiyat REAL, deger REAL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(accn, kisi, tarih, kod, adet, fiyat)
);
CREATE INDEX IF NOT EXISTS ix_insider_cik ON insider_islem(cik, tarih);

CREATE TABLE IF NOT EXISTS makro (
  id TEXT NOT NULL, seri TEXT NOT NULL, tarih TEXT NOT NULL, deger REAL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY (seri, tarih)
);

CREATE TABLE IF NOT EXISTS altin (
  id TEXT NOT NULL, tarih TEXT PRIMARY KEY, ons_usd REAL, gram_usd REAL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS beyan (
  id TEXT NOT NULL, accn TEXT PRIMARY KEY, cik INTEGER, form TEXT, filed TEXT, rapor_tarihi TEXT,
  items TEXT, islendi INTEGER DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_beyan_cik ON beyan(cik, filed);

CREATE TABLE IF NOT EXISTS yabanci (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, form TEXT, accn TEXT, filed TEXT, adr_orani REAL, alinti TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

-- 20-F/40-F kapağındaki dolaşımdaki adi hisse toplamı (karar 99); ADR oranına bölünerek kullanılır
CREATE TABLE IF NOT EXISTS yabanci_kapak (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, accn TEXT, tarih TEXT, hisse REAL, alinti TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""


def simdi() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store(ABC):
    """Depo arayüzü. LocalStore (SQLite) ve ileride CloudStore (D1) uygular."""

    @abstractmethod
    def sorgu(self, sql: str, parametre: tuple | list = ()) -> list[dict]: ...

    @abstractmethod
    def calistir(self, sql: str, parametre: tuple | list = ()) -> int: ...

    @abstractmethod
    def toplu(self, sql: str, satirlar: list) -> None: ...

    def tek(self, sql: str, parametre: tuple | list = ()) -> dict | None:
        r = self.sorgu(sql, parametre)
        return r[0] if r else None

    def upsert(self, tablo: str, satir: dict, anahtar: list[str]) -> None:
        """Ekle ya da güncelle; id/created_at korunur, updated_at yenilenir."""
        satir = dict(satir)
        t = simdi()
        satir.setdefault("id", ulid.yeni())
        satir.setdefault("created_at", t)
        satir["updated_at"] = t
        kolonlar = list(satir.keys())
        guncelle = [k for k in kolonlar if k not in anahtar and k not in ("id", "created_at")]
        sql = (f"INSERT INTO {tablo} ({','.join(kolonlar)}) VALUES ({','.join('?' * len(kolonlar))}) "
               f"ON CONFLICT({','.join(anahtar)}) DO UPDATE SET "
               + ",".join(f"{k}=excluded.{k}" for k in guncelle))
        self.calistir(sql, [satir[k] for k in kolonlar])

    def upsert_toplu(self, tablo: str, satirlar: list[dict], anahtar: list[str]) -> None:
        if not satirlar:
            return
        t = simdi()
        kolonlar = list(satirlar[0].keys())
        for ek in ("id", "created_at", "updated_at"):
            if ek not in kolonlar:
                kolonlar.append(ek)
        guncelle = [k for k in kolonlar if k not in anahtar and k not in ("id", "created_at")]
        sql = (f"INSERT INTO {tablo} ({','.join(kolonlar)}) VALUES ({','.join('?' * len(kolonlar))}) "
               f"ON CONFLICT({','.join(anahtar)}) DO UPDATE SET "
               + ",".join(f"{k}=excluded.{k}" for k in guncelle))
        veriler = []
        for s in satirlar:
            s = dict(s)
            s.setdefault("id", ulid.yeni())
            s.setdefault("created_at", t)
            s["updated_at"] = t
            veriler.append([s.get(k) for k in kolonlar])
        self.toplu(sql, veriler)

    # --- küçük anahtar/değer yardımcıları ---
    def kv_al(self, tablo: str, anahtar: str, varsayilan=None):
        r = self.tek(f"SELECT deger FROM {tablo} WHERE anahtar=?", (anahtar,))
        if not r or r["deger"] is None:
            return varsayilan
        try:
            return json.loads(r["deger"])
        except Exception:
            return r["deger"]

    def kv_yaz(self, tablo: str, anahtar: str, deger) -> None:
        self.upsert(tablo, {"anahtar": anahtar, "deger": json.dumps(deger, ensure_ascii=False)}, ["anahtar"])


class LocalStore(Store):
    def __init__(self, yol):
        self.yol = str(yol)
        self._yerel = threading.local()
        self._yazma_kilidi = threading.RLock()
        with self._yazma_kilidi:
            b = self._baglanti()
            b.executescript(SEMA)
            b.commit()

    def _baglanti(self) -> sqlite3.Connection:
        b = getattr(self._yerel, "b", None)
        if b is None:
            b = sqlite3.connect(self.yol, timeout=60, check_same_thread=False)
            b.row_factory = sqlite3.Row
            b.execute("PRAGMA journal_mode=WAL")
            b.execute("PRAGMA synchronous=NORMAL")
            b.execute("PRAGMA foreign_keys=ON")
            self._yerel.b = b
        return b

    def sorgu(self, sql, parametre=()):
        cur = self._baglanti().execute(sql, parametre)
        return [dict(r) for r in cur.fetchall()]

    def calistir(self, sql, parametre=()):
        with self._yazma_kilidi:
            b = self._baglanti()
            cur = b.execute(sql, parametre)
            b.commit()
            return cur.rowcount

    def toplu(self, sql, satirlar):
        with self._yazma_kilidi:
            b = self._baglanti()
            b.executemany(sql, satirlar)
            b.commit()

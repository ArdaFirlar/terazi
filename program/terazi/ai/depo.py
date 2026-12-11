"""Aşama 2 tabloları (D1 uyumlu: TEXT/INTEGER/REAL, ULID, UTC zaman)."""

SEMA = """
CREATE TABLE IF NOT EXISTS ai_belge (
  id TEXT NOT NULL, accn TEXT PRIMARY KEY, cik INTEGER NOT NULL, ticker TEXT, form TEXT, filed TEXT,
  rapor_tarihi TEXT, ana_belge TEXT, kapsam TEXT, durum TEXT DEFAULT 'bekliyor',
  tahmini_token INTEGER, girdi_token INTEGER, cikti_token INTEGER, sure REAL, mesaj TEXT, okundu_at TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ai_belge_cik ON ai_belge(cik, filed);
CREATE INDEX IF NOT EXISTS ix_ai_belge_durum ON ai_belge(durum);

CREATE TABLE IF NOT EXISTS ai_okuma (
  id TEXT NOT NULL, accn TEXT PRIMARY KEY, cik INTEGER NOT NULL, form TEXT, filed TEXT, ton TEXT,
  sonuc TEXT, model TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ai_okuma_cik ON ai_okuma(cik, filed);

CREATE TABLE IF NOT EXISTS ai_hedef (
  id TEXT PRIMARY KEY, cik INTEGER NOT NULL, accn TEXT, filed TEXT, metrik TEXT, aciklama TEXT,
  mali_yil INTEGER, ceyrek INTEGER, alt REAL, ust REAL, birim TEXT, alinti TEXT,
  donem TEXT, siklik TEXT, gerceklesen REAL, sonuc TEXT, sapma REAL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ai_hedef_cik ON ai_hedef(cik, filed);

CREATE TABLE IF NOT EXISTS ai_profil (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, accn TEXT, filed TEXT, moat TEXT, ceo TEXT, ceo_baslangic INTEGER,
  sonuc TEXT, model TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_karne (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, olculen INTEGER, tutan INTEGER, asan INTEGER, kacan INTEGER,
  oran REAL, skor REAL, ozet TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_not (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, ticker TEXT, metin TEXT, kaynaklar TEXT, kelime INTEGER,
  model TEXT, sure REAL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS haber (
  id TEXT PRIMARY KEY, cik INTEGER NOT NULL, tarih TEXT, baslik TEXT, url TEXT UNIQUE, kaynak TEXT,
  dil TEXT, ilgili INTEGER, onem TEXT, ton TEXT, ozet TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_haber_cik ON haber(cik, tarih);

CREATE TABLE IF NOT EXISTS ai_sohbet (
  id TEXT PRIMARY KEY, oturum TEXT NOT NULL, rol TEXT, metin TEXT, ticker TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ai_sohbet ON ai_sohbet(oturum, created_at);

CREATE TABLE IF NOT EXISTS ai_olcum (
  id TEXT PRIMARY KEY, tarih TEXT, ayar TEXT, girdi_hizi REAL, cikti_hizi REAL, toplam_hiz REAL,
  paralel INTEGER, notlar TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_buyume (
  id TEXT NOT NULL, cik INTEGER PRIMARY KEY, accn TEXT, filed TEXT, etiket TEXT, gerekce TEXT, alinti TEXT,
  hacim_degisimi REAL, hacim_alinti TEXT, model TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
"""


def kur(s) -> None:
    for komut in SEMA.split(";"):
        if komut.strip():
            s.calistir(komut)

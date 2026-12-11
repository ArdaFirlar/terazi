"""Yollar, gizli anahtarlar ve varsayılan ayarlar.

Klasör düzeni (varsayılan):
    <kök>/program      kod (bu paket)
    <kök>/python       gömülü Python
    <kök>/veri         veri klasörü (terazi-yerel.json ile değiştirilebilir)
    <kök>/gizli        terazi.env (depoya girmez)
"""
import copy
import json
from pathlib import Path

PROGRAM_KLASORU = Path(__file__).resolve().parent.parent          # .../program
KOK = PROGRAM_KLASORU.parent                                       # .../Terazi_Project
YEREL_AYAR_DOSYASI = KOK / "terazi-yerel.json"
GIZLI_DOSYA = KOK / "gizli" / "terazi.env"
WEB_KLASORU = PROGRAM_KLASORU / "web"

SEC_USER_AGENT = "Terazi Arda Firlar ardafirlar@gmail.com"
YEREL_PORT = 8765


def yerel_ayar() -> dict:
    """Makineye özel yollar (veri klasörü vb.). Depoya girmez."""
    if YEREL_AYAR_DOSYASI.exists():
        try:
            return json.loads(YEREL_AYAR_DOSYASI.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def yerel_ayar_yaz(d: dict) -> None:
    YEREL_AYAR_DOSYASI.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def veri_klasoru() -> Path:
    yol = yerel_ayar().get("veri_klasoru")
    p = Path(yol) if yol else KOK / "veri"
    p.mkdir(parents=True, exist_ok=True)
    return p


def alt(*parcalar: str) -> Path:
    """Veri klasörü altında bir klasör/dosya yolu; klasörleri oluşturur."""
    p = veri_klasoru().joinpath(*parcalar)
    (p if not p.suffix else p.parent).mkdir(parents=True, exist_ok=True)
    return p


def klasor(*parcalar: str) -> Path:
    """Veri klasörü altında bir klasör; yoksa oluşturur."""
    p = veri_klasoru().joinpath(*parcalar)
    p.mkdir(parents=True, exist_ok=True)
    return p


def gizli_oku() -> dict:
    """gizli/terazi.env içindeki ANAHTAR=deger satırları. Değerler asla loglanmaz."""
    sonuc = {}
    if not GIZLI_DOSYA.exists():
        return sonuc
    for satir in GIZLI_DOSYA.read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        k, v = satir.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v:
            sonuc[k.strip()] = v
    return sonuc


def gizli(anahtar: str) -> str | None:
    return gizli_oku().get(anahtar)   # yalnızca gizli/terazi.env (ortam değişkenleri kullanılmaz)


# ---------------------------------------------------------------------------
# Kullanıcı ayarları (Ayarlar ekranından değişir; SQLite 'ayar' tablosunda durur)
# ---------------------------------------------------------------------------
VARSAYILAN = {
    "esikler": {
        "guvenlik_min": 0.30,        # fırsat bildirimi için en az güvenlik skoru
        "iskonto_min": 0.30,         # baz değere göre en az iskonto
        "haftalik_dusus": 0.15,      # haftalık düşüş uyarısı
        "tehlike_guvenlik": -0.20,   # portföy tehlike bildirimi
    },
    "filtre": {
        "min_fiyat": 1.0,
        "min_piyasa_degeri": 50_000_000,
        "borsalar": ["NYSE", "Nasdaq"],
    },
    "degerleme": {
        "hedef_reel_getiri": 0.06,
        "enflasyon_kaynagi": "m2",   # "m2" = M2 büyümesi − reel büyüme, "elle"
        "enflasyon_elle": 0.03,
        "enflasyon_yil": 10,         # M2 − reel büyüme penceresi (yıl, yıllık bileşik)
        "ufuk_yil": 5,
        "dcf_yil": 10,
        "normal_fcf_yil": 5,
        "buyume_taban": -0.05,
        "buyume_tavan": 0.20,
        "terminal_buyume_tavan": 0.03,
        "kotu_carpan": 0.5,
        "kotu_eksi": 0.02,
        "iyi_carpan": 1.25,
        "carpan_agirligi": 0.0,      # baz değerde çarpanların payı (0 = yalnızca DCF)
        "ince_marj_esik": 0.02,      # medyan SNA (hisse bazlı ödeme öncesi) ve net marj bunun altındaysa büyüme kaynağına bakılır (0 = kapalı; karar 102, 105, 106)
    },
    "agirliklar": {
        "saglamlik": 1.0,
        "kar_kalitesi": 1.0,
        "istikrar": 1.0,
        "yonetim": 1.0,
        "belirsizlik": 1.0,
        "piyasa": 0.5,
    },
    "bayrak_cezasi": 0.25,
    "harita_olcek": 0.15,            # dikey eksen: (reel getiri − hedef) / ölçek → tanh
    "zamanlama": {
        "fiyat_saati": "08:10",      # TR saati; Massive Grouped Daily ~08:00'de hazır
        "sec_kontrol_dk": 120,
    },
    "bildirim": {
        "acik": True,
        "model_hatirlatma_saat": 12,
    },
    "baslangicta_calis": True,
    "model": {
        "llama_server": r"F:\AI\llama.cpp\llama-server.exe",
        "model": r"F:\AI\models\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\3260a77d6f04ad2a5b227b1915b6a1d148140fad\UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf",
        "mmproj": r"F:\AI\models\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\3260a77d6f04ad2a5b227b1915b6a1d148140fad\mmproj-BF16.gguf",
        "port": 8766,
        "ek_argumanlar": "-c 32768 --jinja -np 1 --load-mode none",   # GPU/CPU dağılımı: llama.cpp auto-fit
    },
    "ai": {
        "buyume_etiketi": True,     # ince marjlılarda modele büyüme türünü sor (karar 105)
        "okuma_yil": 3,              # herkes: son 3 yıl (10-K, 10-Q, sonuç bültenleri)
        "aday_yil_sinir": 10,        # adaylar: mevcut CEO'nun dönemi, en fazla 10 yıl (10-K + bültenler)
        "aday_x_min": 0.0,           # aday: güvenlik ≥ bu ve beklenen getiri ekseni ≥ aday_y_min (ya da AL sinyali)
        "aday_y_min": 0.0,
        "oncelik_aday": 60,
        "oncelik_diger": 70,
        "karne_agirligi": 0.4,       # yönetim bileşeninde söz tutma karnesinin payı (en az 3 ölçülmüş hedef)
        "haber_acik": True,          # adaylar için haftalık GDELT taraması
    },
    "yayin": {
        "acik": True,
        "depo": "ArdaFirlar/terazi",
        "site_dali": "gh-pages",
        "kod_dali": "main",
        "sirket_sayisi": 400,        # detayı sitede yayınlanan şirket sayısı
    },
    "yetkinlik_alanim": [],          # kullanıcının yetkinlik alanı sektörleri
    "segment_baslangic_yili": 2009,
}


def birlestir(taban: dict, ust: dict) -> dict:
    """İç içe sözlükleri birleştirir (yeni varsayılanlar eski kayıtlara eklenir)."""
    sonuc = copy.deepcopy(taban)
    for k, v in (ust or {}).items():
        if isinstance(v, dict) and isinstance(sonuc.get(k), dict):
            sonuc[k] = birlestir(sonuc[k], v)
        else:
            sonuc[k] = v
    return sonuc


# ---------------------------------------------------------------------------
# SIC → sektör ve değerleme türü
# ---------------------------------------------------------------------------
SEKTORLER = ["Teknoloji", "Sağlık", "Finans", "Endüstriyel", "Tüketici", "Enerji",
             "Malzeme", "Gayrimenkul", "Kamu hizmeti", "İletişim"]


def sektor(sic) -> str:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return "Diğer"
    if s == 6798 or 6500 <= s <= 6599:
        return "Gayrimenkul"
    if 6000 <= s <= 6799:
        return "Finans"
    if 4800 <= s <= 4899 or 2710 <= s <= 2799 or 7810 <= s <= 7819:
        return "İletişim"
    if 4900 <= s <= 4999:
        return "Kamu hizmeti"
    if 1300 <= s <= 1399 or s in (2911, 2990, 5171, 5172) or 4610 <= s <= 4619:
        return "Enerji"
    if 2830 <= s <= 2836 or 3840 <= s <= 3851 or 8000 <= s <= 8099 or s == 5122 or 8731 <= s <= 8734:
        return "Sağlık"
    if (3570 <= s <= 3579 or 3600 <= s <= 3699 or 7370 <= s <= 7379 or 3810 <= s <= 3829
            or 3861 <= s <= 3869):
        return "Teknoloji"
    if 1000 <= s <= 1499 or 2400 <= s <= 2499 or 2600 <= s <= 2699 or 2800 <= s <= 2829 \
            or 2840 <= s <= 2899 or 3000 <= s <= 3399:
        return "Malzeme"
    if (2000 <= s <= 2399 or 2500 <= s <= 2599 or 3140 <= s <= 3199 or 3630 <= s <= 3639
            or 3711 <= s <= 3711 or 3940 <= s <= 3949 or 5000 <= s <= 5999 or 7000 <= s <= 7299
            or 7900 <= s <= 7999 or 8200 <= s <= 8299):
        return "Tüketici"
    if 1500 <= s <= 1799 or 3400 <= s <= 3999 or 4000 <= s <= 4799 or 7300 <= s <= 7369 \
            or 7380 <= s <= 7399 or 8700 <= s <= 8799:
        return "Endüstriyel"
    return "Diğer"


def degerleme_turu(sic) -> str:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return "Normal"
    if s == 6798:
        return "REIT"
    # 6211 menkul kıymet aracıları (IBKR, SCHW, GS, MS): faaliyet nakdi müşteri bakiyelerini içerir, SNA
    # anlamsız → ROE modeli (karar 108). 6221 çoğunlukla emtia/kripto fonu, eklenmedi.
    if 6000 <= s <= 6199 or 6300 <= s <= 6411 or s == 6211:
        return "Banka/sigorta"
    if 1000 <= s <= 1099 or 1311 <= s <= 1389 or s in (2911, 1221, 1222, 3310, 3312, 3330, 3334):
        return "Emtia"
    return "Normal"

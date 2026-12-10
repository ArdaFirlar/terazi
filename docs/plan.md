# Terazi — Proje Planı (v1.0)

> Tek ana belge. `plan.md` v0.4 ile `plan-v04-ekler.md` birleştirildi; çelişkilerde ekler esas alındı. `kararlar.md` yalnızca tarihsel bağlamdır.
> Arayüz taslakları: "Terazi arayüz taslakları" tasarım tuvali (Pano + harita, Şirket detayı, Telefon görünümü, İşler, Şirket tanıtım notu).
> Kodlamadaki küçük, geri alınabilir kararlar depodaki `docs/karar-kaydi.md` dosyasında tutulur.

**v1.0'da netleşenler (birleştirme sırasında):**
- Tek depo, herkese açık: `ArdaFirlar/terazi`. Ayrı `terazi-site` deposu ve "özel kod deposu" fikri kaldırıldı.
- Portföy sitede hiç yer almaz (şifreli olarak da). Yalnızca şirket PC'sindeki yerel arayüzde durur.
- Telefon/site salt okunur; komut kanalı yok.
- Proje klasörü `F:\Terazi_Project` (v0.4'teki `F:\Terazi` değil).
- İlk toplu indirmede segment verisi 2009'dan itibaren alınır (~30 GB).
- İşçi Windows oturumu açılınca başlar; Ayarlar'dan kapatılabilir.

---

## 1. Amaç ve ilkeler

Terazi, uzun vadeli yatırım için kişisel bir değer tarama aracı.

- **Sayıları algoritma hesaplar.** AI metin okur ve yorumlar; değerleme rakamlarını AI üretmez.
- **Söylenene değil, yapılana bakılır.** Kaynak hiyerarşisi: gerçekleşmiş veri > resmi beyan > haber > yorum.
- **Tek sayı yerine aralık verilir.** Uzun vade esastır; karne en erken 1 yılda çıkar.
- **Kontrol kullanıcıdadır.** AI'ın yaptığı değişiklikler kullanıcıya raporlanır.
- **Parçalar değiştirilebilir:** işçi makine, model, veri kaynağı, depolama.
- **Ücretsiz başlanır,** mimari ölçeklenebilir kurulur.
- **Kişisel kullanım içindir.** Sinyaller tavsiye değildir, karar kullanıcınındır.

---

## 2. Kapsam

| Konu | Karar |
|---|---|
| İlk pazar | Tüm ABD hisseleri (NYSE, Nasdaq, NYSE American). OTC hariç. |
| Penny filtresi | Fiyat < 1 $ ya da piyasa değeri < 50 milyon $ ise hariç. Ayarlardan değiştirilebilir. |
| Sonraki pazarlar | Ülke listesini kullanıcı belirler. Türkiye hariç. Ücretli veriyle. |
| Arayüz | Yerel web arayüzü (tarayıcıda, 127.0.0.1). Windows uygulaması yok; Compose/JDK gerekmez. |
| Telefon | GitHub Pages; salt okunur. |
| Portföy | USD ve gram altın; yalnızca yerelde. |
| Fiyat geçmişi | Ücretsiz kaynakta 2 yıl. 3 ve 5 yıllık değişim veri biriktikçe dolar (kabul edildi). |
| Finansal geçmiş | SEC XBRL, 2009'dan itibaren. |

---

## 3. Tarama ritmi

**a) Günlük fiyat kontrolü (algoritma)**
- Fiyat, değer aralığıyla karşılaştırılır; harita güncellenir.
- Fırsat ve portföy bildirimleri üretilir (Windows bildirimi).
- Eşikler Ayarlar'dan değişir. Varsayılanlar: güvenlik ≥ +0,3, iskonto ≥ %30, haftalık düşüş ≥ %15.
- Her bildirimde "Sebebini araştır" düğmesi (Aşama 2'de AI ile çalışır).

**b) Bilanço geldiğinde**
- Algoritma sayıları okur ve şirketi yeniden değerlendirir. Form 4 verisi bu anda skora katılır.
- (Aşama 2) AI, tüm şirketlerin yönetim metnini okur: MD&A, hedefler, yeni riskler, CEO/CFO beyanları; söz tutma karnesini ve not alanını günceller.

**c) İlk geriye dönük okuma (Aşama 2)**
- Tüm şirketlerde son 3 yıl: 10-K yönetim bölümü ve sonuç bültenleri.
- Aday şirketlerde mevcut CEO'nun dönemi (en fazla 10 yıl).
- Sıra: önce adaylar, sonra piyasa değerine göre.
- Her şirket için 10-K'dan profil (Madde 1, 1A, 3); yılda bir. ~150 saat ek; adaylar öncelikli.
- Kaba tahmin: ~850 saat model çalışması + profil, gece ve hafta sonu çalışmayla ~2 ay.

**d) Diğer AI işleri (Aşama 2):** adaylar için haftalık haber taraması, haftalık özet rapor, isteğe bağlı şirket tanıtım notu, "Sebebini araştır", sohbet.

---

## 4. Mimari

**Yerel (şirket PC'si, `F:\Terazi_Project`)**
- **İşçi:** Python, klasörün içinde gömülü (embeddable) Python ile. Sisteme hiçbir şey kurulmaz; PATH'e ve şirketteki eski Python'a dokunulmaz; admin gerekmez.
- **Görevleri:** toplayıcılar, algoritma, AI işleri, iş kuyruğu.
- **Yerel depo:** SQLite (D1 uyumlu şema) + Parquet.
- **Yerel web sunucusu:** 127.0.0.1; web arayüzünü ve API'yi sunar.
- **Model:** llama-server, Qwen4-35B-A3B instruct (unsloth UD-Q4_K_XL GGUF).
- **Tepsi simgesi:** Model ve İşçi anahtarları, Windows bildirimleri.
- **Klasörler:** program ve veri klasörü kurulumda ayrı ayrı seçilebilir.
- **Başlangıç:** Windows oturumu açılınca başlar (kullanıcının Başlangıç klasöründeki kısayol); Ayarlar'dan aç/kapat.

**Telefon erişimi (GitHub Pages)**
- Tek, herkese açık depo `ArdaFirlar/terazi`. GitHub Free'de Pages yalnızca açık depolarda çalıştığı için kod, harita ve raporlar herkese açık.
- İşçi, sitenin salt okunur kopyasını git olmadan, yalnızca dışa doğru HTTPS ile (GitHub API) gönderir. Dışarıdan PC'ye hiçbir bağlantı açılmaz.
- Arama motoru indekslemesi kapalı (noindex, robots.txt).
- Portföy, API anahtarları ve kişisel veriler depoya ve siteye asla girmez.
- Telefondan komut yok. İşçi/model durumu (açık/kapalı, son görülme, kuyruk) sitede görünür. Gerekirse kullanıcı AnyDesk ile PC'ye bağlanır. Komut kanalı (GitHub Issues + imza, ntfy) değerlendirildi, şimdilik reddedildi.
- GitHub token'ı yalnızca `terazi` deposuna yazma yetkili, ince ayarlı (fine-grained) token; `gizli\terazi.env` içinde.

**Gizli bilgiler:** `F:\Terazi_Project\gizli\terazi.env` (GITHUB_TOKEN, MASSIVE_API_KEY, FRED_API_KEY). `.gitignore`'da; sohbete ve depoya girmez.

**Geçişi kolaylaştıran kurallar** (Cloudflare'e geçiş ileride)
1. API, OpenAPI sözleşmesiyle tanımlanır; yerel ve bulut sürümü aynı sözleşmeyi kullanır.
2. Depo erişimi `Store` arayüzünden geçer (şimdi `LocalStore`, sonra `CloudStore`). Kuyruk da `Queue` arayüzü arkasında.
3. Her kayıtta ULID, UTC zaman, `updated_at` ve point-in-time bilgisi bulunur.
4. Yerel API bile anahtar başlığı ister.
5. Rapor ve harita dosyalarının yapısı R2 ile uyumludur.
6. Web arayüzü yerelde, GitHub Pages'te ve ileride Cloudflare'de aynı kodla çalışır.

---

## 5. Veri kaynakları

- **SEC EDGAR:** companyfacts (XBRL), submissions, 10-K/Q, 8-K, Form 4, 13D/G, DEF 14A, 13F; ticker–borsa listesi. En fazla 10 istek/sn; User-Agent: "Terazi Arda Fırlar ardafirlar@gmail.com". Önce toplu ZIP, sonra günlük artımlı.
- **Segment verisi:** SEC Financial Statement and Notes Data Sets (2009+, NUM dosyasındaki `segments` alanı). companyfacts API'si boyutlu veri içermez.
- **Form 4:** SEC Insider Transactions Data Sets (çeyreklik) + günlük artımlı.
- **Massive Basic (ücretsiz):** Grouped Daily; dakikada 5 istek; 2 yıl geçmiş; TR saatiyle ~08:00'de hazır.
- **FRED:** ücretsiz API anahtarıyla (M2, 10Y faiz, başabaş enflasyon, TÜFE).
- **Altın:** ücretsiz spot fiyat API'si; gram = ons / 31,1035.
- **GDELT (Aşama 2):** yalnızca adaylar ve makro konular.
- **Sicil (Aşama 4):** SEC dava bildirimleri, AAER, CourtListener.
- **Logolar:** şirketin kendi sitesinden bir kez çekilir, yerelde önbelleğe alınır.

---

## 6. Değerleme, skor, harita, sinyal

- **Sektöre göre yöntem:** DCF, ters DCF, EPV ve çarpanlar. Banka/sigortada ROE'ye dayalı PD/DD, REIT'lerde FFO/NAV, emtiada döngü ortası değerler (Aşama 4). Spekülatif (zarar eden) şirketler etiketlenir, filtrelenebilir. Aşama 1: normal işletme (DCF, ters DCF, çarpanlar).
- **DCF:** 5 yıllık normalleştirilmiş FCF, hisse bazlı ödeme maliyet sayılır; büyüme 10 yılda söner; kötü/baz/iyi senaryo → değer aralığı.
- **İskonto oranı:** kullanıcının enflasyon varsayımı (varsayılan M2 − reel büyüme) + hedef reel getiri (%6). Ufuk 5 yıl.
- **Harita:** eksenler −1..+1, merkez (0,0). Dikey: yıllık beklenen getiri (hedefe göre ölçekli). Yatay: güvenlik skoru; kırmızı bayraklar sola iter. Sağ üst = alımlık, sol alt = kaçınılacak.
  - Uzaktan nokta, yakınlaşınca logo (ayrı "Logolar" düğmesi yok).
  - Telefonda iki parmakla yakınlaştırma, tek parmakla kaydırma; masaüstünde tekerlek + sürükleme, + ve − düğmeleri.
  - Hareket izleri, portföy halkası, temalar (Gece, Gündüz, Terminal).
  - Normal Canvas ile çizilir; HTML-in-Canvas kararlı olunca geçilebilir.
- **Harita filtreleri (kaydedilebilir setler):** Sektör ("Yetkinlik alanım" + 10 sektör); piyasa değeri, harita bölgesi, değerleme türü; kırmızı bayrak, moat, yönetim karnesi; insider hareketleri (12 ay), temettü/geri alım; güncellik (30 günde bilanço, 7 günde yeni fırsat, raporu olanlar); listeler (portföy, izleme listesi).
- **Güvenlik skoru bileşenleri:** sağlamlık, kâr kalitesi, istikrar, yönetim (söz tutma karnesi dahil), belirsizlik, piyasa. Kırmızı bayraklar ayrıca işaretlenir.
- **Sinyaller:** AL / SAT / TUT, "neden bu skor" dökümüyle. Sonuçlar ölçülerek kaydedilir.
- **Eşik ve ağırlık optimizasyonu (Aşama 4):** geriye dönük simülasyon; eğitim dönemi, sonra test dönemi; değişim sınırlı ve raporlanır.

---

## 7. Ekranlar

- **Pano** (+ harita)
- **Harita**
- **Fırsatlar ve tehlikeler** (fırsat değerine / tehlikesine göre sıralı)
- **Şirket detayı:**
  - Özet kartı ve "Tamamını oku" bağlantısı (tanıtım notuna)
  - Değer aralığı
  - **Dönemsel değişim:** 1 hafta, 1, 3, 6 ay, 1, 3, 5 yıl; fiyat ve değer tahmini değişimi yan yana.
  - **Finansal grafikler** (Qualtrim tarzı, SEC XBRL, 2009+): gelir, FAVÖK, serbest nakit akışı, hisse başı kazanç, net marj, hisse sayısı, net borç, ROIC, hissedara dönen nakit. Yıllık/çeyreklik; 5 yıl/10 yıl/tümü. F/K ve fiyat geçmişi 2 yıl. Ç4 = yıllık (10-K) − ilk üç çeyrek; türetilenler işaretli.
  - **Gelir kaynakları (segment):** şirketin kendi kalemleri; üç görünüm (ürün/hizmet, faaliyet segmenti, coğrafya); yığılmış çubuk + tablo (pay, yıllık büyüme, varsa segment marjı); altında algoritmanın tek cümlelik yorumu. Segment tanımı değişince işaretlenir; adlar şirkete özel kalır.
  - **Karşılaştırmalı grafikler ("Rakamlar birlikte ne söylüyor?")**, altında kural tabanlı tek cümle (iyi / izlenmeli / uyarı):
    1. Net kâr ↔ serbest nakit akışı
    2. Net kâr büyümesi ↔ hisse başı kazanç büyümesi
    3. ROIC ↔ kullanıcının iskonto çıtası
    4. Serbest nakit akışı ↔ hisse bazlı ödemeler
    5. Gelir ↔ ticari alacaklar
    6. Yatırım harcaması ↔ amortisman
    7. Serbest nakit akışı ↔ temettü + geri alım
    8. Brüt marj ↔ faaliyet marjı
    9. Yönetimin gelir hedefi ↔ gerçekleşen (Aşama 2)
    10. Fiyat ↔ değer aralığı (2 yıl, bant)
    Ek adaylar: stok ↔ gelir büyümesi, Ar-Ge/gelir, organik ↔ satın alma kaynaklı büyüme.
  - Skor dökümü, yönetim karnesi, model notu.
- **Şirket tanıtım notu:** ayrı okuma sayfası (bkz. §8).
- **Portföy:** işlem ve duygu günlüğü; yalnızca yerel.
- **Raporlar, Karne, Makro, Sohbet** (Aşama 2+).
- **İşler:** ilk okumanın yüzdesi, okunan/toplam metin, hız, tahmini bitiş; o anda okunan belge; iş türlerine göre ilerleme; sıradaki işler ve "Öne al"; modeli durdur/aç.
- **Ayarlar:** tüm eşikler, ağırlıklar ve varsayımlar; başlangıçta çalıştırma.
- Telefonda alt menü, masaüstünde yan menü.

---

## 8. Şirket tanıtım notu: yazım kılavuzu

**Hedef okur:** analist ekibinden not alan bir yatırım şirketi yöneticisi. Amaç şirketi tanıtmak. Ne roman gibi ne bilgisayar raporu gibi.

**Üslup:** sade, profesyonel Türkçe; teknik terim ve rakam minimumda (göstergeler şirket detayında kalır); roman dili, sahne, süslü benzetme yok; her paragraf sonucu söyleyen kalın bir cümleyle başlar; her iddia dipnotla kaynağa bağlanır; okuma süresi ~7 dakika.

**Yapı:** **Kısaca** kutusu (ne yapıyor / neden ilginç / ana endişe / görüş) → 1. Şirket ne iş yapıyor 2. Nasıl para kazanıyor 3. Rekabet avantajı 4. Sektör ve rakipler 5. Yönetim 6. Büyüme beklentileri 7. Riskler 8. **İlk bakışta görünmeyenler** (zorunlu, çerçeve içinde; gizli risk/fırsat etiketli) 9. Davalar ve gündem 10. İzlenecek konular (3 madde) 11. Ekibin görüşü → Kaynaklar.

**Okuma sayfası:** Kâğıt ve Gece temaları, içindekiler, PDF indirme.
**Yazan:** yerel model bu kılavuzla; gerekirse Claude (MCP). Gerçek çıktılar görüldükçe kılavuz ayarlanır.

---

## 9. İşçinin davranışı

- **Anahtarlar:** Model ve İşçi ayrı ayrı açılıp kapatılır. Model kapalıyken algoritma işleri sürer, AI işleri kuyrukta bekler. Otomatik iş modu yok.
- **Hatırlatma:** Model 12 saatten uzun kapalı kalırsa bildirim (kapatılabilir).
- **Öncelik:** kullanıcının istekleri kuyrukta öne geçer. İşçi düşük Windows önceliğinde çalışır.
- **Güvenlik:** haber/belge metni veri sayılır; toplu işlerde model yalnızca şemalı alan üretir, araç erişimi yok.

---

## 10. Yedek

Şimdilik yok (karar). Ham veri yeniden indirilebilir. Disk bozulursa AI'ın ilk okuması (~2 ay) kaybolur. Kabul edildi.

---

## 11. Ortam ve yollar

- Hedef makine: şirket PC'si (Windows; RTX 3080 10 GB; ~64 GB RAM; F: SSD; ESET Endpoint Security).
- Proje: `F:\Terazi_Project`. Gizli dosya: `F:\Terazi_Project\gizli\terazi.env`.
- Gömülü Python: 3.14 embeddable (amd64), `F:\Terazi_Project\python`.
- llama-server: `F:\AI\llama.cpp\llama-server.exe`
- Model: `F:\AI\models\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\3260a77d6f04ad2a5b227b1915b6a1d148140fad\UD-Q4_K_XL\Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf`
- mmproj: `F:\AI\models\models--unsloth--Qwen4-35B-A3B-GGUF\snapshots\3260a77d6f04ad2a5b227b1915b6a1d148140fad\mmproj-BF16.gguf`
- GitHub: `ArdaFirlar/terazi` (herkese açık).

---

## 12. Yol haritası

1. **Yerel iskelet (AI'sız)** — veri akışı (SEC toplu + günlük, segment, Form 4, Massive, FRED, altın), OTC/penny filtresi, değerleme (DCF, ters DCF, çarpanlar), güvenlik skoru ve kırmızı bayraklar, günlük fiyat kontrolü ve bildirimler, yerel API (OpenAPI + anahtar), yerel web arayüzü (Pano+Harita, Fırsatlar, Şirket detayı, Portföy, İşler, Ayarlar), tepsi simgesi, başlatıcı `.bat`, GitHub Pages yayını.
   *Bitti ölçütü:* paket F diskinde kurulu; her sabah fiyatlar kontrol ediliyor; bilanço geldikçe şirketler yeniden değerlendiriliyor; harita ve şirket detayı gerçek veriyle çalışıyor; telefonda Pages sitesi açılıyor.
2. **Yerel AI** — llama-server yönetimi; bilanço okuma ve ilk geriye dönük okuma; söz tutma karnesi, profil, tanıtım notu; haberler (GDELT), "Sebebini araştır", sohbet; model test seti.
3. **Bulut** — Cloudflare (D1, R2, Worker API) ve Claude MCP.
4. **Derinlik** — sektör modelleri, sicil, Fed karnesi, temalar; sinyal karnesi, geriye dönük test, optimizasyon ve balans ayarı.
5. **Genişleme** — uluslararası borsalar, değerli metaller, arşiv katmanı.

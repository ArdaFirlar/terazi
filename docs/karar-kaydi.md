# Karar kaydı — Aşama 1

Kodlama sırasında kullanıcıya sorulmadan alınan kararlar. Hepsi geri alınabilir; çoğu Ayarlar ekranından değiştirilebilir.

## Ortam ve paketler
1. **Gömülü Python 3.14.11** (amd64 embeddable). 3.15 daha yeni ama hazır Windows paketleri (wheel) en sorunsuz 3.14'te. Değiştirmek: `kurulum` zip'lerini yenilemek.
2. **Paketler yalnızca polars, pystray, pillow.** HTTP, SQLite, XML için standart kütüphane kullanıldı. DuckDB eklenmedi: Parquet okuma/yazma ve sütunlu hesaplar polars ile yapılıyor.
3. **Yerel port 8765**, model (llama-server) portu 8766. İkisi de yalnızca 127.0.0.1'de dinler.
4. **Gizli anahtarlar yalnızca `gizli\terazi.env`'den okunur.** Ortam değişkenleri bilerek kullanılmıyor: makinedeki başka bir `GITHUB_TOKEN` yanlışlıkla kullanılmasın diye.
5. **Windows açılışında başlatma:** kullanıcının kendi Başlangıç klasörüne kısayol (`pythonw.exe program\run.py --sessiz`). Admin gerekmez. Ayarlar > "Windows açılınca başlat" ile kaldırılır.
6. **İşçi düşük öncelikte** (BELOW_NORMAL) çalışır; llama-server da düşük öncelikle ve pencere açmadan başlatılır.

## Veri
7. **Taranan evren:** SEC'in `company_tickers_exchange.json` listesinde borsası "NYSE" ya da "Nasdaq" olanlar (NYSE American bu listede NYSE olarak geçiyor). "OTC", "CBOE", "TXSE" ve borsası boş olanlar hariç. Ayarlar > Tarama filtresi > Borsalar.
8. **Birden çok ticker'ı olan şirketlerde** SEC listesindeki ilk ticker birincil sayıldı (ör. GOOGL).
9. **Massive ticker biçimi:** Massive sınıf hisselerini noktayla (BRK.B), SEC tireyle (BRK-B) yazar; fiyatlar SEC biçimine çevrilerek saklanıyor.
10. **SEC toplu ZIP'ler** (`veri\sec\ham\facts.zip`, `submissions.zip`, ~3 GB) yeniden işleme için saklanıyor. Silinirse gerektiğinde yeniden iner.
11. **Segment ZIP'leri işlendikten sonra siliniyor.** Yalnızca gelir ve segment faaliyet kârı satırları Parquet'te tutuluyor (~30 GB yerine birkaç yüz MB). Ham dosya gerekirse SEC'ten yeniden iner.
12. **Segment eksenleri:** ProductOrService (ürün/hizmet), BusinessSegments (faaliyet), Geographical (coğrafya); yalnızca tek boyutlu satırlar. Aynı eksende hem toplam hem kırılım raporlanmışsa (ör. Apple: Ürün + Hizmet ile iPhone, Mac…), diğerlerinin toplamına eşit olan kalemler atılıyor.
13. **Günlük beyan takibi:** SEC günlük indeksi (`form.idx`, yoksa `company.idx`). Yeni 10-K/10-Q/8-K/NT gelen şirketlerin companyfacts ve submissions verisi yeniden çekilip şirket yeniden değerleniyor. Varsayılan kontrol aralığı 120 dk.
14. **Form 4:** başlangıçta SEC Insider Transactions veri setlerinden son 5 çeyrek; sonra günlük indeksten tek tek. Yalnızca açık piyasa alım (P) ve satımları (S) sayılıyor. Açık yazım hatası olan satırlar (hisse başı > 100.000 $ ya da işlem > 2 milyar $) atılıyor.
15. **Altın:** önce gold-api.com, olmazsa Swissquote'un herkese açık fiyat akışı (alış/satış ortası); ikisi de ücretsiz ve anahtarsız. Gram = ons / 31,1035. (İlk çalıştırmada gold-api.com'un SSL sertifikasının süresi dolmuştu; yedek kaynak bu yüzden eklendi.)
16. **Logolar:** SEC'teki şirket web sitesinden (apple-touch-icon, icon, favicon). SVG güvenlik nedeniyle alınmıyor. Web sitesi kayıtlı olmayan şirketlerde haritada ticker harfleri görünüyor.
17. **Çeyrek etiketleri takvim çeyreği:** dönem sonu tarihine göre (ör. Apple'ın mali Ç1'i "2025 Ç4"). Nakit akışı gibi yılbaşından birikimli raporlanan kalemlerde çeyrek, ardışık dönemlerin farkından türetiliyor ve grafikte taralı gösteriliyor.
18. **Hisse bölünmesi düzeltmesi:** hisse sayısında 2:1, 3:2, 1:10 gibi "güzel" oranlı sıçrama varsa önceki dönemlerin hisse sayısı ve hisse başı kazancı düzeltiliyor (eski beyanlar geriye dönük düzeltilmemiş oluyor).

## Değerleme ve skor
19. **Sahip serbest nakit akışı** = faaliyet nakdi − yatırım harcaması − hisse bazlı ödeme. Normalleştirme: son 5 yılın SNA marjı medyanı × son 12 ay geliri. Kötü/iyi senaryoda marjın 25./75. yüzdeliği.
20. **Büyüme:** gelirin 5 yıllık bileşik büyümesi (%−5 ile %20 arasında kırpılır), 10 yılda terminal büyümeye söner. Terminal büyüme = min(enflasyon, %3, iskonto − %2). Kötü senaryo: büyüme × 0,5 − 2 puan; iyi senaryo: büyüme × 1,25.
21. **Enflasyon varsayımı** = M2'nin 5 yıllık bileşik büyümesi − reel GSYH'nin 5 yıllık bileşik büyümesi (%1–%8 arasında kırpılır). FRED verisi yoksa %3.
22. **Haritanın dikey ekseni:** beklenen yıllık nominal getiri = (1 + r) × (baz değer / fiyat)^(1/5) − 1; reel getiri = nominal − enflasyon; eksen = tanh((reel − %6) / 15 puan). Gerçek veriyle 8 puanlık ölçek şirketlerin çoğunu eksenin uçlarına yığdığı için 15 puana çıkarıldı (Ayarlar > Harita dikey ölçeği).
23. **Kârlı ama yoğun yatırım nedeniyle SNA'sı negatif şirketler** (ör. büyük altyapı yatırımı yapanlar) spekülatif sayılmıyor: değerleri sektör çarpanlarının (F/K, FD/FAVÖK medyanı) ima ettiği değerden, ±%25 aralıkla.
24. **Banka/sigorta:** ROE'ye dayalı gerekçeli PD/DD = (ROE − g) / (r − g). Güvenlik skorunda nakit akışı yerine özkaynak/varlık ve ROE istikrarı; nakit akışı ve borç bayrakları bankalarda uygulanmıyor. **REIT ve emtia:** DCF, büyüme enflasyonla sınırlı; emtiada normalleştirme 10 yıl. Sektöre özel modeller Aşama 4'te.
25a. **Hisse sayısı:** 18 aydan eski sayılar kullanılmıyor. Kapak sayfasındaki sayı ile net kâr / HBK'nın ima ettiği sayı %30'dan fazla ayrışırsa ima edilen kullanılıyor (çok sınıflı hisseler). Güncel hisse sayısı bulunamayan şirketler (ör. sınıf bazında raporlayan Visa) haritaya alınmıyor.
25. **Veri tutarlılık süzgeci:** piyasa değeri/satış, F/K ya da değer/fiyat mantıksız aralıktaysa (çoğunlukla çok sınıflı hisseler, ör. BRK-B) şirket haritaya alınmıyor, "veri tutarsız" olarak işaretleniyor.
26. **Güvenlik skoru bileşenleri (Aşama 1):** "Yönetim" için söz tutma karnesi yerine sermaye tahsisi göstergeleri: ROIC − iskonto oranı, hisse sayısı eğilimi, insider net alımı, şerefiye/varlık. Karne Aşama 2'de eklenecek.
27. **Kırmızı bayraklar:** 8-K 4.02 (tablolara güvenilmemesi), 8-K 4.01 ya da denetçi adı değişimi, NT 10-K/10-Q, alacak ya da stokların satıştan belirgin hızlı büyümesi, kâr varken negatif faaliyet nakdi, yıllık %7+ sulanma, negatif özkaynak + zarar, yüksek borç. Bayrak başına skor 0,25 (orta için 0,125) sola itiliyor.
28. **Sinyaller:** AL = güvenlik ≥ +0,30, iskonto ≥ %30, spekülatif değil, ciddi bayrak yok. SAT = fiyat iyi senaryonun %5 üstünde ya da şirket sol alt bölgede. Diğerleri TUT.
29. **İlk değerlemede bildirim üretilmiyor** (karşılaştırılacak geçmiş yok); sonraki günlerde yalnızca bölgeye yeni girenler ve sert düşenler bildiriliyor. Windows'ta fırsatlar tek bir özet bildirimde, portföy bildirimleri tek tek.

## Arayüz ve yayın
30. **Varsayılan tema:** masaüstünde Gece, telefonda Gündüz (taslaklardaki gibi). Ayarlar'dan değişir.
31. **Spekülatif şirketler haritada** y = 0 çizgisinde içi boş halka olarak duruyor (değer üretilemediği için beklenen getiri bilinmiyor); "Değerleme türü > Spekülatif" filtresiyle ayrılabilir.
32. **Moat, Yönetim karnesi ve "Rapor var" filtreleri** Aşama 2'ye kadar pasif.
33. **Site = bu deponun `gh-pages` dalı** (GitHub Pages'in açılması token'ın Pages iznine bağlı; izin yetmezse Pages bir kez elle açılır: Settings > Pages > Branch: gh-pages / root), kod `main` dalında. Yayın git olmadan GitHub REST API (blob/tree/commit) ile yapılıyor.
34. **Sitede yalnızca ~400 şirketin ayrıntılı sayfası** var (en iyi fırsatlar, en büyükler, tehlikedekiler). GitHub'ın içerik oluşturma hız sınırları nedeniyle tur başına en çok 400 dosya yükleniyor; kalanlar sonraki günkü yayına kalıyor. Diğer şirketler sitede haritada ve özet olarak görünüyor.
35. **Sitede kişisel veri yok:** portföy, izleme listesi, kayıtlı filtreler, ayarlar ve anahtarlar yayınlanmıyor; yayın öncesinde dosyalar portföy izine karşı otomatik denetleniyor, kod yayınında da gizli anahtar değerleri aranıyor.
36. **llama-server varsayılan argümanları:** `-ngl 99 --n-cpu-moe 28 -c 32768 --jinja` (10 GB VRAM'e MoE katmanlarının bir kısmı CPU'da). Model otomatik açılmıyor; tepsiden ya da arayüzden açılıyor. Ayarlar > Yerel model.
37. **İlk kurulum sırası:** ticker listesi → submissions → companyfacts → FRED → altın → son günlerin fiyatları → değerleme → site yayını → Form 4 → 2 yıllık fiyat geçmişi (~2 saat, dakikada 5 istek) → segment verisi (2009+) → logolar.

---

# Karar kaydı — Aşama 2 (yerel AI)

Aşama 2'de alınan kararlar. Kullanıcıya sorulanlar ayrıca belirtildi; diğerleri geri alınabilir ve çoğu Ayarlar'dan değişir.

## Açık konular
38. **Enflasyon varsayımı (kullanıcı kararı):** M2 − reel büyüme, **10 yıllık** yıllık bileşik ortalama (önceden 5 yıl; 2022-23'teki M2 daralması varsayımı %1 tabanına itiyordu). Ayarlar > Değerleme > "M2 − reel büyüme penceresi (yıl)".
39. **Pages uyarısı:** yayından sonra önce sitenin kendisine bakılıyor (`robots.txt`). Site yanıt veriyorsa Pages API'ye hiç gidilmiyor ("site yayında"). Yanıt vermezse API deneniyor; izin yoksa bildirim tek seferlik ve elle açma tarifiyle.
40. **Kod yayını:** önceden `main` dalı yalnızca ilk kurulumda yayınlanıyordu (depo F:'nin gerisinde kalmıştı). Artık kod dosyalarının özeti değişince site yayınıyla birlikte `main` de güncelleniyor.
41. **Durdurma:** `Terazi'yi durdur.bat` programın açtığı llama-server'ı (127.0.0.1:8766) da kapatıyor; program açılırken aynı porttaki eski llama-server kapatılıyor. Başka llama-server'lara dokunulmuyor.

## Model ve hız
42. **Model argümanları:** `-ngl 99 --n-cpu-moe 28` yerine llama.cpp'nin kendi bellek yerleşimi (auto-fit) + `--load-mode none` + `-np 1`: `-c 32768 --jinja -np 1 --load-mode none`. RTX 3080'de ölçüm (AAPL 10-Q, ~8,2 bin token): okuma 79 → **857 token/sn**, üretim 13,7 → **30,5 token/sn**; belge başına 260 → **61 sn**. Eski ayarda 10 GB VRAM doluyordu (paylaşımlı belleğe taşma). Ayarlar > Yerel model.
43. **mmproj yüklenmiyor:** okunan her şey metin; görüntü modülü VRAM'i boşa harcar. Yol Ayarlar'da kayıtlı duruyor.
44. **Düşünme modu kapalı** (`enable_thinking: false`), sıcaklık 0,2, çıktı JSON şemasına zorlanıyor (`response_format: json_schema`). Geçersiz JSON'da bir kez, daha uzun sınırla yeniden deneniyor.
45. **Çıktı kısaltıldı:** alıntı 8-25 kelime; en çok 8 hedef, 5 yeni risk, 5 beyan, 4 uyarı; JSON tek satır. Üretim, okumanın en pahalı kısmı (belge süresinin ~%85'i).
46. **AI işleri ayrı iş parçacığında:** fiyat, SEC ve değerleme işleri uzun okumalar yüzünden beklemiyor. Model kapatılınca yarım iş cezasız kuyruğa dönüyor; okunmuş belgeler tekrar okunmuyor. Kullanıcının istediği AI işi (sohbet, tanıtım notu, "Sebebini araştır") toplu okumayı belge arasında durdurup öne geçiyor.

## Okuma
47. **Okunan metin:** 10-K ve 10-Q'da MD&A + önceki 10-K'ya göre **yeni ya da değişen risk paragrafları** (paragrafın 6 kelimelik dizilerinin en az yarısı yeni) + 10-Q'da davalar; 8-K Madde 2.02'de EX-99.1 sonuç bülteni. Risk farkı sayesinde 10-Q başına okunacak metin ~15-20 bin token'dan ~7-13 bine iniyor.
48. **Belge 22 bin token'ı aşarsa** paragraf sınırından parçalanıp ayrı okunuyor, sonuçlar birleştiriliyor (32 bin bağlam).
49. **MD&A'yı ayrı ekte veren şirketler** (ör. JPMorgan, yıllık raporu EX-13'te) şimdilik okunmuyor; belge "atlandı" olarak işaretleniyor.
50. **Uydurmaya karşı:** her hedef, risk, beyan ve uyarı belgeden birebir alıntıyla geliyor; alıntı belgede bulunamazsa madde atılıyor.
51. **Belge önbelleği:** okunan belgeler düz metin olarak sıkıştırılıp `veri\belge\<cik>\<accn>.txt.gz` altında tutuluyor (tamamı için tahmini ~4 GB). Silinirse SEC'ten yeniden iner.
52. **Profil:** son 10-K'nın Madde 1 (en çok ~12 bin token), 1A (~8 bin) ve 3'ünden (~2 bin); yılda bir, yeni 10-K gelince. Moat (geniş/dar/yok/belirsiz) ve CEO'nun göreve başlama yılı buradan.
53. **Aday tanımı (kullanıcı kararı: mevcut haliyle kalsın, gerekirse sonra değişir):** haritanın sağ üst çeyreği (güvenlik ≥ 0 ve getiri ekseni ≥ 0, spekülatif değil) + AL sinyali + portföy + izleme listesi. İlk değerlemede ~800 şirket. Ayarlar > `ai.aday_x_min / aday_y_min`.
54. **CEO dönemi:** CEO'nun başlangıç yılı profilden; bulunamazsa aday da 3 yılla sınırlı kalıyor. 3 yıldan eski dönemde yalnızca 10-K ve sonuç bültenleri okunuyor (10-Q'lar değil).
55. **Sıra:** önce adaylar (öncelik 60), sonra diğerleri (70), her grup piyasa değerine göre. Yeni gelen beyanlar SEC günlük kontrolünden sonra otomatik okunuyor.

## Söz tutma karnesi
56. **Dönem eşleme:** hedefin mali yılı/çeyreği şirketin mali yıl sonuna (SEC `fiscalYearEnd`) göre takvime çevriliyor; gerçekleşen değer aynı dönemin XBRL verisinden (±25 gün).
57. **Tuttu/aştı/kaçırdı:** aralık hedeflerinde aralığın içi "tuttu"; tek değerli hedeflerde ±%2 (yüzde hedeflerinde ±0,5 puan). Yatırım harcamasında altında kalmak kaçırma sayılmıyor. Dönem bitip ~100 gün geçmeden "bekliyor".
58. **Hedef güncellemeleri:** aynı dönem ve kalem için ilk verilen hedef ölçülüyor; sonraki güncellemeler gösteriliyor ama karneye ayrıca girmiyor.
59. **Ölçek düzeltmesi:** model "milyon"u tam dolara çevirmeyi unutursa (gerçekleşenle 10³/10⁶/10⁹ kat fark) düzeltiliyor.
60. **Skor:** (tuttu + aştı − kaçırdı) / n × min(1, n/8). En az 3 ölçülmüş hedefte güvenlik skorunun "Yönetim" bileşenine %40 ağırlıkla katılıyor (Ayarlar > `ai.karne_agirligi`).
61. **Model uyarıları bayrak oluyor:** son 15 ayın metinlerinde bulunan süreklilik şüphesi, iç kontrolde önemli zayıflık ve geçmiş tabloların yeniden düzenlenmesi "orta" ciddiyetli kırmızı bayrak.

## Haberler, sohbet, tanıtım notu
62. **Haberler:** GDELT DOC API (anahtarsız), 5 saniyede bir istek; adaylar için haftalık, son 7 gün. Kısa ya da sıradan adlarda (ör. Apple, Target) sorguya hisse/kazanç sözcükleri ekleniyor. Model ilgisiz haberleri eliyor.
63. **"Sebebini araştır":** son 14 günün haberleri + son 45 günün SEC beyanları + yönetimin son açıklamaları; sonuç şirket detayında. Kaynak yoksa "bilinmiyor".
64. **Sohbet:** yalnızca yerel arayüzde; araç erişimi yok; şirket seçilirse profil, okumalar, karne ve değerleme `<veri>` içinde veriliyor. Yanıt kuyruktan (en yüksek öncelik) geliyor.
65. **Tanıtım notu:** plan §8 yapısıyla, ~1.300-1.600 kelime; kaynaklar numaralı (SEC belge klasörü ya da haber bağlantısı). Notu olan şirketlerin sayfası sitede de yayınlanıyor; AI çıktısı değişince site paketi yenileniyor.
66. **Filtreler açıldı:** Moat (profil), Yönetim karnesi (iyi ≥ %70, orta ≥ %45, zayıf; en az 3 ölçülmüş hedef), "Rapor var" (tanıtım notu).
67. **Yabancı ihraççılar okunmuyor (şimdilik):** 10-K/10-Q yerine 20-F/40-F ve 6-K veren şirketler (ör. PDD) için okunacak belge çıkmıyor; iş "0 belge" ile bitiyor. 20-F desteği sonraki adım.
68. **Model bekçisi:** llama-server model açıkken kendiliğinden kapanırsa (ilk denemede 20 bin token'lık bir 10-K'da iz bırakmadan kapandı) program onu yeniden açıyor; yarım belge yeniden okunuyor. Bir saatte 3'ten fazla çökmede vazgeçip bildirim gönderiyor.
69. **Paralel okuma yok (kullanıcı kararı):** model belgeleri sırayla okur (`-np 1`); hız artışı için paralel yuva denenmeyecek.
70. **Aşama 3 (Cloudflare + MCP) ertelendi (kullanıcı kararı, 11 Aralık 2026):** telefon sitesi GitHub Pages'te kalıyor; Cloudflare ve MCP, proje olgunlaşınca ele alınacak. Konuşulanlar o zamana not: site Cloudflare'de statik dosya olarak sunulursa Worker istek limitini harcamaz; MCP girişi GitHub OAuth ile, yalnızca kullanıcının hesabına açık; R2 şimdilik gerekmiyor.
71. **Okunan metin küçültüldü:** sayı tabloları (rakam ağırlıklı satırlar) okumadan önce atılıyor; sayılar zaten XBRL'den geliyor. MD&A en fazla ~17 bin karakter okunuyor; kesilen kısımdan yalnızca "outlook / guidance / expect" geçen paragraflar (≤ 3 bin token) ekleniyor. Bankaların 48–55 bin token'lık 10-Q'ları artık tek parçada okunuyor.
72. **Hedef süzgeci (modelden sonra, kuralla):** yalnızca ileriye dönük, ölçülebilir, dönemi belge tarihinden sonra biten (öncesinde bitmişse açıklanan sonuçtur, hedef değil) ve en fazla 5 yıl sonrası için verilmiş hedefler tutuluyor. Ölçülemeyen ileriye dönük cümleler "beyanlar"a taşınıyor. Alıntı belgede bulunamazsa madde atılıyor. Aralık/± yüzde/mali yıl/çeyrek alıntıdan tamamlanıyor; birim modele bırakılmıyor, metrik ve büyüklükten çıkarılıyor.
73. **Uyarılar kuralla da taranıyor:** süreklilik şüphesi (going concern), iç kontrolde önemli zayıflık ve yeniden düzenleme (restatement) cümleleri belgeden doğrudan aranıyor; model kaçırsa da "dikkat" olarak ekleniyor. "Forward-looking statements" kalıp uyarısı dikkat sayılmıyor.
74. **Türkçe alanlarda yabancı harf temizliği:** modelin arada ürettiği Çince/Kiril/Hangul karakterler siliniyor; alıntılar 45 kelimeyle sınırlı.
75. **Geçici SEC hataları belgeyi atlatmıyor:** 5xx/429/zaman aşımında belge "bekliyor"da kalıyor, sonra yeniden deneniyor.
76. **Model test seti:** 6 belge (NVDA ve BAC sonuç bülteni, AMZN 10-K, AAPL 10-Q, GSMT 10-K, sentetik talimat enjeksiyonu) + 2 profil (MSFT, AAPL), toplam 24 kontrol. İlk okuma ekranındaki "Test setini çalıştır" düğmesiyle çalışıyor (~6 dk). Son sonuç: 24/24 (11 Aralık 2026).
77. **Haberlerde başlık süzgeci:** GDELT sonuçlarından başlığında şirket adı ya da (en az 3 harfli, büyük harfle) ticker geçmeyenler hem kayıtta hem okumada (Sebebini araştır, tanıtım notu, şirket sayfası) eleniyor.
78. **Eski okumalara yeni süzgeç modelsiz uygulanıyor:** süzgeç sürümü değişince program açılışta bir kez tüm kayıtlı okumaları yeniden süzüp hedefleri ve karneleri yeniden hesaplıyor. Eski komutla okunan belgeler yeniden okunmuyor (model saati harcamamak için); gerekirse tek tek "yeniden oku" sonra eklenebilir.

## Değerleme düzeltmeleri ve yabancı şirketler (11 Aralık 2026, 2. oturum)
79. **Yatırım harcaması etiketleri (kullanıcı kararı: üretim etiketleri):** VZ gibi ~190 şirket yatırım harcamasını Terazi'nin tanımadığı XBRL etiketleriyle raporluyordu; yatırım harcaması 0 sayılıyor, serbest nakit akışı şişiyordu (VZ'de ~2 kat, sinyal AL çıkıyordu; 69'u adaydı). Eklenenler: diğer maddi duran varlık/üretim varlığı alımı, net yatırım (PaymentsForProceedsFromProductiveAssets), petrol-gaz edinme/geliştirme, maden, inşaat, su şebekesi. Gayrimenkul alımı, maddi olmayan varlık ve kiralık ekipman alımı **eklenmedi** (büyüme/satın alma). `metrik.KAVRAMLAR`.
80. **Yabancı şirketlerin değerlemesi (kullanıcı kararı: bu oturumda düzelt):** 20-F/40-F veren ~620 şirketin rakamları tutarsızdı (PDD piyasa değeri 528 milyar $, Baidu baz değeri 524 $). Üç sebep vardı, üçü de düzeltildi (81-83).
81. **ADR oranı:** son 20-F/40-F'in kapağından ("American depositary shares, each representing four Class A ordinary shares"; "every three ADSs represent one share" gibi biçimler dahil) çıkarılıyor; kapakta ADS yoksa hisse doğrudan listeli sayılıyor (oran 1). Hisse sayısı ADS'ye çevriliyor (÷ oran), hisse başı kazanç ADS başına (× oran). Sonuç `yabanci` tablosunda (oran + kapak alıntısı). İş: "Yabancı şirketler: ADR oranları" (~1.100 şirketin 20-F'i indiriliyor; metinler okuma önbelleğine giriyor, ~2 saat).
82. **Raporlama para birimi:** yerel para birimi (CNY, JPY, EUR…) USD'nin yarısından sık geçiyorsa asıl para birimi o sayılıyor (yabancılar yalnızca son yılın "kolaylık çevirisini" USD etiketliyor). Değerler FRED aylık ortalama kurlarıyla (H.10, 21 para birimi) dolara çevriliyor: gelir tablosu ve nakit akışı dönem ortalaması, bilanço dönem sonu ayı. Kuru olmayan para birimleri (ARS, CLP, PEN, PHP, ILS, RUB…) değerlenmiyor: "para birimi çevrilemedi". Şirket detayında not olarak görünüyor.
83. **IFRS:** yalnızca ifrs-full taksonomisiyle raporlayanlar için IFRS karşılıkları eklendi (us-gaap'tan sonra denenir). Bu şirketlerin bir kısmı (ör. Alcon) eski us-gaap etiketleriyle, yıllar önceki verilerle değerleniyordu.
84. **Eski veri süzgeci:** son finansal dönemi 22 aydan eski şirket değerlenmiyor ("veri eski"). Ayrıca seri eskiyse (ör. Baidu'nun HBK'sı yalnızca 2010'a kadar etiketli) net kâr / HBK'dan hisse sayısı çıkarılmıyor; hisse sayısı bulunamayan şirket haritaya alınmıyor.
85. **Finansallar yeniden işleniyor:** `FACTS_SURUMU = 2`; program açılınca bir kez FRED (kurlar) → ADR oranları → tüm şirketlerin finansalları (indirilmiş companyfacts.zip'ten; ZIP'ten sonra yeni beyan vermiş olanlar API'den) → tüm değerleme → ilk okuma sırasının yenilenmesi. Aday kümesi değiştiği için bekleyen ilk okuma işlerinin öncelikleri güncel adaylara göre yeniden veriliyor; değerlemeye yeni giren şirketlere okuma işi açılıyor.

## Okuma (2. oturum)
86. **20-F / 40-F / 6-K okunuyor:** 20-F'de Madde 5 (Operating and Financial Review = MD&A), 3.D (riskler), 4 (iş), 8.A.7 (davalar), 6 (yöneticiler, CEO yılı). 40-F'de asıl içerik eklerde: AIF eki (iş, riskler, davalar) + MD&A eki. 6-K'lardan yalnızca dönem sonuç bültenleri okunuyor: SEC dosya dizinindeki açıklamaya, belirsizse ekin ilk 6 bin karakterine bakılıyor; bülten olmayan 6-K'lar "elendi" işaretleniyor ve bir daha denetlenmiyor. 6-K'lar yalnızca son 3 yıl için (CEO döneminde 20-F yeterli). 18 örnek 20-F'in 17'sinde bölümler bulundu (Petrobras'ın çapraz atıflı 20-F'i bulunamıyor → atlanır).
87. **Yabancı şirketlerin hedefleri:** model para değerini belgedeki para biriminde yazıyor; karne, alıntıda dolar işareti yoksa hedefi dönemin ortalama kuruyla dolara çevirip ölçüyor. ADR'li ya da yerel paralı şirketlerde hisse başı kazanç hedefi (hisse mi ADS mi belirsiz) ölçülmüyor.
88. **MD&A'yı bulamayan belgeler:** (a) başlığı sayfa üst bilgisiyle aynı satırda olan belgeler (Morgan Stanley: "| December 2025 Form 10-K | Management's Discussion…") artık bulunuyor; (b) "Item 7" yalnızca atıfsa ("appears on pages 46–160", "incorporated by reference") gerçek MD&A başlıktan aranıyor (Exxon, Citi); (c) MD&A ana belgede değilse EX-13 ekleri ekleniyor (Wells Fargo; adı "Financial Review"). Risk faktörleri, iş ve davalar için de başlığa göre yedek arama var. İçindekiler tablosu, başlığın ardından düz bir paragraf gelip gelmediğine bakılarak ayıklanıyor.
89. **Atlanan ve eski komutla okunan belgeler yeniden sırada (kullanıcı onayı):** "yönetim bölümü bulunamadı" ve geçici SEC hatasıyla atlanmış belgeler (MS'nin 11 belgesi) ile 10 Aralık 23:38 UTC'den önce eski komutla okunmuş BAC belgeleri (56) yeniden okunuyor; bu şirketlerin profili de yeniden çıkarılıyor. `BELGE_SURUMU = 2`.
90. **"Yeniden oku" düğmesi:** şirket detayındaki model notunda; şirketin tüm belgelerini ve profilini güncel kurallarla yeniden okutur (normal öncelikle, onay sorulur). API: `POST /api/sirket/{ticker}/yeniden-oku`.
91. **Hedef etiketi düzeltmesi:** model yatırım harcaması hedefini "serbest nakit akışı" diye etiketleyebiliyordu (VZ'nin "capital program" beklentisi); alıntıda capex/capital expenditures geçip free cash flow geçmiyorsa yatırım harcaması sayılıyor (tersi de). Aynı belgede aynı hedef iki kez gelirse biri atılıyor. Eski okumalara modelsiz uygulandı (`SUZGEC_SURUMU = 4`); VZ'nin karnesi 0'dan 2 ölçülmüş hedefe çıktı.
92. **CEO alıntısı:** model alıntıyı ilgisiz bir cümleden seçerse (alıntıda CEO'nun soyadı ve başlangıç yılı yoksa) yöneticiler bölümünden soyadı + "Chief Executive" + yıl geçen cümle alınıyor; bulunamazsa alıntı boş, yıl "doğrulanmadı" işaretli.
93. **Haber süzgeci:** "Sebebini araştır", henüz değerlendirilmemiş son 14 günün haberlerini önce haber taramasıyla aynı komutla modele değerlendirtiyor; ilgisiz bulunanlar şirket sayfasından, tanıtım notundan ve sebep analizinden çıkıyor.

## Eksik yıllık veriler (11 Aralık 2026, sabah)
94. **companyfacts'te eksik beyanlar XBRL örneğinden tamamlanıyor (kullanıcı kararı: seçenek 2):** yeniden işlemeden sonra 172 şirket "veri eski (son dönem 2024-12)" diye değerleme dışı kalmıştı (çoğu 20-F/40-F; TSMC dahil). Sebep: SEC'in companyfacts API'sinde bu şirketlerin 2026'da verdikleri yıllık raporların olguları yok. Artık şirketin `beyan` tablosunda companyfacts'teki son beyan tarihinden sonra verilmiş finansal beyanları (en çok 4) varsa, beyan klasöründeki çıkarılmış XBRL örneği (`<ana belge>_htm.xml`) indiriliyor, boyutsuz olgular companyfacts biçimine çevrilip ekleniyor. Ayrıştırılan olgular `veri\sec\xbrl_ek\<accn>.json` olarak önbellekte; her beyan bir kez indirilir. Günlük güncellemede (companyfacts gecikirse) de çalışır. `toplayici/xbrl_ek.py`. Denemede TSMC (1,77 trilyon $), Petrobras, KB, Chunghwa, UMC, Shinhan vb. yeniden değerlendi.
95. **Raporlama para birimini dolara çeviren şirketler:** yerel para birimi seçilse de USD olgular da alınıyor, ama yalnızca yerel karşılığı olmayan dönemler için (Diageo 2024'te GBP→USD; argenx EUR→USD). Yerel paranın olduğu dönemlerde kolaylık çevirisi (USD) yine atılıyor.
96. **ADR deseni genişledi:** "each representing 20 B shares" (América Móvil) ve "one preferred share" (Itaú) biçimleri. 1.117 şirketten 136'sında oran bulunamamıştı; ADR işi yeniden çalışıyor (önbellekteki metinlerle). `FACTS_SURUMU = 3`: program açılınca FRED → ADR → finansalların yeniden işlenmesi zinciri bir kez daha çalışır.

## Gelir kavramı (11 Aralık 2026, 3. oturum)
97. **Gelir kavramı şirket geçmişine göre seçiliyor (kullanıcının seçtiği açık iş; yöntem geri alınabilir):** ASC 606 geliri (`RevenueFromContractWithCustomer…`) toplam `Revenues`'tan önce seçiliyordu. Kira, prim, faiz ya da kiralama geliri olan şirketlerde bu yalnızca bir parça: 2025'te NYSE/Nasdaq'ta iki kavramı birlikte raporlayan 494 şirketin 209'unda toplam daha büyüktü, 79'unda 2 katın üstünde (REIT'ler AMT, CCI, EXR, UDR, ESS; sigortacılar CNA, MET; ORIX'te gelirin yarısı). Bankalarda (AXP, IBKR, SOFI) yalnızca komisyon geliri alınıyordu. REIT'lerde seri 2018'de toplamdan ASC 606'ya geçtiği için 5 yıllık gelir büyümesi de çöküyordu. Yeni kural: kavramlar şirketin tüm geçmişinde ikişer ikişer karşılaştırılıyor (aynı dönem, değerler ayrışmışsa büyük olan çifte puan alır; eşit dönemler oy vermez). Her dönemde, o dönem raporlanan kavramlar arasından çiftlerini en çok yenen seçiliyor. NTAP'ın 2024'ten sonra `Revenues`'u alt kalem için kullanması bu sayede doğru ele alınıyor. `RevenuesNetOfInterestExpense` (bankaların net geliri) da yarışa girdi. Banka brüt faiz geliri ve IFRS `RevenueAndOperatingIncome` yalnızca son çare. IFRS'e `RevenueFromSaleOfGoods` ve `RevenueFromRenderingOfServices` eklendi (argenx). 25 örnek şirkette yıllık = 4 çeyrek tutarlılığı 324/350'den 338/350'ye çıktı. **Bilinen istisna:** WMB'de türev zararları toplam geliri ASC 606'nın altına çekiyor; ASC 606 seçilmeye devam ediyor (eski davranış). Segment verisinin gelir etiketleri (`veri_setleri.GELIR_ETIKETLERI`) değişmedi. Seçilen kavram `veri\sec\facts\<cik>_meta.json` içinde `gelir_kavrami`. `metrik.gelir_secici`, `FACTS_SURUMU = 4`. Geri almak: `_gelir_oncelik` çağrısını kaldırıp sürümü artırmak.

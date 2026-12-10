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
15. **Altın:** gold-api.com (ücretsiz, anahtarsız). Gram = ons / 31,1035.
16. **Logolar:** SEC'teki şirket web sitesinden (apple-touch-icon, icon, favicon). SVG güvenlik nedeniyle alınmıyor. Web sitesi kayıtlı olmayan şirketlerde haritada ticker harfleri görünüyor.
17. **Çeyrek etiketleri takvim çeyreği:** dönem sonu tarihine göre (ör. Apple'ın mali Ç1'i "2025 Ç4"). Nakit akışı gibi yılbaşından birikimli raporlanan kalemlerde çeyrek, ardışık dönemlerin farkından türetiliyor ve grafikte taralı gösteriliyor.
18. **Hisse bölünmesi düzeltmesi:** hisse sayısında 2:1, 3:2, 1:10 gibi "güzel" oranlı sıçrama varsa önceki dönemlerin hisse sayısı ve hisse başı kazancı düzeltiliyor (eski beyanlar geriye dönük düzeltilmemiş oluyor).

## Değerleme ve skor
19. **Sahip serbest nakit akışı** = faaliyet nakdi − yatırım harcaması − hisse bazlı ödeme. Normalleştirme: son 5 yılın SNA marjı medyanı × son 12 ay geliri. Kötü/iyi senaryoda marjın 25./75. yüzdeliği.
20. **Büyüme:** gelirin 5 yıllık bileşik büyümesi (%−5 ile %20 arasında kırpılır), 10 yılda terminal büyümeye söner. Terminal büyüme = min(enflasyon, %3, iskonto − %2). Kötü senaryo: büyüme × 0,5 − 2 puan; iyi senaryo: büyüme × 1,25.
21. **Enflasyon varsayımı** = M2'nin 5 yıllık bileşik büyümesi − reel GSYH'nin 5 yıllık bileşik büyümesi (%1–%8 arasında kırpılır). FRED verisi yoksa %3.
22. **Haritanın dikey ekseni:** beklenen yıllık nominal getiri = (1 + r) × (baz değer / fiyat)^(1/5) − 1; reel getiri = nominal − enflasyon; eksen = tanh((reel − %6) / 8 puan).
23. **Kârlı ama yoğun yatırım nedeniyle SNA'sı negatif şirketler** (ör. büyük altyapı yatırımı yapanlar) spekülatif sayılmıyor: değerleri sektör çarpanlarının (F/K, FD/FAVÖK medyanı) ima ettiği değerden, ±%25 aralıkla.
24. **Banka/sigorta:** ROE'ye dayalı gerekçeli PD/DD = (ROE − g) / (r − g). Güvenlik skorunda nakit akışı yerine özkaynak/varlık ve ROE istikrarı; nakit akışı ve borç bayrakları bankalarda uygulanmıyor. **REIT ve emtia:** DCF, büyüme enflasyonla sınırlı; emtiada normalleştirme 10 yıl. Sektöre özel modeller Aşama 4'te.
25. **Veri tutarlılık süzgeci:** piyasa değeri/satış, F/K ya da değer/fiyat mantıksız aralıktaysa (çoğunlukla çok sınıflı hisseler, ör. BRK-B) şirket haritaya alınmıyor, "veri tutarsız" olarak işaretleniyor.
26. **Güvenlik skoru bileşenleri (Aşama 1):** "Yönetim" için söz tutma karnesi yerine sermaye tahsisi göstergeleri: ROIC − iskonto oranı, hisse sayısı eğilimi, insider net alımı, şerefiye/varlık. Karne Aşama 2'de eklenecek.
27. **Kırmızı bayraklar:** 8-K 4.02 (tablolara güvenilmemesi), 8-K 4.01 ya da denetçi adı değişimi, NT 10-K/10-Q, alacak ya da stokların satıştan belirgin hızlı büyümesi, kâr varken negatif faaliyet nakdi, yıllık %7+ sulanma, negatif özkaynak + zarar, yüksek borç. Bayrak başına skor 0,25 (orta için 0,125) sola itiliyor.
28. **Sinyaller:** AL = güvenlik ≥ +0,30, iskonto ≥ %30, spekülatif değil, ciddi bayrak yok. SAT = fiyat iyi senaryonun %5 üstünde ya da şirket sol alt bölgede. Diğerleri TUT.
29. **İlk değerlemede bildirim üretilmiyor** (karşılaştırılacak geçmiş yok); sonraki günlerde yalnızca bölgeye yeni girenler ve sert düşenler bildiriliyor. Windows'ta fırsatlar tek bir özet bildirimde, portföy bildirimleri tek tek.

## Arayüz ve yayın
30. **Varsayılan tema:** masaüstünde Gece, telefonda Gündüz (taslaklardaki gibi). Ayarlar'dan değişir.
31. **Spekülatif şirketler haritada** y = 0 çizgisinde içi boş halka olarak duruyor (değer üretilemediği için beklenen getiri bilinmiyor); "Değerleme türü > Spekülatif" filtresiyle ayrılabilir.
32. **Moat, Yönetim karnesi ve "Rapor var" filtreleri** Aşama 2'ye kadar pasif.
33. **Site = bu deponun `gh-pages` dalı**, kod `main` dalında. Yayın git olmadan GitHub REST API (blob/tree/commit) ile yapılıyor.
34. **Sitede yalnızca ~400 şirketin ayrıntılı sayfası** var (en iyi fırsatlar, en büyükler, tehlikedekiler). GitHub'ın içerik oluşturma hız sınırları nedeniyle tur başına en çok 400 dosya yükleniyor; kalanlar sonraki günkü yayına kalıyor. Diğer şirketler sitede haritada ve özet olarak görünüyor.
35. **Sitede kişisel veri yok:** portföy, izleme listesi, kayıtlı filtreler, ayarlar ve anahtarlar yayınlanmıyor; yayın öncesinde dosyalar portföy izine karşı otomatik denetleniyor, kod yayınında da gizli anahtar değerleri aranıyor.
36. **llama-server varsayılan argümanları:** `-ngl 99 --n-cpu-moe 28 -c 32768 --jinja` (10 GB VRAM'e MoE katmanlarının bir kısmı CPU'da). Model otomatik açılmıyor; tepsiden ya da arayüzden açılıyor. Ayarlar > Yerel model.
37. **İlk kurulum sırası:** ticker listesi → submissions → companyfacts → FRED → altın → son günlerin fiyatları → değerleme → site yayını → Form 4 → 2 yıllık fiyat geçmişi (~2 saat, dakikada 5 istek) → segment verisi (2009+) → logolar.

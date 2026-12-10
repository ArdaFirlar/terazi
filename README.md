# Terazi

Uzun vadeli yatırım için kişisel bir değer tarama aracı. ABD'de NYSE ve Nasdaq'ta listeli şirketleri SEC beyanlarından değerler, bir risk/getiri haritasına yerleştirir ve günlük fiyat kontrolüyle fırsat ve portföy bildirimleri üretir.

> Kişisel kullanım içindir. Sinyaller yatırım tavsiyesi değildir.

## İlkeler
- Sayıları algoritma hesaplar; değerleme rakamlarını AI üretmez.
- Söylenene değil, yapılana bakılır: gerçekleşmiş veri > resmi beyan > haber > yorum.
- Tek sayı yerine aralık (kötü / baz / iyi) verilir.

## Aşama 1 (bu sürüm): yerel iskelet, AI yok
- **Veri:** SEC EDGAR (companyfacts, submissions, günlük beyan listesi, Form 4), SEC Financial Statement and Notes veri setleri (segment kırılımı, 2009+), Massive Grouped Daily (fiyat), FRED (makro), spot altın.
- **Algoritma:** DCF (kötü/baz/iyi), ters DCF, çarpanlar; güvenlik skoru (sağlamlık, kâr kalitesi, istikrar, yönetim, belirsizlik, piyasa); temel kırmızı bayraklar; AL/SAT/TUT.
- **Arayüz:** yerel web arayüzü (127.0.0.1:8765): Pano + harita, Fırsatlar ve tehlikeler, Şirket detayı, Portföy (yalnızca yerel), İşler, Ayarlar.
- **Telefon:** bu deponun `gh-pages` dalında salt okunur site (GitHub Pages). Portföy ve kişisel veriler sitede yer almaz.

## Kurulum (Windows, admin gerekmez)
1. Klasörü bir sürücüye koyun (ör. `F:\Terazi_Project`).
2. `gizli\terazi.env` dosyasına anahtarları yazın: `GITHUB_TOKEN`, `MASSIVE_API_KEY`, `FRED_API_KEY`. Bu dosya depoya asla girmez.
3. `Terazi'yi başlat.bat` dosyasına çift tıklayın. İlk çalıştırmada gömülü Python ve paketler `python\` klasörüne açılır; sisteme hiçbir şey kurulmaz, PATH'e dokunulmaz.
4. Arayüz tarayıcıda açılır. İlk veri indirmesi (SEC ~3 GB, segment verisi ~30 GB) arka planda sürer; ilerleme **İşler** ekranında.

Gömülü Python ve paket zip'leri (`kurulum\*.zip`) boyutları nedeniyle depoda yoktur.

## Klasörler
| Klasör | İçerik |
|---|---|
| `program/terazi` | İşçi (Python): toplayıcılar, değerleme, skor, kuyruk, API, tepsi |
| `program/web` | Arayüz (yerelde ve GitHub Pages'te aynı kod) |
| `kurulum` | Gömülü Python ve paketler (zip), klasör seçimi betiği |
| `veri` | SQLite + Parquet (depoya girmez) |
| `gizli` | Anahtarlar (depoya girmez) |
| `docs` | Plan, karar kaydı, OpenAPI sözleşmesi |

## Mimari kurallar
- API OpenAPI sözleşmesiyle tanımlı (`docs/openapi.json`); yerel API bile `X-Terazi-Anahtar` başlığı ister.
- Depo erişimi `Store`, iş kuyruğu `Queue` arayüzü arkasında (ileride Cloudflare D1).
- Her kayıtta ULID kimlik, UTC zaman, `updated_at`; finansal veriler beyan tarihiyle (point-in-time) saklanır.

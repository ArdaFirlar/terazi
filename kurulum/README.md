# kurulum

- `python-3.14.11-embed-amd64.zip` — python.org'un resmi Windows gömülü (embeddable) Python'u. `Terazi'yi başlat.bat` ilk çalıştırmada `..\python` klasörüne açar.
- `paketler.zip` — Windows için hazır paketler (site-packages içeriği): polars 2.2.0, pystray 0.19.5, pillow 13.0.0 ve bağımlılıkları. `python\Lib\site-packages` içine açılır.
- `python314._pth` — gömülü Python'un arama yolu (`..\program` dahil). Her başlatmada `python\` içine kopyalanır.
- `klasor-sec.ps1` — veri klasörünü (ve istenirse program klasörünü) seçmek için; `Klasörleri seç.bat` çağırır.

Hiçbiri sisteme kurulum yapmaz, PATH'i ve şirketteki Python'u değiştirmez, admin yetkisi istemez.

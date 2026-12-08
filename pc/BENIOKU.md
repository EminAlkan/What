# WA Toplu Gönderim: Bilgisayar (Windows)

Excel listesindeki kişilere **WhatsApp Web** üzerinden mesaj ve belge gönderir.
Mesajlar telefonunuzdaki WhatsApp numarasından gider. Telefon, WhatsApp Web'e bağlı bir cihaz gibi çalışır.

## Kurulum

1. `WaToplu.exe` dosyasını indirin. Kurulum gerekmez, çift tıklayıp açın.
   - Windows "Bilgisayarınız korundu" uyarısı verirse **Ek bilgi > Yine de çalıştır** seçeneğine basın.
     Program imzasız olduğu için bu uyarı çıkar.
2. Bilgisayarda **Google Chrome** ya da **Microsoft Edge** olmalı. Edge her Windows'ta zaten var.
   İlk açılışta tarayıcı sürücüsü otomatik indirilir. Bunun için internet gerekir.
3. **WhatsApp Web'i aç (QR)** düğmesine basın. Açılan pencerede QR kodu telefonla okutun:
   **WhatsApp > Ayarlar > Bağlı cihazlar > Cihaz bağla**.
   Bunu bir kez yapmanız yeterli, oturum hatırlanır.

## Kullanım

1. **Excel:** Listenizi seçin. Ayrıntılar için `Kisi_Listesi_Sablonu.xlsx` şablonuna bakın.
2. **Belge Yolu** sütununa tam yol (`C:\Belgeler\ahmet.pdf`) ya da sadece dosya adı (`ahmet.pdf`) yazabilirsiniz.
   Sadece dosya adı yazarsanız dosya şu yerlerde aranır (alt klasörler dahil):
   - Excel dosyasının bulunduğu klasör
   - Seçtiğiniz "Belge klasörü"
3. **Ortak mesaj** kutusuna yazın. İsterseniz bir **ortak belge/resim** de seçin.
   "Özel Mesaj" ya da "Özel Belge" işaretli olmayan herkese bunlar gider.
4. **▶ Başlat**'a basın.

| Sütun | Ne yazılır |
|---|---|
| Ad | Kişinin adı |
| Telefon | 05xx…, 5xx…, +90 5xx… veya 905xx… |
| Özel Mesaj (E/H) | **E**: satırdaki "Mesaj" gider. Boş/H: ortak mesaj gider |
| Mesaj | Kişiye özel metin |
| Özel Belge (E/H) | **E**: "Belge Yolu"ndaki dosya gider. Boş/H: ortak belge gider |
| Belge Yolu | Tam yol veya dosya adı |

E yerine **Evet**, **X**, **1** ya da Excel onay kutusu da kullanılabilir.

**Mesajda kullanılabilecek kısaltmalar:**

- `{ad}`: kişinin tam adı
- `{ilkad}`: sadece ilk adı
- `{Merhaba|Selam|İyi günler}`: her kişiye bunlardan rastgele biri gider

Resim ve videolar fotoğraf olarak, diğer dosyalar (PDF, Word, Excel…) belge olarak gider.
Hem mesaj hem belge varsa önce mesaj, 2–4 saniye sonra belge gönderilir.

## Gönderim sırasında

- Açılan tarayıcı penceresine dokunmayın. Bilgisayarı uyku moduna almayın.
  Program simge durumunda kalabilir, başka işlerinizi yapabilirsiniz.
- Gönderilen kişiler hatırlanır. Durdurup yeniden başlatırsanız ya da günlük limit dolarsa **kaldığı yerden** devam eder.
- Art arda 3 hata olursa güvenlik için kendiliğinden durur.
- Sonuçlar Excel'in yanına `<ListeAdı>_rapor.csv` olarak yazılır. **Raporu aç** düğmesi bu dosyayı açar.
- **Yeni kampanya**, "gönderildi" kayıtlarını siler. Aynı listeye yeni bir mesaj atacaksanız önce buna basın.

## Spam / ban riskini azaltmak için

| Ayar | Öneri |
|---|---|
| Mesaj arası | 45–120 sn |
| Mola | Her 15–20 mesajda 10–20 dk |
| Günlük limit | Yeni numara: 30–50 · Eski, aktif numara: 100–150 |
| Saat aralığı | 09:00–21:00 (gece gönderim yapmaz, sabah kendisi devam eder) |

- `{ad}` ve `{Merhaba|Selam}` kullanın. Aynı metnin herkese gitmesi spam izi bırakır.
- İlk mesajda link göndermeyin.
- Sizi tanıyan kişilere gönderin. Engellenme ve şikâyet en büyük risktir.
- Hiçbir ayar ban riskini sıfırlamaz. Resmi olmayan otomasyon WhatsApp kurallarına aykırıdır.
- Ticari ya da reklam mesajlarında İYS onayı ve KVKK kuralları geçerlidir.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| "Chrome veya Edge açılamadı" | İnternet bağlantısını kontrol edin. İlk açılışta tarayıcı sürücüsü indirilir. |
| "Ek (ataç / +) düğmesi bulunamadı" ya da "Gönder tuşuna basılamadı" | WhatsApp Web arayüzü değişmiş olabilir. `sender.py` içindeki `JS_HELPERS` seçicilerine bakın. |
| "Numara WhatsApp'ta yok veya geçersiz" | Numaranın doğru olduğunu ve WhatsApp kullandığını kontrol edin. |
| Rapor yazılmıyor | Rapor dosyası Excel'de açıkken yazılamaz. Kapatın. |

Ayarlar ve tarayıcı oturumu `%APPDATA%\WaToplu` klasöründe tutulur.

## Kaynak koddan çalıştırma

```
pip install selenium openpyxl
python wa_toplu.py
```

# WA Toplu Gönderim: Bilgisayar (Windows)

Excel listesindeki kişilere **WhatsApp Web** üzerinden mesaj ve belge gönderir.
Mesajlar telefonunuzdaki WhatsApp numarasından gider. Telefon, WhatsApp Web'e bağlı bir cihaz gibi çalışır.

## Kurulum

1. `WaToplu.exe` dosyasını indirin. Kurulum gerekmez, çift tıklayıp açın.
   Windows "Bilgisayarınız korundu" uyarısı verirse **Ek bilgi > Yine de çalıştır**'a basın. Program imzasız olduğu için bu uyarı çıkar.
2. Üst kısımdan **gönderim yöntemini** seçin.

### Yöntem 1: WhatsApp Masaüstü (varsayılan)

Bilgisayarınızda kurulu **WhatsApp uygulamasını** kullanır (Microsoft Store'daki WhatsApp). Tarayıcı açılmaz, hızlıdır.

1. WhatsApp uygulamasını açın ve oturumunuzun açık olduğundan emin olun.
2. Program her kişi için şunları yapar:
   - sohbeti açar
   - mesajı ya da dosyayı panodan yapıştırır (Ctrl+V)
   - Enter'a basar
3. **Gönderim sırasında klavye ve fareye dokunmayın.** Program her tuştan önce WhatsApp penceresinin önde olduğunu kontrol eder. Başka bir pencere öne gelirse o kişiyi "hata" olarak işaretler ve başka bir yere yazmaz.
4. Gönderim sırasında ana pencere küçülür. Sağ üstte, her zaman üstte duran küçük bir **durum paneli** çıkar. Durdurmak için oradaki **Durdur** düğmesine basın.

> Bu yöntemde program WhatsApp'ın içini okuyamaz. Numara WhatsApp'ta yoksa bunu fark edemez; "Durum" sütunu sadece "gönderme denendi" anlamına gelir.
> Kesin sonuç istiyorsanız WhatsApp Web yöntemini kullanın.

### Yöntem 2: WhatsApp Web

1. Bilgisayarda Chrome ya da Edge olmalı. Edge her Windows'ta zaten var.
2. Sağ üstteki **"● WhatsApp bağlı değil"** düğmesine basın. QR kodu telefonla okutun: **WhatsApp > Ayarlar > Bağlı cihazlar > Cihaz bağla**. Oturum bundan sonra hatırlanır.
3. Her kişi için sayfa yeniden yüklenir. Bu yüzden masaüstü yönteminden yavaştır, ama:
   - her mesajın **gerçekten gidip gitmediğini** kontrol eder
   - numara WhatsApp'ta yoksa bunu fark eder
   - gönderim sırasında bilgisayarı kullanabilirsiniz

## Excel düzeni

Liste ilk sayfada olmalı ve ilk satırda başlıklar bulunmalı. Sütunların sırası önemli değil.

| Sütun | Ne yazılır |
|---|---|
| Adı Soyadı | Kişinin adı |
| Telefon / Numara | 05xx…, 5xx…, +90 5xx… veya 905xx… |
| Kişiye Özel Mesaj | **Dolu** ise bu mesaj gider. **Boş** ise programdaki ortak mesaj gider. |
| Kişiye Özel Resim/Belge | **Dolu** ise bu dosya gider. **Boş** ise programda seçilen ortak dosya gider. |

Dosya sütununa tam yol (`C:\Users\...\resim.jpg`) ya da sadece dosya adı yazabilirsiniz.
Sadece dosya adı yazarsanız dosya Excel'in klasöründe ve **Ayarlar > Dosya klasörü**'nde aranır.

> Eski düzen de çalışır: "Özel Mesaj (E/H)" ve "Özel Belge (E/H)" işaret sütunları varsa program onlara bakar.

## Ekran

- **Sol: Kişiler.** ☐ kutusuyla kime gönderileceğini seçin. **Tümünü Seç** hepsini işaretler.
  - "Mesaj" ve "Dosya" sütunları kişiye özel mi yoksa ortak mı gideceğini gösterir.
  - "Durum" sütununda Gönderildi / Hata / Atlandı yazar.
  - Geçersiz numaralar gri görünür ve seçilemez.
  - Daha önce gönderilenler otomatik olarak seçilmez.
- **Orta: Mesaj.**
  - **Aşağıdaki Mesajı Gönder** işaretliyse, özel mesajı boş olan kişilere kutudaki ortak mesaj gider.
  - **Gönderim türü:** "Sadece mesaj" ya da "Mesaj + dosya".
  - **Mesajı dosyaya açıklama olarak ekle:** Mesaj ayrı gitmez, resmin ya da belgenin altına yazılır.
  - **Ortak dosya seç:** Özel dosyası boş olan kişilere bu dosya gider.
- **Sağ: Önizleme.** Listede bir kişiye tıklayınca, o kişiye tam olarak ne gideceğini gösterir (resim ve mesaj).
  Dosya bulunamazsa burada uyarı çıkar.
- **Alt:**
  - **WhatsApp ile Gönder** gönderimi başlatır, **İşlem Durdur** durdurur.
  - **Rapor** sonuç dosyasını Excel'de açar.
  - **Günlük** ayrıntılı kayıtları gösterir.
- **⚙ Ayarlar:**
  - Bekleme süreleri ve hazır hız ayarları (Güvenli / Normal / Hızlı)
  - Mola ve günlük limit
  - Gönderim saatleri
  - Dosya klasörü
  - Ülke kodu
  - "Gönderildi" kayıtlarını sıfırlama

**Mesajda kullanılabilecek kısaltmalar:**

- `{ad}`: kişinin tam adı
- `{ilkad}`: sadece ilk adı
- `{Merhaba|Selam|İyi günler}`: her kişiye bunlardan rastgele biri gider

Resim ve videolar fotoğraf olarak, diğer dosyalar (PDF, Word, Excel…) belge olarak gider.
Hem mesaj hem belge varsa önce mesaj, 2–4 saniye sonra belge gönderilir.

## Gönderim sırasında

- Bilgisayarı uyku moduna almayın.
- Masaüstü yönteminde klavye ve fareye dokunmayın. Web yönteminde sadece açılan tarayıcı penceresine dokunmayın.
- Gönderilen kişinin işareti kalkar. Durdurup tekrar **WhatsApp ile Gönder**'e basarsanız kalanlarla devam eder.
- Art arda 3 hata olursa güvenlik için kendiliğinden durur.
- Sonuçlar Excel'in yanına `<ListeAdı>_rapor.csv` olarak yazılır. **Rapor** düğmesi bu dosyayı açar.
- Aynı listeye yeni bir kampanya göndermek için: **Ayarlar > Gönderildi kayıtlarını sıfırla**.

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
pip install selenium openpyxl customtkinter pillow
python wa_toplu.py
```

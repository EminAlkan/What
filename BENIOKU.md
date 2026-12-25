# WA Toplu Gönderim (Android)

Excel listesindeki kişilere telefonunuzdaki WhatsApp'tan mesaj ve belge gönderir.
Uygulama WhatsApp'ta sohbeti açar ve "Gönder" düğmesine sizin yerinize basar.
Bunun için Android'in **Erişilebilirlik** iznini kullanır.

## 1. APK'yı oluşturma (bir kez)

1. Bilgisayara **Android Studio** kurun (ücretsiz): https://developer.android.com/studio
2. Bu klasörü açın: `File > Open > WaToplu`. İlk açılışta gerekli dosyalar indirilir (birkaç dakika sürer).
   Android Studio Gradle/AGP sürümünü güncellemeyi önerirse kabul edebilirsiniz.
3. Telefonda **Geliştirici seçenekleri > USB hata ayıklama**yı açın ve telefonu USB ile bağlayın.
4. Yeşil ▶ **Run** düğmesine basın. Uygulama telefona kurulur.
   - APK dosyası olarak almak için: `Build > Build App Bundle(s) / APK(s) > Build APK(s)`.
     Dosya `app/build/outputs/apk/debug/app-debug.apk` konumunda oluşur.

> **Android 13 ve üstü:** APK'yı dosya yöneticisinden kurduysanız erişilebilirlik anahtarı gri görünebilir.
> Çözüm: **Ayarlar > Uygulamalar > WA Toplu Gönderim > ⋮ (sağ üst) > "Kısıtlanmış ayarlara izin ver"**.
> Sonra izni tekrar açın.

## 2. Telefonda hazırlık

1. Uygulamayı açın ve **"İzin ayarlarını aç"** düğmesine basın.
   **Yüklü uygulamalar > WA Toplu Gönderim > Aç** yolunu izleyin.
2. Excel listesini ve kişiye özel belgeleri telefona kopyalayın.
   Örneğin hepsini `Download/Gonderim` klasörüne koyabilirsiniz.
3. Uygulamada:
   - **Excel dosyası seç:** `.xlsx` ya da `.csv` olmalı. Eski `.xls` biçimini Excel'de `.xlsx` olarak kaydedin.
   - **Kişiye özel belgelerin klasörünü seç:** Belgelerin bulunduğu klasörü seçin.
   - **Ortak mesaj:** Kutuya yazın.
   - **Ortak belge/resim:** İsterseniz seçin.

## 3. Excel sütunları

Şablon dosyası: `Kisi_Listesi_Sablonu.xlsx`. Liste **ilk sayfada** olmalı ve ilk satırda başlıklar bulunmalı.

| Sütun | Ne yazılır |
|---|---|
| Adı Soyadı | Kişinin adı |
| Telefon | 05xx…, 5xx…, +90 5xx… veya 905xx… (uygulama düzeltir) |
| Kişiye Özel Mesaj | **Dolu** ise bu mesaj gider, **boş** ise ortak mesaj gider |
| Kişiye Özel Resim/Belge | **Dolu** ise bu dosya gider, **boş** ise ortak dosya gider. Telefonda sadece dosya adına bakılır; dosya seçtiğiniz klasörde olmalı |
| E-posta | E-posta kanalı için (isteğe bağlı). E-postada telefon gerekmez |
| Konu | Kişiye özel e-posta konusu (isteğe bağlı) |

Eski düzen ("Özel Mesaj (E/H)" ve "Özel Belge (E/H)" işaret sütunları) de çalışır.

**Mesajda kullanılabilecek kısaltmalar:**

- `{ad}`: kişinin tam adı
- `{ilkad}`: sadece ilk adı
- `{Merhaba|Selam|İyi günler}`: her kişiye rastgele biri gider. Böylece her mesaj farklı olur.

Hem dosya hem mesaj varsa önce dosya, ardından mesaj gönderilir.

## 4. Kullanım (sürüm 3.1)

Altta dört sekme var: **Gönder**, **Kampanyalar**, **Şablonlar** ve **Ayarlar**.

**Gönder** sekmesinde her şey tek sayfada, yukarıdan aşağı:

1. **Kişi listesi:** "Excel Aç" ile listenizi seçin.
   - Etiketlerde seçili kişi, özel mesaj, özel dosya ve geçersiz numara sayıları görünür.
   - "Kişileri gör ve seç" ekranında arama yapabilir, tek tek ya da tümünü seçebilirsiniz.
2. **Mesaj:**
   - Kayıtlı şablonlar mesaj kutusunun üstünde durur, dokununca uygulanır. "☆ Kaydet" yazdığınızı şablon yapar.
   - {ad} / {ilkad} / {Merhaba|Selam} etiketleri mesaja ekleme yapar.
3. **Dosya:** "Gönder" açıksa ortak dosya seçebilir ve "mesajı dosyanın altına yaz" seçeneğini kullanabilirsiniz.
4. **Önizleme:** Kişiye tam olarak ne gideceğini WhatsApp görünümünde gösterir. ‹ › ile kişiler arasında gezin.
5. **Özet:** Alıcı sayısı, tahmini süre ve hız (Güvenli / Normal / Hızlı).

Alttaki **Gönderimi Başlat** düğmesiyle gönderim başlar. Başlayınca:

- Sayfanın üstünde **canlı gönderim kartı** çıkar. Kartta ilerleme halkası, şu an gönderilen kişi, gönderildi / hata / kalan sayıları, kalan süre ve **Duraklat / Durdur** düğmeleri bulunur.
- Telefonu kullanırken diğer uygulamaların üstünde koyu renkli küçük bir **panel** durur; panelde de Duraklat ve Durdur düğmeleri var.
  - **Yeşil satır:** Telefonu kullanabilirsiniz.
  - **Turuncu satır:** Ekranı birkaç saniye bırakın.
  - **Kırmızı satır:** Birkaç saniye dokunmayın.
- Bitince kartta sonuç ve **Hatalıları gönder** düğmesi çıkar.

**Kampanyalar:**

- Bugün, bu hafta ve toplam gönderilen sayıları ile başarı oranı.
- Her gönderimin kartı. Kartta şu düğmeler var:
  - **Hatalıları gönder**
  - **Tekrar**
  - **Ayrıntı** (kişi kişi sonuç)
  - **Sil**

**Şablonlar:** "Yeni şablon" ile ekleyin. Şablonu kullanabilir, düzenleyebilir ya da silebilirsiniz.

**Ayarlar:**

- Hız ve mola, günlük limit
- Gönderim saatleri
- Telefonu kullanırken davranış
- WhatsApp Business, açılma bekleme süresi
- Dosya klasörü, ülke kodu
- **Tema** (Açık / Koyu / Sistem)
- Rapor ve kayıtlar


### Dosya eşleştirme (öğrenci sonuçları vb.)

- **Uzantı yazmanız gerekmez.** Excel'e `ahmet_sonuc` yazmanız yeterli. Klasörde `ahmet_sonuc.pdf` ya da `.jpg` hangisi varsa o gider. Büyük/küçük harf ve Türkçe karakter farkı önemli değil.
- **Birden fazla dosya** göndermek için noktalı virgülle ayırın: `karne; sertifika`.
- **Kişinin adından bul:** "Dosya" kartındaki bu anahtarı açarsanız Excel'deki dosya sütununu boş bırakabilirsiniz. Klasörde `Ahmet Yılmaz.pdf` (ya da `ahmet_yilmaz.pdf` veya `05321234567.pdf`) varsa dosya Ahmet'e gider. Adına dosya bulunamayan kişi atlanır ve raporda gösterilir.
- **Dosya klasörü** doğrudan "Dosya" kartından seçilir. Öğrenci sonuçlarını tek klasöre koyup o klasörü seçmeniz yeterli.

## SMS ve e-posta ile gönderme (tamamen arka planda)

**Gönder** ekranının en üstünde kanal seçilir: **WhatsApp | SMS | E-posta**.

- **SMS:** Telefonunuzun hattından (varsayılan SIM), ekranı hiç açmadan gönderilir. İlk seferde SMS izni istenir. Dosya gönderilmez, sadece mesaj gider. Önizlemede karakter ve SMS sayısı görünür (Türkçe harfler bir SMS'e sığan karakter sayısını 160'tan 70'e düşürür). Operatör SMS ücreti / paketi geçerlidir. Android çok sayıda SMS gönderilince bir onay penceresi gösterebilir: **Her zaman izin ver**'i seçin.
- **E-posta:** **Ayarlar > E-posta** bölümüne adresinizi ve **uygulama şifresini** girin, **Gmail / Outlook / Yandex** düğmesine basın, **Bağlantıyı test et**. Excel'e **E-posta** sütunu ekleyin (isteğe bağlı **Konu** sütunu). Dosyalar e-postaya ek olarak gider.
  - Gmail için uygulama şifresi: Google Hesabı > Güvenlik > 2 Adımlı Doğrulama > Uygulama şifreleri.

İki kanalda da gönderim başlayınca uygulamayı kapatıp telefonu kullanabilirsiniz. İlerleme, **Duraklat** ve **Durdur** düğmeleri bildirim çubuğunda görünür.

> WhatsApp kanalı tamamen arka planda çalışamaz: Android, başka bir uygulamanın WhatsApp'ta "Gönder"e basmasına ancak WhatsApp ekranı açıkken izin verir. Bu yüzden her mesajda ekran birkaç saniye WhatsApp'a geçer, sonra kaldığınız uygulamaya döner.

## 5. Spam / ban riskini azaltmak için

| Ayar | Öneri |
|---|---|
| Mesaj arası | 45–120 sn (daha uzun = daha güvenli) |
| Mola | Her 15–20 mesajda 10–20 dk |
| Günlük limit | Yeni numara: 30–50 · Eski, aktif numara: 100–150 |

- Mesajlarda `{ad}` ve `{Merhaba|Selam}` kullanın. Aynı metnin herkese gitmesi spam izi bırakır.
- İlk mesajda link göndermeyin.
- Sizi tanıyan ve numaranızı kaydetmiş kişilere gönderin. Engellenme ya da şikâyet en büyük risktir.
- Hiçbir ayar ban riskini sıfırlamaz. Resmi olmayan otomasyon WhatsApp kurallarına aykırıdır.
  Mümkünse ana numaranız yerine işletme için ayrı bir numara kullanın.
- Ticari ya da reklam amaçlı mesajlarda İYS onayı ve KVKK kuralları geçerlidir.

## Sorun giderme

| Belirti | Çözüm |
|---|---|
| "Gönder düğmesi bulunamadı" | Numara WhatsApp'ta olmayabilir. WhatsApp güncellendiyse düğme adı değişmiş olabilir: `WaAccessibilityService.kt` içindeki `findSendButton` fonksiyonuna bakın. |
| Hiçbir şey olmuyor | Erişilebilirlik izni kapanmış olabilir. Bazı telefonlar pil tasarrufu için kapatır. Uygulamayı pil optimizasyonundan çıkarın. |
| Belge gitmiyor | Dosya adı Excel'deki ile birebir aynı mı? Uzantısı (.pdf/.jpg) dahil mi? |
| WhatsApp Business kullanıyorum | Uygulamadaki "WhatsApp Business kullan" anahtarını açın. |

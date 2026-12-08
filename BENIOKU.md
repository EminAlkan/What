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

Eski düzen ("Özel Mesaj (E/H)" ve "Özel Belge (E/H)" işaret sütunları) de çalışır.

**Mesajda kullanılabilecek kısaltmalar:**

- `{ad}`: kişinin tam adı
- `{ilkad}`: sadece ilk adı
- `{Merhaba|Selam|İyi günler}`: her kişiye rastgele biri gider. Böylece her mesaj farklı olur.

Hem mesaj hem belge varsa önce mesaj, 2–5 saniye sonra belge gönderilir.

## 4. Kullanım (sürüm 2.0)

**Kişiler sekmesi**

- **Excel Aç** ile listenizi seçin.
- Her satırda kişinin mesajının ve dosyasının özel mi ortak mı olduğu yazar.
- Kutuya dokunarak kime gönderileceğini seçin. **Tümünü Seç** hepsini işaretler.
- Geçersiz numaralar soluk görünür ve seçilemez. Daha önce gönderilenler otomatik olarak seçilmez.
- 👁 simgesi o kişiye gidecek mesajın önizlemesini açar.

**Mesaj sekmesi**

- **Aşağıdaki Mesajı Gönder:** Özel mesajı boş olanlara ortak mesaj gider.
- **Sadece mesaj / Mesaj + dosya** seçimi.
- **Mesajı dosyaya açıklama olarak ekle:** Mesaj, dosyanın altına yazılır.
- **Ortak dosya seç:** Özel dosyası boş olanlara bu dosya gider.
- **Önizleme:** Seçili kişiye tam olarak ne gideceğini gösterir. ◀ ▶ ile kişiler arasında gezin.

**Gönderim**

- **WhatsApp ile Gönder**'e basın. Sıra her zaman önce dosya, sonra mesaj.
- Gönderim sırasında **telefonunuzu kullanabilirsiniz.** Ekranın üstünde, diğer uygulamaların üzerinde küçük bir panel durur. Panelde kişi, kalan süre, ilerleme ve **Durdur** düğmesi bulunur. Başlığından sürükleyebilir, "—" ile küçültebilirsiniz.
  - **Yeşil satır:** Telefonu kullanabilirsiniz.
  - **Turuncu satır:** Sıradaki mesaj hazır, ekranı birkaç saniye bırakın. Siz dokunurken program araya girmez.
  - **Kırmızı satır:** Birkaç saniye WhatsApp'ta gönderiliyor, dokunmayın. Bitince kullandığınız uygulamaya geri döner.
- Telefon kilitliyse kilidi açmanızı bekler. Gönderim sürerken ekran kapanmaz.
- Bitince özet çıkar (gönderildi / hata / atlandı). Raporu paylaşabilirsiniz.

**⚙ Ayarlar**

- Hız ayarları: Güvenli / Normal / Hızlı
- Mola ve günlük limit
- Gönderim saatleri
- "Telefonu kullanırken araya girme" ve "kullandığım uygulamaya dön" seçenekleri
- WhatsApp Business
- Açılma bekleme süresi
- Dosya klasörü ve ülke kodu
- Rapor, günlük ve kayıt sıfırlama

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

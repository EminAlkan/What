# WA Toplu Gönderim: Bilgisayar (Windows)

Excel listesindeki kişilere **WhatsApp Web** üzerinden mesaj ve belge gönderir.
Mesajlar telefonunuzdaki WhatsApp numarasından gider. Telefon, WhatsApp Web'e bağlı bir cihaz gibi çalışır.

## Kurulum

1. Satıcınızın gönderdiği **WaToplu-Kurulum-...exe** dosyasını açın ve **İleri** deyin. Kurulum masaüstüne simge koyar.
   - Firmanıza özel dosyada lisans kodunuz içindedir; program açılınca kod kendiliğinden girilir.
   - Genel kurulumu (**WaToplu-Kurulum.exe**) kullandıysanız ilk açılışta satıcınızın gönderdiği kodu (ör. `K7P2QX@lisans-merkez-default-rtdb`) yapıştırın.
   - Windows uyarı verirse: **Ek bilgi → Yine de çalıştır**.
   - **Güncelleme:** yeni sürüm çıkınca program açılışta üstte "Yeni sürüm var" der. **Güncelle**'ye basın; program kendini kurup yeniden açılır, lisansınız ve listeleriniz korunur.
   Windows "Bilgisayarınız korundu" uyarısı verirse **Ek bilgi > Yine de çalıştır**'a basın. Program imzasız olduğu için bu uyarı çıkar.
2. Üst kısımdan **gönderim yöntemini** seçin.

### Yöntem 1: WhatsApp Masaüstü (hızlı)

Bilgisayarınızda kurulu **WhatsApp uygulamasını** kullanır (Microsoft Store'daki WhatsApp).

1. WhatsApp uygulamasını açın ve oturumunuzun açık olduğundan emin olun.
2. Program her kişi için:
   - sohbeti açar
   - önce dosyayı, sonra mesajı panodan yapıştırır (Ctrl+V)
   - Enter'a basar
3. **Arada bilgisayarınızı kullanabilirsiniz.** WhatsApp sadece gönderim anında birkaç saniye öne gelir:
   - Siz yazarken ya da fareyi kullanırken araya girmez. Klavyeyi bırakmanızı bekler; köşedeki panel "klavye ve fareyi birkaç saniye bırakın" der.
   - Gönderim bitince çalıştığınız pencereye geri döner.
   - Paneldeki satır **kırmızı** iken (birkaç saniye) klavyeye dokunmayın.
4. Program her tuştan önce WhatsApp'ın önde olduğunu kontrol eder. Değilse başka pencereye yazmaz, o kişiyi "hata" olarak işaretler.

> Bu yöntemde program WhatsApp'ın içini okuyamaz. Numara WhatsApp'ta yoksa bunu fark edemez.
> Kesin sonuç istiyorsanız Web yöntemini kullanın.

### Yöntem 2: WhatsApp Web (tamamen arka planda)

1. Bilgisayarda Chrome ya da Edge olmalı. Edge her Windows'ta zaten var.
2. Sağ üstteki **"● WhatsApp bağlı değil"** düğmesine basın. QR kodu telefonla okutun: **WhatsApp > Ayarlar > Bağlı cihazlar > Cihaz bağla**. Oturum bundan sonra hatırlanır.
3. Gönderim başlayınca tarayıcı gizlenir ve **tamamen arka planda** çalışır; bilgisayarınızı istediğiniz gibi kullanabilirsiniz.
   - Tarayıcıyı görmek için paneldeki **Tarayıcı** düğmesine ya da üstteki "WhatsApp bağlı" düğmesine basın.
   - Gizlemek istemezseniz: **Ayarlar > Gönderim yöntemi**.
4. Her mesajın **gerçekten gidip gitmediğini** kontrol eder ve numara WhatsApp'ta yoksa bunu fark eder.

Bitince program kısa bir özet gösterir (gönderildi / hata / atlandı) ve raporu açmayı önerir.

## Excel düzeni

Liste ilk sayfada olmalı ve ilk satırda başlıklar bulunmalı. Sütunların sırası önemli değil.

| Sütun | Ne yazılır |
|---|---|
| Adı Soyadı | Kişinin adı |
| Telefon / Numara | 05xx…, 5xx…, +90 5xx… veya 905xx… |
| Kişiye Özel Mesaj | **Dolu** ise bu mesaj gider. **Boş** ise programdaki ortak mesaj gider. |
| Kişiye Özel Resim/Belge | **Dolu** ise bu dosya gider. **Boş** ise programda seçilen ortak dosya gider. |
| E-posta | E-posta ile göndermek için (isteğe bağlı). E-postada telefon gerekmez. |
| Konu | Kişiye özel e-posta konusu (isteğe bağlı). Boşsa programdaki konu kullanılır. |

Dosya sütununa tam yol (`C:\Users\...\resim.jpg`) ya da sadece dosya adı yazabilirsiniz.
Sadece dosya adı yazarsanız dosya Excel'in klasöründe ve **Ayarlar > Dosya klasörü**'nde aranır.

> Eski düzen de çalışır: "Özel Mesaj (E/H)" ve "Özel Belge (E/H)" işaret sütunları varsa program onlara bakar.

## Ekran (sürüm 3.0)

Sol kenar çubuğunda dört bölüm var: **Yeni Gönderim**, **Kampanyalar**, **Şablonlar** ve **Ayarlar**. En altta gönderim yöntemi (Masaüstü / Web) ve tema düğmesi bulunur.

**Yeni Gönderim**

1. **Kişi listesi:** Excel'i pencereye sürükleyip bırakın ya da "Dosya seç"e basın. Son kullanılan dosyalar da listelenir.
   - Etiketlerde seçili kişi sayısı, özel mesaj, özel dosya ve geçersiz numara sayıları görünür.
   - "Kişileri gör ve seç" ile tablo açılır; burada arama yapabilir ve tek tek seçebilirsiniz.
2. **Mesaj:**
   - "Şablon seç…" menüsünden kayıtlı bir mesajı uygulayabilir, "☆ Kaydet" ile yazdığınızı şablon yapabilirsiniz.
   - {ad} / {ilkad} / {Merhaba|Selam} düğmeleri, imlecin olduğu yere ekleme yapar.
3. **Dosya:** "Dosya gönder" açıksa ortak dosya ekleyebilir ve "mesajı dosyanın altına yaz" seçeneğini kullanabilirsiniz. Pencereye Excel dışında bir dosya sürüklerseniz ortak dosya olur.

Sağ tarafta şunlar var:

- **Önizleme:** Seçili kişiye tam olarak ne gideceğini WhatsApp görünümünde gösterir.
- **Özet:** Alıcı sayısı, tahmini süre ve hız seçimi.
- **Gönderimi Başlat** düğmesi (kısayol: Ctrl+Enter).

**Gönderim ekranı**

- İlerleme halkası, "şu an" gönderilen kişi ve sonraki mesaja kalan süre.
- Gönderildi / Hata / Atlandı / Kalan sayıları ve kalan süre.
- **Duraklat / Devam et** ve **Durdur** düğmeleri.
- Kişilerin canlı durumu bir tabloda görünür. "Günlük" düğmesi ayrıntılı kayıtları gösterir.
- Bitince "Raporu aç", "Hatalıları yeniden gönder" ve "Yeni gönderim" düğmeleri çıkar.

**Kampanyalar**

- Bugün, bu hafta ve toplam gönderilen sayıları ile başarı oranı.
- Geçmiş gönderimlerin listesi. Bir kampanya seçince sonuçları, mesajı ve şu düğmeler görünür:
  - **Hatalıları yeniden gönder**
  - **Hepsini tekrar gönder**
  - **Rapor**
  - **Sil**

**Şablonlar:** Şablon ekleyin, düzenleyin, silin. "Kullan" düğmesi şablonu doğrudan Yeni Gönderim'e aktarır.

**Ayarlar:**

- Hız ve spam koruması (hazır ayarlar dahil)
- Gönderim saatleri
- WhatsApp Masaüstü bekleme süresi
- WhatsApp Web (gizli tarayıcı, QR bağlantısı)
- Dosya klasörü ve ülke kodu
- Tema
- Günlük ve veri klasörü
- "Gönderildi" kayıtlarını sıfırlama

## E-posta ile gönderme

1. **Ayarlar > E-posta (gönderen hesap)** bölümünde e-posta adresinizi ve **uygulama şifresini** girin, **Gmail / Outlook / Yandex** düğmesine basın (sunucu bilgileri kendiliğinden dolar), sonra **Bağlantıyı test et**.
   - Gmail ve Outlook normal şifreyi kabul etmez. Gmail için: Google Hesabı > Güvenlik > 2 Adımlı Doğrulama'yı açın > **Uygulama şifreleri** > 16 haneli şifreyi buraya yapıştırın.
   - Şifre bilgisayarınızda Windows'un kendi şifrelemesiyle (DPAPI) saklanır.
2. Excel'e **E-posta** sütunu ekleyin. İsterseniz **Konu** sütunuyla kişiye özel konu da yazabilirsiniz.
3. **Yeni Gönderim** ekranının üstünde **Kanal: E-posta**'yı seçin, konuyu yazın (`{ad}` kullanılabilir) ve başlatın.

E-postalar **tamamen arka planda** gider; bilgisayarı kullanmaya devam edebilirsiniz. Mesaj e-postanın metni olur, dosyalar ek olarak gider (toplam en fazla ~24 MB). Dosya eşleştirme kuralları WhatsApp ile aynıdır. E-postada günlük WhatsApp limiti uygulanmaz.

## Gönderim sırasında

- Bilgisayarı uyku moduna almayın.
- Masaüstü yönteminde paneldeki satır kırmızıyken klavyeye dokunmayın. Web yönteminde hiçbir kısıtlama yok.
- Gönderilen kişinin işareti kalkar. Durdurup tekrar **WhatsApp ile Gönder**'e basarsanız kalanlarla devam eder.
- Art arda 3 hata olursa güvenlik için kendiliğinden durur.
- Sonuçlar Excel'in yanına `<ListeAdı>_rapor.csv` olarak yazılır. **Rapor** düğmesi bu dosyayı açar.
- Aynı listeye yeni bir kampanya göndermek için: **Ayarlar > Gönderildi kayıtlarını sıfırla**.


### Dosya eşleştirme (öğrenci sonuçları vb.)

- **Uzantı yazmanız gerekmez.** Excel'e `ahmet_sonuc` yazmanız yeterli. Klasörde `ahmet_sonuc.pdf` ya da `.jpg` hangisi varsa o gider. Büyük/küçük harf ve Türkçe karakter farkı önemli değil.
- **Birden fazla dosya** göndermek için noktalı virgülle ayırın: `karne; sertifika`.
- **Kişinin adından bul:** "Dosya" kartındaki bu anahtarı açarsanız Excel'deki dosya sütununu boş bırakabilirsiniz. Klasörde `Ahmet Yılmaz.pdf` (ya da `ahmet_yilmaz.pdf` veya `05321234567.pdf`) varsa dosya Ahmet'e gider. Adına dosya bulunamayan kişi atlanır ve raporda gösterilir.
- **Dosya klasörü** doğrudan "Dosya" kartından seçilir. Öğrenci sonuçlarını tek klasöre koyup o klasörü seçmeniz yeterli.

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
pip install selenium openpyxl customtkinter pillow tkinterdnd2
python wa_toplu.py
```

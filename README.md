# WA Toplu Gönderim 3.3

Excel listesindeki kişilere **WhatsApp**, **SMS** (Android) ya da **e-posta** ile kişiye özel ya da ortak mesaj ve dosya gönderir.

| Sürüm | İndir | Kılavuz |
|---|---|---|
| **Windows bilgisayar** | [WaToplu-Kurulum.exe](https://github.com/EminAlkan/What/releases/latest/download/WaToplu-Kurulum.exe) | [pc/BENIOKU.md](pc/BENIOKU.md) |
| **Android telefon** | [WaToplu.apk](https://github.com/EminAlkan/What/releases/latest/download/WaToplu.apk) | [BENIOKU.md](BENIOKU.md) |

Excel şablonu: [Kisi_Listesi_Sablonu.xlsx](Kisi_Listesi_Sablonu.xlsx)

## Özellikler

- **Tek ekranda gönderim:** Excel'i seçin (bilgisayarda sürükleyip bırakın), mesajı yazın ve başlatın.
- **Kişiye özel ya da ortak mesaj ve dosya:** Excel'de hücre doluysa o gider, boşsa ortak olan gider.
- **Gönderim sırası:** önce dosya, sonra mesaj. İsterseniz mesaj dosyanın altına açıklama olarak eklenir.
- **Canlı gönderim ekranı:** ilerleme halkası, gönderildi / hata / kalan sayıları ve kalan süre. Gönderimi duraklatıp devam ettirebilirsiniz.
- **Kampanya geçmişi:** her gönderim kaydedilir, istatistikler tutulur. **Hatalıları yeniden gönder** tek tıkla yapılır.
- **Mesaj şablonları:** sık kullanılan mesajları kaydedip tek tıkla kullanabilirsiniz.
- **Spam koruması:** rastgele aralıklar, mola, günlük limit, gönderim saatleri ve Güvenli / Normal / Hızlı hız ayarları.
- **Üç kanal:**
  - **WhatsApp:** bilgisayarda Masaüstü / Web, telefonda WhatsApp uygulaması.
  - **SMS (Android):** telefonun kendi hattından, tamamen arka planda.
  - **E-posta (bilgisayar ve Android):** Gmail / Outlook / Yandex hesabınızdan, dosyalar ek olarak, tamamen arka planda.
- **Arka planda çalışma:**
  - Bilgisayarda Web yöntemi ve e-posta tamamen arka planda çalışır.
  - Android'de SMS ve e-posta tamamen arka planda çalışır; ilerleme bildirim çubuğunda görünür.
  - WhatsApp Masaüstü yönteminde ve Android'de WhatsApp gönderirken, siz cihazı kullanırken araya girmez.
- **Açık ve koyu tema.**

## Lisans (MC Yönetim > Lisans Paneli)

- Firma: Lisans Paneli > **Firma ekle**, uygulama **WA Toplu Gönderim**. Kanallar (WhatsApp, SMS, E-posta, Dosya), bitiş, deneme oradan.
- **Windows:** kaydedince firmaya özel **kurulum dosyası** hazırlanır (temel kurulum + sonuna `#WTKUR1#{"kod","ad","merkez"}#WTSON#`).
  Kurulum bunu programın yanına `ayar.json` olarak yazar; program ilk açılışta kodu kendisi girer (tek deneme, döngü yok).
- **Android:** firma ayrıntısında **Android: link + kod**. Uygulama `KOD@merkez` biçimli tek kodu kabul eder; panodaysa kutu kendiliğinden dolar.
- Askıya alınan lisans hemen, süresi dolan 7 gün sonra kilitlenir; 15 gün kala uyarılır. İnternet yoksa son kayıt 30 gün geçerli.
- Kod: `pc/lisans.py`, `pc/lisans_ui.py`, `app/.../Lisans.kt`, `LisansActivity.kt`.

## Yeni sürüm yayınlamak

1. Sürümü **tek yerde** artırın: `pc/surum.py` (`SURUM = "3.4.0"`). Android sürümü de buradan okunur.
2. `main`'e gönderin. GitHub Actions:
   - Windows: programı derler, kurulumu (`pc/kurulum/WaToplu.iss`) yapar, gerçek Windows'ta **kur / firma ayarı / güncelle / güncelleme akışı / kaldır** diye dener (`pc/kurulum/test.ps1`).
   - Android: APK'yı derler, emülatörde ekranları dener.
   - İkisi de dosyaları bu deponun **Releases > v<sürüm>** sayfasına yükler (yapıt deposu kullanılmaz).
   - `SURUM_TOKEN` tanımlıysa açık dağıtım deposuna (**EminAlkan/wa-toplu-surum**) sabit adlarla da yükler: `WaToplu-Kurulum.exe`, `WaToplu.apk`.
3. MC Yönetim > Lisans Paneli > Uygulamalar > **Sürümler ve güncelleme** > WA Toplu > **GitHub'dan doldur** > **Yayınla**.
   - Bilgisayarlar açılışta "Yeni sürüm var · Güncelle / Sonra" der; Güncelle'ye basınca indirip `/SILENT /GUNCELLE` ile kurar ve yeniden açılır. Lisans ve ayarlar korunur. "Sonra" 20 saat sorulmaz.
   - Telefonlarda aynı çubuk çıkar; Güncelle APK'yı indirir.
   - Yeni firmaya hazırlanan exe de bu linkteki son sürümden yapılır.

## Gizli değerler (Settings > Secrets and variables > Actions)

| Ad | Ne için |
|---|---|
| `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD` | **Sabit imza.** APK her sürümde aynı anahtarla imzalanır, yeni sürüm eskisinin üstüne kurulur. Yoksa geçici anahtar kullanılır ve güncelleme için önce kaldırmak gerekir. |
| `SURUM_TOKEN` | **Dağıtım deposu.** `EminAlkan/wa-toplu-surum` (Public) deposuna yazma izni olan GitHub token'ı (Fine-grained: yalnız o depo, Contents: Read and write). Müşteri linkleri ve paneldeki "GitHub'dan doldur" bu depoyu kullanır. |

# WA Toplu Windows kurulumunu gerçek Windows üzerinde uçtan uca dener (GitHub Actions, windows-latest)
#  1) genel kurulum  2) firmaya özel kurulum (#WTKUR1#..#WTSON#)  3) genel kurulumla güncelleme ayarı korur
#  4) program açılır, kurulumdaki kodu kendisi dener  5) açılışta güncelleme: indirir, sessiz kurar, yeniden açılır
#  6) kaldırma
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
New-Item -ItemType Directory -Force goruntu | Out-Null
function Cek($ad) { $s = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $b = New-Object Drawing.Bitmap $s.Width, $s.Height; $g = [Drawing.Graphics]::FromImage($b); $g.CopyFromScreen(0, 0, 0, 0, $b.Size); $b.Save("$PWD\goruntu\$ad.png") }
function Kapat { Get-Process WaToplu, chromedriver -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 3 }
function Sart($k, $m) { if (!$k) { throw "HATA: $m" }; "TAMAM: $m" }
$app = "$env:LOCALAPPDATA\Programs\WaToplu"; $mas = [Environment]::GetFolderPath('Desktop'); $veri = "$env:APPDATA\WaToplu"
$kur = "$PWD\cikti\WaToplu-Kurulum.exe"
$boy = (Get-Item $kur).Length; "Kurulum boyutu: $([math]::Round($boy/1MB,2)) MB"

# 1) Genel kurulum
$p = Start-Process $kur -PassThru; Start-Sleep 6; Cek '1-genel-sihirbaz'; Get-Process | ? { $_.ProcessName -like 'WaToplu-Kurulum*' } | Stop-Process -Force
Start-Process $kur '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait
Sart (Test-Path "$app\WaToplu.exe") 'program kuruldu'
Sart (Test-Path "$app\_internal") 'program dosyaları kuruldu'
Sart (Test-Path "$mas\WA Toplu Gönderim.lnk") 'masaüstü simgesi'
Sart (!(Test-Path "$app\ayar.json")) 'genel kurulumda firma ayarı yok'

# 2) Panelin yaptığı gibi firmaya özel dosya üret: temel kurulum + #WTKUR1#{json}#WTSON#
$j = '{"kod":"WT7ABC","ad":"Y\u0131ld\u0131z K\u0131rtasiye","merkez":"https://lisans-test-0000.firebaseio.com"}'
$b = [IO.File]::ReadAllBytes($kur); $e = [Text.Encoding]::ASCII.GetBytes('#WTKUR1#' + $j + '#WTSON#')
$fexe = "$PWD\cikti\WaToplu-Kurulum-yildiz-kirtasiye.exe"; $fs = [IO.File]::Create($fexe); $fs.Write($b, 0, $b.Length); $fs.Write($e, 0, $e.Length); $fs.Close()
Start-Process $fexe; Start-Sleep 6; Cek '2-firma-sihirbaz'; Get-Process | ? { $_.ProcessName -like 'WaToplu-Kurulum*' } | Stop-Process -Force
Start-Process $fexe '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait
$a = Get-Content "$app\ayar.json" -Raw; $a
Sart ($a.Contains('WT7ABC') -and $a.StartsWith('{')) 'firma kodu kuruluma geçti (ekli kurulum bozulmadı)'
Start-Process "$app\WaToplu.exe" -ArgumentList '--kurulum-ayari', "$PWD\ayar-okunan.json" -Wait
$o = Get-Content "$PWD\ayar-okunan.json" -Raw -Encoding UTF8; "Programın okuduğu: $o"
Sart ($o.Contains('"kod": "WT7ABC"') -and $o.Contains('Yıldız Kırtasiye')) 'program ayar.json dosyasını okuyor (Türkçe harfler doğru)'

# 3) Genel kurulumla güncelleme firma ayarını silmez
Start-Process $kur '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait
Sart ((Get-Content "$app\ayar.json" -Raw).Contains('WT7ABC')) 'güncelleme firma ayarını korudu'

# 4) Program açılır: kurulumdaki kodu kendisi dener (merkez test adresi olduğu için ulaşamaz, kutu dolu kalır)
Remove-Item $veri -Recurse -Force -ErrorAction SilentlyContinue
Start-Process "$app\WaToplu.exe"; Start-Sleep 15; Cek '3-ilk-acilis-lisans'
Sart ((Get-Process WaToplu -ErrorAction SilentlyContinue).Count -gt 0) 'program açıldı'
$l = Get-Content "$veri\lisans.json" -Raw -ErrorAction SilentlyContinue; "lisans.json: $l"
Sart ($l -and $l.Contains('"denenen": "WT7ABC"')) 'kurulumdaki kod bir kez kendiliğinden denendi'
Kapat
Start-Process "$app\WaToplu.exe"; Start-Sleep 10
Sart ((Get-Content "$veri\lisans.json" -Raw).Contains('"denenen": "WT7ABC"')) 'ikinci açılışta döngüye girmedi'
Kapat

# 5) Açılışta güncelleme: merkez daha yeni sürüm bildirince indirir, sessiz kurar, programı yeniden açar
$srv = Start-Job -ScriptBlock { param($exe)
  $h = New-Object Net.HttpListener; $h.Prefixes.Add('http://localhost:8765/'); $h.Start()
  while ($true) { $c = $h.GetContext(); $p = $c.Request.Url.AbsolutePath
    if ($p -eq '/duyuru.json') { $b = [Text.Encoding]::UTF8.GetBytes('{"mesaj":"Yeni surum","surum":"9.9.9","pc":"http://localhost:8765/kur.exe","tarih":1}') } else { $b = [IO.File]::ReadAllBytes($exe) }
    $c.Response.ContentLength64 = $b.Length; $c.Response.OutputStream.Write($b, 0, $b.Length); $c.Response.Close() }
} -ArgumentList $kur
Start-Sleep 3
$env:WT_GUNCELLEME_ADRES = 'http://localhost:8765/duyuru.json'; $env:WT_GUNCELLEME_OTOMATIK = '1'
Remove-Item "$veri\guncelleme.txt" -ErrorAction SilentlyContinue
$once = (Get-Item "$app\WaToplu.exe").LastWriteTimeUtc
Start-Process "$app\WaToplu.exe"; Start-Sleep 5; Cek '4-guncelleme-iniyor'; Start-Sleep 45; Cek '5-guncelleme-sonrasi'
$g = Get-Content "$veri\guncelleme.txt" -Raw -ErrorAction SilentlyContinue; "guncelleme.txt: $g"
Sart ($g -like '9.9.9|denendi|*') 'yeni sürüm görüldü ve kuruluma geçildi'
Sart ((Get-Item "$env:TEMP\WaToplu-Guncelleme-9.9.9.exe").Length -gt 1000000) 'güncelleme dosyası indi'
Sart ((Get-Content "$app\ayar.json" -Raw).Contains('WT7ABC')) 'güncellemeden sonra firma ayarı duruyor'
Sart ((Get-Process WaToplu -ErrorAction SilentlyContinue).Count -gt 0) 'güncellemeden sonra program yeniden açıldı'
Start-Sleep 10
$g2 = Get-Content "$veri\guncelleme.txt" -Raw
Sart ($g2 -eq $g) 'yeniden açılan program aynı sürümü tekrar denemedi (döngü yok)'
Kapat; Stop-Job $srv; Remove-Item Env:WT_GUNCELLEME_ADRES, Env:WT_GUNCELLEME_OTOMATIK

# 6) Kaldırma
Start-Process "$app\unins000.exe" '/VERYSILENT' -Wait; Start-Sleep 3
Sart (!(Test-Path "$app\ayar.json")) 'kaldırınca firma ayarı silindi'
Sart (!(Test-Path "$app\WaToplu.exe")) 'kaldırınca program silindi'
Sart (!(Test-Path "$mas\WA Toplu Gönderim.lnk")) 'kaldırınca masaüstü simgesi silindi'
"TUM KURULUM TESTLERI TAMAM"

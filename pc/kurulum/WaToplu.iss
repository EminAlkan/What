; WA Toplu Gönderim - Windows kurulumu (Inno Setup 6)
; GitHub Actions derler: .github/workflows/exe.yml
; Elle: pyinstaller ... --onedir (dist\WaToplu)  ve  ISCC.exe /DSurum=3.3.0 WaToplu.iss
;
; Firmaya özel kurulum: MC Yönetim > Lisans Paneli bu dosyanın sonuna #WTKUR1#{ayar}#WTSON# ekler
; ({"kod":..,"ad":..,"merkez":..}). Kurulum bunu okuyup {app}\ayar.json dosyasına yazar;
; program ilk açılışta firma kodunu kendisi girer. Genel kurulumla güncelleme bu dosyayı silmez.
; Güncelleme: program yeni sürümü indirip  /SILENT /SUPPRESSMSGBOXES /NORESTART /GUNCELLE  ile çalıştırır;
; kurulum bitince program yeniden açılır.

#ifndef Surum
  #define Surum "3.3.0"
#endif

[Setup]
AppId={{C6A7E7A1-F7B8-41F6-93BE-43A3C125B5DC}
AppName=WA Toplu Gönderim
AppVersion={#Surum}
AppVerName=WA Toplu Gönderim {#Surum}
AppPublisher=Mehmet Emin Alkan
DefaultDirName={localappdata}\Programs\WaToplu
DefaultGroupName=WA Toplu Gönderim
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=cikti
OutputBaseFilename=WaToplu-Kurulum
DisableWelcomePage=no
DisableDirPage=yes
DisableReadyPage=yes
VersionInfoVersion={#Surum}
SetupIconFile=..\app.ico
UninstallDisplayIcon={app}\WaToplu.exe
UninstallDisplayName=WA Toplu Gönderim
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Messages]
tr.WelcomeLabel1=WA Toplu Gönderim'e hoş geldiniz
tr.FinishedHeadingLabel=WA Toplu Gönderim hazır
tr.ButtonNext=&İleri
tr.ButtonInstall=&Kur
tr.ClickFinish=Masaüstündeki WA Toplu Gönderim simgesinden istediğiniz zaman açabilirsiniz.

[InstallDelete]
; Eski sürümün program dosyaları kalmasın (ayar.json ve kullanıcı verileri korunur)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\WaToplu\*"; DestDir: "{app}"; Excludes: "ayar.json"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\Kisi_Listesi_Sablonu.xlsx"; DestDir: "{userdocs}\WA Toplu Gönderim"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{userprograms}\WA Toplu Gönderim"; Filename: "{app}\WaToplu.exe"
Name: "{userdesktop}\WA Toplu Gönderim"; Filename: "{app}\WaToplu.exe"

[Run]
Filename: "{app}\WaToplu.exe"; Description: "WA Toplu Gönderim'i şimdi aç"; Flags: nowait postinstall skipifsilent
; Programın kendi başlattığı güncellemeden sonra program yeniden açılır
Filename: "{app}\WaToplu.exe"; Flags: nowait; Check: GuncellemeModu

[UninstallDelete]
Type: files; Name: "{app}\ayar.json"

[Code]
var
  Ayar: String;

// Firmaya özel kurulumlarda dosyanın sonunda WTKUR1 ile WTSON işaretleri arasında ASCII json bulunur
function AyarOku: String;
var
  S: AnsiString;
  T: String;
  I: Integer;
begin
  Result := '';
  if not LoadStringFromLockedFile(ExpandConstant('{srcexe}'), S) then Exit;
  T := Copy(S, Length(S) - 8191, 8192);
  I := Pos('#WTKUR1#', T);
  if I = 0 then Exit;
  T := Copy(T, I + 8, Length(T));
  I := Pos('#WTSON#', T);
  if I > 0 then Result := Copy(T, 1, I - 1);
  if (Copy(Result, 1, 1) <> '{') or (Copy(Result, Length(Result), 1) <> '}') then Result := '';
end;

// Chr() yalnızca tek baytlık karakter üretir; Türkçe harfler için tablo (yalnız sihirbaz metni)
function Harf(K: String): String;
var
  I: Integer;
begin
  Result := '?';
  I := Pos(K, '0131 0130 015f 015e 011f 011e 00e7 00c7 00f6 00d6 00fc 00dc 00e2 00ee 00fb 2019 0026 003c');
  if I > 0 then Result := Copy('ıİşŞğĞçÇöÖüÜâîû’&<', (I - 1) div 5 + 1, 1);
end;

function Alan(Ad: String): String;
var
  T: String;
  I: Integer;
begin
  Result := '';
  I := Pos('"' + Ad + '":"', Ayar);
  if I = 0 then Exit;
  T := Copy(Ayar, I + Length(Ad) + 4, Length(Ayar));
  I := 1;
  while (I <= Length(T)) and (T[I] <> '"') do
  begin
    if (T[I] = '\') and (I < Length(T)) then
    begin
      if T[I + 1] = 'u' then
      begin
        Result := Result + Harf(Lowercase(Copy(T, I + 2, 4)));
        I := I + 6;
      end
      else
      begin
        Result := Result + T[I + 1];
        I := I + 2;
      end;
    end
    else
    begin
      Result := Result + T[I];
      I := I + 1;
    end;
  end;
end;

function Firma: Boolean;
begin
  Result := Ayar <> '';
end;

function GuncellemeModu: Boolean;
begin
  Result := Pos('/GUNCELLE', Uppercase(GetCmdTail)) > 0;
end;

function InitializeSetup: Boolean;
begin
  // Güncellemeyi başlatan program kapanırken dosyaları serbest kalsın
  if GuncellemeModu then Sleep(2500);
  Ayar := AyarOku;
  Result := True;
end;

procedure InitializeWizard;
begin
  if Firma then
  begin
    WizardForm.WelcomeLabel1.Caption := Alan('ad');
    WizardForm.WelcomeLabel2.Caption := 'WA Toplu Gönderim işletmeniz için hazırlandı.' + #13#10#13#10 +
      'Lisans kodunuz (' + Alan('kod') + ') dosyanın içinde; kurulum sizden hiçbir ayar istemez.' + #13#10#13#10 +
      'Başlamak için İleri düğmesine basın.';
  end
  else
    WizardForm.WelcomeLabel2.Caption := 'WA Toplu Gönderim bilgisayarınıza kurulacak ve masaüstüne simgesi konacak.' + #13#10#13#10 +
      'Daha önce kurduysanız bu kurulum programı günceller; lisansınız, listeleriniz ve ayarlarınız korunur.' + #13#10#13#10 +
      'Başlamak için İleri düğmesine basın.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and Firma then
    SaveStringToFile(ExpandConstant('{app}\ayar.json'), Ayar, False);
end;

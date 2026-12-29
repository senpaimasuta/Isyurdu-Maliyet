# Programı geçici klasörde derler, kurulum dosyasını masaüstüne, surum.json'u buraya yazar; masaüstündeki "İşyurdu Maliyet" klasörü duruyorsa oraya da koyar. Kayıtlara (Veri) dokunmaz.
$ErrorActionPreference = 'Stop'
$hedef = Join-Path ([Environment]::GetFolderPath('Desktop')) 'İşyurdu Maliyet'
$gecici = Join-Path $env:TEMP 'isyurdu-maliyet-derleme'
$arac = Join-Path (Split-Path $PSScriptRoot) 'Bakim-Takip\.venv\Scripts\pyinstaller.exe'  # PyInstaller ve openpyxl kurulu ortam
Set-Location $PSScriptRoot
& $arac --noconfirm --log-level WARN --onefile --windowed --name Isyurdu-Maliyet --icon "$PSScriptRoot\simge.ico" --distpath $gecici --workpath "$gecici\ara" --specpath $gecici --add-data "$PSScriptRoot\web;web" --hidden-import xlrd baslat.py
if ($LASTEXITCODE) { throw 'Derleme başarısız.' }
$kurulum = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Isyurdu-Maliyet-Kurulum.exe'  # adında "Kurulum" geçen kopya kendini kurar; GitHub'a bu adla yüklenir
Copy-Item "$gecici\Isyurdu-Maliyet.exe" $kurulum -Force
& (Join-Path (Split-Path $arac) 'python.exe') -B guncelle.py $kurulum "$PSScriptRoot\surum.json"  # exe ile birlikte GitHub'a yüklenir
Get-Item $kurulum | Select-Object FullName, Length
if (Get-Process | Where-Object { $_.Path -like "$hedef\*" }) { throw 'Masaüstündeki program açık. Kapatıp tekrar deneyin.' }
if (-not (Test-Path $hedef)) { return }  # kullanıcı masaüstü kopyasını kaldırdıysa yeniden oluşturma
Copy-Item "$gecici\Isyurdu-Maliyet.exe" "$hedef\İşyurdu Maliyet.exe" -Force
Get-Item "$hedef\İşyurdu Maliyet.exe" | Select-Object FullName, Length

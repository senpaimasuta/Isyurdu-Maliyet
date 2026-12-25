# Programı geçici klasörde derler ve masaüstündeki "İşyurdu Maliyet" klasörüne koyar. Kayıtlara (Veri) dokunmaz.
$ErrorActionPreference = 'Stop'
$hedef = Join-Path ([Environment]::GetFolderPath('Desktop')) 'İşyurdu Maliyet'
$gecici = Join-Path $env:TEMP 'isyurdu-maliyet-derleme'
$arac = Join-Path (Split-Path $PSScriptRoot) 'Bakim-Takip\.venv\Scripts\pyinstaller.exe'  # PyInstaller ve openpyxl kurulu ortam
Set-Location $PSScriptRoot
& $arac --noconfirm --log-level WARN --onefile --windowed --name Isyurdu-Maliyet --icon "$PSScriptRoot\simge.ico" --distpath $gecici --workpath "$gecici\ara" --specpath $gecici --add-data "$PSScriptRoot\web;web" baslat.py
if ($LASTEXITCODE) { throw 'Derleme başarısız.' }
if (Get-Process | Where-Object { $_.Path -like "$hedef\*" }) { throw 'Masaüstündeki program açık. Kapatıp tekrar deneyin.' }
New-Item -ItemType Directory -Force $hedef | Out-Null
Copy-Item "$gecici\Isyurdu-Maliyet.exe" "$hedef\İşyurdu Maliyet.exe" -Force
Get-Item "$hedef\İşyurdu Maliyet.exe" | Select-Object FullName, Length

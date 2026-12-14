$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
python -m PyInstaller --noconfirm --clean --onedir --windowed --name JARVIS --collect-all vosk --collect-all trafilatura --collect-all ddgs --collect-all pyttsx3 --hidden-import win32com.client --hidden-import pythoncom main.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
if (Test-Path models) { Copy-Item models dist/JARVIS/models -Recurse -Force }

# Extrai os campos de um comprovante Pix. Uso: .\extrair.ps1 "C:\caminho\da\imagem.jpg" [--texto] [--motor rapidocr_v6tiny]
$env:PYTHONIOENCODING = "utf-8"
Push-Location $PSScriptRoot
try { & "$PSScriptRoot\.venv\Scripts\python.exe" -m src.extrair @args } finally { Pop-Location }

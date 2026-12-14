@echo off
rem Create a desktop shortcut "BizLens.lnk" pointing to BizLens.bat
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell;" ^
  "$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'BizLens.lnk';" ^
  "$sc = $ws.CreateShortcut($lnk);" ^
  "$sc.TargetPath = '%~dp0BizLens.bat';" ^
  "$sc.WorkingDirectory = '%~dp0';" ^
  "$sc.Description = 'BizLens UI (double-click to start)';" ^
  "if (Test-Path '%~dp0.venv\Scripts\python.exe') { $sc.IconLocation = '%~dp0.venv\Scripts\python.exe,0' };" ^
  "$sc.Save();" ^
  "Write-Host ('Desktop shortcut created: ' + $lnk)"
pause
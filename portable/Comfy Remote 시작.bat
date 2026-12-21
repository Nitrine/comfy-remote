@echo off
chcp 65001 >nul
title Comfy Remote
cd /d "%~dp0"
set "COMFY_REMOTE_HOME=%~dp0."
if not exist "data\.shortcut" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Comfy Remote.lnk'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0python\python.exe,0'; $s.Save()" >nul 2>&1
  if not exist data mkdir data
  echo.>"data\.shortcut"
)
echo.
echo   Comfy Remote 실행 중이에요. 브라우저가 열리지 않으면 http://127.0.0.1:8190 을 여세요.
echo   끄려면 이 창을 닫으세요.
echo.
"%~dp0python\python.exe" -m comfy_remote
set "RC=%ERRORLEVEL%"
if "%RC%"=="75" if exist "update\apply.cmd" goto apply_update
if not "%RC%"=="0" (
  echo.
  echo   문제가 생겨서 멈췄어요. 위 메시지를 캡처해서 보내 주세요.
  pause
)
goto :eof

:apply_update
rem 앱 안 업데이트: 이 파일도 바뀔 수 있어서 복사본으로 넘겨요 (call 없이 실행하면 이 파일로 돌아오지 않아요)
copy /y "update\apply.cmd" "%TEMP%\comfy-remote-apply.cmd" >nul
"%TEMP%\comfy-remote-apply.cmd" "%~dp0."

@echo off
chcp 65001 >nul
setlocal
rem Comfy Remote 업데이트 바꿔 끼우기. "Comfy Remote 시작.bat" 이 %TEMP% 로 복사해서 실행해요.
rem 인자: Comfy Remote 폴더. 바꿔 끼운 뒤에는 이 창에서 바로 다시 켜요.
rem (코드 페이지 65001 에서는 한글 이름의 bat 을 실행하지 못해서, 시작 bat 대신 python 을 직접 켜요)
set "ROOT=%~1"
cd /d "%ROOT%" || goto :eof
title Comfy Remote

:do_update
if not exist "update\ready" goto start_app
set /p NEW=<"update\ready"
if not exist "%NEW%\python\python.exe" goto fail_clean
echo.
echo   새 버전으로 바꾸는 중이에요. 잠시만 기다려 주세요...
rem 예전 python 이 완전히 끝날 때까지 기다리기
set TRIES=0
:wait_unlock
if exist "python.old" rmdir /s /q "python.old" 2>nul
ren "python" "python.old" 2>nul && goto swapped
set /a TRIES+=1
if %TRIES% geq 15 goto fail_clean
timeout /t 1 /nobreak >nul
goto wait_unlock
:swapped
move "%NEW%\python" "%ROOT%\python" >nul || goto rollback
"%ROOT%\python\python.exe" -c "import comfy_remote.app, uvicorn, segno" || goto rollback
if exist "config.toml" copy /y "config.toml" "config.toml.before-update" >nul
for %%F in ("Comfy Remote 시작.bat" "사용법.txt" "config.example.toml") do if exist "%NEW%\%%~F" copy /y "%NEW%\%%~F" "%ROOT%\%%~F" >nul
if exist "%NEW%\workflows\README.txt" copy /y "%NEW%\workflows\README.txt" "%ROOT%\workflows\README.txt" >nul
rmdir /s /q "update" 2>nul
echo   업데이트 완료!
goto start_app

:rollback
echo.
echo   새 버전을 켜지 못해서 예전 버전으로 되돌렸어요.
if exist "python" rmdir /s /q "python"
ren "python.old" "python"
rmdir /s /q "update" 2>nul
pause
goto start_app

:fail_clean
echo.
echo   업데이트 파일을 바꿔 끼우지 못했어요. 예전 버전으로 계속 켤게요.
rmdir /s /q "update" 2>nul
pause

:start_app
set "COMFY_REMOTE_HOME=%ROOT%"
echo.
echo   Comfy Remote 실행 중이에요. 끄려면 이 창을 닫으세요.
echo.
"%ROOT%\python\python.exe" -m comfy_remote --no-browser
set "RC=%ERRORLEVEL%"
if "%RC%"=="75" goto do_update
if not "%RC%"=="0" (
  echo.
  echo   문제가 생겨서 멈췄어요. 위 메시지를 캡처해서 보내 주세요.
  pause
)

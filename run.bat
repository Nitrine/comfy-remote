@echo off
chcp 65001 >nul
title Comfy Remote
cd /d "%~dp0"
if not exist .venv (
  echo [설치] 가상환경 생성 중...
  python -m venv .venv || goto :err
)
rem 필요한 패키지가 바뀌었으면 (업데이트 후) 다시 설치
fc /b requirements.txt .venv\requirements.installed >nul 2>&1 || (
  echo [설치] 패키지 설치 중...
  .venv\Scripts\python -m pip install -r requirements.txt || goto :err
  copy /y requirements.txt .venv\requirements.installed >nul
)
.venv\Scripts\python -m comfy_remote
goto :eof
:err
echo 설치 실패. Python 3.11 이상이 설치되어 있는지 확인하세요.
pause

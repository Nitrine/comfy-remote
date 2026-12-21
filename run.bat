@echo off
chcp 65001 >nul
title Comfy Remote
cd /d "%~dp0"
if not exist .venv (
  echo [설치] 가상환경 생성 중...
  python -m venv .venv || goto :err
  .venv\Scripts\python -m pip install -r requirements.txt || goto :err
)
.venv\Scripts\python -m comfy_remote
goto :eof
:err
echo 설치 실패. Python 3.11 이상이 설치되어 있는지 확인하세요.
pause

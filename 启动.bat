@echo off
cd /d "%~dp0"
title 短线道场
set "PY="
py -3 -c "import sys;sys.exit(sys.version_info[1] in range(9))" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto run
python -c "import sys;sys.exit(sys.version_info[1] in range(9))" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto run
echo 没有找到 Python 3.9 以上版本，请先安装 Python。
pause
exit /b 1
:run
%PY% main.py --open
pause

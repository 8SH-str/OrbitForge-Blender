@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
where python >nul 2>&1
if errorlevel 1 goto launcher
python -X utf8 studio.py
goto finish
:launcher
py -3 -X utf8 studio.py
:finish
if errorlevel 1 (
  echo 请确认已安装 Python 3.10 或更新版本及 Tkinter。 / Python 3.10+ and Tk required.
  pause
)
popd

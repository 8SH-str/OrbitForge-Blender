@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
if exist "%~dp0runtime\moderngl" set "PYTHONPATH=%~dp0runtime;%PYTHONPATH%"
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" -X utf8 easy.py
  goto finish
)
where python >nul 2>&1
if errorlevel 1 goto launcher
python -X utf8 easy.py
goto finish
:launcher
py -3 -X utf8 easy.py
:finish
if errorlevel 1 (
  echo 请确认已安装 Python 3.10 或更新版本及 Tkinter。 / Python 3.10+ and Tk required.
  pause
)
popd

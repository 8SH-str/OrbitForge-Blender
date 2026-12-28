@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0"
echo OrbitForge - Blender 模型转台动画 / Turntable renderer
if defined BLENDER_EXE goto ready
for %%G in (blender.exe) do set "BLENDER_EXE=%%~$PATH:G"
if defined BLENDER_EXE goto ready
for %%V in (4.5 4.4 4.3) do if exist "%ProgramFiles%\Blender Foundation\Blender %%V\blender.exe" set "BLENDER_EXE=%ProgramFiles%\Blender Foundation\Blender %%V\blender.exe"
if defined BLENDER_EXE goto ready
echo 请在弹窗里选择 blender.exe / Select Blender 4.3 in the dialog.
for /f "delims=" %%B in ('powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $f=New-Object System.Windows.Forms.OpenFileDialog; $f.Filter='Blender|blender.exe'; if ($f.ShowDialog() -eq 'OK') { $f.FileName }"') do set "BLENDER_EXE=%%B"
:ready
if not exist "%BLENDER_EXE%" goto failed
echo 开始渲染，完成前请勿关闭本窗口 / Rendering, keep this window open.
"%BLENDER_EXE%" -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --blend %*
if errorlevel 1 goto failed
echo 已完成，请查看 renders 或自定义输出目录 / Done. Check renders or --out.
popd
pause
exit /b 0
:failed
echo 渲染失败，请检查 Blender 路径、同名文件和上方日志。
echo Check the Blender path, existing outputs and the log above.
popd
pause
exit /b 1

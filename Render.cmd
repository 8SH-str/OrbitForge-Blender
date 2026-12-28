@echo off
setlocal
pushd "%~dp0"
if defined BLENDER_EXE goto ready
for %%G in (blender.exe) do set "BLENDER_EXE=%%~$PATH:G"
if defined BLENDER_EXE goto ready
for %%V in (4.3 4.4 4.5) do if exist "%ProgramFiles%\Blender Foundation\Blender %%V\blender.exe" set "BLENDER_EXE=%ProgramFiles%\Blender Foundation\Blender %%V\blender.exe"
if defined BLENDER_EXE goto ready
echo Locate your Blender 4.3 executable in the dialog.
for /f "delims=" %%B in ('powershell -NoProfile -STA -Command "Add-Type -AssemblyName System.Windows.Forms; $f=New-Object System.Windows.Forms.OpenFileDialog; $f.Filter='Blender|blender.exe'; if ($f.ShowDialog() -eq 'OK') { $f.FileName }"') do set "BLENDER_EXE=%%B"
:ready
if not exist "%BLENDER_EXE%" goto failed
"%BLENDER_EXE%" -b --factory-startup --python-exit-code 1 -P orbitforge.py -- --blend %*
if errorlevel 1 goto failed
echo Done. Check the renders folder or your --out directory.
popd
pause
exit /b 0
:failed
echo Render failed. Check the log above and the BLENDER_EXE path.
popd
pause
exit /b 1

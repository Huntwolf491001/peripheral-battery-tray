@echo off
chcp 936 >nul
cd /d "%~dp0"

rem 定位 Python（优先本机已装的 3.12）
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
if /i "%PY%"=="python" (set "PYW=pythonw") else (set "PYW=%PY:python.exe=pythonw.exe%")

rem 依赖自检
"%PY%" -c "import hid, pystray, PIL, numpy" >nul 2>nul
if errorlevel 1 goto INSTALL
goto RUN

:INSTALL
echo 首次运行：正在安装 hidapi / pystray / Pillow / numpy ...
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto FAIL
goto RUN

:FAIL
echo.
echo 依赖安装失败，请检查网络后手动执行：
echo     "%PY%" -m pip install hidapi pystray Pillow numpy
pause
exit /b 1

:RUN
start "" "%PYW%" "%~dp0tray.pyw"
exit /b 0

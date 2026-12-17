@echo off
chcp 65001 >nul
cd /d "%~dp0"
setlocal
set "PY="
if defined DANMU_PAINTER_PYTHON if exist "%DANMU_PAINTER_PYTHON%" set "PY=%DANMU_PAINTER_PYTHON%"
if not defined PY if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if not defined PY if exist "%~dp0venv\Scripts\python.exe" set "PY=%~dp0venv\Scripts\python.exe"
if not defined PY for /f "delims=" %%P in ('where python 2^>nul') do if not defined PY set "PY=%%P"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python310\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if not defined PY (
    echo [错误] 未找到 Python 解释器。
    echo        请安装 Python 3.10 或更高版本，安装时勾选 "Add python.exe to PATH"；
    echo        或设置环境变量 DANMU_PAINTER_PYTHON 指向 python.exe 的完整路径。
    pause
    exit /b 1
)

echo ============================================
echo   弹幕绘画机器人 - 一键回滚
echo   （回滚前会自动备份当前状态，防止后悔）
echo ============================================
"%PY%" tools\backup_restore.py restore %1
echo.
pause

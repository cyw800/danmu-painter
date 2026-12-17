@echo off
chcp 65001 >nul
title 弹幕绘画机器人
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
echo   弹幕绘画机器人 - 启动
echo ============================================
echo [信息] Python 解释器: %PY%

rem ---- 检查 Node.js（仅抖音弹幕签名需要，缺失不影响本地绘图）----
where node >nul 2>nul
if errorlevel 1 (
    if defined DANMU_PAINTER_NODE (
        echo [信息] Node.js: %DANMU_PAINTER_NODE%
    ) else (
        echo [警告] 未检测到 Node.js，无法连接抖音直播间（其余功能可用）。
        echo        安装 Node.js 后在本目录执行  npm install jsdom
    )
) else (
    echo [信息] Node.js: 已随 PATH 就绪
)

rem ---- 首次运行自动生成 config.json ----
if not exist "config.json" (
    if exist "config.example.json" (
        copy /y "config.example.json" "config.json" >nul
        echo [提示] 已由 config.example.json 生成 config.json
        echo        请打开 config.json 填写 live_url（直播间地址）与 douyin_cookie（抖音 Cookie）
    )
)

echo [信息] 启动服务: http://127.0.0.1:8000
start /b "DanmuPainter-Server" "%PY%" -m uvicorn web.server:app --host 127.0.0.1 --port 8000
%SystemRoot%\System32\ping.exe -n 4 127.0.0.1 >nul
start "" http://127.0.0.1:8000

echo.
echo 服务已启动，浏览器应已自动打开 http://127.0.0.1:8000
echo 停止服务：在本窗口按 Ctrl+C，然后关闭窗口。
echo.
pause

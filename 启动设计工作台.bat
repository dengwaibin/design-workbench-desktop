@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYW=C:\Users\dengw\AppData\Local\Programs\Python\Python311\pythonw.exe
if not exist "%PYW%" (
    echo 找不到 Python，请把 PYW 改成你本机的 pythonw.exe 路径
    pause
    exit /b 1
)
start "设计工作台" "%PYW%" main.py
exit /b 0

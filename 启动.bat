@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
    echo 未检测到虚拟环境，请先执行以下命令安装：
    echo   python -m venv .venv
    echo   .venv\Scripts\activate
    echo   pip install -r requirements.txt
    pause
    exit /b 1
)
call .venv\Scripts\activate.bat
echo 正在启动教师助手...
python app.py
pause

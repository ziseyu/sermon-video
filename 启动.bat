@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   讲道视频工作台
echo   浏览器会自动打开；关掉这个窗口即停止
echo ============================================
echo.
python app\server.py
if errorlevel 1 (
  echo.
  echo 启动失败。确认已安装 Python 并在 PATH 里。
  pause
)

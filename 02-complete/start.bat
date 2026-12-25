@echo off
chcp 65001 >nul
setlocal

set "ROOT_DIR=%~dp0"
set "BACKEND_DIR=%ROOT_DIR%backend"
set "BASE_URL=http://127.0.0.1:5054"

echo 🚀 正在启动团团笔记 Python 后端...
start "Tuantuan Backend" /B /D "%BACKEND_DIR%" python app.py

echo ⏳ 等待后端服务就绪 (%BASE_URL%)...
powershell -NoProfile -Command "$ok=$false; for($i=0;$i -lt 50;$i++){ try{ $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 '%BASE_URL%/api/health'; if($r.StatusCode -eq 200){ $ok=$true; break } } catch {}; Start-Sleep -Milliseconds 300 }; if(-not $ok){ exit 1 }"

if errorlevel 1 (
  echo ❌ 后端启动失败或超时，请先确认已安装依赖：pip install -r backend\requirements.txt
  pause
  exit /b 1
)

echo ✅ 后端已就绪！
if exist "%ROOT_DIR%node_modules\electron\path.txt" (
  echo 🖥️  正在启动 Electron 桌面端...
  cd /d "%ROOT_DIR%"
  call npm start
) else (
  echo 🌐 正在打开浏览器：%BASE_URL%
  start "" "%BASE_URL%"
)

@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>&1
if %ERRORLEVEL%==0 (
  python "%~dp0listall.py" %*
  goto :end
)

where py >nul 2>&1
if %ERRORLEVEL%==0 (
  py -3 "%~dp0listall.py" %*
  goto :end
)

echo [ERROR] 未找到 python，请先安装并加入 PATH。
pause
exit /b 1

:end
if errorlevel 1 (
  echo.
  echo 运行失败，退出码 %ERRORLEVEL%
  pause
)

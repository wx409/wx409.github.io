@echo off
chcp 65001 >nul
rem wx409 全量备份（每月 1 日由计划任务调用）
rem 由 backup_full.py 完成，本文件只负责：检查 G 盘、记日志、留退出码

set PY=C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe
set LOG=G:\网站备份\full\_monthly_run.log

if not exist "G:\网站备份" (
    echo [%date% %time%] G 盘未挂载，本次跳过>>"%~dp0_backup_skip.log"
    exit /b 2
)

echo.>>"%LOG%"
echo ==================== %date% %time% 开始 ====================>>"%LOG%"
"%PY%" -X utf8 "%~dp0backup_full.py" >>"%LOG%" 2>&1
set RC=%errorlevel%
echo [退出码 %RC%（0-7 正常，>=8 出错）] %date% %time%>>"%LOG%"
exit /b %RC%

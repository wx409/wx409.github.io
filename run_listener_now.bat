@echo off
cd /d "%~dp0"
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\snapshot_listeners_now.py >> temp\listener_now.log 2>&1
if errorlevel 1 exit /b 1
"C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe" -B -X utf8 project_b\publish_owned.py listener_now >> temp\listener_now.log 2>&1
exit /b %ERRORLEVEL%

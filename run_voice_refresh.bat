@echo off
cd /d "%~dp0"
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\refresh_voice_chain.py >> temp\voice_refresh.log 2>&1
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -X utf8 project_b\audit_voice_numbers.py >> temp\voice_refresh.log 2>&1
if errorlevel 1 exit /b 1
"C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe" -B -X utf8 project_b\publish_owned.py voice_refresh >> temp\voice_refresh.log 2>&1
exit /b %ERRORLEVEL%

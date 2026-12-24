@echo off
cd /d "%~dp0"
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\refresh_voice_chain.py >> temp\voice_refresh.log 2>&1
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -X utf8 project_b\audit_voice_numbers.py >> temp\voice_refresh.log 2>&1
if errorlevel 1 exit /b 1
git add data\vocal_measurements.json data\verify_ledger.json data\voice_sources_status.json voice.html >> temp\voice_refresh.log 2>&1
git -c user.name=wx409 -c user.email=wx409@users.noreply.github.com commit -m "data: ?????? + voice ???" >> temp\voice_refresh.log 2>&1
git push origin main >> temp\voice_refresh.log 2>&1

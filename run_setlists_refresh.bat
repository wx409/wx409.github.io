@echo off
cd /d "%~dp0"
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_setlists.py >> temp\setlists_refresh.log 2>&1
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_setlists_page.py --require-current-facts >> temp\setlists_refresh.log 2>&1
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_site_facts.py >> temp\setlists_refresh.log 2>&1
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -X utf8 project_b\inject_site_facts.py >> temp\setlists_refresh.log 2>&1
if errorlevel 1 exit /b 1
"C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe" -B -X utf8 project_b\publish_owned.py setlists_refresh >> temp\setlists_refresh.log 2>&1
exit /b %ERRORLEVEL%

@echo off
cd /d "%~dp0"
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\scan_catalog_index.py --max 800 --timeout 6000 >> temp\catalog_scan.log 2>&1
if errorlevel 1 exit /b 1
"C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe" -B -X utf8 project_b\publish_owned.py catalog_scan >> temp\catalog_scan.log 2>&1
exit /b %ERRORLEVEL%

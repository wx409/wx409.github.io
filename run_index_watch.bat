@echo off
cd /d "%~dp0"
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\watch_song_index.py >> temp\index_watch.log 2>&1
if errorlevel 1 exit /b 1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\fetch_external_stats.py >> temp\index_watch.log 2>&1
if errorlevel 1 exit /b 1
"C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe" -B -X utf8 project_b\publish_owned.py index_watch >> temp\index_watch.log 2>&1
exit /b %ERRORLEVEL%

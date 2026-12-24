@echo off
cd /d "%~dp0"
"C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe" -B -u -X utf8 project_b\build_snapshot_from_official.py --stage 0010 --publish >> temp\qq_index_snapshot.log 2>&1
exit /b %ERRORLEVEL%

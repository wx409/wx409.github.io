@echo off
cd /d D:\wx409.github.io
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\listener_hourly_probe.py --hours 2.6 --interval 15 --songs 15 --timeout 4000 >> temp\listener_probe.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\analyze_listener_hours.py >> temp\listener_analyze.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -X utf8 project_b\listener_publish.py >> temp\listener_probe.log 2>&1

@echo off
cd /d D:\wx409.github.io
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\snapshot_listeners_now.py >> temp\listener_now.log 2>&1
git add data\listener_now.json >> temp\listener_now.log 2>&1
git -c user.name=wx409 -c user.email=wx409@users.noreply.github.com commit -m "data: ????????" >> temp\listener_now.log 2>&1
git push origin main >> temp\listener_now.log 2>&1

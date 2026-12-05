@echo off
cd /d D:\wx409.github.io
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\watch_song_index.py >> temp\index_watch.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\fetch_external_stats.py >> temp\index_watch.log 2>&1
git add data\external_stats.json data\index_watch_state.json data\notifications.json >> temp\index_watch.log 2>&1
git -c user.name=wx409 -c user.email=wx409@users.noreply.github.com commit -m "data: external stats daily" >> temp\index_watch.log 2>&1
git push origin main >> temp\index_watch.log 2>&1

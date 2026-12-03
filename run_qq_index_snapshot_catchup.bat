@echo off
cd /d D:\wx409.github.io
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_snapshot_from_official.py >> temp\qq_index_snapshot.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -X utf8 project_b\build_index_snapshot_page.py >> temp\qq_index_snapshot.log 2>&1
git add data\qq_index_live.json data\qq_index_live_history.jsonl dashboard\index-snapshot.html >> temp\qq_index_snapshot.log 2>&1
git -c user.name=wx409 -c user.email=wx409@users.noreply.github.com commit -m "data: index snapshot catchup" >> temp\qq_index_snapshot.log 2>&1
git push origin main >> temp\qq_index_snapshot.log 2>&1

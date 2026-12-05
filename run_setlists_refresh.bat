@echo off
cd /d D:\wx409.github.io
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_setlists.py >> temp\setlists_refresh.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_setlists_page.py >> temp\setlists_refresh.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\build_site_facts.py >> temp\setlists_refresh.log 2>&1
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -X utf8 project_b\inject_site_facts.py >> temp\setlists_refresh.log 2>&1
git add data\setlists.json data\site_facts.json live\setlists.html why.html ammo.html stories.html >> temp\setlists_refresh.log 2>&1
git -c user.name=wx409 -c user.email=wx409@users.noreply.github.com commit -m "data: daily setlists + site facts refresh" >> temp\setlists_refresh.log 2>&1
git push origin main >> temp\setlists_refresh.log 2>&1

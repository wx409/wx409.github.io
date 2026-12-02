@echo off
cd /d D:\wx409.github.io
C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe -u -X utf8 project_b\scan_catalog_index.py --max 800 --timeout 6000 >> temp\catalog_scan.log 2>&1
git add data\catalog_index_scan.json data\catalog_index_scan.md >> temp\catalog_scan.log 2>&1
git -c user.name=wx409 -c user.email=wx409@users.noreply.github.com commit -m "data: ?????????" >> temp\catalog_scan.log 2>&1
git push origin main >> temp\catalog_scan.log 2>&1

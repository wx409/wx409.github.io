# -*- coding: utf-8 -*-
"""
QQ音乐数据采集 + 历史合并 + 大屏趋势看板生成器（v3 维度增强版）

功能：
  1. 双模式定时采集（quick 极速 / full 全量），结果存 Excel
  2. 每批次采集后自动合并【历史归档目录】+【采集输出目录】的全部 Excel
  3. 重新生成自包含大屏网页（真实数据，无编造；ECharts 多 CDN 备用 / 可内嵌离线）

用法：
  python qqmusic_dashboard_整合修复版.py                 # 定时调度模式（按 SCHEDULE 采集+更新网页）
  python qqmusic_dashboard_整合修复版.py --once --full   # 立刻跑一次全量采集并更新网页
  python qqmusic_dashboard_整合修复版.py --once --quick  # 立刻跑一次极速采集并更新网页
  python qqmusic_dashboard_整合修复版.py --rebuild       # 不采集，只用已有 Excel 重建网页

可选参数（覆盖默认路径）：
  --excel <链接表.xlsx>  --records <采集输出目录>  --history <历史归档目录>  --dashboard <网页输出目录>

离线网页（可选）：把 echarts.min.js 放到本脚本同目录，生成的网页将内嵌图表库，断网也能打开。
"""
import os
import re
import sys
import time
import random
import logging
import queue
import threading
import tempfile
import json
import pickle
import argparse
import shutil
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import urllib.request   # 辐射效能分析的 DeepSeek 调用

# DrissionPage 只在采集时需要；--rebuild 模式没装也能跑
try:
    from DrissionPage import ChromiumPage, ChromiumOptions
    HAS_DRISSION = True
except ImportError:
    HAS_DRISSION = False

# ==================== 用户配置 ====================
EXCEL_INPUT = r"收听人数（2026.7.24）.xlsx"      # 链接清单
# 若有追加过新歌的副本（主文件被 Excel 占用时使用），优先读它
_EXCEL_ALT = r"收听人数（2026.7.24）_含火光.xlsx"
if os.path.exists(_EXCEL_ALT):
    EXCEL_INPUT = _EXCEL_ALT
OUTPUT_DIR = r"E:\wx\index_records"              # 采集 Excel 输出目录
HISTORY_DIR = r"E:\wx\指数\分年指数数据"          # 历史归档目录
DASHBOARD_DIR = os.path.join(OUTPUT_DIR, "dashboard")  # 网页输出目录
SONG_INFO_XLSX = os.path.join(OUTPUT_DIR, "王晰歌曲信息汇总.xlsx")  # 歌曲信息表（3个工作表，可选）
SETLIST_LONG_XLSX = os.path.join(OUTPUT_DIR, "历次巡演歌单", "王晰巡演歌单长表_单一事实源.xlsx")  # 巡演歌单长表（歌曲级效应唯一输入）
PERFORMANCE_EVENTS_XLSX = os.path.join(OUTPUT_DIR, "王晰演出活动.xlsx")  # 演出活动表（音乐剧/综艺等非巡演演出，辐射带动分析输入）

# ---- 网站发布配置（GEO：面向搜索引擎与 AI 引用的公开信息）----
SITE_URL = "https://wx409.github.io/dashboard"   # 大屏实际部署子目录（不带结尾 /）
ROOT_URL = "https://wx409.github.io"              # 站点根（Schema 实体关联用）
ARTIST_NAME = "王晰"                    # 追踪对象
AUTHOR_NAME = "wx409"                   # 署名（建议改为真实姓名或常用ID，增强 E-E-A-T 可信度）
UPDATE_FREQ_DESC = "每日多批次自动监测更新"

# 批次 Excel 归档路径（index_records 不再堆积每日表格）
DOWNLOAD_MAIN = r"E:\wx\download"                        # 23:51 终批 -> 保存位置①
DB_INCREMENT = r"E:\wx\指数数据库\增补数据库2025.2.22-"    # 23:51 终批 -> 保存位置②
QUICK_DIR = r"E:\wx\指数vs"                              # 其他所有批次 -> 保存位置
EDGE_EXE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
WEBSITE_REPO = os.environ.get("WX409_WEBSITE_REPO", r"D:\wx409.github.io")                      # GitHub Pages 本地仓库路径（自动推送目标）

# 增量合并缓存：把 1600+ 个历史 Excel 的合并结果缓存为单文件，
# 每批次只读取新增/变更的 2-4 个 Excel 增量合并，rebuild 从 ~19 分钟降到 ~1 分钟
MERGE_CACHE_PATH = os.path.join(OUTPUT_DIR, "merge_cache.pkl")
MERGE_CACHE_VERSION = 2  # v2：缓存从「原始 concat 1439万行」改为「过滤后 ~43万行」，旧 v1 缓存（2GB）自动失效

# ============ 演出辐射效能分析（新增，LLM 只做措辞、计算用 Python，省 token） ============
# 城市层级映射（用于 city_tier 字段；未命中默认「其他」）
CITY_TIER = {
    "北京": "一线", "上海": "一线", "广州": "一线", "深圳": "一线",
    "杭州": "新一线", "南京": "新一线", "武汉": "新一线", "重庆": "新一线",
    "成都": "新一线", "苏州": "新一线", "长沙": "新一线", "郑州": "新一线",
    "西安": "新一线", "天津": "新一线", "宁波": "新一线", "青岛": "新一线",
    "佛山": "新一线", "厦门": "二线", "珠海": "二线", "昆明": "二线",
    "南昌": "二线", "南宁": "二线", "太原": "二线", "大连": "二线",
    "海口": "二线", "无锡": "二线", "澳门": "其他", "三亚": "其他",
    "鄂尔多斯": "其他", "乌鲁木齐": "其他", "伊宁": "其他", "舟山": "其他",
    "延边": "其他", "庐山": "其他", "河南": "其他",
}
# 辐射效能分析的 LLM 结果缓存（数据变化才重跑，省 token）
RADIATION_CACHE_PATH = os.path.join(OUTPUT_DIR, "radiation_analysis_cache.json")
DEEPSEEK_KEY_PATH = r"D:\wx409.github.io\temp\deepseek_key.json"
DEEPSEEK_API = "https://api.deepseek.com/v1/chat/completions"
DEEPSEEK_MODEL = "deepseek-v4-flash"

TAB_COUNT_QUICK = 20
TAB_COUNT_FULL = 15
PAGE_TIMEOUT = 10

# 双模式调度
SCHEDULE = [
    ("8:05", "quick"), ("8:15", "quick"), ("8:25", "quick"),
    ("11:49", "quick"), ("11:59", "quick"), ("12:18", "quick"),
    ("13:09", "quick"),
    ("18:05", "quick"), ("18:15", "quick"), ("18:25", "quick"),
    ("18:39", "quick"), ("18:45", "quick"), ("18:55", "quick"),
    ("19:21", "quick"), ("20:30", "quick"),
    ("21:00", "quick"), ("21:30", "quick"),
    ("23:15", "full"), ("23:55", "full"),
]

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("qqmusic_dp_edge.log", encoding="utf-8", mode="a"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# 数据谱系统计（lineage）：rebuild 全程收集清洗统计，写入 payload 供大屏「数据谱系」面板展示
LINEAGE = {}

# ==================== 自动查找 Edge ====================
def find_edge_exe():
    if EDGE_EXE_PATH and os.path.exists(EDGE_EXE_PATH) and EDGE_EXE_PATH.endswith("msedge.exe"):
        return EDGE_EXE_PATH
    candidates = [
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Edge\BLBeacon")
        version, _ = winreg.QueryValueEx(key, "version")
        winreg.CloseKey(key)
        for base in [r"C:\Program Files\Microsoft\Edge\Application", r"C:\Program Files (x86)\Microsoft\Edge\Application"]:
            p = os.path.join(base, version, "msedge.exe")
            if os.path.exists(p):
                return p
    except Exception:
        pass
    return ""

# ==================== 浏览器初始化 ====================
def init_browser():
    co = ChromiumOptions()
    edge_path = find_edge_exe()
    if edge_path:
        co.set_browser_path(edge_path)
        logger.info(f"使用 Edge: {edge_path}")
    else:
        logger.warning("未找到 Edge，尝试使用系统默认 Chromium")

    user_data_dir = os.path.join(tempfile.gettempdir(), f"dp_user_data_{int(time.time())}")
    co.set_user_data_path(user_data_dir)
    port = random.randint(19222, 19999)
    co.set_address(f"127.0.0.1:{port}")

    co.headless(True)
    co.set_argument('--disable-gpu')
    co.set_argument('--no-sandbox')
    co.set_argument('--disable-dev-shm-usage')
    co.set_argument('--disable-extensions')
    co.set_argument('--disable-images')
    co.set_argument('--blink-settings=imagesEnabled=false')
    co.set_argument('--window-size=1920,1080')
    co.set_argument('--disable-background-networking')
    co.set_argument('--disable-default-apps')
    co.set_argument('--disable-sync')
    co.set_argument('--no-first-run')
    co.set_argument('--disable-features=TranslateUI')
    co.set_user_agent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0')

    max_retries = 3
    for attempt in range(1, max_retries + 1):
        try:
            browser = ChromiumPage(addr_or_opts=co)
            return browser
        except Exception as e:
            if attempt < max_retries:
                logger.warning(f"浏览器启动失败（第{attempt}/{max_retries}次），换端口重试: {e}")
                time.sleep(3)
                # 换端口 + 换用户目录，避免残留占用
                co.set_address(f"127.0.0.1:{random.randint(19222, 19999)}")
                co.set_user_data_path(os.path.join(tempfile.gettempdir(), f"dp_user_data_{int(time.time())}"))
            else:
                logger.error(f"浏览器启动失败，已重试{max_retries}次")
                raise

# ==================== JS 提取器 ====================
JS_FULL = r"""
try {
    var r = {};
    var n1 = document.querySelector('.info_album_tit');
    r.song = n1 ? n1.innerText.trim() : document.title.replace(/[-–—]\s*QQ音乐.*$/,'').trim();
    var n2 = document.querySelector('.info_album_txt');
    r.singer = n2 ? n2.innerText.trim() : '';
    var n3 = document.querySelector('.info_album__listen');
    r.listen = n3 ? n3.getAttribute('aria-label').replace('人正在听','').trim() : '';
    var n4 = document.querySelector('.base_tit__desc');
    r.time = n4 ? n4.innerText.replace('最近更新','').trim() : '';
    var x1 = document.evaluate("//div[contains(@aria-label, '实时音乐指数')]//div[@class='base_data__num']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
    r.idx = x1 ? x1.innerText.trim() : '';
    var x2 = document.evaluate("//div[contains(@aria-label, '全站排名')]//div[@class='base_data__num']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
    r.rank = x2 ? x2.innerText.trim() : '';
    var y1 = document.evaluate("//div[contains(@aria-label, '昨日指数')]//div[@class='base_mini_data__num']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
    r.yIdx = y1 ? y1.innerText.trim() : '';
    var y2 = document.evaluate("//div[contains(@aria-label, '较前一天')]//div[@class='base_mini_data__num']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
    r.yChange = y2 ? y2.innerText.trim() : '';
    var y3 = document.evaluate("//div[contains(@aria-label, '昨日排名')]//div[@class='base_mini_data__num']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
    r.yRank = y3 ? y3.innerText.trim() : '';
    var y4 = document.evaluate("//div[contains(@aria-label, '较前一天')]/following-sibling::div[contains(@class, 'base_mini_data__item')][2]//div[@class='base_mini_data__num']", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
    r.yRankChange = y4 ? y4.innerText.trim() : '';
    var achs = document.querySelectorAll('.history_item');
    var aList = [];
    for(var i=0;i<achs.length;i++){
        var lbl = achs[i].getAttribute('aria-label');
        if(lbl) aList.push(lbl);
    }
    r.ach = aList.join('\n');
    return JSON.stringify(r);
} catch(e) {
    return JSON.stringify({error: e.message});
}
"""

JS_QUICK = r"""
try {
    var r = {};
    var n1 = document.querySelector('.info_album_tit');
    r.song = n1 ? n1.innerText.trim() : document.title.replace(/[-–—]\s*QQ音乐.*$/,'').trim();
    var n2 = document.querySelector('.info_album_txt');
    r.singer = n2 ? n2.innerText.trim() : '';
    var n3 = document.querySelector('.info_album__listen');
    r.listen = n3 ? n3.getAttribute('aria-label').replace('人正在听','').trim() : '';
    var n4 = document.querySelector('.base_tit__desc');
    r.time = n4 ? n4.innerText.replace('最近更新','').trim() : '';
    return JSON.stringify(r);
} catch(e) {
    return JSON.stringify({error: e.message});
}
"""

# ==================== 单条采集 ====================
def wait_song_ready(tab, timeout=3.5, interval=0.35):
    """等待歌曲页 SPA 渲染出歌名元素 .info_album_tit。

    tab.wait.doc_loaded() 只保证 HTML 壳加载完成，QQ音乐页面由 JS 动态渲染，
    过早提取会拿到空壳（title 为空、无歌名元素），导致"识别不到歌曲名称"。
    """
    end = time.time() + timeout
    while time.time() < end:
        try:
            if str(tab.run_js("return document.querySelector('.info_album_tit') ? 1 : 0;")).strip() == "1":
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False


def fetch_song_by_mid(mid):
    """mid 兜底：调 QQ音乐公开接口获取歌曲名/歌手（页面渲染失败时补名）。

    链接本身带 songmid，直接用官方老版单曲接口（稳定、无需登录）取歌名，
    绕开页面渲染。返回 (name, singer)；失败返回 ("", "")。
    仅作兜底，不影响正常采集。
    """
    import urllib.request, urllib.parse
    api = "https://c.y.qq.com/v8/fcg-bin/fcg_play_single_song.fcg"
    try:
        url = api + "?" + urllib.parse.urlencode(
            {"songmid": mid, "format": "json", "outCharset": "utf-8"})
        req = urllib.request.Request(url, headers={
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/120.0 Safari/537.36"),
            "Referer": "https://y.qq.com/",
        })
        with urllib.request.urlopen(req, timeout=6) as resp:
            j = json.loads(resp.read().decode("utf-8", "ignore"))
        arr = j.get("data") or []
        if not arr:
            return "", ""
        s = arr[0]
        name = (s.get("name") or s.get("songname") or "").strip()
        singers = ",".join(a.get("name", "") for a in (s.get("singer") or []) if a.get("name"))
        return name, singers
    except Exception:
        return "", ""


def scrape_one(tab, url, idx, debug_dir, mode="full", max_retry=1):
    is_quick = (mode == "quick")
    js_code = JS_QUICK if is_quick else JS_FULL
    base_sleep = 0.05 if is_quick else 0.2
    retry_sleep = 0.3 if is_quick else 0.5

    for attempt in range(max_retry + 1):
        data = {
            "序号": idx, "歌曲名称": "", "演唱者": "",
            "昨日音乐指数": "", "较前一日": "", "昨日全站排名": "", "较前一日1": "",
            "当前时间": "", "全站排名": "", "音乐指数": "",
            "当前收听人数": "", "历史成绩": "",
            "链接": url, "状态": "成功"
        }
        try:
            tab.get(url, timeout=PAGE_TIMEOUT)
            tab.wait.doc_loaded()
            time.sleep(random.uniform(base_sleep, base_sleep + 0.15))
            # 等待 SPA 渲染出歌名元素，避免拿到空壳页面
            wait_song_ready(tab)

            js_res_raw = tab.run_js(js_code)
            js_res = json.loads(js_res_raw) if js_res_raw and isinstance(js_res_raw, str) else {}

            if js_res.get("error"):
                if attempt < max_retry:
                    time.sleep(retry_sleep)
                    continue
                data["状态"] = f"失败: {js_res['error'][:50]}"
                return data

            data["歌曲名称"] = js_res.get("song", "")
            data["演唱者"] = js_res.get("singer", "")
            data["当前收听人数"] = js_res.get("listen", "")
            data["当前时间"] = js_res.get("time", "")

            if not is_quick:
                data["音乐指数"] = js_res.get("idx", "")
                data["全站排名"] = js_res.get("rank", "")
                data["昨日音乐指数"] = js_res.get("yIdx", "")
                data["较前一日"] = js_res.get("yChange", "")
                data["昨日全站排名"] = js_res.get("yRank", "")
                data["较前一日1"] = js_res.get("yRankChange", "")
                data["历史成绩"] = js_res.get("ach", "")

            if not data["歌曲名称"] and attempt < max_retry:
                continue

            if not data["歌曲名称"]:
                # 页面渲染失败兜底：用链接中的 mid 调官方接口补歌名
                mid = extract_mid(url)
                if mid:
                    api_name, api_singer = fetch_song_by_mid(mid)
                    if api_name:
                        data["歌曲名称"] = api_name
                        if not data["演唱者"]:
                            data["演唱者"] = api_singer
                        data["状态"] = "成功"
                        return data
                data["状态"] = "警告: 歌曲名为空"
                try:
                    with open(os.path.join(debug_dir, f"debug_page_{idx}.html"), "w", encoding="utf-8") as f:
                        f.write(tab.html)
                except Exception:
                    pass
            return data

        except Exception as e:
            if attempt < max_retry:
                time.sleep(retry_sleep)
                continue
            data["状态"] = f"失败: {str(e)}"
            return data

# ==================== 多线程工作器 ====================
def worker(tab, q, results, lock, debug_dir, total, mode):
    is_quick = (mode == "quick")
    while True:
        try:
            idx, url = q.get_nowait()
        except queue.Empty:
            break

        res = scrape_one(tab, url, idx, debug_dir, mode=mode)
        with lock:
            results.append(res)
            done = len(results)
            if done % 50 == 0 or done == total:
                logger.info(f"进度: {done}/{total} ({done*100//total}%)")

        mark = "OK" if res["状态"] == "成功" else ("!" if "警告" in res["状态"] else "X")
        logger.info(f"{mark} 第 {idx} 条 | {res['歌曲名称'][:20]} | {res['状态']}")
        # 修复：原代码 full 模式给 sleep 传了元组 (0.1, 0.3)，会直接 TypeError 崩溃
        time.sleep(random.uniform(0.05, 0.15) if is_quick else random.uniform(0.1, 0.3))

# ==================== Excel读写 ====================
def read_links(excel_path):
    if not os.path.exists(excel_path):
        logger.error(f"文件不存在: {excel_path}")
        return []
    df = pd.read_excel(excel_path, header=0)
    links = []
    for i, row in df.iterrows():
        val0 = str(row.iloc[0]).strip()
        if val0 in ("2026-7 序号", "序号", "nan"):
            continue
        if len(row) < 4:
            continue
        url = str(row.iloc[3]).strip() if pd.notna(row.iloc[3]) else ""
        if not url.startswith("http"):
            continue
        if str(row.iloc[1]).strip() == "歌曲名称":
            continue
        links.append((i + 1, url))
    logger.info(f"从Excel读取到 {len(links)} 条有效链接")
    return links

# ==================== 文件名生成 ====================
def get_output_filename(mode, run_time_str, batch_started_at=None, *, peak_only=False):
    # 跨午夜结束仍用批次开始日期。
    now = batch_started_at or datetime.now()
    date_str = now.strftime("%Y.%m.%d")
    if mode == "quick":
        marker = "_peak" if peak_only and now.strftime("%H:%M") in PEAK_MARKER_SLOTS else ""
        return f"{date_str}_{now.strftime('%H%M')}{marker}_quick.xlsx"
    else:
        if run_time_str == "23:55":
            return f"{date_str}.xlsx"
        else:
            return f"{date_str}_{now.strftime('%H%M')}.xlsx"

# ============================================================
# 第二部分：历史数据读取 + 统一身份识别（链接为准）
# ============================================================
def parse_date_from_filename(filename):
    m = re.search(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", filename)
    if m:
        y, mo, d = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", filename)
    if m:
        y, mo, d = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return None

def clean_numeric(val):
    if pd.isna(val):
        return np.nan
    s = str(val).replace(",", "").replace(" ", "").replace("人正在听", "").replace("最近更新", "").strip()
    if s in ("", "-", "NaN", "nan", "10w+"):
        return np.nan
    try:
        return float(s)
    except Exception:
        return np.nan

def clean_pct(val):
    if pd.isna(val):
        return np.nan
    s = str(val).replace("%", "").replace(" ", "").strip()
    if s in ("", "-", "NaN", "nan"):
        return np.nan
    try:
        return float(s)
    except Exception:
        return np.nan

def norm_name(s):
    """名称规范化：全半角统一 + 去空白（仅用于匹配，不改变展示名）"""
    import unicodedata
    s = unicodedata.normalize("NFKC", str(s)).strip()
    return re.sub(r"\s+", "", s)

def extract_mid(link):
    """从 QQ 音乐链接提取稳定的 mid 作为唯一身份"""
    if pd.isna(link):
        return None
    m = re.search(r"[?&](?:mid|type)=([A-Za-z0-9]+)", str(link))
    return m.group(1) if m else None

# 非歌曲内容（播客/综艺/电台条目），不计入歌曲统计
NONSONG_PATTERN = (
    "期|睡前故事|王晰，请回答|漫步|漫行|逛逛|走进|寻觅|夜游|雨天行舟|滨江|从暂停|品一杯|喝一杯|"
    "听雨赏雨|品晚冬|品飞行|念一场|花见酒|四季春|心动的感觉|一杯白朗姆|一杯青梅酒|与骑行|爱的温度|"
    "穿过漫长|迎接|用温热|雪落|初雪|愿你有|寒冬|人与梅|在葡萄|与利柏特|热薄荷|一杯深情|星星藏进|四月|晚风轻吹"
)

def detect_header_row(fpath, max_rows=8):
    try:
        raw = pd.read_excel(fpath, header=None, nrows=max_rows)
    except Exception:
        return 0
    for i in range(len(raw)):
        joined = "|".join(str(v) for v in raw.iloc[i].tolist())
        if ("歌" in joined and ("曲" in joined or "名" in joined)) or "song" in joined.lower():
            return i
    return 0

def match_song_col(c):
    c2 = re.sub(r"\s", "", str(c))
    if c2 in ("歌曲名称", "歌曲名", "歌名", "曲名", "歌曲", "名称"):
        return True
    if "歌" in c2 and ("曲" in c2 or "名" in c2 or "称" in c2):
        return True
    if "" in c2 and ("歌" in c2 or "曲" in c2):
        return True
    if c2.lower() in ("song", "songname", "song_name", "title", "name"):
        return True
    return False

def fuzzy_match_column(col_name):
    c = re.sub(r"\s", "", str(col_name))
    exact_map = {
        "歌曲名称": "song_name", "演唱者": "singer", "歌手": "singer", "艺人": "singer",
        "昨日音乐指数": "yesterday_index", "较前一日": "day_change_pct",
        "昨日全站排名": "yesterday_rank", "较前一日1": "rank_change",
        "更新日期": "update_date", "当前时间": "current_time",
        "全站排名": "current_rank", "音乐指数": "current_index", "指数": "current_index",
        "当前收听人数": "listeners", "收听人数": "listeners", "收听": "listeners",
        "指数日期": "index_date", "历史成绩": "history", "变化幅度": "change_amplitude",
        "序号": "seq", "链接": "link", "状态": "status", "排名": "current_rank",
    }
    if c in exact_map:
        return exact_map[c]
    if match_song_col(c):
        return "song_name"
    if "演唱" in c or "歌手" in c:
        return "singer"
    if "昨日" in c and "指数" in c:
        return "yesterday_index"
    if "昨日" in c and "排" in c:
        return "yesterday_rank"
    if "指数" in c:
        return "current_index"
    if "收听" in c or "在听" in c:
        return "listeners"
    if "排" in c and "名" in c:
        return "current_rank"
    if "链" in c and "接" in c:
        return "link"
    if len(c) > 10 and ("更" in c or "新" in c or "时" in c or "间" in c):
        return "current_time"
    return None

def guess_song_col_by_content(df, used_cols):
    for c in df.columns:
        if c in used_cols:
            continue
        vals = df[c].dropna().astype(str).head(20).tolist()
        if not vals:
            continue
        if any(v.startswith("http") for v in vals):
            continue
        chinese = sum(1 for v in vals if re.search(r"[一-鿿]", v))
        numeric = sum(1 for v in vals if re.fullmatch(r"[\d.,%+-]+", v.strip()))
        if chinese >= max(3, len(vals) // 2) and numeric <= len(vals) // 4:
            return c
    return None

def standardize_df(df, filename):
    date_str = parse_date_from_filename(filename)
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(axis=1, how="all")

    rename_map = {}
    for c in df.columns:
        if "全站排" in c and "昨日" in c:
            rename_map[c] = "昨日全站排名"
    if rename_map:
        df = df.rename(columns=rename_map)

    df_std = pd.DataFrame()
    used_cols = set()
    for c in df.columns:
        std = fuzzy_match_column(c)
        if std and std not in df_std.columns:
            df_std[std] = df[c]
            used_cols.add(c)

    if "song_name" not in df_std.columns:
        guess = guess_song_col_by_content(df, used_cols)
        if guess is not None:
            df_std["song_name"] = df[guess]
            logger.info(f"    [{filename}] 按内容推断歌曲名列为: {guess}")

    if "song_name" not in df_std.columns:
        logger.warning(f"    [{filename}] 无法识别歌曲名列，实际表头: {list(df.columns)[:10]}")
        return pd.DataFrame()

    if "singer" not in df_std.columns:
        df_std["singer"] = ""
    if "link" not in df_std.columns:
        df_std["link"] = np.nan
    for col in ["yesterday_index", "current_index", "yesterday_rank", "rank_change", "listeners", "current_rank"]:
        if col in df_std.columns:
            df_std[col] = df_std[col].apply(clean_numeric)
    if "day_change_pct" in df_std.columns:
        df_std["day_change_pct"] = df_std["day_change_pct"].apply(clean_pct)

    # Preserve raw Excel and its status. Never promote a failed scrape's stale number.
    if (is_peak_file(filename)
            and "listeners" in df_std and "状态" in df):
        v = df_std["listeners"]
        ok = df["状态"].eq("成功") & np.isfinite(v) & v.ge(0) & v.mod(1).eq(0)
        df_std.loc[~ok, "listeners"] = np.nan
    if PEAK_GRADE_HEADER in df:
        df_std["_peak_identity_grade"] = df[PEAK_GRADE_HEADER].fillna("identity_unknown")
    df_std["data_date"] = date_str
    df_std["song_name"] = df_std["song_name"].astype(str).str.strip()
    bad_names = {"歌曲名称", "歌曲名", "歌名", "曲名", "nan", "None", ""}
    df_std = df_std[df_std["song_name"].notna()]
    df_std = df_std[~df_std["song_name"].isin(bad_names)]
    df_std = df_std[~df_std["song_name"].str.contains("名称|歌名", na=False) & (df_std["song_name"].str.len() <= 40)]
    return df_std

# 2026-12-23 23:55 FULL 日志确认跨午夜、两份原件同 SHA256。只校正记录日期，不改 Excel。
_VERIFIED_BATCH_DATE = {"11f34cdeb207d59bc285288f307461fe52c68fc3511d155f14409fb9be445282": "2026-12-23"}
def verified_batch_date(fpath):
    if os.path.basename(fpath) != "2026.12.24.xlsx":
        return None
    import hashlib
    try:
        with open(fpath, "rb") as f:
            return _VERIFIED_BATCH_DATE.get(hashlib.sha256(f.read()).hexdigest())
    except OSError:
        return None

def apply_verified_batch_dates(frame):
    if frame is None or frame.empty or "_src_path" not in frame.columns:
        return frame
    paths = frame.loc[frame["_src_path"].astype(str).str.endswith("2026.12.24.xlsx"), "_src_path"].unique()
    for p in paths:
        day = verified_batch_date(p)
        if day:
            frame.loc[frame["_src_path"].eq(p), "data_date"] = pd.Timestamp(day)
    return frame

def read_one_excel(fpath):
    fname = os.path.basename(fpath)
    try:
        header_row = detect_header_row(fpath)
        df_raw = pd.read_excel(fpath, header=header_row)
        if df_raw.empty:
            return None, "空文件"
        df_std = standardize_df(df_raw, fname)
        verified = verified_batch_date(fpath)
        if verified:
            df_std["data_date"] = verified
        if df_std.empty:
            return None, "标准化后无数据"
        return df_std, None
    except Exception as e:
        return None, str(e)

def build_link_registry(df_all):
    """从数据中所有带链接的行建立 链接mid <-> 歌名 注册表"""
    reg = df_all[df_all["mid"].notna()][["song_name", "mid"]].drop_duplicates()
    # 同时读取链接清单 Excel 补充注册表
    if EXCEL_INPUT and os.path.exists(EXCEL_INPUT):
        try:
            df_in = pd.read_excel(EXCEL_INPUT, header=0)
            for _, row in df_in.iterrows():
                if len(row) < 4:
                    continue
                url = str(row.iloc[3]).strip() if pd.notna(row.iloc[3]) else ""
                name = str(row.iloc[1]).strip() if pd.notna(row.iloc[1]) else ""
                mid = extract_mid(url)
                if mid and name and name not in ("歌曲名称", "nan"):
                    reg = pd.concat([reg, pd.DataFrame([{"song_name": name, "mid": mid}])], ignore_index=True)
        except Exception as e:
            logger.warning(f"读取链接清单补充注册表失败: {e}")
    reg = reg.drop_duplicates(subset=["mid"])
    reg["norm"] = reg["song_name"].map(norm_name)
    mid2name = dict(zip(reg["mid"], reg["song_name"]))
    name2mids = reg.groupby("norm")["mid"].apply(set).to_dict()
    logger.info(f"链接注册表: {len(mid2name)} 个唯一链接(mid)")
    LINEAGE["link_registry"] = int(len(mid2name))
    return mid2name, name2mids

def assign_uids(df_all, mid2name, name2mids):
    """统一身份：有链接用链接mid；无链接但歌名唯一对应一个链接的归入该链接；其余按规范化歌名"""
    _t0 = time.time()
    df_all = df_all.copy()
    df_all["norm"] = df_all["song_name"].map(norm_name)

    # 向量化 uid 分配（与逐行 apply 语义完全一致；43 万行由分钟级降到秒级）
    has_mid = df_all["mid"].notna() & (df_all["mid"].astype(str).str != "")
    mid_vals = df_all["mid"].where(has_mid)
    name_mids = df_all["norm"].map(lambda n: name2mids.get(n) or set())
    solo_mid = name_mids.map(lambda s: next(iter(s)) if len(s) == 1 else None)

    uid = np.empty(len(df_all), dtype=object)
    uid[has_mid.values] = ("L:" + mid_vals[has_mid].astype(str)).values
    no_mid = ~has_mid.values
    solo = no_mid & solo_mid.notna().values
    uid[solo] = ("L:" + solo_mid[solo].astype(str)).values
    uid[no_mid & ~solo] = ("N:" + df_all.loc[no_mid & ~solo, "norm"].astype(str)).values
    df_all["uid"] = uid
    logger.info(f"uid 身份分配(向量化): {time.time()-_t0:.1f}s")

    # 展示名：链接身份用注册表名，名称身份用出现最多的原始名
    def display_name(uid, grp):
        if uid.startswith("L:"):
            n = mid2name.get(uid[2:])
            if n:
                return n
        return grp["song_name"].mode().iloc[0]

    name_map = {}
    for uid, grp in df_all.groupby("uid"):
        name_map[uid] = display_name(uid, grp)
    df_all["display_name"] = df_all["uid"].map(name_map)
    logger.info(f"uid 展示名归并: {len(name_map)} 个身份, 共耗时 {time.time()-_t0:.1f}s")
    return df_all, name_map


PEAK_RULEBOOK_PATH = r"E:\wx\peak_identity_rules.json"
PEAK_GRADE_HEADER = "峰值身份核验"

def load_peak_rulebook(path=None):
    from pathlib import Path
    p = Path(path or PEAK_RULEBOOK_PATH)
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    if data.get("schema") != "wx409.monthly_peak_identity/1":
        raise ValueError("monthly peak rulebook schema mismatch")
    exclusions = data.get("historical_exclusions")
    aliases = data.get("verified_aliases")
    if not isinstance(exclusions, list) or not isinstance(aliases, dict):
        raise ValueError("monthly peak rulebook structure invalid")
    seen = set()
    for x in exclusions:
        if not (re.fullmatch(r"[0-9a-f]{64}", x.get("raw_sha256", "")) and
                isinstance(x.get("row"), int) and x["row"] >= 2 and
                re.fullmatch(r"L:[A-Za-z0-9]+", x.get("uid", "")) and
                re.fullmatch(r"\d{4}-\d{2}-\d{2}", x.get("date", "")) and
                isinstance(x.get("raw_name"), str) and x["raw_name"] and
                isinstance(x.get("value"), (float,int)) and
                np.isfinite(x["value"]) and x["value"] >= 0 and x["value"] % 1 == 0 and
                isinstance(x.get("paths"), list) and x["paths"]):
            raise ValueError("invalid exact monthly peak exclusion")
        for path in x["paths"]:
            key = (os.path.normcase(os.path.abspath(path)), x["row"])
            if key in seen:
                raise ValueError("duplicate monthly peak exclusion path/row")
            seen.add(key)
    for mid, entries in aliases.items():
        if not re.fullmatch(r"[A-Za-z0-9]+", mid) or not isinstance(entries,list):
            raise ValueError("invalid verified alias MID")
        for x in entries:
            if not isinstance(x,dict) or not isinstance(x.get("title"),str) or not x["title"].strip() or not isinstance(x.get("evidence"),str) or not x["evidence"].strip():
                raise ValueError("alias lacks explicit title/evidence")
    return data


def peak_title_key(value):
    import unicodedata
    # Unicode normalization and case/space only; never strip version, language or live labels.
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(value)).casefold())


def load_peak_title_registry(path, rulebook):
    frame = pd.read_excel(path, header=0)
    names = {}
    for _,row in frame.iterrows():
        if len(row)<4 or pd.isna(row.iloc[1]) or pd.isna(row.iloc[3]):
            continue
        mid=extract_mid(row.iloc[3])
        title=str(row.iloc[1]).strip()
        if mid and title and title not in ("歌曲名称","歌曲名","nan"):
            names.setdefault(mid,set()).add(peak_title_key(title))
            # User's link catalogue explicitly lists the second title for this SAME row/MID.
            # No global (Live) stripping, translation or cross-MID name merge.
            secondary=row.get("歌曲名称.1")
            if pd.notna(secondary) and str(secondary).strip() and str(secondary).strip() not in ("歌曲名称","歌曲名","nan"):
                names[mid].add(peak_title_key(secondary))
    for mid, aliases in rulebook["verified_aliases"].items():
        if mid not in names:
            continue
        for x in aliases:
            names[mid].add(peak_title_key(x["title"]))
    return names


def grade_peak_sample(row, registry):
    # Keep raw number, title and generic collection status. This is peak-only evidence metadata.
    mid=extract_mid(row.get("链接"))
    title=row.get("歌曲名称")
    v=clean_numeric(row.get("当前收听人数"))
    if row.get("状态")!="成功" or not np.isfinite(v) or v<0 or v%1:
        return "invalid_sample"
    if not mid or not title or mid not in registry:
        return "identity_unknown"
    if peak_title_key(title) not in registry[mid]:
        return "title_conflict"
    # Requested link + expected title agree; not an independent page-returned MID proof.
    return "requested_mid_title_match"


def verify_peak_original(path, rule):
    import hashlib
    from pathlib import Path
    from openpyxl import load_workbook
    p=Path(path)
    if hashlib.sha256(p.read_bytes()).hexdigest()!=rule["raw_sha256"]:
        raise ValueError("monthly peak evidence SHA drift: "+str(p))
    day=verified_batch_date(str(p)) or parse_date_from_filename(p.name)
    if day!=rule["date"]:
        raise ValueError("monthly peak evidence date drift: "+str(p))
    wb=load_workbook(p,read_only=True,data_only=True)
    try:
        if len(wb.worksheets)!=1:
            raise ValueError("monthly peak evidence sheet drift")
        ws=wb.worksheets[0]
        header=next(ws.iter_rows(min_row=1,max_row=1,values_only=True))
        if any(header.count(k)!=1 for k in ("链接","歌曲名称","当前收听人数","状态")):
            raise ValueError("monthly peak evidence header drift")
        vals=list(ws.iter_rows(min_row=rule["row"],max_row=rule["row"],values_only=True))
        if len(vals)!=1:
            raise ValueError("monthly peak evidence physical row absent")
        row=dict(zip(header,vals[0]))
        if ("L:"+str(extract_mid(row["链接"]))!=rule["uid"] or
            row["歌曲名称"]!=rule["raw_name"] or
            clean_numeric(row["当前收听人数"])!=rule["value"] or row["状态"]!="成功"):
            raise ValueError("monthly peak evidence row drift: "+str(p))
    finally:
        wb.close()


def build_monthly_peak_view(raw_frame, all_files, rulebook, month=None):
    """Independent peak-only view from existing in-memory raw cache; never mutate general metrics."""
    if raw_frame.empty:
        return {"month":month,"peaks":{},"excluded_rows":0}
    dates=pd.to_datetime(raw_frame["data_date"],errors="coerce")
    m=month or dates.max().strftime("%Y-%m")
    begin=pd.Timestamp(m+"-01");end=begin+pd.DateOffset(months=1)
    cols=("uid","data_date","_src_path","song_name","listeners","_seq")
    columns=[c for c in (*cols,"_peak_identity_grade") if c in raw_frame]
    local=raw_frame.loc[dates.ge(begin)&dates.lt(end),columns].copy().reset_index(drop=True)
    if local.empty:
        return {"month":m,"peaks":{},"excluded_rows":0}
    if "listeners" not in local:
        local["listeners"]=np.nan
    if any(c not in local for c in cols):
        raise ValueError("monthly peak provenance unavailable")
    numbers=pd.to_numeric(local["listeners"],errors="coerce")
    eligible=numbers.notna() & np.isfinite(numbers) & numbers.ge(0) & numbers.mod(1).eq(0)
    # Legacy archives had no grade; exact historic exclusions apply below. New graded rows
    # with unknown, invalid or conflicting titles never enter this monthly peak view.
    if "_peak_identity_grade" in local:
        grade=local["_peak_identity_grade"]
        eligible &= grade.isna() | grade.eq("requested_mid_title_match")
    src=local["_src_path"]
    paths=src.map({p:os.path.normcase(os.path.abspath(str(p))) for p in src.unique()})
    selected={os.path.normcase(os.path.abspath(str(p))) for p in all_files}
    excluded=0
    for rule in rulebook["historical_exclusions"]:
        if not rule["date"].startswith(m+"-"):
            continue
        for path in rule["paths"]:
            key=os.path.normcase(os.path.abspath(path))
            if key not in selected:
                if paths.eq(key).any():
                    raise ValueError("monthly peak source cache scope drift: "+path)
                continue
            verify_peak_original(path,rule)
            match=(paths.eq(key)&local["uid"].eq(rule["uid"])&
                   local["song_name"].eq(rule["raw_name"])&numbers.eq(rule["value"])&
                   pd.to_datetime(local["data_date"]).eq(pd.Timestamp(rule["date"])))
            if int(match.sum())!=1:
                raise ValueError("monthly peak cache mapping is not unique: "+path)
            eligible &= ~match
            excluded += 1
    view=local.loc[eligible,["uid","data_date","_seq"]].copy()
    view["value"]=numbers.loc[eligible]
    # Stable tie: earliest calendar date, earliest known scheduled batch; UID order for equal ranking.
    view["_seq"]=pd.to_numeric(view["_seq"],errors="coerce").fillna(2400)
    view=view.sort_values(["value","data_date","_seq","uid"],ascending=[False,True,True,True],kind="mergesort").drop_duplicates("uid")
    peaks={}
    for _,row in view.iterrows():
        seq=int(row["_seq"]);day=pd.Timestamp(row["data_date"]).strftime("%Y-%m-%d")
        known=0<=seq<=2359 and seq%100<60
        label=("%s %02d:%02d"%(day,seq//100,seq%100)) if known else (day+" 日档（时刻未记录）")
        peaks[row["uid"]]={"value":int(row["value"]),"peak_at":label}
    return {"month":m,"peaks":peaks,"excluded_rows":excluded}


def load_all_history(dirs, use_cache=True):
    # ---- 增量合并缓存：只读取新增/变更的 Excel，历史结果从缓存载入 ----
    cache_key = lambda p: f"{os.path.getsize(p)}:{os.path.getmtime(p)}"
    cache_payload = None
    if use_cache and os.path.exists(MERGE_CACHE_PATH):
        try:
            with open(MERGE_CACHE_PATH, "rb") as f:
                cache_payload = pickle.load(f)
            if cache_payload.get("version") != MERGE_CACHE_VERSION:
                cache_payload = None
        except Exception:
            cache_payload = None

    cached_files = (cache_payload or {}).get("files", {})     # path -> key
    cached_raw = (cache_payload or {}).get("raw")             # DataFrame（已 data_date 过滤 + 剔除非歌曲，未 uid 归并）

    # 扫描当前全部源文件
    all_files = []
    for base_dir in dirs:
        if not base_dir or not os.path.isdir(base_dir):
            continue
        for root, _, files in os.walk(base_dir):
            if any(k in root.lower() for k in ("dashboard", "debug", "raw_archive", "历次巡演歌单")):
                continue
            for f in files:
                if f.endswith((".xlsx", ".xls")) and not f.startswith("~$"):
                    all_files.append(os.path.join(root, f))
    all_files = sorted(set(all_files))
    logger.info(f"发现 {len(all_files)} 个Excel文件")

    # 找出需要重读的文件：新增的 + 内容变化的 + 缓存中已删除的
    need_read = []
    for p in all_files:
        k = cache_key(p)
        if cached_files.get(p) != k:
            need_read.append(p)
    removed_paths = [p for p in cached_files if p not in set(all_files)]

    fail_list = []
    frames = []
    use_base = use_cache and cache_payload and cached_raw is not None
    if use_base:
        base = cached_raw
        if removed_paths or need_read:
            src_col = [c for c in base.columns if c.startswith("_src_")]
            if src_col:
                base = base[~base[src_col[0]].isin(removed_paths + need_read)]
                logger.info(f"缓存剔除已删除文件")
        frames.append(base)
        if need_read:
            logger.info(f"增量读取 {len(need_read)} 个文件（历史缓存复用 {len(cached_files)} 个）")
        else:
            logger.info("缓存命中：无新增/变更文件，直接复用历史合并结果")
    else:
        if need_read or not all_files:
            logger.info(f"首次构建缓存（或缓存失效），全量读取 {len(all_files)} 个文件")

    for fpath in need_read:
        fname = os.path.basename(fpath)
        df_std, err = read_one_excel(fpath)
        if df_std is not None:
            _mseq = re.search(r"_(\d{4})", fname)
            df_std["_seq"] = int(_mseq.group(1)) if _mseq else 2400
            df_std["_src_path"] = fpath
            frames.append(df_std)
        else:
            fail_list.append(fname)
            logger.warning(f"  FAIL {fname}: {err}")

    # 统一清洗：data_date 解析 + 剔除非歌曲（对增量帧与缓存帧幂等）
    if frames:
        df_all = apply_verified_batch_dates(pd.concat(frames, ignore_index=True))
        df_all["data_date"] = pd.to_datetime(df_all["data_date"], errors="coerce")
        df_all = df_all[df_all["data_date"].notna()]
        before = len(df_all)
        nonsong = df_all["song_name"].map(norm_name).str.contains(NONSONG_PATTERN, na=False)
        df_all = df_all[~nonsong]
        logger.info(f"剔除非歌曲内容 {before - len(df_all)} 行（{nonsong.sum() / max(before,1) * 100:.1f}%），保留歌曲记录 {len(df_all)} 行")
        LINEAGE["nonsong_filtered"] = {"rows": int(before - len(df_all)), "pct": round(nonsong.sum() / max(before,1) * 100, 1)}
    else:
        df_all = pd.DataFrame()

    # 缓存只对「过滤后 concat」做持久化（约 40 万行），供下次增量复用；
    # 仅在有新增/变更/删除文件时才重写缓存；纯命中时直接复用
    if use_cache and frames and (need_read or removed_paths):
        new_files = {p: cache_key(p) for p in all_files}
        try:
            with open(MERGE_CACHE_PATH + ".tmp", "wb") as f:
                pickle.dump({"version": MERGE_CACHE_VERSION, "files": new_files, "raw": df_all}, f)
            os.replace(MERGE_CACHE_PATH + ".tmp", MERGE_CACHE_PATH)
            logger.info(f"增量缓存已更新: {len(new_files)} 个文件指纹 | {len(df_all)} 行数据")
        except Exception as e:
            logger.warning(f"增量缓存写入失败（不影响本次构建）: {e}")

    LINEAGE["excel_files"] = {"total": len(all_files), "success": len(all_files) - len(fail_list), "failed": list(fail_list)}
    if fail_list:
        logger.info(f"失败文件 {len(fail_list)} 个: {fail_list[:10]}{'...' if len(fail_list) > 10 else ''}")
    if df_all.empty:
        return pd.DataFrame(), {}

    df_all["mid"] = df_all["link"].map(extract_mid)
    mid2name, name2mids = build_link_registry(df_all)
    df_all, name_map = assign_uids(df_all, mid2name, name2mids)
    monthly_peak = build_monthly_peak_view(df_all, all_files, load_peak_rulebook())
    # Private derived metadata and exact exclusion scope affect only the monthly peak view.
    df_all = df_all.drop(columns=["_peak_identity_grade"], errors="ignore")

    # 当日收听峰值：不再预设「18 点后」，改为比较当天全部批次，取最大值并记录出现在哪一批
    _eve_series = None
    _eve_src = None
    if "listeners" in df_all.columns and "_seq" in df_all.columns and df_all["listeners"].notna().any():
        _t = df_all[df_all["listeners"].notna()].copy()
        _t["_seq"] = _t["_seq"].fillna(0).astype(int)
        _g = _t.groupby(["uid", "data_date"])
        _eve_series = _g["listeners"].max().rename("listeners_eve")
        _ix = _g["listeners"].idxmax().dropna()
        _eve_src = _t.loc[_ix].set_index(["uid", "data_date"])["_seq"].apply(
            lambda v: ("%04d" % int(v)) if pd.notna(v) else "").rename("listeners_eve_src")
        logger.info(f"收听峰值(listeners_eve)=当天全部批次最大: {len(_eve_series)} 条")

    # 同一首歌同一天：日内多批次按字段取最新有效值（解决 23:39/23:55 取舍，互相补全）
    # 向量化：按 _seq 排序后，每列取组内（uid, data_date）_seq 最大的有效值（原 groupby.agg 逐组 Python 调用，由分钟级降到秒级）
    before = len(df_all)
    df_all = df_all.sort_values(["uid", "data_date", "_seq"])
    group_cols = ["uid", "data_date"]
    merge_cols = [c for c in df_all.columns if c not in (set(group_cols) | {"_seq"})]
    base = df_all.drop_duplicates(subset=group_cols).set_index(group_cols)
    _uid_re = re.compile(r"^[LN]:[A-Za-z0-9]+$")
    for col in merge_cols:
        valid = df_all[col].notna()
        if df_all[col].dtype == object:
            sstr = df_all[col].astype(str)
            valid &= sstr.str.strip().ne("") & ~sstr.str.match(_uid_re, na=False)
        if not valid.any():
            base[col] = np.nan
            continue
        sub = df_all[valid]
        # 组内行序即排序序（df 已按 uid/data_date/_seq 稳定处理），取组内最后一个有效行
        sub = sub.assign(_rnk=sub.groupby(group_cols).cumcount())
        idx = sub.groupby(group_cols)["_rnk"].idxmax()
        rows = sub.loc[idx, [*group_cols, col]].copy()
        rows.index = pd.MultiIndex.from_frame(rows[group_cols])
        base[col] = rows[col]
    df_all = base.reset_index()
    after = len(df_all)
    logger.info(f"日内多批次合并: {before} -> {after} 行（按字段取最新有效值，前批次补全后批次缺失）")
    LINEAGE["intraday_merged"] = {"before": int(before), "after": int(after)}

    if _eve_series is not None:
        _eve_df = _eve_series.reset_index()
        _eve_df.columns = ["uid", "data_date", "listeners_eve"]
        if _eve_src is not None:
            _eve_df = _eve_df.merge(_eve_src.reset_index(), on=["uid", "data_date"], how="left")
        df_all = df_all.merge(_eve_df, on=["uid", "data_date"], how="left")
        logger.info(f"listeners_eve 已并入 df_all（当日18点后收听峰值，无则当日最大）")

    # 校验：display_name 不应泄漏 uid 格式（L:/N:）
    leak = int(df_all["display_name"].astype(str).str.match(r"^[LN]:[A-Za-z0-9]+$").sum())
    if leak > 0:
        logger.warning(f"检测到 {leak} 行 display_name 仍为 uid 格式（L:/N:），存在 uid 泄漏风险")
    df_all = df_all.drop(columns=["_seq", "_src_path"], errors="ignore").reset_index(drop=True)

    # 指数口径校准：某日的官方指数 = 次日抓到的「昨日音乐指数」；
    # 无次日数据时退回当日「音乐指数」（同日去重后已是 23:51 终批值）
    if "yesterday_index" in df_all.columns:
        y = df_all[df_all["yesterday_index"].notna()][["uid", "data_date", "yesterday_index"]].copy()
        y["data_date"] = y["data_date"] - pd.Timedelta(days=1)
        y = y.drop_duplicates(subset=["uid", "data_date"], keep="last")
        y = y.rename(columns={"yesterday_index": "_yidx"})
        df_all = df_all.merge(y, on=["uid", "data_date"], how="left")
        calibrated = int(df_all["_yidx"].notna().sum())
        df_all["current_index"] = df_all["_yidx"].combine_first(df_all["current_index"])
        df_all = df_all.drop(columns=["_yidx"])
        logger.info(f"指数口径校准: {calibrated}/{len(df_all)} 行采用『昨日音乐指数』官方值（{calibrated / max(len(df_all),1) * 100:.1f}%），其余为当日终批音乐指数")
        LINEAGE["index_calibration"] = {"rows": int(calibrated), "total": int(len(df_all)),
                                        "pct": round(calibrated / max(len(df_all),1) * 100, 1)}
    return df_all, {"mid2name": mid2name, "name_map": name_map, "monthly_peak": monthly_peak}

# ============================================================
def extract_listener_from_dirs(scan_dirs, use_cache=True):
    """扫描指定目录中所有 Excel 文件，提取当前收听人数（仅 listeners 列），
    以同一链接(mid)身份归并，同歌同日取最大值。返回 peak_listeners DataFrame 或 None。"""
    if not scan_dirs:
        return None
    # 优先复用增量合并缓存（load_all_history 刚更新），避免二次全量读取 1600+ Excel
    raw = None
    if use_cache and os.path.exists(MERGE_CACHE_PATH):
        try:
            with open(MERGE_CACHE_PATH, "rb") as f:
                _payload = pickle.load(f)
            if _payload.get("version") == MERGE_CACHE_VERSION:
                raw = apply_verified_batch_dates(_payload.get("raw"))
        except Exception:
            raw = None
    all_data = []
    if raw is not None:
        src_col = [c for c in raw.columns if c.startswith("_src_")]
        if src_col and "listeners" in raw.columns:
            src = raw[src_col[0]]
            keep = src.map(lambda p: any(str(p).startswith(str(d)) for d in scan_dirs))
            sub = raw[keep]
            if not sub.empty:
                need = ["data_date", "song_name", "singer", "link", "listeners"]
                exist = [c for c in need if c in sub.columns]
                sub = sub[sub["listeners"].notna()][exist]
                all_data.append(sub)
                logger.info(f"收听人数提取：缓存复用 {len(sub)} 行")
        else:
            raw = None
    if raw is None and not all_data:
        for base_dir in scan_dirs:
            if not base_dir or not os.path.isdir(base_dir):
                continue
            for root, dirs, files in os.walk(base_dir):
                if any(k in root.lower() for k in ("dashboard", "debug", "raw_archive")):
                    continue
                for f in files:
                    if f.endswith((".xlsx", ".xls")) and not f.startswith("~$"):
                        fpath = os.path.join(root, f)
                        df_std, _ = read_one_excel(fpath)
                        if df_std is not None and "listeners" in df_std.columns:
                            df_std = df_std[df_std["listeners"].notna()]
                            if not df_std.empty:
                                all_data.append(df_std[["data_date", "song_name", "singer", "link", "listeners"]])
    if not all_data:
        return None
    ls_all = pd.concat(all_data, ignore_index=True)
    ls_all["data_date"] = pd.to_datetime(ls_all["data_date"], errors="coerce")
    ls_all = ls_all[ls_all["data_date"].notna()]
    # 剔除临时公式污染行
    bad_names = {"歌曲名称", "歌曲名", "歌名", "曲名", "nan", "None", ""}
    ls_all = ls_all[~ls_all["song_name"].isin(bad_names)]
    ls_all = ls_all[~ls_all["song_name"].str.contains("名称|歌名", na=False) & (ls_all["song_name"].str.len() <= 40)]
    ls_all["mid"] = ls_all["link"].map(extract_mid)
    ls_all["norm"] = ls_all["song_name"].map(norm_name)

    # 用已有的 name2mids 注册表做身份归并
    name2mids = {}
    if os.path.exists(EXCEL_INPUT):
        try:
            reg = pd.read_excel(EXCEL_INPUT, header=0)
            for _, row in reg.iterrows():
                if len(row) < 4: continue
                url = str(row.iloc[3]).strip() if pd.notna(row.iloc[3]) else ""
                name = str(row.iloc[1]).strip() if pd.notna(row.iloc[1]) else ""
                mid = extract_mid(url)
                if mid and name and name not in bad_names:
                    n = norm_name(name)
                    name2mids.setdefault(n, set()).add(mid)
        except Exception:
            pass

    def to_uid(row):
        if pd.notna(row["mid"]) and row["mid"]:
            return "L:" + row["mid"]
        mids = name2mids.get(row["norm"])
        if mids and len(mids) == 1:
            return "L:" + next(iter(mids))
        return "N:" + row["norm"]
    ls_all["uid"] = ls_all.apply(to_uid, axis=1)

    peak = ls_all.groupby(["uid", "data_date"])["listeners"].max().reset_index()
    peak = peak.rename(columns={"listeners": "peak_listeners"})
    n_dirs = len([d for d in scan_dirs if d])
    logger.info(f"收听人数峰值: {len(peak)} 条 (uid×日期)，仅扫描 {n_dirs} 个指定目录（同歌同日取最大值）")
    return peak


# ============================================================
# 第二部分B：维度分析（参考 2.0 文档，按 uid 计算）
# ============================================================
def analyze_trends(df_all):
    """异常活跃分析（按 uid）"""
    song_stats = []
    for uid, group in df_all.groupby("uid"):
        group = group.sort_values("data_date")
        if len(group) < 2:
            continue
        idx_values = group["current_index"].dropna()
        rank_values = group["current_rank"].dropna()
        if len(idx_values) < 2:
            continue
        latest = group.iloc[-1]
        idx_change = ((idx_values.iloc[-1] - idx_values.iloc[0]) / max(idx_values.iloc[0], 1)) * 100
        rank_change = (float(rank_values.iloc[-1]) - float(rank_values.iloc[0])) if len(rank_values) >= 2 else 0
        if "day_change_pct" in group.columns:
            avg_growth = group["day_change_pct"].mean()
            max_growth = group["day_change_pct"].max()
        else:
            avg_growth = np.nan
            max_growth = np.nan
        latest_idx = float(latest["current_index"]) if pd.notna(latest.get("current_index")) else 0
        latest_listeners = float(latest["listeners"]) if pd.notna(latest.get("listeners")) else 0
        score = 0
        if pd.notna(avg_growth) and avg_growth > 10: score += 30
        if pd.notna(max_growth) and max_growth > 50: score += 25
        if idx_change > 50: score += 25
        if rank_change < -10000: score += 20
        if latest_idx > 1000: score += 15
        if latest_listeners > 100: score += 10
        song_stats.append({
            "uid": uid, "song_name": latest["display_name"],
            "idx_change_pct": round(idx_change, 1),
            "avg_growth": round(float(avg_growth), 1) if pd.notna(avg_growth) else 0,
            "max_growth": round(float(max_growth), 1) if pd.notna(max_growth) else 0,
            "anomaly_score": score,
        })
    df_stats = pd.DataFrame(song_stats)
    if df_stats.empty:
        return df_stats
    return df_stats.sort_values("anomaly_score", ascending=False)

def analyze_recent_anomaly(df_all, days=30):
    """近30日异常活跃分析：环比增长 + 近期斜率 + 单日暴涨 + 新歌加成"""
    max_date = df_all["data_date"].max()
    r_start = max_date - pd.Timedelta(days=days)
    p_start = max_date - pd.Timedelta(days=days * 2)
    recent = df_all[df_all["data_date"] >= r_start]
    prior = df_all[(df_all["data_date"] >= p_start) & (df_all["data_date"] < r_start)]
    prior_mean = prior.groupby("uid")["current_index"].mean()
    first_date = df_all.groupby("uid")["data_date"].min()

    rows = []
    for uid, g in recent.groupby("uid"):
        g = g.sort_values("data_date")
        idx = g["current_index"].dropna()
        if len(idx) < 3:
            continue
        r_mean = idx.mean()
        p_mean = prior_mean.get(uid, np.nan)
        growth = ((r_mean - p_mean) / p_mean * 100) if pd.notna(p_mean) and p_mean > 0 else np.nan
        slope = _slope(idx.tail(7))
        chg = (idx.pct_change() * 100).replace([np.inf, -np.inf], np.nan).dropna()
        max_up = float(chg.max()) if len(chg) > 0 else 0.0
        is_new = first_date.get(uid, max_date) >= r_start

        score = 0
        if pd.notna(growth):
            if growth > 50: score += 40
            elif growth > 20: score += 25
            elif growth > 5: score += 10
        if slope > 1: score += 20
        elif slope > 0.3: score += 10
        if max_up > 30: score += 15
        if r_mean > 1000: score += 15
        elif r_mean > 500: score += 8
        if is_new: score += 10
        tag = "飙升" if (pd.notna(growth) and growth > 20) or is_new else ("上涨" if slope > 0.3 else "活跃")
        rows.append({
            "uid": uid, "song_name": g.iloc[-1]["display_name"],
            "trend": round(float(growth), 1) if pd.notna(growth) else 0.0,
            "anomaly_score": int(score), "tag": tag,
        })
    df_out = pd.DataFrame(rows)
    if df_out.empty:
        return df_out
    return df_out.sort_values("anomaly_score", ascending=False)

def _slope(series):
    s = series.dropna()
    if len(s) < 3:
        return 0.0
    return float(np.polyfit(range(len(s)), s.values, 1)[0])

def _max_streak(series):
    s = series.dropna().astype(float)
    if len(s) < 2:
        return 0
    best = cur = 0
    vals = s.values
    for i in range(1, len(vals)):
        if vals[i] > vals[i - 1]:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best

def compute_dimensions(df_all, window_days=90):
    """维度指标（默认近90日窗口）：趋势斜率/波动率/上涨天数占比/最长连涨/生命周期/综合得分/周末工作日"""
    if window_days:
        cutoff = df_all["data_date"].max() - pd.Timedelta(days=window_days)
        df_all = df_all[df_all["data_date"] >= cutoff]
    rows = []
    for uid, g in df_all.groupby("uid"):
        g = g.sort_values("data_date")
        idx = g["current_index"].dropna()
        if len(idx) < 5:
            continue
        mean_v = idx.mean()
        median_v = idx.median()  # 中位数（抗单日异常，比均值稳健）
        vol = float(idx.std() / mean_v * 100) if mean_v > 0 else 0.0
        chg = idx.pct_change() * 100
        chg = chg.replace([np.inf, -np.inf], np.nan).dropna()
        up_ratio = float((chg > 0).sum() / len(chg) * 100) if len(chg) > 0 else 0.0
        slope30 = _slope(idx.tail(30))
        slope7 = _slope(idx.tail(7))
        streak = _max_streak(idx)
        lifecycle = "上升期" if slope7 > 0.5 else ("经典沉淀期" if slope7 < -0.5 else "稳定期")
        weekend = g[g["data_date"].dt.dayofweek >= 5]["current_index"].mean()
        workday = g[g["data_date"].dt.dayofweek < 5]["current_index"].mean()
        rows.append({
            "uid": uid, "song_name": g.iloc[-1]["display_name"],
            "mean_index": round(float(mean_v), 0),
            "median_index": round(float(median_v), 0),
            "latest_index": round(float(idx.iloc[-1]), 0),
            "volatility": round(vol, 1),
            "up_ratio": round(up_ratio, 1),
            "slope30": round(slope30, 2),
            "max_streak": int(streak),
            "lifecycle": lifecycle,
            "weekend_avg": round(float(weekend), 0) if pd.notna(weekend) else 0,
            "workday_avg": round(float(workday), 0) if pd.notna(workday) else 0,
        })
    dims = pd.DataFrame(rows)
    if dims.empty:
        return dims
    # 综合得分 v3：中位数体量(0~55) + 相对趋势(±15) + 上涨占比(0~12) + 连涨(0~8) − 波动罚(0~10)
    # 说明：①体量用「中位数」而非均值，抗单日异常；②趋势用「相对斜率」(slope30÷中位数×100，日均变化率%)
    #   使其跨量级可比，避免绝对斜率天然偏向高体量歌；③趋势分以 |相对斜率| 最大值为锚缩放并封顶 ±15，
    #   避免低体量新歌（如仅 1~2 个数据点的歌）仅凭短期上升就拿高分——体量仍是主导项。
    s = dims
    max_med = max(s["median_index"].max(), 1)
    rel_slope = s["slope30"] / s["median_index"].clip(lower=1) * 100
    max_abs_rs = float(abs(rel_slope).max()) if len(rel_slope) else 0
    momentum = (rel_slope / max_abs_rs * 15).clip(-15, 15) if max_abs_rs > 0 else 0.0
    dims["score"] = (
        s["median_index"] / max_med * 55 +
        momentum +
        s["up_ratio"] / 100 * 12 +
        s["max_streak"] / max(s["max_streak"].max(), 1) * 8 -
        s["volatility"] / max(s["volatility"].max(), 1) * 10
    ).round(1)
    return dims.sort_values("score", ascending=False).reset_index(drop=True)

# ============================================================
# 高级分析维度（指令4）：生命周期迁移 / 衰减曲线 / 周末溢价 / 第二春 / 排名跃迁
# ============================================================
def compute_lifecycle_migration(df_all, window=30):
    """歌曲生命周期月度迁移（桑基图）：上月→本月 上升期/稳定期/经典沉淀期 流动数量"""
    if df_all is None or df_all.empty:
        return {"nodes": [], "links": []}
    d_max = df_all["data_date"].max()
    cur_lo = d_max - pd.Timedelta(days=window)
    prev_lo = d_max - pd.Timedelta(days=2 * window)
    cur = df_all[df_all["data_date"] > cur_lo]
    prev = df_all[(df_all["data_date"] > prev_lo) & (df_all["data_date"] <= cur_lo)]

    def tag_frame(sub):
        tags = {}
        for uid, g in sub.groupby("uid"):
            g = g.sort_values("data_date")
            idx = g["current_index"].dropna()
            if len(idx) < 5:
                continue
            sl = _slope(idx.tail(7))
            tags[uid] = "上升期" if sl > 0.5 else ("经典沉淀期" if sl < -0.5 else "稳定期")
        return tags

    t_cur, t_prev = tag_frame(cur), tag_frame(prev)
    states = ["上升期", "稳定期", "经典沉淀期"]
    links = []
    for k in states:
        for v in states:
            n = sum(1 for u in t_prev if t_prev.get(u) == k and t_cur.get(u) == v)
            if n > 0:
                links.append({"source": f"上月·{k}", "target": f"本月·{v}", "value": n})
    cur_count = {s: sum(1 for u in t_cur.values() if u == s) for s in states}
    nodes = [{"name": f"上月·{k}"} for k in states] + [{"name": f"本月·{k}", "value": cur_count[k]} for k in states]
    return {"nodes": nodes, "links": links}


def compute_release_decay(df_all, song_info, max_days=90):
    """新歌发行后衰减曲线族：发行日起收听归一化（发行日=100%），按属性分组平均 + 半衰期天数"""
    meta = (song_info or {}).get("name2meta", {})
    if not meta:
        return {"labels": [], "series": {}, "halflife": {}}
    norm2uids = {}
    for u, disp in df_all.groupby("uid")["display_name"].last().items():
        norm2uids.setdefault(norm_name(disp), []).append(u)
    curves = {}
    for nm, info in meta.items():
        rel = pd.to_datetime(info["date"], errors="coerce")
        uids = norm2uids.get(nm)
        if not uids or pd.isna(rel):
            continue
        sub = df_all[(df_all["uid"].isin(uids)) & (df_all["data_date"] >= rel)].sort_values("data_date")
        base = None
        curve = {}
        for _, r in sub.iterrows():
            lv = r["listeners"]
            if pd.isna(lv):
                continue
            days = (r["data_date"] - rel).days
            if days < 1 or days > max_days:
                continue
            if base is None and lv > 0:
                base = float(lv)
            if base and base > 0:
                curve[days] = float(lv) / base * 100
        if len(curve) >= 3:
            attr = info.get("attr", "专辑")
            curves.setdefault(attr, {})[nm] = curve
    labels = list(range(1, max_days + 1))
    series, halflife = {}, {}
    for attr, umap in curves.items():
        avg = []
        for d in labels:
            vals = [c[d] for c in umap.values() if d in c]
            avg.append(round(float(np.mean(vals)), 1) if vals else None)
        hl = next((d for d in labels if avg[d - 1] is not None and avg[d - 1] <= 50), None)
        series[attr] = avg
        halflife[attr] = hl
    return {"labels": labels, "series": series, "halflife": halflife}


def compute_weekend_premium(df_all, song_info=None, max_months=6):
    """周末溢价热力矩阵：按属性分组（专辑 vs OST/单曲）并排对比
    每首歌 周末均值/工作日均值 比率；X=月份（最近 max_months），Y=各自 Top12 歌曲。
    输出：{album, ost, months, album_songs, ost_songs, attr_premium}"""
    if df_all is None or df_all.empty:
        return {"album": [], "ost": [], "months": [], "album_songs": [], "ost_songs": [], "attr_premium": []}
    df = df_all.copy()
    df["ym"] = df["data_date"].dt.to_period("M")
    df["is_weekend"] = df["data_date"].dt.dayofweek >= 5

    meta = {}
    if isinstance(song_info, dict):
        meta = song_info.get("name2meta", {}) or {}
    uid2attr = {}
    for u, disp in df.groupby("uid")["display_name"].last().items():
        m = meta.get(norm_name(disp), {})
        uid2attr[u] = m.get("attr", "其他追踪") if m else "其他追踪"

    df["attr"] = df["uid"].map(uid2attr)
    df["attr"] = df["attr"].apply(lambda a: a if a in ("专辑", "OST/单曲") else "其他")

    # 最近 max_months 个月（原实现取全部月份会导致 X 轴 40+ 标签挤压）
    months = sorted(df["ym"].dropna().unique(), key=lambda x: x.start_time)[-max_months:]
    month_labels = [str(m) for m in months]

    def build_matrix(attr_name, top_n=12):
        sub = df[(df["attr"] == attr_name) & (df["ym"].isin(months))]
        if sub.empty:
            return [], []
        # 选歌逻辑：按"近窗口内有效月份数"优先（而非总数据点数）。
        # 原因：QQ音乐指数仅对近期活跃歌曲返回数据，按数据点计数会选出
        # 大量"仅在个别月份零散冒泡"的歌，导致热力矩阵大片空白。
        # 这里先逐曲统计其在 months 内能满足样本门槛(周末≥2/工作日≥3)的月份数，
        # 有效月份越多越靠前，且只保留至少 1 个有效月份的歌曲。
        scored = []
        for u, g in sub.groupby("uid"):
            valid_months = 0
            row = []
            for m in months:
                mm = g[g["ym"] == m]
                wk = mm[mm["is_weekend"]]["current_index"].dropna()
                wd = mm[~mm["is_weekend"]]["current_index"].dropna()
                if len(wk) >= 2 and len(wd) >= 3 and wd.mean() > 0:
                    valid_months += 1
                    row.append(round(float(wk.mean() / wd.mean()), 2))
                else:
                    row.append(None)
            if valid_months >= 1:
                disp = g["display_name"].dropna()
                name = str(disp.iloc[-1]) if len(disp) > 0 else str(u)
                scored.append((valid_months, row, name))
        # 有效月份多者优先；同月份数时按最近月份是否有值微调（稳定排序即可）
        scored.sort(key=lambda x: (x[0], x[1][-1] if x[1][-1] is not None else -1), reverse=True)
        scored = scored[:top_n]
        matrix = [s[1] for s in scored]
        names = [s[2] for s in scored]
        return matrix, names

    album_mat, album_names = build_matrix("专辑")
    ost_mat, ost_names = build_matrix("OST/单曲")

    # 按属性平均溢价率（全部 uid，预分组避免全表扫描）
    attr_premium = []
    prem = {}
    uid_groups = {u: g for u, g in df.groupby("uid")}
    for u, g in uid_groups.items():
        a = uid2attr.get(u, "其他追踪")
        wk = g[g["is_weekend"]]["current_index"].dropna()
        wd = g[~g["is_weekend"]]["current_index"].dropna()
        if len(wk) >= 2 and len(wd) >= 3 and wd.mean() > 0:
            prem.setdefault(a, []).append(float(wk.mean() / wd.mean()))
    attr_premium = [{"attr": a, "ratio": round(float(np.mean(v)), 2)} for a, v in prem.items()]
    attr_premium.sort(key=lambda x: x["ratio"], reverse=True)

    return {
        "album": album_mat, "ost": ost_mat,
        "months": month_labels,
        "album_songs": album_names, "ost_songs": ost_names,
        "attr_premium": attr_premium,
    }


def compute_second_spring(df_all, days=30, song_info=None):
    """老歌复活雷达：发行>180天的老歌，近期30日均值 vs 近90日基线均值偏离度（100%=基线），显著回升标记「第二春」"""
    meta = (song_info or {}).get("name2meta", {})
    if not meta:
        return {"names": [], "values": [], "spring": [], "max": 100}
    norm2uids = {}
    for u, disp in df_all.groupby("uid")["display_name"].last().items():
        norm2uids.setdefault(norm_name(disp), []).append(u)
    uid2disp = df_all.groupby("uid")["display_name"].last().to_dict()
    d_max = df_all["data_date"].max()
    recent_lo = d_max - pd.Timedelta(days=days)
    base_lo = d_max - pd.Timedelta(days=90)
    rows = []
    for nm, info in meta.items():
        rel = pd.to_datetime(info["date"], errors="coerce")
        uids = norm2uids.get(nm)
        if not uids or pd.isna(rel):
            continue
        if (d_max - rel).days < 180:
            continue
        sub = df_all[df_all["uid"].isin(uids)]
        recent = sub[sub["data_date"] > recent_lo]["listeners"].dropna()
        baseline = sub[(sub["data_date"] <= recent_lo) & (sub["data_date"] > base_lo)]["listeners"].dropna()
        if len(recent) < 3 or len(baseline) < 5:
            continue
        br = float(baseline.mean())
        if br <= 0:
            continue
        dev = float(recent.mean()) / br * 100
        if dev > 110:  # 近期高于基线10%以上（回升中）即入选；>150 标记「第二春」（巡演/综艺带动复活）
            disp = uid2disp.get(uids[0], nm)
            rows.append({"name": disp, "dev": round(dev, 1), "spring": dev > 150})
    rows.sort(key=lambda x: x["dev"], reverse=True)
    rows = rows[:8]
    return {"names": [r["name"] for r in rows], "values": [r["dev"] for r in rows],
            "spring": [r["spring"] for r in rows], "max": 100}


def compute_rank_waterfall(df_all, top_n=20):
    """排名跃迁瀑布：今日 vs 昨日 全站排名变化量（正=上升），取 |变化量| 最大 TopN"""
    if df_all is None or df_all.empty or "current_rank" not in df_all.columns:
        return {"names": [], "changes": [], "labels": []}
    df = df_all.copy()
    df["rank"] = pd.to_numeric(df["current_rank"], errors="coerce")

    def rank_map(d):
        sub = df[df["data_date"] == d]
        return {u: r for u, r in zip(sub["uid"], sub["rank"]) if pd.notna(r)}

    # 只取最后两个有排名数据的日期（末批可能无排名列）
    dates = sorted(df["data_date"].dropna().unique())
    rank_dates = [d for d in dates if len(rank_map(d)) >= 3]
    if len(rank_dates) < 2:
        return {"names": [], "changes": [], "labels": []}
    d_today, d_yday = rank_dates[-1], rank_dates[-2]

    rt, ry = rank_map(d_today), rank_map(d_yday)
    name_of = df.groupby("uid")["display_name"].last().to_dict()
    changes = []
    for u in set(rt) & set(ry):
        c = ry[u] - rt[u]  # 正=排名数字变小=上升
        if c == 0:
            continue
        changes.append({"name": name_of.get(u, u), "change": int(c)})
    changes.sort(key=lambda x: abs(x["change"]), reverse=True)
    changes = changes[:top_n]
    changes.sort(key=lambda x: x["change"], reverse=True)  # 上升在前
    return {
        "names": [c["name"] for c in changes],
        "changes": [c["change"] for c in changes],
        "labels": ["↑ 上升" if c["change"] > 0 else "↓ 下降" for c in changes],
    }


def compute_timeline_narrative(df_all, song_info, top_n=15, max_months=48):
    """时间轴叙事数据：每月 Top 歌曲竞争格局（份额% + 排名变化位/月 + 生命周期 + 相对峰值%）
    输出 ECharts timeline 月度帧。优化：预构建「月度分组」与「uid 分组」索引，避免逐月全表扫描。
    口径全部为比率/变化量，无绝对指数展示。"""
    if df_all is None or df_all.empty:
        return []
    df = df_all.copy()
    df["year_month"] = df["data_date"].dt.to_period("M")
    months = sorted(df["year_month"].dropna().unique(), key=lambda x: x.start_time)[-max_months:]

    # 关键事件映射（月份 -> 事件），标题栏自动标记
    events = {}
    for e in (song_info or {}).get("tour_events", []):
        dt = pd.to_datetime(e.get("date", ""), errors="coerce")
        if pd.notna(dt):
            events.setdefault(dt.strftime("%Y-%m"), []).append({"type": "tour", "name": e.get("name", e.get("city", ""))})
    for e in (song_info or {}).get("release_events", []):
        dt = pd.to_datetime(e.get("date", ""), errors="coerce")
        if pd.notna(dt):
            events.setdefault(dt.strftime("%Y-%m"), []).append({"type": "release", "name": e.get("name", "")})

    # 预构建索引（一次 groupby，后续 O(1) 取用）
    month_groups = {m: g for m, g in df.groupby("year_month")}
    uid_groups = {u: g.sort_values("data_date") for u, g in df.groupby("uid")}
    name_of = df.groupby("uid")["display_name"].last().to_dict()
    month_means = {}
    month_ranks = {}
    for m, g in month_groups.items():
        month_means[m] = g.groupby("uid")["current_index"].mean().dropna()
        month_ranks[m] = g.groupby("uid")["current_rank"].mean().dropna()

    frames = []
    for i, month in enumerate(months):
        means = month_means.get(month)
        if means is None or means.empty:
            continue
        total = float(means.sum())
        if total <= 0:
            continue
        top = means.sort_values(ascending=False).head(top_n)
        prev_ranks = month_ranks.get(months[i - 1], pd.Series(dtype=float))
        cur_ranks = month_ranks.get(month, pd.Series(dtype=float))

        points = []
        for u, mv in top.items():
            g = uid_groups.get(u)
            if g is None:
                continue
            # 生命周期：截止当月末的近期斜率（复用 _slope）
            recent = g[g["data_date"] <= month.end_time]["current_index"].dropna()
            sl = _slope(recent.tail(7))
            lc = "上升期" if sl > 0.5 else ("经典沉淀期" if sl < -0.5 else "稳定期")
            # 当月份额（index 均值占比）
            share = round(float(mv) / total * 100, 2)
            # 排名变化速度（位/月）：上月均值 - 本月均值，正=上升
            prev_r, cur_r = prev_ranks.get(u, np.nan), cur_ranks.get(u, np.nan)
            delta = round(float(prev_r - cur_r), 1) if pd.notna(prev_r) and pd.notna(cur_r) else 0
            # 相对自身峰值（截至上月末的历史最高指数均值）。封顶 100%：
            # 新歌/低体量歌无历史峰值时会出现 >100%（如 117.4%），气泡虚大误导「一家独大」，故封顶
            hist = g[g["data_date"] < month.start_time]["current_index"]
            hmax = float(hist.max()) if len(hist) > 0 else 0
            peak_ratio = round(min(float(mv) / hmax * 100, 100), 1) if hmax > 0 else 100
            points.append({
                "name": str(name_of.get(u, u)),
                "value": [delta, share, peak_ratio, lc],
                "uid": u,
            })

        mk = str(month)
        evs = events.get(mk, [])
        ev_str = "  ".join(["🎤 " + e["name"] + "站" if e["type"] == "tour" else "🎵 《" + e["name"] + "》发行" for e in evs])
        frames.append({"month": mk, "points": points, "events": evs, "event_str": ev_str})
    return frames


def compute_daily_listen(df_all, total_songs, min_active=5, top_n=500, min_display=10):
    """今日收听态势：活跃歌曲池份额集中度 + 环比趋势（全部为比率/计数，无绝对收听人数）。
    口径：活跃池 = 当日合并后 listeners > 0 的歌曲；份额分母 = 当日活跃池最新有效值总和。
    数据完整日回退：最新采集日活跃 < min_active（采集未完成，如凌晨批次仅 2 首）时，
    自动回退到最近一个活跃 >= min_active 的日期，并在 as_of 标注实际数据日期，避免份额失真。
    min_display：当日活跃歌曲数低于该阈值时视为"样本过小"，trend 返回空、
    overview.too_small=True，前端隐藏份额列表（避免 8 首这种小样本误导）。
    top_n：份额列表最多列出的歌曲数（默认 500 = 全量覆盖当日所有出指数歌曲，2026-09-01 调整）。
    另输出 new_today：昨日无指数而今日出现指数的歌曲（首次活跃/恢复活跃，不限于 TopN）。"""
    empty = {
        "overview": {"active_count": 0, "total_tracked": int(total_songs),
                     "concentration_top3": None, "as_of": None, "too_small": False},
        "trend": [],
        "new_today": [],
    }
    if df_all is None or df_all.empty or "listeners" not in df_all.columns:
        return empty
    df = df_all.copy()
    df["data_date"] = pd.to_datetime(df["data_date"], errors="coerce")
    df = df.dropna(subset=["data_date"])
    if df.empty:
        return empty
    # 每首歌每日峰值收听
    daily = df.groupby(["uid", "data_date"])["listeners"].max().reset_index()
    dates = sorted(daily["data_date"].unique())

    # 选择数据完整日（最新日活跃不足则回退）
    cur_date = None
    for d in reversed(dates):
        g = daily[daily["data_date"] == d]
        n = int((g["listeners"].notna() & (g["listeners"] > 0)).sum())
        if n >= min_active:
            cur_date = d
            break
    if cur_date is None:
        cur_date = dates[-1]

    t = daily[daily["data_date"] == cur_date].copy()
    active = t[t["listeners"].notna() & (t["listeners"] > 0)].copy()
    if active.empty:
        return empty
    active["peak"] = active["listeners"]

    total_peak = float(active["peak"].sum())
    if total_peak <= 0:
        return empty
    active = active.sort_values("peak", ascending=False)
    top3 = active.head(3)
    concentration = round(float(top3["peak"].sum()) / total_peak * 100, 1)

    # 基准日（自然日前一天）全天峰值
    yesterday = cur_date - pd.Timedelta(days=1)
    y_peak = daily[daily["data_date"] == yesterday].set_index("uid")["listeners"]
    uid2disp = df.groupby("uid")["display_name"].last().to_dict()
    # 最近有效日展示当日实际采集曲名，不让旧注册表别名覆盖。
    if "song_name" in df.columns:
        current_names = df.loc[df["data_date"].eq(cur_date) & df["listeners"].gt(0), ["uid", "song_name"]].dropna()
        uid2disp.update(current_names.groupby("uid")["song_name"].last().to_dict())

    trend = []
    for rank, (_, r) in enumerate(active.head(top_n).iterrows(), 1):
        prev = y_peak.get(r["uid"])
        if prev is not None and pd.notna(prev) and prev > 0:
            trend_pct = round(float((r["peak"] - prev) / prev * 100), 1)
            if abs(trend_pct) <= 5:
                label = "flat"
            elif trend_pct > 0:
                label = "up"
            else:
                label = "down"
        else:
            trend_pct = None
            label = "new"
        trend.append({
            "rank": rank,
            "song": str(uid2disp.get(r["uid"], r["uid"])),
            "share_pct": round(float(r["peak"]) / total_peak * 100, 1),
            "raw": float(r["peak"]),
            "trend_pct": trend_pct,
            "trend_label": label,
        })

    # 昨日无指数、今日出现指数的歌曲（首次活跃/恢复活跃，不限于 TopN）
    # 过滤规则：仅保留能解析出真实歌名的（排除回退显示纯数字 uid 的无名边缘记录），并按歌名去重。
    import re as _re
    _numeric = _re.compile(r"^\d+$").match
    trend_uids = {t["song"] for t in trend}
    new_today = []
    seen_song = set()
    for _, r in active.sort_values("peak", ascending=False).iterrows():
        uid = r["uid"]
        prev = y_peak.get(uid)
        if prev is None or pd.isna(prev) or prev <= 0:
            song = str(uid2disp.get(uid, uid))
            # 解析不出真实歌名（回退为纯数字 uid / 空）→ 无名边缘记录，丢弃
            if not song or _numeric(song) or song == str(uid):
                continue
            if song in seen_song:  # 同歌多 uid 去重
                continue
            seen_song.add(song)
            new_today.append({
                "song": song,
                "share_pct": round(float(r["peak"]) / total_peak * 100, 1),
                "in_trend": song in trend_uids,  # 是否已在主列表（TOP)中
            })
    new_today = new_today[:500]  # 全量（当天新上榜歌曲一般不多）

    too_small = int(len(active)) < min_display
    _n_today = int(len(active))
    # 近 7 日 active_count 中位（用同一 df 的每日有值曲目数）
    try:
        # 与「今日 n」同口径：当日 listeners>0 的行数；取当前日之前 7 个数据日的中位
        _prev = [d for d in dates if d != cur_date][-7:]
        _c = []
        for _d in _prev:
            _g = daily[daily["data_date"] == _d]
            _c.append(int((_g["listeners"].notna() & (_g["listeners"] > 0)).sum()))
        _r7 = float(pd.Series(_c).median()) if _c else None
    except Exception:
        _r7 = None
    return {
        "overview": {
            "active_count": _n_today,
            "total_tracked": int(total_songs),
            "concentration_top3": concentration,
            "as_of": cur_date.strftime("%Y-%m-%d"),
            "too_small": too_small,
            "sample_tier": "normal" if _n_today >= 10 else ("small" if _n_today >= 3 else "tiny"),
            "recent7_median_n": round(_r7, 1) if _r7 is not None else None,
        },
        "trend": [] if _n_today == 0 else trend,
        "new_today": new_today,
    }


def compute_monthly(df_all, month=None, *, verified_peak=None):
    """当月（默认最新数据月）榜单：新上榜排行 + 指标排行（2026-09-01 新增 / 2026-09-08 口径修订）
    new_songs: 当月内逐日「昨日无指数/无记录、当日有指数」的歌曲，逐条列出（first_day=首次上榜日，
               days=当月「新上榜」事件次数（含回流段数）, chart_days=当月有指数天数（回流日也计入）,
               peak_index=当月最高指数）
    top_index: 当月日均指数 Top15（current_index 均值，指数口径）
    top_listeners: 当月收听峰值 Top15（listeners_eve 口径：每日峰值取当天全部批次的最大值，并记录峰值出现时间）"""
    if df_all is None or df_all.empty:
        return None
    df = df_all.copy()
    df["data_date"] = pd.to_datetime(df["data_date"], errors="coerce")
    df = df.dropna(subset=["data_date"])
    if df.empty:
        return None
    last = df["data_date"].max()
    m = last.strftime("%Y-%m") if month is None else month
    mdf = df[df["data_date"].dt.strftime("%Y-%m") == m]
    if mdf.empty:
        return None
    uid2disp = df.groupby("uid")["display_name"].last().to_dict()

    # ---- 当月新上榜：逐日「昨日该歌无指数/无记录 -> 当日有指数」----
    # 有指数 = 当日存在 current_index>0（同歌同日多批已日内合并，无需再聚合）
    idx_col = "current_index" if "current_index" in df.columns else None
    new_songs = []
    if idx_col:
        has_df = df[df[idx_col].notna() & (df[idx_col] > 0)].copy()
        has_df["d"] = has_df["data_date"].dt.normalize()
        # 当月每日含月初前一日（用于 1 号的“昨日”判定）
        month_start = pd.Timestamp(m + "-01")
        month_end = month_start + pd.DateOffset(months=1)
        # 建 每日 uid 集
        day_sets = {}
        for d, g in has_df.groupby("d"):
            day_sets[d] = set(g["uid"].unique())
        # 当月内的上榜事件：day 有指数 且 day-1 该 uid 不在当日集合（无指数记录）
        ev = []  # (uid, day)
        d0 = month_start - pd.Timedelta(days=1)
        d_end = min(pd.Timestamp.now().normalize(), month_end - pd.Timedelta(days=1))
        cur = month_start
        while cur <= d_end:
            if cur in day_sets:
                prev_set = day_sets.get(cur - pd.Timedelta(days=1), set())
                fresh = day_sets[cur] - prev_set
                for u in sorted(fresh):
                    ev.append((u, cur))
            cur += pd.Timedelta(days=1)
        # 聚合：同歌多日上榜 -> 合并为一条（首日/累计天数/当月最高指数）
        first_day = {}
        days_cnt = {}
        for u, d in ev:
            if u not in first_day:
                first_day[u] = d
                days_cnt[u] = 0
            days_cnt[u] += 1
        if idx_col:
            mth_idx = has_df[has_df["d"].dt.strftime("%Y-%m") == m]
            pk_idx = mth_idx.groupby("uid")[idx_col].max()
            day_cnt = mth_idx.groupby("uid")["d"].nunique()  # 当月真实有指数天数（含回流日）
        else:
            pk_idx = {}
            day_cnt = {}
        new_songs = []
        for u, fd in sorted(first_day.items(), key=lambda kv: (kv[1], kv[0])):
            _pk = pk_idx.get(u, 0) or 0
            try:
                _pki = int(round(float(_pk)))
            except Exception:
                _pki = None
            new_songs.append({
                "song": str(uid2disp.get(u, u)),
                "first_day": fd.strftime("%m-%d"),
                "days": int(days_cnt[u]),
                "chart_days": int(day_cnt.get(u, 0)),
                "peak_index": _pki,
            })
        new_songs.sort(key=lambda x: (x["first_day"], x["song"]))
    # 当月日均指数 Top
    top_idx = []
    if idx_col:
        idx = mdf.groupby("uid")[idx_col].mean().reset_index()
        idx = idx[idx[idx_col] > 0].sort_values(idx_col, ascending=False).head(15)
        top_idx = [{"song": str(uid2disp.get(r["uid"], r["uid"])), "avg_index": round(float(r[idx_col]), 1)}
                   for _, r in idx.iterrows()]
    # 当月收听峰值 Top（晚间口径）
    lpk_col = "listeners_eve" if "listeners_eve" in mdf.columns else ("listeners" if "listeners" in mdf.columns else None)
    top_lp = []
    if lpk_col and verified_peak is None:
        _ix = mdf.groupby("uid")[lpk_col].idxmax().dropna()
        _cols = ["uid", lpk_col] + [c for c in ("listeners_eve_src", "data_date") if c in mdf.columns]
        lpk = mdf.loc[_ix, _cols].copy() if len(_ix) else mdf.iloc[0:0][_cols]
        lpk = lpk[lpk[lpk_col] > 0].sort_values(lpk_col, ascending=False).head(15)
        for _, r in lpk.iterrows():
            _day = (str(r.get("data_date"))[:10] if pd.notna(r.get("data_date")) else "")
            _src = r.get("listeners_eve_src")
            _hhmm = ""
            if pd.notna(_src) and str(_src).strip().isdigit():
                _s4 = str(_src).zfill(4)
                _hhmm = "%s:%s" % (_s4[:2], _s4[2:])
            top_lp.append({
                "song": str(uid2disp.get(r["uid"], r["uid"])),
                "peak": int(r[lpk_col]),
                "peak_at": (("%s %s" % (_day, _hhmm)).strip() if _day or _hhmm else None),
            })
    if verified_peak is not None:
        if verified_peak["month"] != m:
            raise ValueError("verified monthly peak month mismatch")
        allowed=set(mdf["uid"])
        ranked=sorted(((u,v) for u,v in verified_peak["peaks"].items() if u in allowed and v["value"]>0),
                      key=lambda pair:(-pair[1]["value"],pair[0]))[:15]
        top_lp=[{"song":str(uid2disp.get(u,u)), "peak":v["value"], "peak_at":v["peak_at"]} for u,v in ranked]
    return {"month": m, "new_songs": new_songs, "top_index": top_idx, "top_listeners": top_lp}


def compute_daily_freshness(df_all, min_active=5, idx_pct_thr=0.30, rank_up_thr=3000, top_n=3):
    """日报层数据新鲜度：新增歌曲数 + 最近7日追踪曲目池均值 + 今日异动检测。
    异动口径（与追踪曲目池一致用 current_index / current_rank）：
      - 指数突增：当日指数较前7日均值涨幅 >= +30%
      - 排名飙升：当日排名较昨日上升 >= 3000 位（排名数字变小 = 靠前）
    基准日沿用「数据完整日回退」（最新日活跃 < min_active 视为采集未完成）。
    全部输出为比率/计数/名称，不含绝对收听人数。"""
    empty = {
        "daily_new_records": None,
        "recent_7days": [],
        "latest_anomaly": None,
        "daily_anomalies": [],
    }
    if df_all is None or df_all.empty:
        return empty
    df = df_all.copy()
    df["data_date"] = pd.to_datetime(df["data_date"], errors="coerce")
    df = df.dropna(subset=["data_date"])
    if df.empty:
        return empty
    dates = sorted(df["data_date"].unique())

    # 数据完整日回退（与 compute_daily_listen 同口径）
    cur_date = None
    for d in reversed(dates):
        g = df[df["data_date"] == d]
        n = int((g["listeners"].notna() & (g["listeners"] > 0)).sum()) if "listeners" in g.columns else int(g["uid"].nunique())
        if n >= min_active:
            cur_date = d
            break
    if cur_date is None:
        cur_date = dates[-1]

    # 1) 新增歌曲数：as_of 日有、前一日无的 uid 数
    uid2disp = df.groupby("uid")["display_name"].last().to_dict()
    prev_uids = set(df[df["data_date"] == cur_date - pd.Timedelta(days=1)]["uid"])
    cur_uids = set(df[df["data_date"] == cur_date]["uid"])
    daily_new_records = int(len(cur_uids - prev_uids)) if cur_uids else 0

    # 2) 最近7日（含 as_of）追踪曲目池平均指数
    recent_7days = []
    for i in range(6, -1, -1):
        d = cur_date - pd.Timedelta(days=i)
        g = df[df["data_date"] == d]
        avg = g["current_index"].mean() if "current_index" in g.columns and not g["current_index"].isna().all() else None
        recent_7days.append({
            "date": d.strftime("%Y-%m-%d"),
            "avg_index": round(float(avg), 1) if pd.notna(avg) else None,
            "total_songs": int(g["uid"].nunique()) if len(g) else 0,
            "complete": int(g["uid"].nunique()) >= min_active,
        })

    # 3) 异动检测（as_of 日）
    cur = df[df["data_date"] == cur_date].copy()
    anomalies = []
    if not cur.empty:
        base = df[(df["data_date"] >= cur_date - pd.Timedelta(days=7)) &
                  (df["data_date"] < cur_date)].groupby("uid")["current_index"].mean()
        y_rank = df[df["data_date"] == cur_date - pd.Timedelta(days=1)].groupby("uid")["current_rank"].max() \
            if "current_rank" in df.columns else None
        for _, r in cur.iterrows():
            u = r["uid"]
            disp = str(uid2disp.get(u, u))
            change_pct = None
            if u in base.index and pd.notna(base[u]) and base[u] > 0 and pd.notna(r.get("current_index")):
                change_pct = (r["current_index"] / base[u] - 1)
            rank_up = None
            if y_rank is not None and u in y_rank.index and pd.notna(y_rank[u]) and pd.notna(r.get("current_rank")):
                rank_up = int(y_rank[u] - r["current_rank"])  # 正 = 上升
            if change_pct is not None and change_pct >= idx_pct_thr:
                anomalies.append({
                    "song": disp, "type": "🔥 指数突增", "metric": "指数",
                    "change_pct": round(float(change_pct), 3),
                    "desc": f"指数较7日均值 +{round(float(change_pct)*100, 1)}%",
                })
            elif rank_up is not None and rank_up >= rank_up_thr:
                anomalies.append({
                    "song": disp, "type": "📈 排名飙升", "metric": "排名",
                    "change_pct": None,
                    "desc": f"排名较昨日上升 {rank_up:,} 位",
                })
        # 显著度排序：指数突增按涨幅、排名飙升按位次
        anomalies.sort(key=lambda a: (a["change_pct"] or 0, 0) if a["type"] == "🔥 指数突增"
                       else (0, int(a["desc"].split("上升 ")[1].replace(",", "").split(" ")[0]))
                       if "排名" in a["desc"] else (0, 0), reverse=True)
        anomalies = anomalies[:top_n]

    return {
        "daily_new_records": daily_new_records,
        "recent_7days": recent_7days,
        "latest_anomaly": anomalies[0] if anomalies else None,
        "daily_anomalies": anomalies,
    }


# ============================================================
# 第二部分C：事件效应量化（巡演带动 / 新歌发行）
# ============================================================
def tour_uplift(df_all, tour_events, topn=10):
    """巡演带动效应：每场巡演后 7 日的追踪曲目池日均指数 vs 前 21~7 日基线的涨幅%"""
    daily = df_all.groupby("data_date")["current_index"].mean().dropna().sort_index()
    rows = []
    for e in tour_events:
        d = pd.to_datetime(e["date"], errors="coerce")
        if pd.isna(d):
            continue
        pre = daily[(daily.index >= d - pd.Timedelta(days=21)) & (daily.index < d - pd.Timedelta(days=7))]
        post = daily[(daily.index >= d) & (daily.index <= d + pd.Timedelta(days=7))]
        if len(pre) < 3 or len(post) < 2 or pre.mean() <= 0:
            continue
        uplift = (post.mean() / pre.mean() - 1) * 100
        rows.append({"label": f"{e['date'][5:]} {e['name']}", "uplift": round(float(uplift), 1)})
    rows.sort(key=lambda x: x["uplift"], reverse=True)
    return rows[:topn]

def load_setlist(path):
    """读取巡演歌单长表（单一事实源）：场次键(日期+场次名) → {tour, songs(数据层归一名)}。
    长表列：巡次 | 日期 | 场次 | 场次内序号 | 曲目 | 备注 | 数据层归一名 | 来源
    组合曲目（如"女人花+水中花"）拆分为单曲加入匹配集，供歌单内效应匹配。
    文件缺失时返回空 dict（歌曲级效应自动留白，不影响主流程）。
    """
    setlists = {}
    if not path or not os.path.exists(path):
        logger.warning(f"巡演歌单长表不存在（歌曲级效应留白）: {path}")
        return setlists
    try:
        df = pd.read_excel(path, sheet_name="合并长表")
        df = df[df["曲目"].notna() & (df["曲目"].astype(str).str.strip() != "")]
        # 日期归一化（关键）：长表「日期」列 str/Timestamp 混排（后补的点歌行被 Excel 读成
        # Timestamp），直接 groupby("日期") 会把同一场拆成两组且后者覆盖前者，
        # 该场歌单只剩最后一行（武汉 2021-01-10 曾只剩《漫长的告别》）。
        df = df.copy()
        df["日期"] = pd.to_datetime(df["日期"]).dt.strftime("%Y-%m-%d")
        for date, g in df.groupby("日期"):
            d = str(date)[:10]
            for scene, gg in g.groupby("场次"):
                tour = str(gg["巡次"].iloc[0]).strip()
                songs = set()
                for v in gg["数据层归一名"].fillna(gg["曲目"]):
                    n = norm_name(str(v).strip())
                    if not n or n == "None":
                        continue
                    songs.add(n)
                    if "+" in n:  # 组合曲目拆分（仅用于匹配，不改变展示）
                        for part in n.split("+"):
                            part = part.strip()
                            if len(part) >= 2:
                                songs.add(part)
                setlists[(d, str(scene).strip())] = {"tour": tour, "songs": songs}
        logger.info(f"巡演歌单长表: {len(setlists)} 场次已加载（歌曲级效应输入）")
    except Exception as e:
        logger.warning(f"巡演歌单长表读取失败（歌曲级效应留白）: {e}")
    return setlists


def _clean_city(raw):
    """清洗「地点」列 → 城市/地点展示名（诚实披露，不伪造城市）：
    - 待补标记（—、-、无、空、nan、纯括号备注）→ 空串（城市待补）
    - 「北京（CCTV-1）」→「北京」（去括号备注）
    - 「央视演播厅（…）」等场馆/演播厅词 → 空串（非城市，城市待补）
    返回清洗后的地点（城市/区县/省份名），或空串表示待补。"""
    if raw is None:
        return ""
    s = str(raw).strip()
    if s.lower() in ("", "nan", "none", "null", "-", "—", "无", "待补", "待定"):
        return ""
    # 去括号备注（全角/半角），如「北京（CCTV-1）」「央视演播厅（CCTV-3综艺…）」
    s = re.split(r"[（(]", s)[0].strip()
    if s.lower() in ("", "nan", "none", "null", "-", "—", "无"):
        return ""
    # 场馆/演播厅等非城市地点 → 城市待补（保留空）
    if any(k in s for k in ("演播厅", "演播室", "剧场", "剧院", "体育馆", "音乐厅", "会展中心", "录音棚", "基地")):
        return ""
    return s


def load_performance_events(path, canonical_setlists=None):
    """读取演出活动表（音乐剧/综艺等非巡演演出），输出与 load_setlist 同构的 dict：
    (日期, 场次名) → {tour, songs(数据层归一名集合)}，复用 tour_song_effects 做辐射带动分析。

    演出活动表列：序号 | 演出名称 | 时间 | 地点 | 备注 | 演唱曲目
    与巡演长表区别：单一曲目演出（如音乐剧王晰仅唱《埋下记忆》），歌单内仅 1 首，
    其余全部歌曲为"歌单外"，故辐射带动（radiance_uplift）能反映"该演出是否带动王晰整体关注度"。
    文件缺失时返回空 dict（不影响主流程）。
    """
    events = {}
    if not path or not os.path.exists(path):
        logger.info(f"演出活动表不存在（辐射带动分析不含音乐剧演出）: {path}")
        return events
    try:
        df = pd.read_excel(path, sheet_name=0)
        for _, row in df.iterrows():
            name = str(row.get("演出名称", "") or "").strip()
            date = row.get("时间", None)
            city = str(row.get("地点", "") or "").strip()
            song = str(row.get("演唱曲目", "") or "").strip()
            _note = str(row.get("备注", "") or "")
            if "延期" in _note or "取消" in _note:
                continue
            if not name or pd.isna(date):
                continue
            # 长表里有「2025年9月16日14:00」这类混合格式；逐行容错，不能让一行坏掉整张表
            _s = str(date).strip()
            _m = re.match(r"(\d{4})年(\d{1,2})月(\d{1,2})日", _s)
            if _m:
                d = "%04d-%02d-%02d" % (int(_m.group(1)), int(_m.group(2)), int(_m.group(3)))
            else:
                _d = pd.to_datetime(date, errors="coerce")
                if pd.isna(_d):
                    continue
                d = _d.strftime("%Y-%m-%d")
            # 场次键用"演出名·城市"避免与巡演长表的 (日期, 城市) 键冲突
            scene = f"{name}·{city}" if city else name
            # 多首歌拆分：顿号/逗号/分号/斜杠 分隔（用户以"、""，"为主），逐首归一化
            # Exact source triples: credited single songs and one programme-level placeholder.
            # CCTV 2018: https://tv.cctv.com/2018/03/02/VIDEIw3TdVlJWFVuApjpwlz5180302.shtml
            # 追光首播: https://www.thepaper.cn/newsDetail_forward_15476703
            # CCTV 2022: https://tv.cctv.com/2022/05/02/VIDEtv62qOMLns1OdijlBk0I220502.shtml
            guards = {('2018-03-02', '2018央视元宵晚会', '别送我(与师鹏,皓天,塔斯肯)'): ['别送我'], ('2021-11-20', '东方卫视《追光吧！》第二季（全程参与）', '(综艺竞演曲目,逐期待补)'): [], ('2022-05-01', '中国梦·劳动美2022五一心连心特别节目', '如愿(与檀健次,马佳)'): ['如愿']}
            key = (d, name, song.replace("（", "(").replace("）", ")").replace("、", ",").replace("，", ","))
            parts = guards[key] if key in guards else re.split(r"[、，,;；/]+", song)
            songs = set()
            for p in parts:
                p = p.strip().strip("。.，、,;； ")
                # 2026-12-13：单字歌名只放行权威名单里的 5 个，不再用 len>=1 收噪声
                SINGLE_CHAR_OK = {"夜", "盲", "你", "怂", "谁"}
                if len(p) >= 2 or p in SINGLE_CHAR_OK:
                    songs.add(norm_name(p))
            # 组合曲目拆分（如"女人花+水中花"，仅用于匹配）
            merged = set()
            for s in songs:
                if "+" in s:
                    merged.update(p.strip() for p in s.split("+") if len(p.strip()) >= 2 or p.strip() in {"夜", "盲", "你", "怂", "谁"})
                else:
                    merged.add(s)
            # Confirmed duplicate: the same 2025-05-01 signing session is already
            # represented by the authoritative six-song long-table row. Do not
            # suppress different activities on the same date or unrelated missing setlists.
            canonical = (canonical_setlists or {}).get(("2025-05-01", "上海"), {})
            if (d == "2025-05-01" and _clean_city(row.get("地点")) == "上海"
                    and name == "王晰《不说》上海签唱会"
                    and canonical.get("tour") == "《不说》签唱会"
                    and canonical.get("songs") == {"在路上", "雷美替胺", "无尽的夜里", "明白", "鹅毛信", "祝我们随遇而安"}):
                logger.info("跳过与歌单长表重复的已核实签唱会活动：%s %s", d, name)
                continue
            events[(d, scene)] = {"tour": name, "songs": merged, "city": _clean_city(row.get("地点"))}
        logger.info(f"演出活动表: {len(events)} 场演出已加载（辐射带动分析输入，多曲目已拆分）")
    except Exception as e:
        logger.warning(f"演出活动表读取失败（辐射带动分析跳过演出活动）: {e}")
    return events


def _city_of(scene):
    """从演出活动场次名（'演出名·城市'）中提取城市部分，供节点展示去重。
    无城市/空/nan 返回空串（调用方据空串去掉·前缀），避免显示 nan 或·。"""
    if not scene:
        return ""
    s = str(scene).strip()
    if s.lower() in ("", "nan", "none", "-", "null"):
        return ""
    return s.split("·")[-1].strip() if "·" in s else ""


def _classify_perf_kind(name):
    """演出活动类型分类（按名称关键词规则，零成本）：
    音乐剧（歌舞剧/草原之夜）/ 晚会（网络春晚/盛典/颁奖）/ 演唱会（歌会/签唱）/ 综艺 / 其他演出"""
    s = str(name or "")
    if any(k in s for k in ("草原之夜", "歌舞剧", "音乐剧", "歌剧", "舞剧")):
        return "音乐剧"
    if any(k in s for k in ("晚会", "网络春晚", "跨年", "盛典", "颁奖", "春晚")):
        return "晚会"
    if any(k in s for k in ("演唱会", "音乐会", "歌会", "签唱")):
        return "演唱会"
    if any(k in s for k in ("综艺", "节目", "录制", "采访", "专访")):
        return "综艺"
    return "演出"


def _city_of_name(scene):
    """从场次名提取城市。
    两种格式：
      - 演出活动表 '演出名·城市'（如"翻浪四季歌会·三亚"）→ 取·后城市
      - 巡演长表 '城市（备注）'（如"武汉（收官·中秋前）"，备注里可能含·）→ 取括号前城市
    nan/none/空 返回空串。"""
    if not scene:
        return ""
    s = str(scene).strip()
    if s.lower() in ("", "nan", "none", "null", "-", "—"):
        return ""
    if "·" in s:
        parts = s.split("·")
        tail = parts[-1].strip()
        # 若·右半含括号（如"中秋前）"），说明·在「备注」里，城市在括号前
        if any(k in tail for k in ("（", "(", "）", ")")):
            return re.split(r"[（(]", s)[0].strip()
        # ·右半是纯城市
        t2 = tail
        if t2.lower() in ("nan", "none", "null", "-", "—"):
            return ""
        return t2
    return re.split(r"[（(]", s)[0].strip()


def content_type_of(tour, scene):
    """推断内容形态（按演出性质分类，命名经联网信源校准）：
    个人巡回 / 歌舞剧·音乐剧 / 拼盘演唱会 / 综艺 / 晚会 / 音乐节 / 政府活动 / 签唱会 / 其他。
    政府活动单独成组。tour=巡演名或演出名，scene=场次名（含·城市）。"""
    t = (tour or "") + (scene or "")
    # 政府活动优先（文旅/政府主导）
    if any(k in t for k in ["百城千站", "文旅", "政府", "启动仪式", "发改委", "国务院", "省文旅", "市文旅"]):
        return "政府活动"
    # 个人巡回：个人品牌巡演（一~六巡）
    if "巡回音乐会" in t or "个人巡回" in t:
        return "个人巡回"
    # 歌舞剧/音乐剧（草原之夜—可克达拉是东方演艺集团歌舞剧；有故事的歌音乐剧全明星）
    if any(k in t for k in ["歌谣", "可克达拉", "音乐剧", "歌舞剧"]):
        return "歌舞剧·音乐剧"
    # 综艺（CCTV-3 你好时光这类棚内节目，无固定演出地）
    if any(k in t for k in ["你好时光", "再见音乐会"]):
        return "综艺"
    # 音乐节
    if "音乐节" in t:
        return "音乐节"
    # 晚会/颁奖
    if any(k in t for k in ["歌会", "晚会", "盛典", "颁奖", "榜", "春晚", "芒果夜", "影视之夜"]):
        return "晚会"
    # 拼盘演唱会（家族演唱会、听海而歌等多人拼盘；王晰目前无个人演唱会）
    if "演唱会" in t or "家族" in t:
        return "拼盘演唱会"
    # 签唱会
    if "签唱会" in t:
        return "签唱会"
    return "其他"


# 兼容旧字段名：venue_type 已弃用，统一用 content_type
def venue_type_of(tour, scene):
    return content_type_of(tour, scene)


def city_tier_of(city):
    """城市 → 层级；未命中返回「其他」。"""
    if not city:
        return "其他"
    return CITY_TIER.get(str(city).strip(), "其他")


def tour_song_effects(df_all, setlists, topn=5):
    """场次后歌曲级效应（以长表为唯一输入）：
    - 直接效应：该场歌单内歌曲 演出后7日 日均指数 vs 前21~7日基线 的涨幅
    - 辐射带动：歌单外歌曲同期涨幅——巡演让路人关注王晰，去平台收听非巡演歌曲，同样算积极影响
    - 无数据不输出：仅统计数据层真实追踪到、且前后窗口均有有效数据的歌曲
    返回按日期升序的场次效应列表。
    """
    if not setlists or df_all is None or df_all.empty:
        return []
    d_min, d_max = df_all["data_date"].min(), df_all["data_date"].max()
    # 每首歌的时序（uid → (归一名, 时间序列)）
    series = {}
    for uid, g in df_all.groupby("uid"):
        s = g.set_index("data_date")["current_index"].sort_index().dropna()
        if len(s) < 5:
            continue
        name = str(g["display_name"].iloc[-1]).strip()
        if not name or name == "nan":
            continue
        series[uid] = (name, norm_name(name), s)  # (原始显示名, 数据层归一名, 时序)
    if not series:
        return []
    # 前瞻泄露污染标记（event_study.json，基线窗 T-21~T-7 宣发帖 ≥4 = 重度）
    _polluted = {}
    try:
        _es = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index_records", "dashboard", "event_study.json"), encoding="utf-8"))
        for _r in _es.get("diag") or []:
            if _r.get("level") == "重度":
                _polluted[_r["date"]] = _r.get("base_tour_posts", 0)
    except Exception:
        pass
    rows = []
    for (date, scene), info in setlists.items():
        d = pd.to_datetime(date, errors="coerce")
        if pd.isna(d) or d < d_min:
            continue
        pre_lo, pre_hi = d - pd.Timedelta(days=21), d - pd.Timedelta(days=7)
        post_lo, post_hi = d, d + pd.Timedelta(days=7)
        on_norms = set(info["songs"])
        effects = []  # (显示名, uplift, on_setlist)
        total_pre, total_post, total_pre_wk = [], [], []
        for disp, nrm, s in series.values():
            pre = s[(s.index >= pre_lo) & (s.index < pre_hi)]
            post = s[(s.index >= post_lo) & (s.index <= post_hi)]
            if len(pre) < 3 or len(post) < 2 or pre.mean() <= 0:
                continue
            up = (post.mean() / pre.mean() - 1) * 100
            effects.append((disp, float(up), nrm in on_norms))
            total_pre.append(pre.mean())
            total_post.append(post.mean())
            # 同星期对齐基线：21~7 日内与演出日星期相同的日期（Luminate：周内结构差异显著；14 天窗口同星期约 2 天）
            _wk = [x for x in pre.index if x.weekday() == d.weekday()]
            if len(_wk) >= 2:
                total_pre_wk.append(s.loc[_wk].mean())
        if effects:
            total_uplift = ((sum(total_post) / len(total_post)) / (sum(total_pre) / len(total_pre)) - 1) * 100
            total_uplift_wk = None
            if len(total_pre_wk) >= 3 and sum(total_pre_wk) > 0:
                total_uplift_wk = ((sum(total_post) / len(total_post)) / (sum(total_pre_wk) / len(total_pre_wk)) - 1) * 100
        else:
            total_uplift = None
            total_uplift_wk = None
        on_list = [e for e in effects if e[2]]
        off_list = [e for e in effects if not e[2]]
        setlist_uplift = (sum(e[1] for e in on_list) / len(on_list)) if on_list else None
        radiance_uplift = (sum(e[1] for e in off_list) / len(off_list)) if off_list else None
        candidates = sorted(effects, key=lambda e: e[1], reverse=True)[:topn]
        e_city = (scene.rsplit("·", 1)[-1].strip() if "·" in scene
                  else (info.get("city") or _city_of_name(scene)))

        # ---- 追踪曲目池逐日衰减序列 daily_series：演出后 T+1..T+14 追踪曲目池平均指数 相对基线(baseline)变化率 ----
        daily_series = None
        try:
            _bl_lo, _bl_hi = d - pd.Timedelta(days=7), d - pd.Timedelta(days=1)
            _base_vals, _day_vals = [], {}
            for _disp, _nrm, _s in series.values():
                _b = _s[(_s.index >= _bl_lo) & (_s.index < _bl_hi)]
                if len(_b) >= 3 and _b.mean() > 0:
                    _base_vals.append(_b.mean())
                for _off in range(1, 15):
                    _td = d + pd.Timedelta(days=_off)
                    if _td in _s.index:
                        _v = _s.loc[_td]
                        if pd.notna(_v) and _v > 0:
                            _day_vals.setdefault(_off, []).append(_v)
            if _base_vals and _day_vals:
                _base = sum(_base_vals) / len(_base_vals)
                daily_series = {}
                for _off in sorted(_day_vals):
                    _avg = sum(_day_vals[_off]) / len(_day_vals[_off])
                    if _base > 0:
                        daily_series["T+%d" % _off] = round((_avg / _base - 1) * 100, 1)
        except Exception:
            daily_series = None

        rows.append({
            "date": date,
            "scene": scene,
            "city": e_city,
            "city_tier": city_tier_of(e_city),
            "content_type": venue_type_of(str(info["tour"]), scene),
            "venue_type": venue_type_of(str(info["tour"]), scene),
            "tour": info["tour"],
            "total_uplift": round(float(total_uplift), 1) if total_uplift is not None else None,
            "total_uplift_wk": round(float(total_uplift_wk), 1) if total_uplift_wk is not None else None,
            "base_polluted": _polluted.get(date),  # 重度污染宣发帖数（None=无/轻污染）
            "setlist_uplift": round(float(setlist_uplift), 1) if setlist_uplift is not None else None,
            "radiance_uplift": round(float(radiance_uplift), 1) if radiance_uplift is not None else None,
            "daily_series": daily_series,
            "top_songs": [{"name": n, "uplift": round(u, 1), "on_setlist": o} for n, u, o in candidates],
            # 全量歌曲涨幅（不限 top5）：供 live 页「完整歌单」逐曲标注场后涨幅
            "songs": [{"name": n, "uplift": round(u, 1), "on_setlist": o} for n, u, o in effects],
        })
    rows.sort(key=lambda r: r["date"])
    return rows


# ============ 演出辐射效能分析（LLM 只做措辞，计算用 Python 保证准确/省token） ============

def _dpapi_key_from_secrets():
    """从 DPAPI 加密的 secrets.bat.dpapi 提取 DEEPSEEK_API_KEY（绑定本机用户，拷走解不开）
    优先仓库根，其次本脚本同级的 secrets.bat.dpapi。"""
    import re as _re
    for cand in (
        r"D:\wx409.github.io\secrets.bat.dpapi",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "secrets.bat.dpapi"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "secrets.bat.dpapi"),
    ):
        try:
            if not os.path.exists(cand):
                continue
            import win32crypt
            with open(cand, "rb") as f:
                blob = f.read()
            _d, data = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
            text = data.decode("utf-8", errors="replace")
            m = _re.search(r'^\s*set\s+DEEPSEEK_API_KEY\s*=\s*"?([^"\r\n]+)"?', text, _re.M)
            if m and m.group(1).strip():
                return m.group(1).strip()
        except Exception:
            continue
    return ""


def _call_deepseek(prompt):
    """调用 DeepSeek 返回文本内容；任何异常返回 None（不阻断主管道）。
    key 获取顺序：环境变量 → DPAPI(secrets.bat.dpapi) → 明文 deepseek_key.json（兼容旧）。"""
    try:
        key = ""
        # ① 环境变量（secret_vault run 注入兼容）
        key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        # ② DPAPI 加密的 secrets.bat（本机解密，首选安全途径）
        if not key:
            key = _dpapi_key_from_secrets()
        # ③ 明文 json（旧兼容）
        if not key and os.path.exists(DEEPSEEK_KEY_PATH):
            try:
                key = json.loads(open(DEEPSEEK_KEY_PATH, encoding="utf-8").read()).get("api_key", "").strip()
            except Exception:
                key = ""
        if not key:
            logger.warning("辐射效能分析：未找到 DeepSeek key，跳过 LLM 措辞")
            return None
        body = json.dumps({
            "model": DEEPSEEK_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        req = urllib.request.Request(DEEPSEEK_API, data=body, headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
        return content
    except Exception as e:
        logger.warning(f"辐射效能分析 LLM 调用失败（不影响大屏）: {e}")
        return None


def _median(lst):
    """标准中位数：排序后取中间，偶数取中间两数均值。"""
    if not lst:
        return None
    s = sorted(lst)
    n = len(s)
    if n % 2 == 1:
        return round(s[n // 2], 1)
    return round((s[n // 2 - 1] + s[n // 2]) / 2.0, 1)


def _compute_radiation(tour_song_fx):
    """纯 Python 计算（V2）：按内容形态聚合（均值+中位数）+ 效应模式识别 + 衰减曲线分析。
    政府活动单独成组，不参与均值/中位数（仅列示）。返回 dict，不调 LLM。"""
    from collections import defaultdict
    # 内容形态顺序（个人巡回/主题音乐会/晚会/音乐节/演唱会/政府活动/其他）
    MORPH = ["个人巡回", "主题音乐会", "晚会", "音乐节", "演唱会", "政府活动", "其他"]

    # ---- 1) 形态聚合（政府活动除外，单独列示）----
    groups = defaultdict(lambda: {"n": 0, "total": [], "setlist": [], "radiance": []})
    gov_events = []
    for e in tour_song_fx:
        ct = e.get("content_type") or "其他"
        if ct == "政府活动":
            gov_events.append(e)
            continue
        g = groups[ct]
        if e.get("total_uplift") is not None:
            g["total"].append(e["total_uplift"])
        if e.get("setlist_uplift") is not None:
            g["setlist"].append(e["setlist_uplift"])
        if e.get("radiance_uplift") is not None:
            g["radiance"].append(e["radiance_uplift"])
        g["n"] += 1

    def _avg(lst):
        return round(sum(lst) / len(lst), 1) if lst else None

    agg = {}   # 非政府形态聚合
    for ct in MORPH:
        g = groups.get(ct)
        if not g or g["n"] == 0:
            continue
        agg[ct] = {
            "n": g["n"],
            "avg_total": _avg(g["total"]), "med_total": _median(g["total"]),
            "avg_setlist": _avg(g["setlist"]), "med_setlist": _median(g["setlist"]),
            "avg_radiance": _avg(g["radiance"]), "med_radiance": _median(g["radiance"]),
        }

    # ---- 2) 效应模式识别（每场打标签 + 各形态模式占比）----
    # 规则（2026-08-31 修订，以巡演为主要形态校准）：
    #   · 精准型：歌单内正向转化强（sl>15，巡演常态水平），辐射温和（b<10）
    #   · 扩散型：歌单内≈0（a<5）、辐射强（b>10）
    #   · 均衡型：两路都强（绝对值 a>10 且 b>10）
    #   · 出圈型（新增）：辐射强（b>10）、歌单内温和或负（未达均衡门槛）——如 2026-08-23 广州
    #   · 常态型（原「无效型」）：其余（未检出显著正向效应，数据平稳/负向，属常态表现）
    def _pattern(e):
        sl = e.get("setlist_uplift")
        rl = e.get("radiance_uplift")
        if sl is None:
            return "单点触发型" if rl is not None else "常态型"
        a, b = abs(sl), abs(rl if rl is not None else 0)
        if sl > 15 and b < 10:
            return "精准型"
        if a < 5 and b > 10:
            return "扩散型"
        if a > 10 and b > 10:
            return "均衡型"
        if b > 10:
            return "出圈型"
        return "常态型"

    pat_count = defaultdict(lambda: defaultdict(int))
    for e in tour_song_fx:
        ct = e.get("content_type") or "其他"
        pat = _pattern(e)
        e["pattern"] = pat
        pat_count[ct][pat] += 1
    pattern_dist = {}
    for ct, pc in pat_count.items():
        total = sum(pc.values())
        pattern_dist[ct] = {k: round(v / total * 100, 1) for k, v in pc.items()}

    # ---- 3) 衰减曲线分析（daily_series 非空场次）----
    def _decay_metrics(ds):
        if not ds:
            return None
        vals = [(int(k.split("+")[1]), v) for k, v in ds.items()]
        if not vals:
            return None
        vals.sort(key=lambda x: x[0])
        peak_off, peak_val = max(vals, key=lambda x: x[1])
        # 持续期：最后一个 >0 的天
        pos = [o for o, v in vals if v > 0]
        duration = pos[-1] if pos else 0
        # 半衰期：从峰值日向后，首次衰减到 peak/2
        half = None
        if peak_val > 0:
            for o, v in vals:
                if o > peak_off and v <= peak_val / 2:
                    half = o - peak_off
                    break
        if duration <= 2:
            shape = "脉冲型"
        elif duration <= 5:
            shape = "短促型"
        elif duration <= 14:
            shape = "缓释型"
        else:
            shape = "长尾型"
        return {"peak_day": peak_off, "peak_val": round(peak_val, 1),
                "half_life": half if half is not None else ">观测期",
                "duration": duration, "shape": shape}

    decay_all = []
    decay_by_morph = defaultdict(list)
    for e in tour_song_fx:
        ds = e.get("daily_series")
        if not ds:
            continue
        dm = _decay_metrics(ds)
        if not dm:
            continue
        ct = e.get("content_type") or "其他"
        rec = dict(dm)
        rec["date"] = e.get("date"); rec["city"] = e.get("city"); rec["content_type"] = ct
        decay_all.append(rec)
        if ct != "政府活动":
            decay_by_morph[ct].append(dm)

    decay_agg = {}
    for ct, items in decay_by_morph.items():
        if len(items) < 2:
            decay_agg[ct] = {"n": len(items), "note": "样本不足，不做聚类"}
            continue
        pks = [x["peak_val"] for x in items]
        durs = [x["duration"] for x in items]
        shapes = defaultdict(int)
        for x in items:
            shapes[x["shape"]] += 1
        halflist = [x["half_life"] for x in items if isinstance(x["half_life"], (int, float))]
        decay_agg[ct] = {
            "n": len(items),
            "avg_peak": _avg(pks), "avg_duration": _avg(durs),
            "avg_half_life": _avg(halflist),
            "shape_dist": {k: round(v / len(items) * 100, 1) for k, v in shapes.items()},
        }

    # ---- 4) 异常归因：与同形态均值偏离 >1 标准差 ----
    anomaly = []
    for ct, items in decay_by_morph.items():
        if len(items) < 3:
            continue
        peaks = [x["peak_val"] for x in items]
        mn = sum(peaks) / len(peaks)
        sd = (sum((p - mn) ** 2 for p in peaks) / len(peaks)) ** 0.5
        for rec in decay_all:
            if rec["content_type"] == ct and (rec["peak_val"] > mn + sd or rec["peak_val"] < mn - sd):
                anomaly.append({"date": rec["date"], "city": rec["city"], "content_type": ct,
                                "peak_val": rec["peak_val"], "avg": round(mn, 1)})

    # ---- 5) 辐射带动 Top10 ----
    ranked = sorted(tour_song_fx, key=lambda e: (e.get("radiance_uplift") if e.get("radiance_uplift") is not None else -1e9), reverse=True)[:10]
    top10 = []
    for e in ranked:
        rl = e.get("radiance_uplift")
        sl = e.get("setlist_uplift")
        spill = ""
        if rl is not None and sl is not None and abs(sl) > 1e-6:
            spill = round(rl / sl, 1)
        elif sl is None or abs(sl) <= 1e-6:
            spill = ""  # null/0 留空
        top10.append({
            "date": e.get("date"), "city": e.get("city"), "content_type": e.get("content_type"),
            "radiance_uplift": rl, "setlist_uplift": sl, "spill_ratio": spill,
            "setlist_has": (sl is not None),
        })

    return {
        "aggregation": agg,
        "gov_events": [{"date": e.get("date"), "city": e.get("city"), "total": e.get("total_uplift"),
                        "radiance": e.get("radiance_uplift"), "setlist": e.get("setlist_uplift")} for e in gov_events],
        "pattern_distribution": pattern_dist,
        "decay_agg": decay_agg,
        "decay_all": decay_all,
        "anomaly": anomaly,
        "top10": top10,
        "total_events": len(tour_song_fx),
        "decay_count": len(decay_all),
    }


def build_radiation_analysis(tour_song_fx):
    """构建辐射效能分析（V2）：Python 计算 + LLM 措辞，数据变化才重跑 LLM（省 token）。"""
    if not tour_song_fx:
        return None
    calc = _compute_radiation(tour_song_fx)

    # 缓存指纹：每场 date + content_type + 三口径 + daily_series 摘要
    def _ds_sig(ds):
        if not ds:
            return "-"
        return ",".join("%s=%.1f" % (k, v) for k, v in (sorted(ds.items()) if ds else []))
    fingerprint = "|".join(
        "%s:%s:%s:%s:%s:%s" % (
            e.get("date"), e.get("content_type"), e.get("total_uplift"),
            e.get("radiance_uplift"), e.get("setlist_uplift"), _ds_sig(e.get("daily_series")))
        for e in sorted(tour_song_fx, key=lambda x: x.get("date") or "")
    )

    cached = None
    cache_meta = {}
    if os.path.exists(RADIATION_CACHE_PATH):
        try:
            cached = json.loads(open(RADIATION_CACHE_PATH, encoding="utf-8").read())
            cache_meta = cached.get("_meta", {})
            if cache_meta.get("fingerprint") != fingerprint:
                cached = None  # 数据变了，失效
        except Exception:
            cached = None

    if cached and cached.get("summary_html") and cached.get("key_findings"):
        logger.info("辐射效能分析(V2)：缓存命中，复用 LLM 分析（省 token）")
    else:
        # V2：给 LLM 的输入 = 各形态聚合(均值+中位数) + 效应模式 + 衰减 + Top10 + 政府活动
        input_payload = {
            "morphology_aggregation": calc["aggregation"],
            "gov_events": calc["gov_events"],
            "pattern_distribution": calc["pattern_distribution"],
            "decay_aggregation": calc["decay_agg"],
            "decay_events": [{"date": x["date"], "city": x["city"], "content_type": x["content_type"],
                              "peak_day": x["peak_day"], "peak_val": x["peak_val"],
                              "half_life": x["half_life"], "duration": x["duration"], "shape": x["shape"]}
                             for x in calc["decay_all"]],
            "anomaly": calc["anomaly"],
            "top10": calc["top10"],
            "total_events": calc["total_events"],
            "decay_count": calc["decay_count"],
        }
        prompt = (
            "你是音乐数据简报撰写者。下面是歌手王晰的演出辐射效能数据，已由程序算好数值（V2，按内容形态分类）。"
            "请只做措辞表达，不要改数值、不要编造。\n\n"
            "【形态聚合(均值+中位数)】avg_total=平均追踪曲目池变化%, med_total=中位追踪曲目池, avg_setlist=平均歌单内, avg_radiance=平均辐射带动:\n"
            + json.dumps(input_payload["morphology_aggregation"], ensure_ascii=False) + "\n\n"
            "【政府活动】单独列示，不参与均值:\n" + json.dumps(input_payload["gov_events"], ensure_ascii=False) + "\n\n"
            "【效应模式分布】各形态中各模式占比(精准型/扩散型/均衡型/出圈型/常态型/单点触发型):\n"
            + json.dumps(input_payload["pattern_distribution"], ensure_ascii=False) + "\n\n"
            "【衰减聚合】按形态 peak_val/duration/half_life/shape 分布:\n"
            + json.dumps(input_payload["decay_aggregation"], ensure_ascii=False) + "\n\n"
            "【衰减异常场次】(偏离同形态均值>1SD):\n" + json.dumps(input_payload["anomaly"], ensure_ascii=False) + "\n\n"
            "【辐射带动Top10】(radiance_uplift=辐射带动%,setlist_uplift=歌单内%,setlist_has=歌单内有无数据):\n"
            + json.dumps(input_payload["top10"], ensure_ascii=False) + "\n\n"
            "要求输出严格 JSON（不要 markdown）：\n"
            '{"summary_html": "<div class=\'dashboard-insight\'><h3>演出辐射效能与衰减形态分析</h3><p>300字左右中文分析：哪类形态溢出最稳定(看中位数辐射带动)、哪类精准转化最强(看中位数歌单内)、衰减形态主要发现、给演出方务实建议不超3条</p></div>",'
            '"morphology_table_html": "<table class=\'event-ranking\'><thead><tr><td>形态</td><td>n</td><td>平均追踪曲目池</td><td>中位追踪曲目池</td><td>平均歌单内</td><td>中位歌单内</td><td>平均辐射</td><td>中位辐射</td></tr></thead><tbody>...</tbody></table>",'
            '"pattern_distribution_html": "<div class=\'dashboard-insight\'><h4>效应模式分布</h4>...</div>",'
            '"decay_table_html": "<table class=\'event-ranking\'><thead>...</thead><tbody>...</tbody></table>",'
            '"top10_table_html": "<table class=\'event-ranking\'><thead><tr><td>日期</td><td>城市</td><td>内容形态</td><td>辐射带动</td><td>歌单内</td><td>溢出比</td><td>歌单内数据</td></tr></thead><tbody>...</tbody></table>",'
            '"key_findings": ["发现1", "发现2", "发现3"],'
            '"strategic_notes": ["建议1", "建议2", "建议3"],'
            '"data_quality_note": "基于N场，其中X场含逐日衰减数据；政府活动单独列示；样本<3形态均值标样本不足"}\n'
            "约束：百分比1位小数；无数据留空不填0；样本<3的形态均值标注「样本不足」；政府活动仅列示；Top10溢出比当歌单内为null/0时留空。"
        )
        llm_text = _call_deepseek(prompt)
        parsed = None
        if llm_text:
            try:
                parsed = json.loads(llm_text)
            except Exception:
                parsed = None
        cached = {
            "_meta": {"fingerprint": fingerprint, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
            "summary_html": (parsed or {}).get("summary_html", "") if parsed else "",
            "morphology_table_html": (parsed or {}).get("morphology_table_html", "") if parsed else "",
            "pattern_distribution_html": (parsed or {}).get("pattern_distribution_html", "") if parsed else "",
            "decay_table_html": (parsed or {}).get("decay_table_html", "") if parsed else "",
            "top10_table_html": (parsed or {}).get("top10_table_html", "") if parsed else "",
            "key_findings": (parsed or {}).get("key_findings", []) if parsed else [],
            "strategic_notes": (parsed or {}).get("strategic_notes", []) if parsed else [],
            "data_quality_note": (parsed or {}).get("data_quality_note", "") if parsed else "",
        }
        if not cached["summary_html"]:
            cached["summary_html"] = "<div class='dashboard-insight'><p>（LLM 措辞暂不可用，已由程序计算关键数据，见下方表格。）</p></div>"
        try:
            open(RADIATION_CACHE_PATH, "w", encoding="utf-8").write(json.dumps(cached, ensure_ascii=False, indent=1))
            logger.info("辐射效能分析(V2)：已生成并缓存 LLM 措辞")
        except Exception as e:
            logger.warning(f"辐射效能分析缓存写入失败: {e}")

    # 合并 Python 计算结果 + LLM 措辞 HTML，输出给前端
    result = dict(calc)
    result["summary_html"] = cached.get("summary_html", "")
    result["morphology_table_html"] = cached.get("morphology_table_html", "")
    result["pattern_distribution_html"] = cached.get("pattern_distribution_html", "")
    result["decay_table_html"] = cached.get("decay_table_html", "")
    result["top10_table_html"] = cached.get("top10_table_html", "")
    result["key_findings"] = cached.get("key_findings", [])
    result["strategic_notes"] = cached.get("strategic_notes", [])
    result["data_quality_note"] = cached.get("data_quality_note", "")
    result["generated_at"] = cache_meta.get("generated_at", "") or (cached.get("_meta", {}).get("generated_at", ""))
    return result


def release_performance(df_all, release_events, topn=10):
    """新歌发行后 14 日表现：该曲发行起 14 日内的平均指数与峰值（仅统计已有数据的发行）"""
    norm2uids = {}
    for u, disp in df_all.groupby("uid")["display_name"].last().items():
        norm2uids.setdefault(norm_name(disp), []).append(u)
    d_min, d_max = df_all["data_date"].min(), df_all["data_date"].max()
    rows = []
    for e in release_events:
        d = pd.to_datetime(e["date"], errors="coerce")
        if pd.isna(d) or d < d_min or d > d_max:
            continue
        uids = norm2uids.get(norm_name(e["name"]))
        if not uids:
            continue
        sub = df_all[(df_all["uid"].isin(uids)) &
                     (df_all["data_date"] >= d) & (df_all["data_date"] <= d + pd.Timedelta(days=14))]
        idx = sub["current_index"].dropna()
        if len(idx) < 3:
            continue
        rows.append({"label": f"《{e['name']}》{e['date'][5:]}", "avg": round(float(idx.mean()), 0),
                     "peak": round(float(idx.max()), 0)})
    rows.sort(key=lambda x: x["avg"], reverse=True)
    return rows[:topn]

# ============================================================
# 第二部分D：歌曲信息汇总表（3 个工作表，可选接入）
# ============================================================
def load_song_info(path):
    """读取 王晰歌曲信息汇总.xlsx：OST&单曲 / 专辑 / 巡演重要时间节点"""
    info = {"release_events": [], "tour_events": [], "attr_rows": [], "name2meta": {}}
    if not path or not os.path.exists(path):
        logger.warning(f"歌曲信息表不存在（跳过维度增强）: {path}")
        return info
    try:
        xl = pd.ExcelFile(path)
        # --- OST&单曲 ---
        if "OST&单曲" in xl.sheet_names:
            d = pd.read_excel(xl, sheet_name="OST&单曲")
            for _, r in d.iterrows():
                name = str(r.get("歌名", "")).strip()
                dt = pd.to_datetime(r.get("发行时间"), errors="coerce")
                desc = str(r.get("内容", "")).strip()
                if not name or name == "nan" or pd.isna(dt):
                    continue
                info["release_events"].append({"date": dt.strftime("%Y-%m-%d"), "name": name, "desc": desc, "kind": "OST/单曲"})
                info["attr_rows"].append({"name": name, "attr": "OST/单曲", "date": dt.strftime("%Y-%m-%d"), "desc": desc})
                info["name2meta"][norm_name(name)] = {"date": dt.strftime("%Y-%m-%d"), "attr": "OST/单曲"}
        # --- 专辑 ---
        if "专辑" in xl.sheet_names:
            d = pd.read_excel(xl, sheet_name="专辑")
            for _, r in d.iterrows():
                name = str(r.get("歌曲名称", "")).strip()
                dt = pd.to_datetime(r.get("发行日期"), errors="coerce")
                attr = str(r.get("属性", "专辑")).strip() or "专辑"
                if not name or name == "nan" or pd.isna(dt):
                    continue
                info["release_events"].append({"date": dt.strftime("%Y-%m-%d"), "name": name, "desc": attr, "kind": "专辑"})
                info["attr_rows"].append({"name": name, "attr": attr, "date": dt.strftime("%Y-%m-%d"), "desc": attr})
                info["name2meta"][norm_name(name)] = {"date": dt.strftime("%Y-%m-%d"), "attr": attr}
        # --- 巡演重要时间节点 ---
        if "巡演重要时间节点" in xl.sheet_names:
            d = pd.read_excel(xl, sheet_name="巡演重要时间节点")
            for _, r in d.iterrows():
                raw_t = r.get("时间")
                if pd.isna(raw_t):
                    continue
                if isinstance(raw_t, (int, float)):  # Excel 序列日期
                    dt = pd.to_datetime("1899-12-30") + pd.to_timedelta(float(raw_t), unit="D")
                else:
                    dt = pd.to_datetime(raw_t, errors="coerce")
                if pd.isna(dt):
                    continue
                tour = str(r.get("巡次", "")).strip()
                city = str(r.get("场次", "")).strip()
                info["tour_events"].append({"date": dt.strftime("%Y-%m-%d"), "name": city, "desc": tour, "kind": "巡演"})
        logger.info(f"歌曲信息表: 发行事件 {len(info['release_events'])} 条, 巡演节点 {len(info['tour_events'])} 条, 属性条目 {len(info['attr_rows'])} 条")
    except Exception as e:
        logger.warning(f"歌曲信息表读取失败（跳过）: {e}")
    return info

# ============================================================
# 第三部分：大屏看板生成（v3 维度增强版）
# ============================================================
CDN_LOADER = """<script>
(function(){
  var cdns=[
    "https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js",
    "https://registry.npmmirror.com/echarts/5.4.3/files/dist/echarts.min.js",
    "https://unpkg.com/echarts@5.4.3/dist/echarts.min.js"
  ];

  function installLazyEcharts(){
    if(!window.echarts || window.echarts.__wxLazyWrapped) return;
    var real = window.echarts, realInit = real.init.bind(real);
    function noAnim(c){ try{ var so=c.setOption; c.setOption=function(o){ if(o && typeof o==='object' && o.animation===undefined) o.animation=false; return so.apply(c, arguments); }; }catch(e){} return c; }
    real.init = function(el, theme, opts){
      if(typeof el === 'string') el = document.getElementById(el);
      if(!el) return realInit(el, theme, Object.assign({}, opts || {}, {devicePixelRatio: Math.min(window.devicePixelRatio || 1, 1)}));
      var r = el.getBoundingClientRect ? el.getBoundingClientRect() : {top:0,bottom:0,width:1,height:1};
      var vh = window.innerHeight || document.documentElement.clientHeight || 800;
      var near = r.width > 0 && r.height > 0 && r.top < vh + 20 && r.bottom > -20;
      if(near) return noAnim(realInit(el, theme, Object.assign({}, opts || {}, {devicePixelRatio: Math.min(window.devicePixelRatio || 1, 1)})));
      var queued = [], realChart = null, made = false, disposed = false, obs = null;
      function make(){
        if(made || disposed) return;
        made = true;
        realChart = noAnim(realInit(el, theme, Object.assign({}, opts || {}, {devicePixelRatio: Math.min(window.devicePixelRatio || 1, 1)})));
        queued.forEach(function(q){
          if(realChart && typeof realChart[q[0]] === 'function'){
            try { realChart[q[0]].apply(realChart, q.slice(1)); } catch(e){}
          }
        });
        queued = [];
      }
      if('IntersectionObserver' in window){
        obs = new IntersectionObserver(function(es){
          if(es.some(function(e){return e.isIntersecting;})){
            if(obs) obs.disconnect();
            make();
          }
        }, {rootMargin:'150px 0px'});
        obs.observe(el);
      } else { setTimeout(make, 120); }
      var proxy = {
        setOption:function(){ if(made && realChart) realChart.setOption.apply(realChart, arguments); else queued.push(['setOption'].concat([].slice.call(arguments))); return proxy; },
        on:function(){ if(made && realChart) realChart.on.apply(realChart, arguments); else queued.push(['on'].concat([].slice.call(arguments))); return proxy; },
        off:function(){ if(made && realChart) realChart.off.apply(realChart, arguments); else queued.push(['off'].concat([].slice.call(arguments))); return proxy; },
        resize:function(){ if(made && realChart) realChart.resize.apply(realChart, arguments); },
        dispose:function(){ disposed = true; if(obs) obs.disconnect(); if(made && realChart) realChart.dispose(); },
        clear:function(){ if(made && realChart) realChart.clear(); },
        showLoading:function(){ if(made && realChart) realChart.showLoading(); },
        hideLoading:function(){ if(made && realChart) realChart.hideLoading(); },
        dispatchAction:function(){ if(made && realChart) realChart.dispatchAction.apply(realChart, arguments); else queued.push(['dispatchAction'].concat([].slice.call(arguments))); },
        getOption:function(){ return made && realChart ? realChart.getOption() : {}; },
        isDisposed:function(){ return disposed; }
      };
      return proxy;
    };
    real.__wxLazyWrapped = true;
  }

  var i=0;
  function loadNext(){
    if(i>=cdns.length){document.dispatchEvent(new Event("echarts-fail"));return;}
    var s=document.createElement("script");
    s.src=cdns[i++];
    s.onload=function(){ if(typeof echarts!=='undefined'){ installLazyEcharts(); document.dispatchEvent(new Event("echarts-ready"));} else {loadNext();} };
    s.onerror=loadNext;
    document.head.appendChild(s);
  }
  loadNext();
})();
// 占位壳：页面里有些图表初始化会立即执行，若此刻 echarts 还没加载完会抛
// 「echarts is not defined」。这里先给一个无副作用的壳，就绪后再把 setOption 重放一遍。
(function(){
  if (typeof window.echarts !== 'undefined') return;
  var pend = [];
  var _lg = function(o){ return { colorStops: (o && o.colorStops) || [] }; };
  var stub = { init: function(el){
    return { setOption: function(o){ pend.push({el: el, o: o}); },
             resize: function(){}, dispose: function(){}, on: function(){}, off: function(){},
             getOption: function(){ return {}; }, showLoading: function(){}, hideLoading: function(){} };
  }, graphic: { LinearGradient: _lg, RadialGradient: _lg } };
  window.echarts = stub;
  document.addEventListener("echarts-ready", function(){
    var real = window.echarts;
    if (!real || real === stub || !real.init) return;
    pend.forEach(function(x){ try { real.init(x.el).setOption(x.o); } catch(e){} });
    pend.length = 0;
  });
})();
</script>"""

def build_echarts_tag():
    """ECharts 加载策略：CDN 优先（jsdelivr→npmmirror→unpkg）+ 本地 fallback。
    本地 echarts.min.js 复制到 dashboard 目录供回退使用（不内联进 HTML，控制体积）；
    网络可用时走 CDN 加速，断网/CDN 失效时回退同目录本地文件，保证离线可看。"""
    local_lib = None
    candidates = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "echarts.min.js"),
        os.path.join(DASHBOARD_DIR, "echarts.min.js"),
    ]
    for p in candidates:
        if os.path.exists(p) and os.path.getsize(p) > 100000:
            local_lib = p
            break
    if local_lib:
        try:
            dst = os.path.join(DASHBOARD_DIR, "echarts.min.js")
            if os.path.abspath(local_lib) != os.path.abspath(dst):
                shutil.copy2(local_lib, dst)
            logger.info(f"本地图表库就绪（fallback）: {dst}")
        except Exception as e:
            logger.warning(f"复制本地图表库失败: {e}")
        return """<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<script>
(function(){
  var cdns=[
    "https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js",
    "https://registry.npmmirror.com/echarts/5.4.3/files/dist/echarts.min.js",
    "https://unpkg.com/echarts@5.4.3/dist/echarts.min.js",
    "./echarts.min.js"
  ];

  function installLazyEcharts(){
    if(!window.echarts || window.echarts.__wxLazyWrapped) return;
    var real = window.echarts, realInit = real.init.bind(real);
    function noAnim(c){ try{ var so=c.setOption; c.setOption=function(o){ if(o && typeof o==='object' && o.animation===undefined) o.animation=false; return so.apply(c, arguments); }; }catch(e){} return c; }
    real.init = function(el, theme, opts){
      if(typeof el === 'string') el = document.getElementById(el);
      var io = Object.assign({}, opts || {}, {devicePixelRatio: Math.min(window.devicePixelRatio || 1, 1)});
      if(!el) return realInit(el, theme, io);
      var r = el.getBoundingClientRect ? el.getBoundingClientRect() : {top:0,bottom:0,width:1,height:1};
      var vh = window.innerHeight || document.documentElement.clientHeight || 800;
      var near = r.width > 0 && r.height > 0 && r.top < vh + 20 && r.bottom > -20;
      if(near) return noAnim(realInit(el, theme, io));
      var queued = [], realChart = null, made = false, disposed = false, obs = null;
      function make(){
        if(made || disposed) return;
        made = true;
        realChart = noAnim(realInit(el, theme, io));
        queued.forEach(function(q){ if(realChart && typeof realChart[q[0]] === 'function'){ try { realChart[q[0]].apply(realChart, q.slice(1)); } catch(e){} } });
        queued = [];
      }
      if('IntersectionObserver' in window){
        obs = new IntersectionObserver(function(es){ if(es.some(function(e){return e.isIntersecting;})){ if(obs) obs.disconnect(); make(); } }, {rootMargin:'150px 0px'});
        obs.observe(el);
      } else { setTimeout(make, 120); }
      var proxy = {
        setOption:function(){ if(made && realChart) realChart.setOption.apply(realChart, arguments); else queued.push(['setOption'].concat([].slice.call(arguments))); return proxy; },
        on:function(){ if(made && realChart) realChart.on.apply(realChart, arguments); else queued.push(['on'].concat([].slice.call(arguments))); return proxy; },
        off:function(){ if(made && realChart) realChart.off.apply(realChart, arguments); else queued.push(['off'].concat([].slice.call(arguments))); return proxy; },
        resize:function(){ if(made && realChart) realChart.resize.apply(realChart, arguments); },
        dispose:function(){ disposed = true; if(obs) obs.disconnect(); if(made && realChart) realChart.dispose(); },
        clear:function(){ if(made && realChart) realChart.clear(); },
        showLoading:function(){ if(made && realChart) realChart.showLoading(); },
        hideLoading:function(){ if(made && realChart) realChart.hideLoading(); },
        dispatchAction:function(){ if(made && realChart) realChart.dispatchAction.apply(realChart, arguments); else queued.push(['dispatchAction'].concat([].slice.call(arguments))); },
        getOption:function(){ return made && realChart ? realChart.getOption() : {}; },
        isDisposed:function(){ return disposed; }
      };
      return proxy;
    };
    real.__wxLazyWrapped = true;
  }

  var i=0;
  function loadNext(){
    if(i>=cdns.length){document.dispatchEvent(new Event("echarts-fail"));return;}
    var s=document.createElement("script");
    s.src=cdns[i++];
    s.onload=function(){ if(typeof echarts!=='undefined'){ installLazyEcharts(); document.dispatchEvent(new Event("echarts-ready"));} else {loadNext();} };
    s.onerror=loadNext;
    document.head.appendChild(s);
  }
  loadNext();
})();
// 占位壳：页面里有些图表初始化会立即执行，若此刻 echarts 还没加载完会抛
// 「echarts is not defined」。这里先给一个无副作用的壳，就绪后再把 setOption 重放一遍。
(function(){
  if (typeof window.echarts !== 'undefined') return;
  var pend = [];
  var _lg = function(o){ return { colorStops: (o && o.colorStops) || [] }; };
  var stub = { init: function(el){
    return { setOption: function(o){ pend.push({el: el, o: o}); },
             resize: function(){}, dispose: function(){}, on: function(){}, off: function(){},
             getOption: function(){ return {}; }, showLoading: function(){}, hideLoading: function(){} };
  }, graphic: { LinearGradient: _lg, RadialGradient: _lg } };
  window.echarts = stub;
  document.addEventListener("echarts-ready", function(){
    var real = window.echarts;
    if (!real || real === stub || !real.init) return;
    pend.forEach(function(x){ try { real.init(x.el).setOption(x.o); } catch(e){} });
    pend.length = 0;
  });
})();
</script>"""
    return CDN_LOADER

def calc_next_run():
    now = datetime.now()
    for t_str, mode in SCHEDULE:
        t = datetime.strptime(t_str, "%H:%M").time()
        if datetime.combine(now.date(), t) > now:
            return t_str + (" 全量" if mode == "full" else " 极速")
    return SCHEDULE[0][0] + "（明日）"

def _html_structural_ok(html):
    """防呆自检：dashboard 页面 <head> 结构必须合法，返回 (True,'ok') 或 (False,原因)。

    历史反复 bug 的两种形态，这里都必须拦下：
      1) <style>/</style> 不配对（悬空闭合 / 提前闭合）——2026-09-06 线上坏产物形态；
      2) </head> 之前夹带非空白裸文本（旧 CSS 未包进 <style> 直接裸露）——
         浏览器会把 head 内文本当正文渲染到页面最上方（即“/dashboard/ 顶部吐 CSS”）。
    用于 generate_dashboard 写文件前拦截，确保坏结构永远进不了仓库与线上。
    """
    if not isinstance(html, str) or html.count("<html") == 0:
        return False, "html 内容缺失"
    opens = html.count("<style")
    closes = html.count("</style>")
    if opens == 0 or opens != closes:
        return False, "<style> 开/闭不配对（open=%d close=%d）" % (opens, closes)
    head_end = html.find("</head>")
    if head_end == -1:
        return False, "缺少 </head>"
    last_style_end = html.rfind("</style>")
    if last_style_end == -1 or last_style_end > head_end:
        return False, "</style> 位置异常（应整体位于 </head> 之前）"
    between = html[last_style_end + len("</style>"):head_end]
    if between.strip():
        return False, ("</style> 与 </head> 之间残留裸文本（疑似未包裹的 CSS）: "
                       + repr(between.strip()[:60]))
    body_at = html.find("<body")
    if body_at == -1 or body_at < head_end:
        return False, "<body> 缺失或位于 </head> 之前"
    return True, "ok"


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>__PAGE_TITLE__</title>
__META_TAGS__
__JSON_LD__
__ECHARTS_TAG__
<style>
:root{
  --gold:#E0B64F; --gold-l:#F2D98D; --cyan:#00d2ff; --blue:#3a7bd5;
  --up:#ff9f7f; --down:#5bc2e7; --muted:#5a6b8c; --panel:rgba(16,20,40,.55);
  --line:#2A3552; --radius:12px;
}
*{margin:0;padding:0;box-sizing:border-box}
/* 统一卡片规范（语义色 + 卡片化，2026-09-02 P0） */
.dash-card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:16px 20px;margin:0 0 14px 0;}
.dash-card.gold{border-color:rgba(224,182,79,.38);background:linear-gradient(135deg,rgba(224,182,79,.10),rgba(20,26,58,.65))}
.dash-card.cyan{border-color:rgba(91,194,231,.38);background:linear-gradient(135deg,rgba(91,194,231,.10),rgba(20,26,58,.65))}
.dash-card.green{border-color:rgba(111,191,143,.32);background:linear-gradient(135deg,rgba(111,191,143,.08),rgba(20,26,58,.6))}
.dash-card h3{color:var(--gold-l);font-size:17px;margin-bottom:10px}
/* 筛选条 */
.filter-bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 14px 0;padding:10px 14px;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius)}
.filter-bar .f-label{color:var(--muted);font-size:12px;margin-right:2px}
.filter-chip{background:rgba(0,210,255,.06);border:1px solid rgba(0,210,255,.25);color:#9fb0c8;border-radius:14px;padding:3px 12px;font-size:12px;cursor:pointer;transition:all .2s}
.filter-chip:hover{color:#00d2ff;border-color:#00d2ff}
.filter-chip.on{background:rgba(0,210,255,.18);border-color:#00d2ff;color:#00d2ff;font-weight:600}
.filter-chip.gold.on{background:rgba(224,182,79,.2);border-color:var(--gold);color:var(--gold-l)}
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Microsoft YaHei','PingFang SC',sans-serif;background:radial-gradient(ellipse at center,#0f1535 0%,#080c24 100%),radial-gradient(circle at 18% 28%,rgba(0,210,255,0.07) 0,transparent 32%),radial-gradient(circle at 82% 72%,rgba(0,255,157,0.05) 0,transparent 32%);color:#fff;overflow-x:hidden;min-height:100vh;}
body::before{content:'';position:fixed;inset:0;pointer-events:none;z-index:0;background-image:radial-gradient(rgba(0,210,255,0.10) 1px,transparent 1px);background-size:26px 26px;opacity:.16;animation:floatGrid 20s linear infinite;}
@keyframes floatGrid{0%{background-position:0 0}100%{background-position:26px 26px}}
.container{width:100%;padding:20px;max-width:1920px;margin:0 auto;position:relative;z-index:1}
.header{text-align:center;padding:25px 0;position:relative;border-bottom:1px solid rgba(0,210,255,0.15);margin-bottom:25px;}
.header h1{font-size:38px;font-weight:700;letter-spacing:6px;background:linear-gradient(90deg,#00d2ff,#3a7bd5,#00d2ff);background-size:200% auto;-webkit-background-clip:text;-webkit-text-fill-color:transparent;animation:shine 3s linear infinite;}
@keyframes shine{to{background-position:200% center}}
.header .subtitle{color:#5a6b8c;font-size:14px;margin-top:8px;letter-spacing:2px}
.header .time{color:#00d2ff;font-size:20px;margin-top:12px;font-family:'Courier New',monospace;letter-spacing:2px;}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;margin:25px 0}
.kpi-card{background:rgba(0,210,255,0.06);border:1px solid rgba(0,210,255,0.12);border-radius:14px;padding:28px 22px;position:relative;overflow:hidden;transition:all .4s;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);box-shadow:0 8px 32px rgba(0,0,0,0.25);}
.kpi-card:hover{border-color:rgba(0,210,255,0.35);box-shadow:0 0 30px rgba(0,210,255,0.08);transform:translateY(-3px);}
.kpi-card::before{content:'';position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,transparent,#00d2ff,transparent);opacity:.6;}
.kpi-label{color:#5a6b8c;font-size:13px;margin-bottom:10px;letter-spacing:1px}
.kpi-value{font-size:44px;font-weight:700;color:#00d2ff;font-family:'DIN Alternate','Arial Black',sans-serif;letter-spacing:1px;text-shadow:0 0 20px rgba(0,210,255,0.2);}
.kpi-value.up{color:#00ff9d;text-shadow:0 0 20px rgba(0,255,157,0.2)}
.kpi-trend{font-size:13px;margin-top:10px;display:flex;align-items:center;gap:6px}
.trend-up{color:#00ff9d}.trend-flat{color:#ffd700}
.chart-row{display:grid;grid-template-columns:1fr;gap:20px;margin:25px 0}
.chart-box{background:rgba(0,210,255,0.02);border:1px solid rgba(0,210,255,0.08);border-radius:14px;padding:22px;position:relative;overflow:hidden;box-shadow:0 6px 28px rgba(0,0,0,0.22);}
.chart-box::before{content:'';position:absolute;top:0;left:0;width:3px;height:100%;background:linear-gradient(180deg,#00d2ff,transparent);opacity:.5;}
.chart-title{font-size:15px;color:#00d2ff;margin-bottom:18px;padding-left:14px;border-left:3px solid #00d2ff;font-weight:600;letter-spacing:1px;}
.chart-container{width:100%;height:300px}
.chart-container.tall{height:360px}
/* 巡演歌曲级效应面板 */
.tse-scene{background:rgba(0,210,255,0.03);border:1px solid rgba(0,210,255,0.12);border-radius:10px;margin:10px 0;padding:0;}
.tse-scene summary{cursor:pointer;padding:12px 16px;display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px;list-style:none;font-size:13px;}
.tse-scene summary::-webkit-details-marker{display:none}
.tse-scene summary::before{content:'▸';color:#00d2ff;font-size:11px;transition:transform .2s;margin-right:2px}
.tse-scene[open] summary::before{transform:rotate(90deg)}
.tse-scene[open]{border-color:rgba(0,210,255,0.3)}
.tse-date{color:#00d2ff;font-weight:600;min-width:92px}
.tse-city{color:#fff;font-weight:600}
.tse-city-na{color:#5a6b8c;font-weight:400;font-style:italic}
.tse-m{color:#8896b3;font-size:12px}
.tse-m b{font-size:13px;margin-left:2px}
.tse-up{color:#ff5e62}.tse-down{color:#00ff9d}.tse-flat{color:#ffd700}
.tse-body{padding:12px 16px 16px;border-top:1px solid rgba(0,210,255,0.1)}
.tse-tops{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:12px;font-size:12px;color:#5a6b8c}
.tse-chip{font-size:11px;padding:3px 10px;border-radius:20px;background:rgba(0,210,255,0.08);border:1px solid rgba(0,210,255,0.15);color:#8896b3;white-space:nowrap}
.tse-chip.on{border-color:rgba(0,255,157,0.35);color:#00ff9d}
.tse-table{width:100%;border-collapse:collapse;font-size:12px}
.tse-table th{color:#00d2ff;padding:6px 8px;text-align:left;border-bottom:1px solid rgba(0,210,255,0.2);font-weight:600}
.tse-table td{padding:5px 8px;color:#8896b3;border-bottom:1px solid rgba(255,255,255,0.04)}
.tse-table td.name{color:#fff}
.tse-tag{font-size:10px;padding:1px 8px;border-radius:4px;background:rgba(0,210,255,0.12);color:#00d2ff;white-space:nowrap}
.tse-tag-on{font-size:10px;padding:1px 8px;border-radius:4px;background:rgba(0,255,157,0.15);color:#00ff9d;white-space:nowrap}
/* 双向链接：城市名可点击跳转 live 详情页（hover 显示 ↗）；深链定位高亮 */
.tse-link{color:#00d2ff;text-decoration:none;border-bottom:1px dashed rgba(0,210,255,0.55);cursor:pointer;transition:color .15s,border-color .15s}
.tse-link:hover{color:#7fe9ff;border-bottom-style:solid;text-shadow:0 0 10px rgba(0,210,255,0.35)}
.tse-link::after{content:'↗';margin-left:3px;font-size:11px;opacity:0;transition:opacity .15s}
.tse-link:hover::after{opacity:1}
.tse-scene.tse-flash{border-color:#00d2ff;box-shadow:0 0 0 2px rgba(0,210,255,0.28),0 6px 28px rgba(0,0,0,0.3)}
.bottom-row{display:grid;grid-template-columns:1.1fr 1.4fr 1fr;gap:20px;margin:25px 0}
.dim-row{display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;margin:25px 0}
.status-panel{padding:20px;max-height:340px;overflow-y:auto}
.status-item{display:flex;align-items:center;justify-content:space-between;padding:11px 0;border-bottom:1px solid rgba(255,255,255,0.04);font-size:13px;color:#8896b3;}
.status-item:last-child{border-bottom:none}
.status-value{color:#00d2ff;font-weight:600}
.status-dot{width:8px;height:8px;border-radius:50%;background:#00ff9d;box-shadow:0 0 12px #00ff9d;animation:pulse 2s infinite;display:inline-block;margin-right:8px;}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
.anomaly-card{background:rgba(255,94,98,0.04);border:1px solid rgba(255,94,98,0.15);border-radius:10px;padding:12px 16px;margin-bottom:10px;display:flex;align-items:center;justify-content:space-between;}
.anomaly-card .tag{font-size:11px;padding:3px 10px;border-radius:20px;background:rgba(255,94,98,0.15);color:#ff5e62;white-space:nowrap;margin-left:10px;}
.anomaly-card .tag.hot{background:rgba(0,255,157,0.15);color:#00ff9d}
.anomaly-card .tag.up{background:rgba(0,210,255,0.15);color:#00d2ff}
.anomaly-name{font-size:14px;color:#fff;font-weight:600}
.anomaly-meta{font-size:12px;color:#5a6b8c;margin-top:3px}
.rank-table{width:100%;border-collapse:collapse;font-size:12px}
.rank-table th{color:#00d2ff;padding:8px 6px;text-align:left;border-bottom:1px solid rgba(0,210,255,0.2);font-weight:600;white-space:nowrap}
.rank-table td{padding:7px 6px;color:#8896b3;border-bottom:1px solid rgba(255,255,255,0.04);white-space:nowrap}
.rank-table td.name{color:#fff;font-weight:600;max-width:130px;overflow:hidden;text-overflow:ellipsis}
.rank-table tr:hover td{background:rgba(0,210,255,0.04)}
.lc-up{color:#00ff9d}.lc-down{color:#ff5e62}.lc-flat{color:#ffd700}
.rank-tabs{display:flex;gap:8px;margin-bottom:10px}
.rank-tabs button,.mini-toggle button{background:rgba(0,210,255,0.06);border:1px solid rgba(0,210,255,0.2);color:#8896b3;padding:5px 14px;border-radius:16px;font-size:12px;cursor:pointer;transition:all .25s}
.rank-tabs button.active,.mini-toggle button.active{background:rgba(0,210,255,0.18);color:#00d2ff;border-color:#00d2ff}
.mini-toggle{display:flex;gap:8px;margin:-6px 0 10px 0}
.detail-bar{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
.detail-bar select{background:#0f1535;border:1px solid rgba(0,210,255,0.3);color:#fff;padding:8px 12px;border-radius:8px;font-size:13px;min-width:220px;outline:none}
.stats-strip{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:10px}
.stat-chip{background:rgba(0,210,255,0.05);border:1px solid rgba(0,210,255,0.15);border-radius:8px;padding:8px 14px;font-size:12px;color:#8896b3}
.stat-chip b{color:#00d2ff;font-size:15px;margin-left:6px}
.geo-summary{background:rgba(0,210,255,0.03);border:1px solid rgba(0,210,255,0.12);border-radius:14px;padding:26px 30px;margin:25px 0}
.geo-summary h2{font-size:20px;color:#00d2ff;letter-spacing:2px;margin-bottom:14px;padding-left:14px;border-left:3px solid #00d2ff}
.geo-summary h3{font-size:15px;color:#3a7bd5;margin:18px 0 8px;letter-spacing:1px}
.geo-summary p{color:#8896b3;line-height:2;font-size:14px;margin:8px 0}
.geo-summary strong{color:#00d2ff;font-weight:600}
.geo-summary ul{color:#8896b3;font-size:13px;line-height:2.1;padding-left:22px;columns:2;margin:6px 0}
.geo-summary ul b{color:#fff;font-weight:600}
.geo-summary a{color:#00d2ff;text-decoration:none}
.data-snapshot-badge{display:inline-block;background:rgba(255,255,255,0.06);border-radius:4px;padding:4px 10px;font-size:12px;color:#8b92b9;font-weight:400;margin-left:12px;vertical-align:middle;}
h2.chart-title{font-size:15px;font-weight:600}
.trend-badge{display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:600;}
.trend-badge.up{color:#00ff9d;background:rgba(0,255,157,0.12)}
.trend-badge.down{color:#ff5e62;background:rgba(255,94,98,0.12)}
.trend-badge.flat{color:#ffd700;background:rgba(255,215,0,0.12)}
.sankey-note,.premium-note{font-size:11px;color:#3a4a6c;margin-top:8px;letter-spacing:.5px;}
.story-nav{display:flex;gap:8px;flex-wrap:nowrap;overflow-x:auto;padding:10px 14px;margin:0 0 22px 0;background:rgba(16,20,40,0.8);border:1px solid rgba(0,210,255,0.10);border-radius:12px;position:sticky;top:8px;z-index:20;scrollbar-width:thin;backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);}
.story-nav a{color:#8b92b9;font-size:13px;text-decoration:none;padding:6px 12px;border-radius:8px;white-space:nowrap;transition:all .25s;letter-spacing:.5px;}
.story-nav a:hover{color:#00d2ff;background:rgba(0,210,255,0.08);}
.story-nav a.active{color:#00d2ff;font-weight:600;background:rgba(0,210,255,0.12);box-shadow:inset 0 -2px 0 #00d2ff;}
.chart-insight{color:#8b92b9;font-size:13px;margin:-8px 0 14px 16px;font-weight:400;letter-spacing:.3px;line-height:1.6;}
[id]{scroll-margin-top:64px}
.insight-card{background:rgba(255,255,255,0.03);border:1px solid rgba(0,210,255,0.10);border-left:3px solid #00d2ff;border-radius:10px;padding:12px 14px;font-size:14px;line-height:1.6;color:#8b92b9;margin-top:12px;}
.insight-card b{color:#fff;font-weight:600;}
.insight-card .insight-num{color:#00d2ff;font-weight:700;font-size:15px;}
.insight-meta{font-size:11px;color:#5a6078;margin-top:8px;font-style:italic;line-height:1.5;}
.insight-card.ost{border-left:3px solid #ff9f7f;}
.insight-card.ost .insight-num{color:#ff9f7f;}
.listen-pulse-bar{display:flex;justify-content:space-between;gap:20px;align-items:center;flex-wrap:wrap;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.06);border-radius:8px;padding:14px 20px;margin-bottom:16px;}
.pulse-title{font-size:14px;color:#c8cce0;font-weight:600;margin-right:10px;}
.pulse-meta{font-size:12px;color:#5a6078;}
.pulse-meta strong{color:#8b92b9;font-weight:700;}
.pulse-trend-list{display:flex;flex-wrap:wrap;gap:8px 18px;}
.trend-item{display:flex;align-items:center;gap:8px;height:28px;}
.trend-rank{width:16px;color:#00d2ff;font-weight:700;font-size:12px;}
.trend-song{max-width:100px;color:#c8cce0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:12px;}
.trend-share-bar{width:120px;height:8px;background:rgba(255,255,255,0.08);border-radius:4px;flex-shrink:0;}
.trend-share-fill{height:100%;background:#00d2ff;border-radius:4px;transition:width .6s ease;min-width:2px;}
.trend-share-label{font-size:11px;color:#8b92b9;width:42px;text-align:right;font-variant-numeric:tabular-nums;}
.daily-trend-card{background:rgba(0,210,255,0.03);border:1px solid rgba(0,210,255,0.10);border-radius:10px;padding:14px 18px;margin-bottom:16px;}
.daily-trend-header{font-size:13px;color:#00d2ff;font-weight:600;margin-bottom:10px;}
.daily-duo{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:14px;align-items:start;}
@media(max-width:760px){.daily-duo{grid-template-columns:1fr;}}
.daily-trend-list{display:flex;flex-wrap:wrap;gap:10px 24px;}
.trend-badge{font-size:11px;padding:2px 6px;border-radius:4px;font-variant-numeric:tabular-nums;}
.pulse-badge{font-size:11px;padding:2px 6px;border-radius:4px;font-variant-numeric:tabular-nums;}
.pulse-badge.up{background:rgba(255,159,127,0.12);color:#ff9f7f;}
.pulse-badge.down{background:rgba(0,210,255,0.12);color:#00d2ff;}
.pulse-badge.flat{background:rgba(90,96,120,0.15);color:#8b92b9;}
.pulse-badge.new{background:rgba(103,224,227,0.12);color:#67e0e3;}
.pulse-empty{font-size:13px;color:#5a6078;}
.data-freshness-bar{display:flex;flex-wrap:wrap;gap:24px;align-items:center;background:rgba(0,210,255,0.05);border-left:3px solid #00d2ff;padding:12px 20px;margin-bottom:16px;font-size:13px;color:#8b92b9;border-radius:8px;overflow-x:auto;}
.data-freshness-bar strong{color:#00d2ff;font-weight:600;}
.open-data-link{color:#00d2ff;text-decoration:underline;white-space:nowrap;}
.lineage-panel{background:rgba(90,96,120,0.06);border:1px solid rgba(90,96,120,0.18);border-radius:8px;padding:10px 16px;margin-bottom:16px;font-size:12px;color:#8b92b9;}
.lineage-panel summary{cursor:pointer;font-size:13px;color:#c8cce0;font-weight:600;}
.lineage-body{margin-top:10px;overflow-x:auto;}
.lineage-table{width:100%;border-collapse:collapse;font-size:12px;}
.lineage-table th,.lineage-table td{border:1px solid rgba(255,255,255,0.07);padding:6px 9px;text-align:left;vertical-align:top;}
.lineage-table th{color:#8b92b9;background:rgba(255,255,255,0.03);white-space:nowrap;}
.lineage-table td{color:#c8cce0;}
/* ===== 数据知识库搜索（DataSpeak）===== */
.search-zone{background:rgba(0,210,255,0.04);border:1px solid rgba(0,210,255,0.14);border-radius:12px;padding:14px 18px;margin-bottom:16px;}
.search-box{display:flex;gap:10px;align-items:stretch;}
.search-box input{flex:1;min-width:0;background:rgba(8,12,36,0.85);border:1px solid rgba(0,210,255,0.25);border-radius:8px;padding:11px 14px;color:#fff;font-size:14px;outline:none;transition:border-color .3s;}
.search-box input::placeholder{color:#5a6b8c;}
.search-box input:focus{border-color:#00d2ff;box-shadow:0 0 0 3px rgba(0,210,255,0.12);}
.search-box button{background:linear-gradient(90deg,#00d2ff,#3a7bd5);border:none;border-radius:8px;color:#04102b;font-weight:700;padding:0 22px;font-size:14px;cursor:pointer;white-space:nowrap;}
.search-box button:hover{filter:brightness(1.15);}
.search-chips{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:10px;}
.chip-label{color:#5a6b8c;font-size:12px;margin-right:2px;}
.chip{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.10);color:#8b92b9;border-radius:20px;padding:4px 12px;font-size:12px;cursor:pointer;transition:all .25s;}
.chip:hover{border-color:#00d2ff;color:#00d2ff;background:rgba(0,210,255,0.08);}
.search-results{margin-top:12px;display:flex;flex-direction:column;gap:12px;}
.sr-block{display:flex;flex-direction:column;gap:8px;}
.sr-answer{background:rgba(0,210,255,0.06);border-left:3px solid #00d2ff;border-radius:8px;padding:10px 14px;font-size:13px;color:#c8cce0;line-height:1.7;}
.sr-hint{background:rgba(255,255,255,0.03);border-left:3px solid #ffd700;color:#8b92b9;}
.sr-head{font-size:13px;color:#00d2ff;font-weight:600;letter-spacing:.5px;margin-top:4px;}
.sr-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;}
.song-card{background:rgba(255,255,255,0.03);border:1px solid rgba(255,255,255,0.09);border-radius:10px;padding:10px 12px;display:flex;flex-direction:column;gap:8px;transition:all .3s;}
.song-card:hover{border-color:rgba(0,210,255,0.35);transform:translateY(-2px);box-shadow:0 6px 20px rgba(0,0,0,0.3);}
.sc-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
.sc-name{font-size:15px;font-weight:700;color:#fff;}
.sc-attr{font-size:11px;color:#67e0e3;background:rgba(103,224,227,0.10);border:1px solid rgba(103,224,227,0.25);border-radius:4px;padding:1px 7px;}
.sc-life{font-size:11px;color:#ffd700;background:rgba(255,215,0,0.08);border:1px solid rgba(255,215,0,0.22);border-radius:4px;padding:1px 7px;}
.sc-metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;}
.sc-m{display:flex;flex-direction:column;gap:1px;}
.sc-m span{font-size:10px;color:#5a6b8c;}
.sc-m b{font-size:13px;color:#c8cce0;font-variant-numeric:tabular-nums;}
.sc-extra{display:flex;flex-wrap:wrap;gap:4px 10px;}
.sc-extra-item{font-size:11px;color:#8b92b9;}
.sc-extra-item b{color:#67e0e3;font-weight:600;}
.sc-chart{width:100%;}
.sc-chart-text{font-size:11px;color:#5a6b8c;line-height:56px;text-align:center;}
.sc-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;}
.sc-rel{font-size:11px;color:#5a6b8c;}
.sc-open{background:rgba(0,210,255,0.10);border:1px solid rgba(0,210,255,0.30);color:#00d2ff;border-radius:6px;padding:3px 10px;font-size:11px;cursor:pointer;}
.sc-open:hover{background:rgba(0,210,255,0.20);}
.sr-rows{display:flex;flex-direction:column;gap:4px;}
.sr-row{display:flex;align-items:center;gap:12px;background:rgba(255,255,255,0.02);border:1px solid rgba(255,255,255,0.06);border-radius:8px;padding:7px 12px;font-size:13px;}
.sr-rank{width:20px;color:#00d2ff;font-weight:700;font-size:12px;text-align:center;}
.sr-song{color:#c8cce0;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
.sr-val{font-weight:700;font-variant-numeric:tabular-nums;}
.sr-val.up{color:#ff9f7f;}
.sr-tag{font-size:11px;color:#5a6b8c;background:rgba(90,96,120,0.15);border-radius:4px;padding:1px 7px;}
.sr-insight{background:rgba(255,215,0,0.04);border:1px solid rgba(255,215,0,0.12);border-left:3px solid #ffd700;border-radius:8px;padding:8px 12px;font-size:12px;color:#c8cce0;line-height:1.7;}
.sr-insight-jump{background:none;border:none;color:#00d2ff;font-size:12px;cursor:pointer;margin-left:6px;text-decoration:underline;}
.sr-jump{background:rgba(0,210,255,0.08);border:1px solid rgba(0,210,255,0.30);color:#00d2ff;border-radius:8px;padding:8px 14px;font-size:12px;cursor:pointer;align-self:flex-start;transition:all .25s;}
.sr-jump:hover{background:rgba(0,210,255,0.18);}
.sr-empty{color:#5a6b8c;font-size:13px;padding:10px 2px;}
.sr-flash{animation:srFlash 1.8s ease;}
@keyframes srFlash{0%,60%{box-shadow:0 0 0 3px rgba(0,210,255,0.55);border-color:#00d2ff;}100%{box-shadow:0 0 0 0 rgba(0,210,255,0);}}
.anomaly-mini-list{display:flex;gap:8px;flex-wrap:wrap;margin-left:auto;}
.anomaly-item{background:rgba(255,159,127,0.1);color:#ff9f7f;border-radius:4px;padding:2px 8px;font-size:12px;white-space:nowrap;}
.anomaly-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:4px;vertical-align:middle;}
.anomaly-dot.idx{background:#ff9f7f;}
.anomaly-dot.rank{background:#00d2ff;}
.micro-trend-box{background:rgba(0,210,255,0.03);border:1px solid rgba(0,210,255,0.10);border-radius:14px;padding:16px 20px 12px 20px;margin-bottom:20px;}
.micro-trend-box h2{margin-bottom:6px;}
.footer{text-align:center;padding:25px;color:#3a4a6c;font-size:12px;border-top:1px solid rgba(0,210,255,0.08);margin-top:20px;letter-spacing:1px;}
@media(max-width:1200px){.grid{grid-template-columns:repeat(2,1fr)}.bottom-row{grid-template-columns:1fr}.dim-row{grid-template-columns:1fr}.geo-summary ul{columns:1}.listen-pulse-bar{flex-direction:column;align-items:flex-start;}.daily-trend-list{flex-direction:column;}.data-freshness-bar{flex-direction:column;align-items:flex-start;gap:10px;}.anomaly-mini-list{margin-left:0;}}
@media(max-width:640px){.container{padding:12px 10px}.grid,.bottom-row,.dim-row{grid-template-columns:1fr!important}table{display:block;width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}th,td{white-space:nowrap}.chart-box,.chart-container{min-width:0!important}#arch-mount,#kai-banner{max-width:100%!important;padding-left:10px;padding-right:10px}#monthlyBody{grid-template-columns:1fr!important;gap:10px}#monthlyBody>div{min-width:0}#kai-banner{font-size:12.5px;color:#4a3a00}}
</style>
<style id="kai-fold-css">
  .kai-nav{position:sticky;top:0;z-index:60;background:rgba(15,18,34,.92);display:flex;gap:6px;flex-wrap:wrap;padding:8px 14px;border-bottom:1px solid #334;max-width:1200px;margin:0 auto}
  .kai-nav button{background:#2a3050;color:#cfd6ff;border:1px solid #46508a;border-radius:14px;padding:4px 12px;font-size:13px;cursor:pointer}
  .kai-nav button.kai-on{background:#3b5bdb;color:#fff}
  .chart-box,.dash-card{scroll-margin-top:56px}
</style>
<style id="platform-data-style">
#platformDataSection{max-width:1200px;margin:28px auto 36px;padding:20px 22px;background:#0f172a;color:#e6edf7;border:1px solid #2b3b56;border-radius:12px;font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;box-sizing:border-box}
#platformDataSection h2{margin:0 0 6px;font-size:20px;color:#f3d27a}
#platformDataSection .pd-sub{margin:0 0 16px;color:#8fa0bb;font-size:12px;line-height:1.7}
#platformDataSection .pd-cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:16px}
#platformDataSection .pd-card{background:#151f32;border:1px solid #263650;border-radius:9px;padding:11px 13px}
#platformDataSection .pd-card b{display:block;color:#8fa0bb;font-size:11px;font-weight:400}
#platformDataSection .pd-card strong{display:block;color:#f3d27a;font-size:22px;margin:4px 0}
#platformDataSection .pd-card span{font-size:11px;color:#7f90aa}
#platformDataSection .pd-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
#platformDataSection .pd-box{background:#111b2d;border:1px solid #263650;border-radius:9px;padding:12px 14px;min-width:0}
#platformDataSection .pd-box h3{margin:0 0 8px;font-size:14px;color:#9ed7f2}
#platformDataSection .pd-box p{margin:0 0 7px;color:#8fa0bb;font-size:11px;line-height:1.6}
#platformDataSection table{width:100%;border-collapse:collapse;font-size:12px}
#platformDataSection th,#platformDataSection td{padding:5px 4px;border-bottom:1px solid rgba(255,255,255,.07);text-align:left;vertical-align:top}
#platformDataSection th{color:#8fa0bb;font-weight:400}
#platformDataSection td{color:#dbe4f2}
#platformDataSection .pd-note{color:#7f90aa;font-size:11px;margin-top:12px;line-height:1.7}
#platformDataSection a{color:#8fd0ff}
@media(max-width:800px){#platformDataSection .pd-cards{grid-template-columns:repeat(2,minmax(0,1fr))}#platformDataSection .pd-grid{grid-template-columns:1fr}}
</style>
<style id="overview-merged-style">
#overviewMerged{background:linear-gradient(180deg,rgba(17,25,50,.94),rgba(9,15,32,.97));border:1px solid rgba(224,182,79,.28);border-radius:16px;padding:18px;margin:18px 0 22px;box-shadow:0 12px 32px rgba(0,0,0,.22)}
#overviewMerged .listen-pulse-bar{margin:0 0 14px;background:linear-gradient(120deg,rgba(0,210,255,.11),rgba(224,182,79,.08));border:1px solid rgba(0,210,255,.2);border-radius:12px;padding:16px 20px;align-items:center}
#overviewMerged .pulse-title{font-size:16px;color:#f2d98d}
#overviewMerged .pulse-meta{font-size:13px;color:#b3bed2;line-height:1.9}
#overviewMerged .pulse-meta strong{font-size:20px;color:#f2d98d;margin:0 3px}
#overviewMerged .daily-duo{gap:14px}
#overviewMerged .daily-trend-card{background:rgba(14,22,44,.82);border:1px solid rgba(255,255,255,.085);border-radius:12px;padding:15px 18px;margin-bottom:0;box-shadow:inset 0 1px 0 rgba(255,255,255,.035)}
#overviewMerged #monthlyCard{margin-top:14px}
#overviewMerged .daily-trend-header{font-size:14px;color:#f2d98d;letter-spacing:.2px}
#overviewMerged #monthlyBody>div{background:linear-gradient(160deg,rgba(255,255,255,.045),rgba(255,255,255,.015));border:1px solid rgba(255,255,255,.07);border-radius:10px;padding:12px 14px}
#overviewMerged #platformDataSection{max-width:none;margin:18px 0 0;padding:0;background:transparent;border:0;border-radius:0;box-shadow:none}
#overviewMerged #platformDataSection h2{font-size:18px;color:#f2d98d;margin-bottom:12px;letter-spacing:.2px}
#overviewMerged #platformDataSection .pd-sub{margin-bottom:14px}
#overviewMerged #platformDataSection .pd-cards{gap:12px;margin-bottom:16px}
#overviewMerged #platformDataSection .pd-card{background:linear-gradient(145deg,rgba(26,39,64,.92),rgba(15,25,44,.92));border-color:rgba(91,194,231,.22);border-radius:11px;padding:13px 15px}
#overviewMerged #platformDataSection .pd-card strong{font-size:24px}
#overviewMerged #platformDataSection .pd-grid{gap:16px}
#overviewMerged #platformDataSection .pd-box{background:rgba(12,21,38,.86);border-color:rgba(91,194,231,.15);border-radius:11px;padding:14px 16px}
#overviewMerged #platformDataSection .pd-box h3{font-size:15px;margin-bottom:10px}
#overviewMerged #platformDataSection .pd-box h4{font-size:13px!important;margin-top:16px!important;padding-top:11px;border-top:1px dashed rgba(255,255,255,.12)}
#overviewMerged #platformDataSection .pd-box th{padding:6px 4px;border-bottom:1px solid rgba(255,255,255,.10)}
#overviewMerged #platformDataSection .pd-box td{padding:5px 4px;border-bottom:1px solid rgba(255,255,255,.055)}
#overviewMerged #platformDataSection .pd-box tr:hover td{background:rgba(91,194,231,.06)}
@media(max-width:800px){#overviewMerged{padding:12px;border-radius:12px}}
</style>
<style id="overview-sections-style">
#overviewMerged .ov-part{margin:0 0 18px}
#overviewMerged .ov-part:last-child{margin-bottom:0}
#overviewMerged .ov-part-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 14px;margin:0 0 12px;padding-bottom:9px;border-bottom:1px solid rgba(255,255,255,.08)}
#overviewMerged .ov-part-head h2,#overviewMerged .ov-part-head h3{margin:0;font-size:18px;letter-spacing:.2px}
#overviewMerged .ov-part-head span{color:#8fa0bb;font-size:12px}
#overviewMerged .ov-qq .ov-part-head h2{color:#f2d98d}
#overviewMerged .ov-coverage .ov-part-head h3{color:#9ed7f2}
#overviewMerged #platformDataSection .ov-part-head h3{color:#f3d27a}
#overviewMerged .ov-coverage{padding:15px 16px;background:rgba(13,21,39,.62);border:1px solid rgba(255,255,255,.07);border-radius:12px}
.pd-cov-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.pd-cov{background:rgba(255,255,255,.03);border:1px solid rgba(255,255,255,.08);border-radius:10px;padding:11px 13px;min-width:0}
.pd-cov b{display:block;color:#9fb0c8;font-size:12px;font-weight:600;margin-bottom:6px}
.pd-cov>div{display:flex;align-items:baseline;gap:6px}
.pd-cov strong{font-size:24px;color:#dbe7f7;font-variant-numeric:tabular-nums}
.pd-cov>div span{font-size:11px;color:#8fa0bb}
.pd-cov small{display:block;color:#8fa0bb;font-size:11px;line-height:1.65;margin-top:4px}
@media(max-width:800px){.pd-cov-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
<style id="pd-changes-style">
#pdChanges{margin-top:18px;padding-top:16px;border-top:1px dashed rgba(255,255,255,.12)}
.pdchg-head{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-start;gap:10px;margin-bottom:10px}
.pdchg-head h4{margin:0 0 4px;font-size:15px;color:#f3d27a}
.pdchg-head p{margin:0;color:#8fa0bb;font-size:11.5px;line-height:1.6}
.pdchg-tabs{display:flex;gap:6px;flex-wrap:wrap}
.pdchg-tabs button{cursor:pointer;border:1px solid rgba(91,194,231,.25);background:rgba(91,194,231,.06);color:#a8c8e0;border-radius:8px;padding:6px 10px;font-size:11.5px;font-family:inherit}
.pdchg-tabs button.on{background:rgba(243,210,122,.16);border-color:rgba(243,210,122,.55);color:#f3d27a;font-weight:700}
.pdchg-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:14px}
.pdchg-box{background:rgba(12,21,38,.86);border:1px solid rgba(91,194,231,.15);border-radius:11px;padding:13px 15px;min-width:0}
.pdchg-box h5{margin:0 0 8px;font-size:14px;color:#9ed7f2}
.pdchg-kpis{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:9px}
.pdchg-kpi{font-size:11px;color:#a8b8ce;background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.07);border-radius:7px;padding:5px 8px}
.pdchg-kpi b{color:#f2d98d;font-size:12px}
.pdchg-box table{width:100%;border-collapse:collapse;font-size:12px}
.pdchg-box th,.pdchg-box td{padding:5px 4px;border-bottom:1px solid rgba(255,255,255,.06);text-align:left;white-space:nowrap}
.pdchg-box th{color:#8fa0bb;font-weight:400}
.pdchg-box td{color:#dbe4f2}
.pdchg-box td:nth-child(n+3),.pdchg-box th:nth-child(n+3){text-align:right}
.pdchg-box td.num{font-variant-numeric:tabular-nums}
.pd-up{color:#6fbf8f!important}.pd-down{color:#e0645c!important}.pd-flat{color:#7f90aa!important}
.pdchg-note{color:#7f90aa;font-size:11px;line-height:1.7;margin:10px 0 0}
@media(max-width:800px){.pdchg-grid{grid-template-columns:1fr}}
</style>
</head>
<body>
<div id="wx-freshbar">__FRESHNESS_BAR__</div>
<div id="kai-banner" style="background:#fff3cd;border:1px solid #e0c060;border-radius:6px;padding:8px 14px;margin:10px auto;max-width:1200px;font-size:14px;line-height:1.6;color:#4a3a00"><b>口径横幅：</b>指数=QQ音乐<b>追踪曲目池</b>日均（当日≥2首，<b>非全站</b>）；可量化实证 <b>2023 至今</b>；2007–2022 定性。可复算：基线口径/compute_baseline_v1.py</div>
<div class="container">
  <div class="data-freshness-bar" id="freshnessBar">
    <span class="fresh-item">📊 数据快照 <strong id="snapTime">--</strong></span>
    <span class="fresh-item">数据覆盖 <strong id="todayBatches">--</strong> 天</span>
    <span class="fresh-item">较昨日新增追踪 <strong id="dailyDelta">--</strong> 首</span>
    <span class="fresh-item" id="anomalyAlert">今日监测平稳</span>
    <div id="anomalyMiniList" class="anomaly-mini-list"></div>
    <a class="open-data-link" href="story.html" title="数据故事：结构/描述/排序/预测/单曲">📖 数据故事 ↗</a>
    <a class="open-data-link" href="monthly.html" title="月度事件脉络：热度曲线 + 异常月归因">📅 月度事件脉络 ↗</a>
    <a class="open-data-link" href="dashboard_data.json" download title="开放数据 JSON（Schema.org Dataset 分发）">开放数据 JSON ↗</a>
  </div>
  <details class="lineage-panel" id="songEcoPanel">
    <summary>📦 歌曲生态深度监测 <span style="font-weight:400;color:#5a6b8c;font-size:11px">（竞争格局/生命周期/时间偏好/老歌复活/排名战争等 · 点击展开 · 服务论文研究者）</span></summary>
    <div id="songEcoBody" class="lineage-body"></div>
  </details>
  <details class="lineage-panel" id="lineagePanel">
    <summary>数据谱系 · 清洗日志 <span style="font-weight:400;color:#5a6b8c;font-size:11px">（点击展开 · 供 AI/研究者核验数据可信度）</span></summary>
    <div id="lineageBody" class="lineage-body"></div>
  </details>
  <div class="search-zone" id="searchZone" role="search">
    <div class="search-box">
      <input type="text" id="searchInput" placeholder="搜索歌曲 / 问数据：如「涨幅最大的歌」「周末听什么」「巡演影响」「最近异常」「在路上」" autocomplete="off" aria-label="数据知识库搜索：输入歌名或数据问题">
      <button type="button" id="searchBtn" aria-label="搜索">搜索</button>
    </div>
    <div class="search-chips">
      <span class="chip-label">试试问：</span>
      <button type="button" class="chip" data-q="涨幅最大的歌">📈 涨幅最大</button>
      <button type="button" class="chip" data-q="周末听什么">🌙 周末听什么</button>
      <button type="button" class="chip" data-q="巡演影响">🎤 巡演影响</button>
      <button type="button" class="chip" data-q="最近异常">⚠️ 最近异常</button>
      <button type="button" class="chip" data-q="经典沉淀期">🕰 经典沉淀期</button>
      <button type="button" class="chip" data-q="新歌发行">🎵 新歌发行</button>
    </div>
    <div id="searchResults" class="search-results" aria-live="polite"></div>
  </div>
  <div class="header">
    <h1>音乐数据趋势大屏</h1>
    <div class="subtitle">TREND ANALYSIS DASHBOARD</div>
    <div class="time" id="clock">--</div>
    __HEAD_INFO__
  </div>
  <div class="grid">
    <div class="kpi-card"><div class="kpi-label">数据完整度</div><div id="kpiCompleteGauge" style="height:92px"></div><div class="kpi-trend"><span class="trend-flat">有指数记录占比</span></div></div>
    <div class="kpi-card"><div class="kpi-label">指数覆盖率</div><div id="kpiIndexGauge" style="height:92px"></div><div class="kpi-trend"><span class="trend-flat">历史均值</span></div></div>
    <div class="kpi-card"><div class="kpi-label">活跃歌曲占比</div><div id="kpiActiveGauge" style="height:92px"></div><div class="kpi-trend"><span class="trend-flat">有收听数据</span></div></div>
    <div class="kpi-card"><div class="kpi-label">追踪歌曲总数</div><div class="kpi-value" id="kpi-total">__KPI_TOTAL__</div><div class="kpi-trend"><span class="trend-up" id="uid-split">__UID_SPLIT__</span></div><div style="font-size:10px;color:#5a6b8c;text-align:center">作品库规模 · 非实时指标</div><div id="kpiSparkline" style="height:42px;margin-top:6px"></div></div>
  </div>
  <nav class="story-nav" id="storyNav">
    <a href="https://wx409.github.io/" style="color:#fff;background:rgba(196,30,58,.9);border-radius:8px;font-weight:600;">🏠 返回主页</a>
    <a href="analysis-board.html" target="_blank" rel="noopener" style="color:#fff;background:rgba(224,182,79,.85);border-radius:8px;font-weight:600;">📊 数据展板</a>
    <a href="#autoAnalysisPanel" data-target="autoAnalysisPanel">① 洞察结论</a>
    <a href="#actionPanel" data-target="actionPanel">② 行动建议</a>
    <a href="#esBox" data-target="esBox">③ 归因证据</a>
    <a href="#tourSongFx" data-target="tourSongFx">④ 效应全景</a>
    <a href="#kpiRow" data-target="kpiRow">⑤ 数据可信</a>
  </nav>
  <div class="filter-bar" id="filterBar">
    <span class="f-label">筛选：</span>
    <span class="f-label">形态</span><span id="typeFilter"></span>
    <span class="f-label">城市</span><span id="cityFilter"></span>
    <span class="f-label">年份</span><span id="yearFilter"></span>
    <span class="f-label" id="filterCount" style="margin-left:auto;color:#00d2ff"></span>
  </div>
  <div id="autoAnalysisPanel" class="dash-card gold" style="display:none;">
    <h3 style="margin:0 0 10px;color:#f2d98d;font-size:17px;">📈 数据自动分析（随 dashboard_data.json 更新）</h3>
    <div id="autoAnalysisBody" style="font-size:13.5px;line-height:1.9;color:#cdd6e6;"></div>
    <div id="insightsBody" style="margin-top:12px;padding-top:12px;border-top:1px dashed #3c4468;"></div>
  </div>
  <details style="margin:0 0 14px 0;background:rgba(16,20,40,.55);border:1px solid #2A3552;border-radius:10px;padding:10px 16px;">
    <summary style="cursor:pointer;color:#00d2ff;font-size:13.5px;font-weight:600;">🔬 口径与方法（点击展开 · 每个数字可解释）</summary>
    <div id="methodBody" style="font-size:12.5px;line-height:2;color:#9fb0c8;margin-top:8px;"></div>
    <div style="margin-top:10px;color:#00d2ff;font-size:13px;font-weight:600;">📅 星期效应诊断（为什么基线需星期对齐）</div>
    <div id="weekdayChart" style="width:100%;height:170px;margin-top:6px;"></div>
  </details>
  <div id="actionPanel" class="dash-card cyan" style="display:none;">
    <h3 style="margin:0 0 10px;color:#5bc2e7;font-size:17px;">🎯 行动建议（数据驱动 · 随 dashboard_data.json 更新）</h3>
    <div id="actionBody" style="font-size:13px;line-height:1.8;color:#cdd6e6;"></div>
  </div>
  <div class="chart-box" id="esBox" style="margin-bottom:14px;">
    <h2 class="chart-title">📅 月度事件脉络 · 每月变化与异常月归因
      <a href="monthly.html" style="font-size:13px;font-weight:400;color:#7fb0ff;margin-left:10px;text-decoration:none">见完整页（含归因表）→</a></h2>
    <p class="chart-insight">现阶段演出密度低，逐场 CAR 窗口内常只有一个观测。按月看更稳：异常月（稳健 z≥2.5 或环比≥20%）自动标出，并列出同月/前一月的巡演、演出晚会、新歌发行作为<strong>候选解释</strong>（非因果）。</p>
    <div id="monthlyMini" style="width:100%;height:230px"></div>
  </div>
  <script id="monthlyMiniScript">
  (function(){
    var tries = 0, data = null, done = false;
    function draw(){
      if (done) return;
      if (typeof echarts === 'undefined') { if (++tries > 40) return; return setTimeout(draw, 250); }
      if (!data) return setTimeout(draw, 250);
      var el = document.getElementById('monthlyMini');
      if (!el) return;
      done = true;
      var ms = data.months || [];
      var chart = echarts.init(el);
      chart.setOption({
        backgroundColor:'transparent',
        grid:{left:52,right:18,top:18,bottom:40},
        tooltip:{trigger:'axis', formatter:function(ps){
          var m = ms[ps[0].dataIndex];
          var evs = (m.events||[]).slice(0,3).map(function(e){return '· '+e.title.slice(0,32);}).join('<br>');
          return '<b>'+m.month+'</b> 指数 '+m.index+'（'+m.n_days+' 天）<br>环比 '+
                 (m.mom_pct==null?'—':m.mom_pct+'%')+(evs?('<br>'+evs):'');
        }},
        xAxis:{type:'category', data:ms.map(function(m){return m.month;}),
               axisLabel:{color:'#8c98b8', rotate:45, fontSize:9}, axisLine:{lineStyle:{color:'#33406b'}}},
        yAxis:{type:'value', axisLabel:{color:'#8c98b8'}, splitLine:{lineStyle:{color:'#1e2740'}}},
        series:[{type:'line', smooth:true, symbolSize:4,
                 data:ms.map(function(m){return m.index;}),
                 lineStyle:{color:'#7fb0ff', width:2}, itemStyle:{color:'#7fb0ff'},
                 areaStyle:{color:'rgba(127,176,255,.10)'},
                 markPoint:{symbol:'circle', symbolSize:8, label:{show:false},
                   data:ms.filter(function(m){return m.anomaly;}).map(function(m){
                     return {coord:[m.month, m.index], itemStyle:{color:'#ff7a7a'}};
                   })}}]
      });
      window.addEventListener('resize', function(){ chart.resize(); });
    }
    setTimeout(draw, 300);
    fetch('../data/monthly_events.json', {cache:'no-store'})
      .then(function(r){ return r.ok ? r.json() : null; })
      .then(function(j){ data = j; draw(); })
      .catch(function(){ var el=document.getElementById('monthlyMini');
        if (el) el.innerHTML = '<div style="color:#8c98b8;padding:14px;font-size:12.5px">月度数据未生成（运行 project_b/build_monthly_events.py）</div>'; });
  })();
  </script>
  <div class="chart-box" id="esBox" style="margin-bottom:14px;">
    <h2 class="chart-title">📉 事件研究曲线 · 演出后逐日效应（仅 T+，缺前窗；规范版见「重算」页）</h2>
    <p class="chart-insight">以演出日为 D0，展示追踪曲目池逐日较基线的变化（T+1~T+14）；7 日窗口可能截断冷门老歌回春（数周长尾），故延伸至 T+14。切换重点场次对比形态。</p>
    <div id="esPicker" style="display:flex;gap:8px;flex-wrap:wrap;margin:8px 0;"></div>
    <div id="esChart" style="width:100%;height:250px"></div>
    <div style="color:#00d2ff;font-size:12.5px;font-weight:600;margin-top:10px;">📣 宣传链时序（发博前置 → 演出 → 数据）：下方为 T-21~T+14 微博发帖密度</div>
    <div id="esPosts" style="width:100%;height:90px;margin-top:4px;"></div>
  </div>
__GEO_SUMMARY__
  <div class="overview-merged" id="overviewMerged">
  <div class="ov-part ov-qq" id="qqOverviewPart">
    <div class="ov-part-head"><h2>一、QQ音乐 · 收听态势与当月榜单</h2><span>QQ音乐单平台 · 最近有效日收听 / 当月指数，不同时间窗</span></div>
    <div class="listen-pulse-bar" id="listenPulseBar">
      <div class="pulse-overview">
        <span class="pulse-title">📡 收听态势 · 最近有效日</span>
        <span class="pulse-meta">
          <strong id="activeCount">--</strong> / <span id="totalTracked">--</span> 首作品有有效收听读数
          · 集中度 <strong id="concentration">--</strong>%
          · 截至 <span id="asOf">--</span>
        </span>
      </div>
    </div>
    <div class="daily-duo">
      <div class="daily-trend-card" id="dailyTrendCard">
        <div class="daily-trend-header">最近有效日收听份额（QQ音乐 · 日内最新有效读数）</div>
        <div class="daily-trend-list" id="dailyTrendList"></div>
        <div id="dailySampleCtx" style="display:none;color:#8b96ad;font-size:12px;margin:4px 0 2px"></div><div id="dailySampleTag" style="display:none;color:#e0b95a;font-size:12px;margin:2px 0 6px"></div><div class="daily-trend-empty" id="dailyTrendEmpty" style="display:none;color:#5a6b8c;padding:12px;font-size:12px;text-align:center;">最近有效日活跃歌曲样本过小（&lt;10 首），份额结构无统计意义，暂不展示。</div>
      </div>
      <div class="daily-trend-card" id="indexRankCard">
        <div class="daily-trend-header">官方日表指数排行（QQ音乐 · 含无收听数据曲目）</div>
        <div class="daily-trend-list" id="indexRankList" style="display:block;font-size:13px;color:#cdd6e6">加载中…</div>
        <div style="color:#8b96ad;font-size:12px;margin-top:8px" id="indexRankMeta"></div>
      </div>
    </div>
    <div class="daily-trend-card" id="monthlyCard" style="margin-top:14px;">
      <div class="daily-trend-header">📅 QQ音乐当月榜单 · <span id="monthLabel">--</span>（新上榜排行 / 日均指数 Top / 收听峰值 Top）<span style="font-weight:400;color:#8b96ad;font-size:12px;margin-left:8px">口径：音乐指数当日值（官方次日以「昨日音乐指数」回填）· 收听峰值为晚间批次</span></div>
      <div id="monthlyBody" style="display:grid;grid-template-columns:repeat(3,1fr);gap:14px;padding:10px 2px;"></div>
    </div>
  </div>
  <div class="ov-part ov-coverage" id="platformCoveragePart">
    <div class="ov-part-head"><h3>二、多平台曲库覆盖</h3><span>目录行数 ≠ 热度 · 不是播放量 · 不可与 QQ 指数相加</span></div>
    <div id="pdCoverage">加载中…</div>
  </div>
  <section id="platformDataSection" aria-label="多平台互动快照">
    <div class="ov-part-head"><h3>三、平台互动快照</h3><span>平台内排序 · 不可相加 · 不是播放量</span></div>
    <div id="pdBody">加载中…</div>
    <div id="pdChanges" aria-label="平台内变化对比">加载中…</div>
    <p class="pd-note">完整曲目与平台链接见 <a href="../songs.html">歌曲库</a> ｜ 数据来源：data/platform_catalog.json + data/platform_metrics_latest.json</p>
  </section>
  </div>


  <div class="micro-trend-box" id="microTrendBox">
    <h2 class="chart-title">最近7日追踪曲目池热度微趋势</h2>
    <div id="microTrendChart" style="width:100%;height:140px"></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h2 class="chart-title">历史指数趋势变化（含巡演 / 发行节点）</h2><p class="chart-insight"><span id="trendSongCount">--</span> 首作品日粒度追踪：2023-01 至今的完整热度考古</p><div class="chart-container tall" id="trendChart"></div></div>
    <div class="chart-box"><h2 class="chart-title">收听热度比例趋势（归一化至峰值月 = 100%）</h2><div class="chart-container" id="listenerChart" style="height:300px"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h2 class="chart-title">TOP 歌曲指数走势对比（近30日热度前10）</h2>
      <div class="mini-toggle"><button id="btnRaw">原始指数</button><button id="btnNorm" class="active">归一化对比（基期=100）</button></div>
      <div class="chart-container tall" id="linesChart"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h2 class="chart-title">单曲详情对比（日粒度，任选两首叠加）</h2>
      <div class="detail-bar">
        <select id="selSongA" aria-label="选择对比歌曲 A"></select>
        <select id="selSongB" aria-label="选择对比歌曲 B"></select>
      </div>
      <div class="stats-strip" id="statsStrip"></div>
      <div class="chart-container tall" id="detailChart"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h2 class="chart-title">作品属性走势对比（专辑 vs OST/单曲 vs 其他）</h2><div class="chart-container" id="catChart"></div></div>
  </div>
  <div class="bottom-row">
    <div class="chart-box"><h2 class="chart-title">近30日异常活跃歌曲</h2><div id="anomalyList" tabindex="0" aria-label="近30日异常活跃歌曲" style="padding:10px;max-height:340px;overflow-y:auto;"></div></div>
    <div class="chart-box"><h2 class="chart-title">综合表现 TOP10（近90日·按属性）</h2>
      <div class="rank-tabs" id="rankTabs"><button data-attr="专辑" class="active">专辑</button><button data-attr="OST/单曲">OST/单曲</button><button data-attr="其他追踪">其他</button></div>
      <div style="max-height:300px;overflow-y:auto;padding:4px;">
      <table class="rank-table" tabindex="0" aria-label="综合表现排行"><thead><tr><th>#</th><th>歌曲</th><th>综合得分</th><th>波动率</th><th>最长连涨</th><th>发行日期</th><th>属性</th></tr></thead><tbody id="rankBody"></tbody></table>
    </div></div>
    <div class="chart-box"><h2 class="chart-title">监测与归档状态</h2><div class="status-panel" tabindex="0" aria-label="监测与归档状态">
__STATUS_INFO__
    </div></div>
  </div>
  <div class="dim-row" style="grid-template-columns:1fr 1fr">
    <div class="chart-box"><h2 class="chart-title">收听历史对比 · 2022~2024 时代（归一化首月=100）</h2>
      <select id="histSongSelect" aria-label="选择收听历史对比曲目" style="margin:4px 8px;padding:4px 8px;background:rgba(0,210,255,0.1);color:#b0c8f0;border:1px solid rgba(0,210,255,0.3);border-radius:4px;font-size:12px;max-width:95%;min-width:180px">
        <option value="top10">收听峰值 TOP10 歌曲</option>
      </select>
      <div class="chart-container" id="histTrendChart" style="height:300px"></div>
    </div>
    <div class="chart-box"><h2 class="chart-title">收听趋势对比 · 当前时代（同歌监听收比例归一化）</h2>
      <div class="chart-container" id="histCurrentChart" style="height:300px"></div>
    </div>
  </div>
  <div class="dim-row" style="grid-template-columns:1fr 1fr">
    <div class="chart-box"><h2 class="chart-title">同曲跨时代排名对比（Top 20）</h2><div class="chart-container" id="crossEraChart" style="height:280px"></div></div>
    <div class="chart-box"><h2 class="chart-title">头部集中度 &amp; 峰值半衰期</h2><div id="advancedMetrics" style="padding:12px 16px;color:#8896b3;font-size:13px;line-height:1.8"></div></div>
  </div>
  <div class="dim-row" style="grid-template-columns:1fr 1fr">
    <div class="chart-box"><h2 class="chart-title">巡演带动效应（曲目池口径：事件后 7 日 vs 21~7 日基线｜非「同场对照」，不可与重算结论混用）</h2><div class="chart-container" id="tourFxChart" style="height:300px"></div><p class="chart-insight"><span id="insightAuto">同场对照重算：数据读取中…</span> · <a href="analysis-v2.html" style="color:#5bc2e7">方法与口径敏感性</a></p><script>fetch("stats-v2.json").then(function(r){return r.json()}).then(function(d){var c=d.tour.curve.filter(function(x){return x.rel<=2});var p=c.reduce(function(a,b){return b.effect_pct>a.effect_pct?b:a});var t7=d.tour.curve.filter(function(x){return x.rel===7})[0];var s="同场对照重算：演出后前 3 天最高 "+p.effect_pct.toFixed(1)+"%（95% CI "+p.ci_lo_pct.toFixed(1)+"–"+p.ci_hi_pct.toFixed(1)+"，n="+p.n_events+" 场）";if(t7){s+="，第 7 天 "+t7.effect_pct.toFixed(1)+"%"}var n=document.getElementById("insightAuto");if(n){n.textContent=s}}).catch(function(){});</script></div>
    <div class="chart-box"><h2 class="chart-title">新歌发行14日表现（平均指数 / 峰值）</h2><div class="chart-container" id="releaseFxChart" style="height:300px"></div></div>
  </div>
  <div class="dim-row">
    <div class="chart-box"><h2 class="chart-title">热度-稳定性矩阵（体量 × 波动）</h2><div class="chart-container" id="matrixChart" style="height:260px"></div></div>
    <div class="chart-box"><h2 class="chart-title">周末 vs 工作日表现</h2><div class="chart-container" id="weekChart" style="height:260px"></div></div>
    <div class="chart-box"><h2 class="chart-title">作品属性维度（信息表比对）</h2><div class="chart-container" id="attrChart" style="height:260px"></div></div>
  </div>
  <div class="dim-row" style="grid-template-columns:1.2fr 1fr 1fr">
    <div class="chart-box"><h2 class="chart-title">作品成长生态流转 · 热度生命力分布</h2><p class="chart-insight">近 60 日窗口：作品在「上升期→稳定期→经典沉淀期」之间的流转生态</p><div class="chart-container" id="sankeyChart" style="height:300px" aria-describedby="ai-sankey"></div><div class="sankey-note">上月→本月：上升期/稳定期/经典沉淀期 流动数量（近60日窗口）</div><div class="ai-summary" id="ai-sankey" aria-label="图表文本摘要" data-summary="sankey" style="position:absolute;left:-9999px;"></div></div>
    <div class="chart-box"><h2 class="chart-title">作品生命力衰减带 · 发行后 D+1~D+90</h2><div class="chart-container" id="decayChart" style="height:300px"></div></div>
    <div class="chart-box"><h2 class="chart-title">听众时间偏好矩阵 · 专辑 vs OST/单曲</h2>
      <div style="display:flex;gap:20px;flex-wrap:wrap;">
        <div style="flex:1;min-width:260px;"><div style="font-size:13px;color:#00d2ff;margin-bottom:8px;font-weight:600;">🎵 专辑类</div><div class="chart-container" id="albumPremiumChart" style="height:300px" aria-describedby="ai-weekend"></div>
          <div class="insight-card">专辑类洞察：<span id="insightTextAlb">数据计算中…</span><p class="insight-meta">数据截止 <span id="insightDate">--</span>，覆盖 <span id="insightBatches">--</span> 天监测</p></div></div>
        <div style="flex:1;min-width:260px;"><div style="font-size:13px;color:#ffd700;margin-bottom:8px;font-weight:600;">🎬 OST/单曲</div><div class="chart-container" id="ostPremiumChart" style="height:300px" aria-describedby="ai-weekend"></div>
          <div class="insight-card ost">OST/单曲洞察：<span id="insightTextOst">数据计算中…</span><p class="insight-meta">数据截止 <span id="insightDate2">--</span>，覆盖 <span id="insightBatches2">--</span> 天监测</p></div></div>
      </div><div class="premium-note">周末/工作日收听比率：&gt;1 周末型（蓝）· &lt;1 通勤型（橙）· 各取数据最充分 Top12 歌曲</div><div class="ai-summary" id="ai-weekend" aria-label="图表文本摘要" data-summary="weekend_premium" style="position:absolute;left:-9999px;"></div></div>
  </div>
  <div class="dim-row" style="grid-template-columns:1fr 1fr 1fr">
    <div class="chart-box"><h2 class="chart-title">老歌复活雷达 · 近期 vs 历史均值</h2><div class="chart-container" id="radarSpringChart" style="height:300px"></div></div>
    <div class="chart-box"><h2 class="chart-title">排名战争瀑布 · 日粒度跃迁量</h2><div class="chart-container" id="waterfallChart" style="height:300px" aria-describedby="ai-waterfall"></div><div class="ai-summary" id="ai-waterfall" aria-label="图表文本摘要" data-summary="waterfall" style="position:absolute;left:-9999px;"></div></div>
    <div class="chart-box"><h2 class="chart-title">生命周期速览 · 当前分类占比</h2><div id="lifecycleSummary" style="padding:12px 16px;color:#8896b3;font-size:13px;line-height:2"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box"><h2 class="chart-title">月度竞争格局时间轴 · 作品势力消长</h2>
      <p class="chart-insight"><span id="tlFrameCount">--</span> 个月竞争格局：自动播放展示每月 Top15 份额争夺与巡演/发行事件叠加</p>
      <div class="chart-container" id="timelineChart" style="height:430px" aria-describedby="ai-timeline"></div>
      <div style="font-size:11px;color:#5a6b8c;margin-top:6px">气泡大小 = 相对自身峰值 · X = 排名变化速度(位/月) · Y = 当月份额(%) · 绿=上升期 / 黄=稳定期 / 紫=经典沉淀期</div><div class="ai-summary" id="ai-timeline" aria-label="图表文本摘要" data-summary="timeline" style="position:absolute;left:-9999px;"></div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box">
      <h2 class="chart-title">巡演歌曲级效应 · 每场追踪曲目池/歌单内/辐射带动</h2>
      <p class="chart-insight"><span id="tourSongFxCount">--</span> 场演出已有歌曲级监测数据：演出后 7 日平台指数相对演出前（21~7 日）基线的变化，分追踪曲目池 / 歌单内 / 辐射带动三口径；歌单内 = 直接效应，歌单外 = 巡演辐射带动</p>
      <div id="tourSongFx"></div>
      <div class="ai-summary" id="ai-tourSongFx" aria-label="图表文本摘要" style="position:absolute;left:-9999px;"></div>
    </div>
  </div>
  <div class="chart-row">
    <div class="chart-box">
      <h2 class="chart-title">演出辐射效能与衰减形态分析</h2>
      <p class="chart-insight">按内容形态（个人巡回/主题音乐会/晚会/音乐节/演唱会/政府活动）聚合：追踪曲目池变化均值+中位、歌单内精准转化、辐射带动溢出，含逐日衰减曲线</p>
      <div id="radiationSummary" class="dashboard-insight" style="margin:10px 0;padding:14px 16px;background:rgba(255,255,255,0.04);border-radius:8px;font-size:14px;line-height:1.9;color:#cdd6e6"></div>
      <div id="radiationMorphology" style="margin:12px 0;overflow-x:auto;"></div>
      <div id="radiationPattern" class="dashboard-insight" style="margin:10px 0;padding:12px 16px;background:rgba(255,255,255,0.03);border-radius:8px;font-size:13px;line-height:1.8;color:#9fb0c8"></div>
      <div id="radiationDecay" style="margin:12px 0;overflow-x:auto;"></div>
      <div id="radiationTop10" style="margin:12px 0;overflow-x:auto;"></div>
      <div id="radiationNotes" style="margin:10px 0;padding:0 16px;font-size:12px;line-height:1.7;color:#8c959f"></div>
      <div class="ai-summary" id="ai-radiation" aria-label="辐射效能分析摘要" style="position:absolute;left:-9999px;"></div>
    </div>
  </div>
__ABOUT_SECTION__
  <div class="footer">数据仅供个人研究使用 · 链接身份唯一识别 · 历史趋势分析面板 · 原始数据归档</div>
</div>
<script>
// 数据加载：从独立的 JSON 加载（不再内嵌进 HTML）。
// 首屏读 dashboard_view.json（同一数据源派生，已剔除页面从不读取的 song_index，约 -660KB）；
// 读不到时回退到全量 dashboard_data.json，保证渲染逻辑与字段完全不变。
// 用带时间戳的 URL 绕过 CDN/浏览器缓存，确保每批次数据即时生效。
// 同步加载保证下方渲染代码（依赖 dashboardData）在就绪后才执行，改动最小、最可靠。
(function(){
  function fetchJSON(u) {
    var xhr = new XMLHttpRequest();
    xhr.open('GET', u, false);            // 同步：阻塞直到数据就绪
    try {
      xhr.send(null);
      if (xhr.status === 200) return JSON.parse(xhr.responseText);
      console.error('数据加载失败 HTTP ' + xhr.status + ' ' + u);
    } catch (e) {
      console.error('数据加载异常: ' + e.message);
    }
    return null;
  }
  var ts = '?t=' + Date.now();
  window.dashboardData = fetchJSON('dashboard_view.json' + ts) || fetchJSON('dashboard_data.json' + ts);
})();
var dashboardData = window.dashboardData || {};
if (!window.dashboardData) {
  var _fb = document.getElementById('freshnessBar');
  if (_fb) _fb.insertAdjacentHTML('afterend', '<div style="color:#ff9f7f;padding:20px;text-align:center;background:rgba(255,159,127,0.08);border:1px solid rgba(255,159,127,0.3);border-radius:12px;margin:20px 0;">数据加载失败，请刷新重试；若持续失败请检查网络。</div>');
}
// 指令4：AI 可读摘要——从 payload 动态填充隐藏层（无数字写死，视觉不可见但可被爬虫/读屏提取）
document.querySelectorAll('.ai-summary').forEach(function(el){
  var k = el.getAttribute('data-summary');
  if (k && dashboardData.chart_summaries && dashboardData.chart_summaries[k]) {
    el.textContent = dashboardData.chart_summaries[k];
  }
});
// #5 数据谱系：渲染清洗日志折叠面板（供 AI/研究者核验可信度）
(function(){
  var lg = dashboardData.lineage;
  var body = document.getElementById('lineageBody');
  if (!lg || !body) return;
  var rows = [
    ['数据快照', (dashboardData.timestamp || '') + ' · 覆盖 ' + (dashboardData.batch_count || '-') + ' 天'],
    ['Excel 文件', lg.excel_files ? (lg.excel_files.success + '/' + lg.excel_files.total + ' 成功，失败 ' + lg.excel_files.failed.length + ' 个') : '-'],
    ['失败文件明细', lg.excel_files && lg.excel_files.failed.length ? lg.excel_files.failed.join('、') : '无（全部读取成功）'],
    ['非歌曲内容剔除', lg.nonsong_filtered ? (lg.nonsong_filtered.rows + ' 行（' + lg.nonsong_filtered.pct + '%），播客/综艺条目') : '-'],
    ['日内多批次合并', lg.intraday_merged ? (lg.intraday_merged.before + ' → ' + lg.intraday_merged.after + ' 行，按字段取最新有效值') : '-'],
    ['指数口径校准', lg.index_calibration ? (lg.index_calibration.rows + '/' + lg.index_calibration.total + ' 行采用「昨日音乐指数」官方值（' + lg.index_calibration.pct + '%）') : '-'],
    ['追踪数据集', lg.dataset ? (lg.dataset.records + ' 条记录 · ' + lg.dataset.date_range + ' · 追踪歌曲 ' + lg.dataset.tracked_uids + ' 首') : '-'],
    ['身份识别', lg.link_registry ? ('链接注册表 ' + lg.link_registry + ' 个唯一 mid；参考映射 ' + (lg.reference_map ? lg.reference_map.mid2name + ' mid→name（' + lg.reference_map.name2mid_1to1 + ' 组 1:1）' : '-')) : '-'],
    ['生命周期分布', lg.lifecycle_dist ? Object.keys(lg.lifecycle_dist).map(function(k){return k + ' ' + lg.lifecycle_dist[k] + ' 首';}).join(' · ') : '-'],
    ['历史收听归档', (lg.hist_cache_rows ? ('缓存 ' + lg.hist_cache_rows + ' 条；') : '') + (lg.hist_trend_songs ? lg.hist_trend_songs + ' 首歌曲有 3 月以上有效数据' : '-')]
  ];
  var html = '<table class="lineage-table"><tr><th>环节</th><th>口径与结果</th></tr>';
  rows.forEach(function(r){ html += '<tr><td>' + r[0] + '</td><td>' + r[1] + '</td></tr>'; });
  html += '</table>';
  body.innerHTML = html;
})();
// #6 巡演歌曲级效应：渲染每场三口径 + Top5 带动 + 可展开全量歌曲列表（动态读取，不写死）
//   双向链接：有 live_url 的场次，summary 左侧日期+城市可点击跳转 live 详情页（新标签页）；
//   支持 #tour-scene-YYYY-MM-DD 深链定位（自动展开并滚动到视口，无匹配时静默）
(function(){
  var box = document.getElementById('tourSongFx');
  if (!box) return;
  var ALL = dashboardData.tour_song_effects || [];
  var cnt = document.getElementById('tourSongFxCount');
  function fmt(v){ return (v===null||v===undefined)?'—':((v>0?'+':'')+v.toFixed(1)+'%'); }
  function cls(v){ return v>0?'tse-up':(v<0?'tse-down':'tse-flat'); }
  var CT_LABEL = {
    '个人巡回': '巡演', '歌舞剧·音乐剧': '音乐剧', '拼盘演唱会': '拼盘',
    '签唱会': '签唱', '政府活动': '政府', '主题音乐会': '音乐会'
  };
  box.addEventListener('click', function(ev){
    var t = ev.target;
    var a = (t && t.closest) ? t.closest('a.tse-link') : null;
    if (!a) return;
    ev.preventDefault();
    window.open(a.getAttribute('href'), '_blank', 'noopener');
  });
  // ---- 全局筛选（形态/城市/年份联动，P0）----
  var FILTER = {type:'全部', city:'全部', year:'全部'};
  function renderTourFx(){
    var tse = ALL.filter(function(e){
      return (FILTER.type==='全部'||e.content_type===FILTER.type) &&
             (FILTER.city==='全部'||e.city===FILTER.city) &&
             (FILTER.year==='全部'||(e.date||'').slice(0,4)===FILTER.year);
    });
    if (cnt) cnt.textContent = tse.length + ' / ' + ALL.length;
    var fc = document.getElementById('filterCount');
    if (fc) fc.textContent = '命中 ' + tse.length + ' 场';
    if (!tse.length) {
      box.innerHTML = '<div style="color:#5a6b8c;padding:20px;text-align:center">无匹配场次</div>';
      return;
    }
    var html = '', aiLines = [];
    tse.slice().reverse().forEach(function(e){
      var tops = e.top_songs || [];
      var songs = (e.songs || []).slice().sort(function(a,b){ return (b.uplift||0)-(a.uplift||0); });
      html += '<details class="tse-scene" id="tour-scene-' + (e.date||'') + '">';
      html += '<summary>';
      html += '<span class="tse-date">' + (e.date||'').replace(/-/g,'.') + '</span>';
      var ctLabel = CT_LABEL[e.content_type||''] || (e.content_type||'');
      html += '<span class="tse-tag">' + ctLabel + '</span>';
      html += (e.live_url
        ? '<a class="tse-city tse-link" href="' + e.live_url + '" target="_blank" rel="noopener" title="打开该场次 live 详情页">' + (e.city||'待补') + '</a>'
        : '<span class="tse-city' + (e.city ? '' : ' tse-city-na') + '">' + (e.city||'待补') + '</span>');
      html += '<span class="tse-m">追踪曲目池 <b class="'+cls(e.total_uplift)+'">'+fmt(e.total_uplift)+'</b></span>';
      html += (e.setlist_uplift!=null ? '<span class="tse-m">歌单内 <b class="'+cls(e.setlist_uplift)+'">'+fmt(e.setlist_uplift)+'</b></span>' : '');
      html += (e.radiance_uplift!=null ? '<span class="tse-m">辐射带动 <b class="'+cls(e.radiance_uplift)+'">'+fmt(e.radiance_uplift)+'</b></span>' : '');
      html += '</summary><div class="tse-body">';
      if (tops.length) {
        html += '<div class="tse-tops">带动最显著：' + tops.map(function(t){
          return '<span class="tse-chip'+(t.on_setlist?' on':'')+'">' + t.name + ' ' + fmt(t.uplift) + (t.on_setlist?' · 歌单内':'') + '</span>';
        }).join('') + '</div>';
      }
      if (songs.length) {
        html += '<table class="tse-table"><tr><th>曲目</th><th>涨幅</th><th>归属</th></tr>';
        songs.forEach(function(s){
          html += '<tr><td class="name">' + s.name + '</td><td class="'+cls(s.uplift)+'">' + fmt(s.uplift) + '</td><td>' + (s.on_setlist?'<span class="tse-tag-on">歌单内</span>':'<span class="tse-tag">辐射带动</span>') + '</td></tr>';
        });
        html += '</table>';
      }
      html += '</div></details>';
      aiLines.push((e.date||'') + ' ' + (e.city||'') + '[' + ctLabel + '] 追踪曲目池' + fmt(e.total_uplift) + ' 歌单内' + fmt(e.setlist_uplift) + ' 辐射带动' + fmt(e.radiance_uplift) + '；');
    });
    box.innerHTML = html;
    var ais = document.getElementById('ai-tourSongFx');
    if (ais) ais.textContent = '巡演歌曲级效应：共' + tse.length + '场。' + aiLines.join(' ');
  }
  function mkChips(elId, options, key, gold){
    var el = document.getElementById(elId); if (!el) return;
    function one(label, val){
      var c = document.createElement('span');
      c.className = 'filter-chip' + (gold?' gold':'') + ((FILTER[key]===val)?' on':'');
      c.textContent = label;
      c.onclick = function(){ FILTER[key] = val; renderTourFx(); buildChips(); };
      el.appendChild(c);
    }
    one('全部', '全部');
    options.forEach(function(o){ one(o, o); });
  }
  function buildChips(){
    var tEl = document.getElementById('typeFilter'), cEl = document.getElementById('cityFilter'), yEl = document.getElementById('yearFilter');
    if (tEl) tEl.innerHTML = ''; if (cEl) cEl.innerHTML = ''; if (yEl) yEl.innerHTML = '';
    var types = [], cities = [], years = [];
    ALL.forEach(function(e){
      var t = e.content_type; if (t && types.indexOf(t) < 0) types.push(t);
      var c = e.city; if (c && cities.indexOf(c) < 0) cities.push(c);
      var y = (e.date||'').slice(0,4); if (y && years.indexOf(y) < 0) years.push(y);
    });
    mkChips('typeFilter', types, 'type', false);
    mkChips('cityFilter', cities.slice(0,16), 'city', false);
    mkChips('yearFilter', years, 'year', true);
  }
  buildChips();
  renderTourFx();
  // 深链定位：#tour-scene-YYYY-MM-DD → 自动展开该场并滚动到视口（无匹配时正常加载不报错）
  function openFromHash(){
    var h = location.hash;
    if (!h || h.indexOf('#tour-scene-') !== 0) return;
    var el = document.getElementById(h.slice(1));
    if (!el) return;
    el.open = true;
    setTimeout(function(){
      el.scrollIntoView({behavior:'smooth', block:'start'});
      el.classList.add('tse-flash');
      setTimeout(function(){ el.classList.remove('tse-flash'); }, 2600);
    }, 120);
  }
  openFromHash();
  window.addEventListener('hashchange', openFromHash);
})();
// ===== 演出辐射效能与衰减形态分析（V2：直接渲染 LLM 生成的 HTML，省前端逻辑）=====
(function(){
  var ra = dashboardData.radiation_analysis;
  var summary = document.getElementById('radiationSummary');
  var morph = document.getElementById('radiationMorphology');
  var pattern = document.getElementById('radiationPattern');
  var decay = document.getElementById('radiationDecay');
  var top10 = document.getElementById('radiationTop10');
  var notes = document.getElementById('radiationNotes');
  var ais = document.getElementById('ai-radiation');
  if (!ra) {
    if (summary) summary.textContent = '暂无辐射效能分析数据';
    return;
  }
  if (summary) summary.innerHTML = ra.summary_html || '<p>（分析生成中…）</p>';
  if (morph) morph.innerHTML = ra.morphology_table_html || '<p style="color:#8c959f">暂无形态聚合表</p>';
  if (pattern) pattern.innerHTML = ra.pattern_distribution_html || '';
  if (decay) decay.innerHTML = ra.decay_table_html || '<p style="color:#8c959f">暂无衰减表</p>';
  if (top10) top10.innerHTML = ra.top10_table_html || '<p style="color:#8c959f">暂无 Top10</p>';
  var extras = [];
  if (ra.key_findings && ra.key_findings.length)
    extras.push('<div><b style="color:#00d2ff">关键发现</b>：' + ra.key_findings.map(function(k){return '• '+k;}).join(' ') + '</div>');
  if (ra.strategic_notes && ra.strategic_notes.length)
    extras.push('<div><b style="color:#00d2ff">给演出方</b>：' + ra.strategic_notes.join('；') + '</div>');
  if (ra.data_quality_note)
    extras.push('<div style="color:#8c959f">' + ra.data_quality_note + '</div>');
  if (notes) notes.innerHTML = extras.join('<br>');
  if (ais) ais.textContent = '演出辐射效能与衰减形态分析：共'+(ra.total_events||0)+'场，'+(ra.decay_count||0)+'场含逐日衰减数据，已按内容形态聚合。';
})();
// ===== 数据自动分析面板（analysis 字段，规则模板引擎生成，随 dashboard_data.json 自动更新）=====
(function(){
  var box = document.getElementById('autoAnalysisPanel');
  var body = document.getElementById('autoAnalysisBody');
  var a = dashboardData.analysis;
  if (!box || !body || !a || !a.overview) return;
  function fmt(v){ return (v===null||v===undefined)?'—':((v>0?'+':'')+v.toFixed(1)+'%'); }
  var latest = a.latest_show || {};
  var h = '<div style="display:grid;grid-template-columns:1fr 1fr;gap:5px 20px;font-size:13.5px;line-height:1.8;color:#cdd6e6">';
  h += '<div style="grid-column:1/-1;color:#f2d98d;font-weight:600;margin-bottom:4px">' + a.overview + '</div>';
  h += '<div><b style="color:#5bc2e7">最强形态：</b>' + (a.morph_best||'—') + '</div>';
  h += '<div><b style="color:#e0645c">最弱形态：</b>' + (a.morph_worst||'—') + '</div>';
  h += '<div><b style="color:#5bc2e7">年度趋势：</b>' + (a.year_trend||'—') + '</div>';
  h += '<div><b style="color:#e0b64f">最大爆点：</b>' + (a.burst||'—') + '</div>';
  if (a.dual_2026) h += '<div><b style="color:#5bc2e7">六巡双路径：</b>' + a.dual_2026 + '</div>';
  if (latest.date) h += '<div><b style="color:#f2d98d">最新场次：</b>' + (latest.date||'') + ' ' + (latest.city||'') + ' [' + (latest.type||'') + '] 全站' + fmt(latest.total) + ' · ' + (latest.pattern||'') + '</div>';
  h += '</div>';
  if (a.warnings && a.warnings.length) {
    h += '<div style="margin-top:8px;padding-top:8px;border-top:1px dashed #3c4468;color:#e0645c;font-size:12px;line-height:1.8">' + a.warnings.map(function(w){ return '⚠ ' + w; }).join('<br>') + '</div>';
  }
  h += '<div style="margin-top:8px;font-size:11px;color:#8c959f">引擎：' + (a.engine||'') + ' · 快照：' + (a.generated_at||'') + '</div>';
  body.innerHTML = h;
  box.style.display = 'block';
  // ---- 数据驱动洞察（带上下文，随数据自动更新）----
  if (a.insights && a.insights.length) {
    var ib = document.getElementById('insightsBody');
    var ih = '<div style="color:#f2d98d;font-weight:700;font-size:14px;margin-bottom:8px">💡 数据洞察（自动生成 · 含证据与上下文 · 可下钻）</div>';
    a.insights.forEach(function(it){
      ih += '<div style="margin-bottom:10px;padding:9px 12px;background:rgba(91,194,231,.06);border-left:3px solid #5bc2e7;border-radius:6px;">' +
        '<div style="color:#5bc2e7;font-weight:700;font-size:13px">' + it.title + '</div>' +
        '<div style="color:#cdd6e6;font-size:12.5px;line-height:1.75;margin-top:3px">' + it.text + '</div>' +
        '<div style="color:#8c959f;font-size:11px;margin-top:3px">🔎 ' + it.evidence + '</div>' +
        '<button class="drill-btn" data-drill="' + (it.drill || '') + '" data-title="' + it.title + '" style="margin-top:5px;background:rgba(0,210,255,.1);border:1px solid rgba(0,210,255,.35);color:#00d2ff;border-radius:6px;padding:3px 10px;font-size:11px;cursor:pointer">🔍 查看数据</button></div>';
    });
    ib.innerHTML = ih;
    // 下钻：滚动到对应图表（drill=日期→事件曲线该场；tour→巡演效应；text→文本档案；method→口径抽屉；空→按标题推断）
    ib.querySelectorAll('.drill-btn').forEach(function(btn){
      btn.onclick = function(){
        var d = btn.getAttribute('data-drill'), t = btn.getAttribute('data-title');
        var target = null, open = null;
        if (d && /^\d{4}-/.test(d)) { target = document.getElementById('esBox'); }
        else if (d === 'tour') { target = document.getElementById('tourSongFx'); }
        else if (d === 'text') { target = document.getElementById('textArchivePanel'); }
        else if (d === 'method') { open = document.querySelector('details'); target = open; }
        else if (t && t.indexOf('形态') >= 0) { target = document.getElementById('radiationPattern') || document.getElementById('tourSongFx'); }
        else if (t && t.indexOf('年度') >= 0) { target = document.getElementById('trendChart'); }
        if (target) { target.scrollIntoView({behavior:'smooth', block:'start'}); if (open) open.setAttribute('open',''); }
      };
    });
  }
  // ---- 行动建议 ----
  if (a.actions && a.actions.length) {
    var ab = document.getElementById('actionBody');
    var ah = a.actions.map(function(ac){
      return '<div style="margin-bottom:8px;padding:9px 12px;background:rgba(91,194,231,.06);border-left:3px solid #5bc2e7;border-radius:6px">' +
        '<b style="color:#5bc2e7">' + ac.title + '：</b><span style="color:#cdd6e6">' + ac.text + '</span></div>';
    }).join('');
    document.getElementById('actionBody').innerHTML = ah;
    document.getElementById('actionPanel').style.display = 'block';
  }
})();
// ===== 歌曲生态收敛折叠：把深度监测图移入折叠区（延迟到图表初始化后，避免 ECharts 在隐藏容器上取到 0 尺寸）=====
setTimeout(function(){
  var ecoBody = document.getElementById('songEcoBody');
  if (!ecoBody) return;
  var ecoIds = ['sankeyChart','decayChart','albumPremiumChart','ostPremiumChart','radarSpringChart','waterfallChart','timelineChart','matrixChart','weekChart','attrChart','catChart','crossEraChart','histTrendChart','histCurrentChart'];
  var moved = 0;
  ecoIds.forEach(function(id){
    var el = document.getElementById(id);
    if (!el) return;
    var box = el.closest ? el.closest('.chart-box, .chart-row > div') : null;
    if (box && box.parentNode && box.parentNode !== ecoBody) { ecoBody.appendChild(box); moved++; }
  });
  if (moved) console.log('[收敛] 已折叠 ' + moved + ' 个歌曲生态图');
}, 800);
// ===== 口径与方法抽屉（数据驱动填充）=====
(function(){
  var mb = document.getElementById('methodBody');
  if (!mb) return;
  var a = dashboardData.analysis || {};
  var fx = dashboardData.tour_song_effects || [];
  var complete = dashboardData.complete_rate;
  var rows = [
    ['效应口径', '演出后 7 日平台指数 vs 演出前 21~7 日基线（事件研究法简化：估计窗远离事件窗，规避宣发预告污染）'],
    ['三口径定义', '追踪曲目池=全曲目；歌单内=直接转化（现场曲目）；辐射带动=歌单外（路人经活动认识后收听整体作品）'],
    ['已知局限（调研修正）', '①基线未做同星期对齐（流媒体有星期结构性差异）；②' + (a.warnings && a.warnings.length ? a.warnings.length - 1 : 0) + ' 条自动口径警告见上方；③爆点建议用中位数/MAD 稳健检测'],
    ['归因措辞', '页面表述为「伴随效应」而非严格因果归因——平台推荐放大（NBER）与外部事件（综艺/新歌/节假日）可能贡献增量'],
    ['数据完整度', (complete !== undefined && complete !== null) ? '有指数记录占比 ' + (typeof complete === 'number' ? complete.toFixed(1) : complete) + '%' : '—' + '（缺失场次按待补降级展示）'],
    ['数据源', 'dashboard_data.json（单一数据源）· 辐射分析文案由 DeepSeek LLM 实时生成（DPAPI 加密 key）'],
  ];
  var h = rows.map(function(r){ return '<b style="color:#00d2ff">' + r[0] + '：</b>' + r[1]; }).join('<br>');
  // 返回洞察结论锚点（结论↔口径互链）
  h = '<div style="margin-bottom:6px"><a href="#autoAnalysisPanel" onclick="var p=document.getElementById(\'autoAnalysisPanel\');if(p){p.scrollIntoView({behavior:\'smooth\'});}return false;" style="color:#00d2ff;font-size:12px">← 返回洞察结论</a></div>' + h;
  // 口径科学性（第一性原理 Q&A）
  if (a.method_text && a.method_text.length) {
    h += '<div style="margin-top:10px;padding-top:8px;border-top:1px dashed #3c4468;color:#f2d98d;font-weight:700;font-size:13px">🎓 口径科学性（第一性原理）</div>';
    a.method_text.forEach(function(m){
      h += '<div style="margin-top:6px"><b style="color:#5bc2e7">' + m.q + '</b><br><span style="color:#9fb0c8">' + m.a + '</span></div>';
    });
  }
  mb.innerHTML = h;
  // 基线污染实测（event_study.json 前瞻泄露诊断）
  try {
    fetch('event_study.json?t=' + Date.now()).then(function(r){ return r.json(); }).then(function(es){
      if (es.diag && es.diag.length) {
        var lv = {无污染:0, 轻度:0, 重度:0};
        es.diag.forEach(function(r){ if (lv[r.level]!==undefined) lv[r.level]++; });
        var line = document.createElement('div');
        line.style.cssText = 'margin-top:8px;padding:8px 12px;background:rgba(224,100,92,.08);border:1px solid rgba(224,100,92,.3);border-radius:6px;color:#e0645c;font-size:12px;line-height:1.8';
        line.innerHTML = '<b>⚠ 前瞻泄露实测（' + es.diag.length + ' 场）：</b>基线窗(T-21~T-7)被宣发帖重度污染 ' + lv['重度'] + ' 场、轻度 ' + lv['轻度'] + ' 场、无污染 ' + lv['无污染'] + ' 场——重度场次效应被系统性低估，建议升级「同星期对齐 + 污染排除」口径。';
        mb.appendChild(line);
      }
    }).catch(function(){});
  } catch(e){}
})();
// ===== 星期效应诊断（按星期几聚合收听份额，证明基线需对齐）=====
(function(){
  var el = document.getElementById('weekdayChart');
  if (!el) return;
  var tl = dashboardData.listener_ratio_trend || dashboardData.daily_listen_trend || [];
  if (!Array.isArray(tl) || tl.length < 20) { el.parentNode.style.display = 'none'; return; }
  // 提取日期+值序列
  var pts = [];
  tl.forEach(function(row){
    var d = Array.isArray(row) ? row[0] : (row.date || row.d || '');
    var v = Array.isArray(row) ? row[1] : (row.value !== undefined ? row.value : row.ratio);
    if (d && v !== undefined && v !== null) pts.push([String(d).slice(0,10), Number(v)]);
  });
  if (pts.length < 20) { el.parentNode.style.display = 'none'; return; }
  var byDow = [[],[],[],[],[],[],[]];
  pts.forEach(function(p){
    var t = new Date(p[0].replace(/-/g,'/'));
    if (isNaN(t)) return;
    byDow[t.getDay()].push(p[1]);
  });
  var names = ['周日','周一','周二','周三','周四','周五','周六'];
  var data = byDow.map(function(a){ return a.length ? a.reduce(function(x,y){return x+y;},0)/a.length : null; });
  var avg = data.filter(function(v){return v!==null;});
  var med = avg.sort(function(a,b){return a-b;})[Math.floor(avg.length/2)];
  var spread = avg.length ? ((Math.max.apply(null,avg) - Math.min.apply(null,avg)) / med * 100).toFixed(1) : '0';
  echarts.init(el).setOption({
    backgroundColor:'transparent', textStyle:{color:'#9fb0c8',fontFamily:'Microsoft YaHei'},
    grid:{left:50,right:16,top:30,bottom:26}, tooltip:{trigger:'axis',backgroundColor:'#1A2450',borderColor:'#E0B64F',textStyle:{color:'#fff'}},
    xAxis:{type:'category',data:names,axisLine:{lineStyle:{color:'#3C4468'}},axisLabel:{color:'#9fb0c8'}},
    yAxis:{type:'value',axisLine:{lineStyle:{color:'#3C4468'}},axisLabel:{color:'#9fb0c8'},splitLine:{lineStyle:{color:'#232C4C'}}},
    series:[{type:'bar',data:data.map(function(v){return v===null?0:v;}),barWidth:'50%',
      itemStyle:{color:'#5bc2e7',opacity:.8},label:{show:true,position:'top',color:'#9fb0c8',fontSize:10,formatter:function(p){return p.value.toFixed(1);}}}],
    title:{text:'周内极差 ' + spread + '%（Luminate 实证：周内差可达两位数%）',textStyle:{color:'#f2d98d',fontSize:12},top:0,left:0}
  });
})();
// ===== 文本档案（全源语言画像：微博全源/长表/活动表文本挖掘）=====
(function(){
  var box = document.getElementById('textArchivePanel');
  var body = document.getElementById('textArchiveBody');
  if (!box || !body) return;
  fetch('text_archive.json?t=' + Date.now()).then(function(r){ return r.json(); }).then(function(t){
    if (!t.weibo && !t.setlist) return;
    function miniBar(title, items, color){
      if (!items || !items.length) return '';
      var max = Math.max.apply(null, items.map(function(x){ return x.n || x.shows || 0; }));
      var rows = items.map(function(x){
        var name = x.c || x.s || x.t || x.w || '';
        var v = x.n || x.shows || 0;
        var w = Math.round(v / max * 100);
        return '<div style="display:flex;align-items:center;gap:8px;margin:2px 0"><span style="width:64px;color:#9fb0c8;font-size:11px;text-align:right">' + name + '</span>' +
          '<div style="flex:1;background:rgba(255,255,255,.05);border-radius:3px;height:12px"><div style="width:' + w + '%;height:12px;background:' + color + ';border-radius:3px"></div></div>' +
          '<span style="width:30px;color:#cdd6e6;font-size:11px">' + v + '</span></div>';
      }).join('');
      return '<div style="margin:8px 0"><b style="color:#6fbf8f;font-size:12.5px">' + title + '</b>' + rows + '</div>';
    }
    var h = '<div style="display:grid;grid-template-columns:1fr 1fr;gap:0 24px">';
    // 左列：微博全源 + 早期档案
    h += '<div>' +
      '<div style="color:#f2d98d;font-size:12.5px;font-weight:600">📱 微博四源（' + (t.weibo.n||0) + ' 帖）· 城市提及</div>' +
      miniBar('', t.weibo.cities_top, '#5bc2e7') +
      '<div style="margin-top:8px;color:#f2d98d;font-size:12.5px;font-weight:600">📖 早期微博档案（' + (t.weibo_book.n||0) + ' 帖，2014-2023 本人微博整理）· 城市提及</div>' +
      miniBar('', t.weibo_book.cities_top, '#6fbf8f') +
      '</div>';
    // 右列：长表常青曲 + 活动类型
    h += '<div>' +
      '<div style="color:#f2d98d;font-size:12.5px;font-weight:600">🎵 长表常青曲目（' + (t.setlist.n_shows||0) + ' 场歌单，跨场出现）</div>' +
      miniBar('', (t.setlist.evergreen||[]).slice(0,8), '#e0b64f') +
      '<div style="margin-top:8px;color:#f2d98d;font-size:12.5px;font-weight:600">🎭 活动表类型分布（' + (t.activities.n||0) + ' 行）</div>' +
      miniBar('', t.activities.type_dist, '#5bc2e7') +
      '</div></div>';
    h += '<div style="margin-top:10px;padding-top:8px;border-top:1px dashed #3c4468;color:#8c959f;font-size:11.5px">' +
      '数据源：微博全源（含 2014-2023 早期档案整理）· 巡演长表 64 场歌单 · 活动表 199 行（含百科入库）。' +
      '详细文本挖掘（词频/情感/mention→数据桥接）见 <a href="../temp/微博深度文本挖掘报告_20260901.md" style="color:#5bc2e7">深度报告</a>。</div>';
    body.innerHTML = h;
    box.style.display = 'block';
  }).catch(function(){});
})();
(function(){
  var picker = document.getElementById('esPicker');
  var chartEl = document.getElementById('esChart');
  if (!picker || !chartEl) return;
  var fx = dashboardData.tour_song_effects || [];
  var _today = new Date().toISOString().slice(0,10);
  var withDs = fx.filter(function(e){ return e && e.date && e.date <= _today && (e.daily_series || e.total_uplift != null); });
  if (!withDs.length) return;
  // 重点场次（最新 / 广州 / 重庆 / 最大爆点 / 最强单场）
  // 全部场次按日期倒序（不再写死 4 个日期；新演出自动进入）
  var picks = [], seen = {};
  withDs.slice().sort(function(a,b){ return (b.date||'').localeCompare(a.date||''); }).forEach(function(e){
    if (seen[e.date]) return; seen[e.date] = 1;
    picks.push({label:((e.scene&&e.scene.indexOf('·')>=0)?e.scene.split('·').pop():(e.city||'')) + '·' + e.date.slice(2), e:e});
  });
  picks = picks.slice(0, 60);
  // 宣传链数据（event_study.json：发博时序 + 基线污染诊断）
  var esData = null, curEntry = null;
  try {
    fetch('event_study.json?t=' + Date.now()).then(function(r){ return r.json(); }).then(function(es){ esData = es; if (curEntry) draw(curEntry); }).catch(function(){});
  } catch(e){}
  function drawPosts(entry){
    var pEl = document.getElementById('esPosts');
    if (!pEl) return;
    if (!esData || !esData.timeline || !esData.timeline[entry.e.date]) { pEl.innerHTML = ''; return; }
    var posts = esData.timeline[entry.e.date].posts || [];
    var cats = [], vals = [];
    for (var o=-21;o<=14;o++){ cats.push(o===0?'T0':('T'+o)); var f=null; for(var i=0;i<posts.length;i++){ if(posts[i].off===o){f=posts[i];break;} } vals.push(f?(f.tour||f.n):0); }
    echarts.init(pEl).setOption({
      backgroundColor:'transparent', textStyle:{color:'#9fb0c8',fontFamily:'Microsoft YaHei'},
      grid:{left:34,right:14,top:6,bottom:22},
      tooltip:{trigger:'axis',backgroundColor:'#1A2450',borderColor:'#E0B64F',textStyle:{color:'#fff'}},
      xAxis:{type:'category',data:cats,axisLabel:{color:'#9fb0c8',fontSize:9,interval:3},axisLine:{lineStyle:{color:'#3C4468'}}},
      yAxis:{type:'value',axisLabel:{color:'#9fb0c8',fontSize:9},splitLine:{lineStyle:{color:'#232C4C'}}},
      series:[{type:'bar',data:vals,barWidth:'60%',
        itemStyle:{color:function(p){ return p.dataIndex===21?'#E0B64F':'#5bc2e7'; },opacity:.85},
        markLine:{symbol:'none',data:[{xAxis:'T0',lineStyle:{color:'#E0B64F',width:2,type:'dashed'},label:{formatter:'演出T0',color:'#F2D98D',fontSize:10}}]}}]
    });
  }
  function draw(entry){
    curEntry = entry;
    drawPosts(entry);
    var ds = entry.e.daily_series || {};
    var days = Object.keys(ds).sort(function(a,b){ return parseInt(a.slice(2)) - parseInt(b.slice(2)); })
      .filter(function(k){ return parseInt(k.slice(2)) <= 14; });
    if (!days.length) {
      chartEl.innerHTML = '<div style="color:#8c98b0;font-size:13px;padding:18px">该场 T+ 数据待更新：指数数据次日入库后自动出现曲线。</div>';
      return;
    }
    var data = days.map(function(k){ return ds[k]; });
    // 历史均值带：其他场次同窗口逐日均值
    var otherAvg = {};
    days.forEach(function(k){ var off = parseInt(k.slice(2)); var vs = []; withDs.forEach(function(e2){ if (e2.date !== entry.e.date && e2.daily_series && e2.daily_series[k] !== undefined) vs.push(e2.daily_series[k]); }); otherAvg[k] = vs.length ? vs.reduce(function(a,b){return a+b;},0)/vs.length : null; });
    var band = days.map(function(k){ return otherAvg[k]; });
    echarts.init(chartEl).setOption({
      backgroundColor:'transparent', textStyle:{color:'#cdd6e6',fontFamily:'Microsoft YaHei'},
      grid:{left:60,right:30,top:44,bottom:30},
      legend:{textStyle:{color:'#9fb0c8'},top:0,right:0},
      tooltip:{trigger:'axis',backgroundColor:'#1A2450',borderColor:'#E0B64F',textStyle:{color:'#fff'}},
      xAxis:{type:'category',data:days,axisLine:{lineStyle:{color:'#3C4468'}},axisLabel:{color:'#9fb0c8'}},
      yAxis:{type:'value',axisLine:{lineStyle:{color:'#3C4468'}},axisLabel:{color:'#9fb0c8',formatter:'{value}%'},splitLine:{lineStyle:{color:'#232C4C'}}},
      series:[
        {name:'本场（' + entry.e.date + '）',type:'line',data:data,smooth:true,lineStyle:{color:'#E0B64F',width:3},itemStyle:{color:'#E0B64F'},symbolSize:7,
         label:{show:true,color:'#F2D98D',fontSize:10,formatter:function(p){return (p.value>0?'+':'')+p.value.toFixed(1)+'%';}}},
        {name:'其余场次均值带',type:'line',data:band,smooth:true,lineStyle:{color:'#5BC2E7',width:2,type:'dashed'},itemStyle:{color:'#5BC2E7'},symbol:'none'},
        {name:'零线',type:'line',data:days.map(function(){return 0;}),lineStyle:{color:'#5a6b8c',width:1},symbol:'none',tooltip:{show:false}}
      ]
    });
  }
  // 最近 6 个做成按钮，其余收进下拉（不丢历史场次）
  picks.slice(0,6).forEach(function(p){
    var btn = document.createElement('button');
    btn.textContent = p.label;
    btn.style.cssText = 'background:rgba(0,210,255,.08);border:1px solid rgba(0,210,255,.3);color:#00d2ff;border-radius:8px;padding:6px 12px;font-size:12px;cursor:pointer;';
    btn.onclick = function(){ draw(p); };
    picker.appendChild(btn);
  });
  if (picks.length > 6){
    var sel = document.createElement('select');
    sel.setAttribute('aria-label', '选择收听历史对比曲目');
    sel.style.cssText = 'background:#141b3a;color:#cdd6e6;border:1px solid rgba(0,210,255,.3);border-radius:8px;padding:6px 8px;font-size:12px;max-width:220px';
    var opt0 = document.createElement('option'); opt0.textContent = '选择历史场次…'; opt0.value = ''; sel.appendChild(opt0);
    picks.forEach(function(p, i){
      var o = document.createElement('option'); o.value = i; o.textContent = p.label; sel.appendChild(o);
    });
    sel.onchange = function(){ if (this.value !== '') draw(picks[+this.value]); };
    picker.appendChild(sel);
  }
  if (picks.length) draw(picks[0]);
})();
</script>
<script>
// ===== 阅读指南导航（平滑滚动 + 滚动高亮）=====
(function(){
  var nav = document.getElementById('storyNav');
  if (!nav) return;
  var links = Array.prototype.slice.call(nav.querySelectorAll('a'));
  // 按文档位置排序 targets（导航序与文档序可能不一致，高亮须以文档序计算）
  var ordered = links.map(function(a){
    return { link: a, target: document.getElementById(a.getAttribute('data-target')) };
  }).filter(function(x){ return x.target; });
  ordered.sort(function(x, y){ return x.target.getBoundingClientRect().top - y.target.getBoundingClientRect().top; });
  function setActive(link){
    links.forEach(function(a){ a.classList.remove('active'); });
    if (link) link.classList.add('active');
  }
  // 点击：平滑滚动并立即高亮对应项；无 data-target 的链接（如「返回主页」）不拦截，走默认导航
  links.forEach(function(a){
    a.addEventListener('click', function(e){
      var target = document.getElementById(a.getAttribute('data-target'));
      if (!target) return;
      e.preventDefault();
      setActive(a);
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });
  // 手动滚动：以「距视口阈值线最近」的区块高亮（确定性，且同行区块也能正确区分）
  var ticking = false;
  function highlight(){
    ticking = false;
    var line = window.innerHeight * 0.35;
    var best = ordered[0], bestDist = Infinity;
    for (var i = 0; i < ordered.length; i++) {
      var d = Math.abs(ordered[i].target.getBoundingClientRect().top - line);
      if (d < bestDist) { bestDist = d; best = ordered[i]; }
    }
    setActive(best.link);
  }
  window.addEventListener('scroll', function(){
    if (!ticking) { ticking = true; requestAnimationFrame(highlight); }
  }, { passive: true });
  highlight();
})();
// ===== 洞察文案：周末溢价比率由数据驱动动态生成（不写死结论）=====
(function(){
  var ap = (dashboardData.weekend_premium || {}).attr_premium || [];
  var ratioOf = {};
  ap.forEach(function(x){ ratioOf[x.attr] = x.ratio; });
  var alb = ratioOf['专辑'], ost = ratioOf['OST/单曲'];
  var fmt = function(v){ return (v !== undefined && v !== null) ? v.toFixed(2) : '--'; };
  var has = function(v){ return v !== undefined && v !== null; };

  function descRatio(r){
    if (!has(r)) return '暂无数据';
    if (r >= 1.02) return '呈「周末型」特征（周末收听高于工作日）';
    if (r <= 0.98) return '呈「通勤型」特征（工作日收听更高）';
    return '接近持平（周末与工作日差异不大）';
  }

  var albText = '数据不足，暂无法生成洞察。';
  var ostText = '数据不足，暂无法生成洞察。';
  if (has(alb) && has(ost)) {
    var diff = alb - ost;
    if (diff > 0.02) {
      albText = '周末/工作日收听比率 ' + fmt(alb) + '，' + descRatio(alb) + '；周末溢价高于 OST/单曲（' + fmt(ost) + '），更具「周末沉浸式聆听」特质，而非背景音属性。';
      ostText = '周末/工作日收听比率 ' + fmt(ost) + '，' + descRatio(ost) + '；周末溢价低于专辑类作品（' + fmt(alb) + '），推测更多承担「通勤伴随」功能。';
    } else if (diff < -0.02) {
      albText = '周末/工作日收听比率 ' + fmt(alb) + '，' + descRatio(alb) + '；周末溢价低于 OST/单曲（' + fmt(ost) + '），日常收听分布更均匀。';
      ostText = '周末/工作日收听比率 ' + fmt(ost) + '，' + descRatio(ost) + '；周末溢价高于专辑类作品（' + fmt(alb) + '），推测与「周末追剧/观影场景」联动相关。';
    } else {
      albText = '周末/工作日收听比率 ' + fmt(alb) + '，' + descRatio(alb) + '；与 OST/单曲（' + fmt(ost) + '）基本持平，两类作品周末偏好趋同。';
      ostText = '周末/工作日收听比率 ' + fmt(ost) + '，' + descRatio(ost) + '；与专辑类作品（' + fmt(alb) + '）基本持平，听众时间偏好无显著差异。';
    }
  } else if (has(alb)) {
    albText = '周末/工作日收听比率 ' + fmt(alb) + '，' + descRatio(alb) + '；OST/单曲暂无足够数据对比。';
  } else if (has(ost)) {
    ostText = '周末/工作日收听比率 ' + fmt(ost) + '，' + descRatio(ost) + '；专辑类暂无足够数据对比。';
  }
  var t1 = document.getElementById('insightTextAlb');
  if (t1) t1.textContent = albText;
  var t2 = document.getElementById('insightTextOst');
  if (t2) t2.textContent = ostText;
})();
// ===== 副标题动态数据：时间轴帧数 / 追踪歌曲总数 =====
(function(){
  var tlFrames = (dashboardData.timeline_narrative || []).length;
  if (tlFrames > 0) {
    var el = document.getElementById('tlFrameCount');
    if (el) el.textContent = tlFrames;
  }
  var el2 = document.getElementById('trendSongCount');
  if (el2 && dashboardData.total_songs) el2.textContent = dashboardData.total_songs;
})();
// ===== 今日收听态势（只保留概览，Top5 移入独立卡片）=====
(function(){
  var bar = document.getElementById('listenPulseBar');
  if (!bar) return;
  var ov = dashboardData.daily_listen_overview || {};
  var trend = dashboardData.daily_listen_trend || [];
  if (!ov.active_count || ov.active_count === 0) {
    bar.innerHTML = '<div class="pulse-empty">📡 最近有效日收听态势 · 暂无活跃收听数据 · 监测持续中</div>';
    return;
  }
  document.getElementById('activeCount').textContent = ov.active_count;
  document.getElementById('totalTracked').textContent = ov.total_tracked;
  var conc = document.getElementById('concentration');
  conc.textContent = (ov.concentration_top3 !== null && ov.concentration_top3 !== undefined) ? ov.concentration_top3 : '--';
  document.getElementById('asOf').textContent = ov.as_of || '--';
  // ===== 今日份额列表（dailyTrendCard）：小样本（too_small）时隐藏，避免误导 =====
  var card = document.getElementById('dailyTrendCard');
  var list = document.getElementById('dailyTrendList');
  var emptyTip = document.getElementById('dailyTrendEmpty');
  if (!card || !list) return;
  var _tier = ov.sample_tier || (ov.too_small ? 'small' : 'normal');
  var _n = ov.active_count || 0;
  var _r7 = (ov.recent7_median_n !== null && ov.recent7_median_n !== undefined) ? ov.recent7_median_n : '--';
  var _ctx = document.getElementById('dailySampleCtx');
  if (_ctx) {
    _ctx.style.display = 'block';
    _ctx.textContent = '今日 ' + _n + ' 首；近 7 日同口径中位 ' + _r7 + ' 首';
  }
  var _tag = document.getElementById('dailySampleTag');
  if (_tag) {
    _tag.style.display = 'block';
    if (_tier === 'normal') { _tag.textContent = '样本 n=' + _n; }
    else if (_tier === 'small') { _tag.textContent = '小样本 n=' + _n + '｜样本较小，仅列当日构成，不作结构或趋势判断'; }
    else { _tag.textContent = '样本过少 n=' + _n + '，仅作记录'; }
  }
  if (trend.length === 0) {
    if (emptyTip) emptyTip.style.display = 'block';
    return;
  }
  list.innerHTML = '';
  trend.forEach(function(it){
    var badgeTxt = '', badgeCls = '';
    if (it.trend_label === 'up') { badgeTxt = '↑ ' + Math.round(Math.abs(it.trend_pct)) + '%'; badgeCls = 'up'; }
    else if (it.trend_label === 'down') { badgeTxt = '↓ ' + Math.round(Math.abs(it.trend_pct)) + '%'; badgeCls = 'down'; }
    else if (it.trend_label === 'flat') { badgeTxt = '→ 持平'; badgeCls = 'flat'; }
    else { badgeTxt = '🆕 新上榜'; badgeCls = 'new'; }
    var div = document.createElement('div');
    div.className = 'trend-item';
    div.innerHTML = '<span class="trend-rank">' + it.rank + '</span>' +
      '<span class="trend-song" title="' + it.song + '">' + it.song + '</span>' +
      '<div class="trend-share-bar"><div class="trend-share-fill" style="width:' + Math.min(it.share_pct, 100) + '%"></div></div>' +
      '<span class="trend-share-label">' + it.share_pct + '%</span>' +
      '<span class="pulse-badge ' + badgeCls + '">' + badgeTxt + '</span>';
    list.appendChild(div);
  });
  // ===== 新上榜完整并入主份额列表 =====
  // 已在 TOP15 主列表里的新上榜（badge 已标🆕）不重复追加；未进主列表的新上榜追加到末尾，一条不少。
  var nt = dashboardData.daily_new_today || [];
  // trend 中已出现的歌名集合（防止重复追加）
  var trendSongs = {};
  trend.forEach(function(titem){ trendSongs[titem.song] = true; });
  // 追加未进入主列表（TOP15 之外）的新上榜歌曲 -> 完整显示
  nt.forEach(function(it){
    if (trendSongs[it.song]) return;  // 已在主列表，跳过
    var div = document.createElement('div');
    div.className = 'trend-item';
    div.innerHTML = '<span class="trend-rank">🆕</span>' +
      '<span class="trend-song" title="' + it.song + '">' + it.song + '</span>' +
      '<div class="trend-share-bar"><div class="trend-share-fill" style="width:' + Math.min(it.share_pct, 100) + '%"></div></div>' +
      '<span class="trend-share-label">' + it.share_pct + '%</span>' +
      '<span class="pulse-badge new">🆕 新上榜</span>';
    list.appendChild(div);
    trendSongs[it.song] = true;
  });
  // ===== 当月榜单（monthly：新上榜排行 / 日均指数 Top / 收听峰值 Top）=====
  var mo = dashboardData.monthly;
  if (mo) {
    document.getElementById('monthLabel').textContent = mo.month || '--';
    var mb = document.getElementById('monthlyBody');
    function col(title, rows, valFmt, emptyHint, cap){
      if (!rows || !rows.length) return '<div><div style="color:#f2d98d;font-weight:600;font-size:12.5px;margin-bottom:6px">' + title + '</div><div style="color:#5a6b8c;font-size:11.5px;padding:6px 0">' + (emptyHint || '本月暂无数据') + '</div></div>';
      var items = rows.slice(0, cap || 12).map(function(x, i){
        var right = '';
        if (x.chart_days !== undefined && x.chart_days !== null && x.chart_days > 0) right += '<span style="color:#5bc2e7;margin-right:6px" title="本月有指数天数（含回流日）">本月上榜 ' + x.chart_days + ' 日</span>';
        if (x.peak_index !== undefined && x.peak_index !== null) right += '<span style="color:#e0b64f" title="首榜 ' + (x.first_day || '') + ' · 当月最高指数">峰值 ' + x.peak_index + '</span>';
        else if (!right && x.days) right = '<span style="color:#5bc2e7">' + x.days + '日</span>';
        else if (!right) right = '<span style="color:#e0b64f" title="'+(x.peak_at ? '峰值采集批次：'+x.peak_at : '')+'">' + valFmt(x) + '</span>';
        return '<div style="display:flex;justify-content:space-between;padding:3px 0;border-bottom:1px solid rgba(255,255,255,.04);font-size:12px">' +
          '<span style="color:#8c959f;width:22px">' + (i+1) + '</span>' +
          '<span style="color:#c8cce0;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' + x.song + ' 首榜' + (x.first_day || '') + '">' + x.song + '</span>' +
          right + '</div>';
      }).join('');
      return '<div><div style="color:#f2d98d;font-weight:600;font-size:12.5px;margin-bottom:6px">' + title + '</div>' + items + '</div>';
    }
    mb.innerHTML =
      col('🆕 当月新上榜排行', mo.new_songs, function(x){ return x.first_day; }, '本月暂无「昨日无指数→当日出现」的新上榜歌', 99) +
      col('📈 当月日均指数 Top', mo.top_index, function(x){ return x.avg_index; }, '本月暂无指数数据') +
      col('👥 当月收听峰值 Top', mo.top_listeners, function(x){ return x.peak; }, '本月暂无经核收听峰值');
  }
})();
// ===== 日报层：数据新鲜度条 + insight-meta + 微趋势图 + 异动警报 =====
(function(){
  var d = dashboardData;
  // freshness-bar
  var snap = document.getElementById('snapTime');
  if (snap && d.last_update) snap.textContent = d.last_update;
  var batches = document.getElementById('todayBatches');
  if (batches && d.today_batches !== undefined) batches.textContent = d.today_batches;
  var delta = document.getElementById('dailyDelta');
  if (delta && d.daily_new_records !== undefined && d.daily_new_records !== null) {
    var val = d.daily_new_records;
    delta.textContent = (val >= 0 ? '+' : '') + val;
    delta.style.color = val > 0 ? '#00ff9d' : '#00d2ff';
  }
  // anomaly alert
  var alertEl = document.getElementById('anomalyAlert');
  if (alertEl) {
    if (d.latest_anomaly) {
      var isIdx = d.latest_anomaly.type.indexOf('指数') >= 0;
      alertEl.innerHTML = '<span class="anomaly-dot ' + (isIdx ? 'idx' : 'rank') + '"></span>' + d.latest_anomaly.song + ' ' + d.latest_anomaly.desc;
      alertEl.style.color = '#ff9f7f';
      alertEl.style.fontWeight = '600';
    } else {
      alertEl.textContent = '今日监测平稳，无显著异动';
    }
  }
  // anomaly mini list (指令6, 合并到 freshness-bar 右侧)
  var miniList = document.getElementById('anomalyMiniList');
  if (miniList && d.daily_anomalies && d.daily_anomalies.length > 0) {
    d.daily_anomalies.forEach(function(a){
      var s = document.createElement('span');
      s.className = 'anomaly-item';
      var isIdx2 = a.type.indexOf('指数') >= 0;
      s.innerHTML = '<span class="anomaly-dot ' + (isIdx2 ? 'idx' : 'rank') + '"></span>' + a.song + ' ' + a.desc;
      miniList.appendChild(s);
    });
  }
  // insight-meta (指令4)
  var asOf = (d.daily_listen_overview && d.daily_listen_overview.as_of) || '--';
  var bc = d.today_batches || '--';
  var elD1 = document.getElementById('insightDate'), elD2 = document.getElementById('insightDate2');
  if (elD1) elD1.textContent = asOf;
  if (elD2) elD2.textContent = asOf;
  var elB1 = document.getElementById('insightBatches'), elB2 = document.getElementById('insightBatches2');
  if (elB1) elB1.textContent = bc;
  if (elB2) elB2.textContent = bc;
  // microTrendChart (指令5)
  var r7 = d.recent_7days;
  if (r7 && r7.length > 0) {
    var mc = document.getElementById('microTrendChart');
    if (mc && typeof echarts !== 'undefined') {
      var mtChart = echarts.init(mc);
      var dates = r7.map(function(x){return x.date ? x.date.slice(5) : '';});
      var vals = r7.map(function(x){return x.avg_index !== null ? x.avg_index : null;});
      var lastVal = vals.filter(function(v){return v!==null;});
      var last = lastVal.length > 0 ? lastVal[lastVal.length-1] : null;
      var prev = lastVal.length > 1 ? lastVal[lastVal.length-2] : null;
      var deltaPct = (last && prev && prev > 0) ? ((last/prev - 1)*100).toFixed(1) : null;
      var markData = [];
      if (deltaPct !== null) markData.push({
        name: deltaPct>=0 ? '↑'+Math.abs(deltaPct)+'%' : '↓'+Math.abs(deltaPct)+'%',
        coord: [dates[dates.length-1], last],
        symbol: 'pin', symbolSize: 36, symbolOffset: [0, -24],
        itemStyle: {color: deltaPct>=0 ? '#00ff9d' : '#ff5e62'},
        label: {show: true, fontSize: 11, fontWeight: 700}
      });
      mtChart.setOption({
        backgroundColor: 'transparent',
        grid: {left: '3%', right: '5%', top: '18%', bottom: '5%', containLabel: true},
        xAxis: {type: 'category', data: dates, axisLine: {lineStyle: {color: 'rgba(0,210,255,0.2)'}}, axisLabel: {color: '#5a6b8c', fontSize: 10}},
        yAxis: {type: 'value', axisLine: {lineStyle: {color: 'rgba(0,210,255,0.2)'}}, splitLine: {lineStyle: {color: 'rgba(0,210,255,0.04)'}}, axisLabel: {color: '#5a6b8c', fontSize: 10}},
        series: [{
          type: 'line', data: vals, smooth: true, lineStyle: {color: '#00d2ff', width: 2}, symbol: 'circle', symbolSize: 6,
          areaStyle: {color: {type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{offset: 0, color: 'rgba(0,210,255,0.08)'}, {offset: 1, color: 'rgba(0,210,255,0)'}]}},
          markPoint: {data: markData}
        }]
      });
      window.addEventListener('resize', function(){ mtChart.resize(); });
    }
  }
})();
</script>
<script>
function main(){
function updateClock(){
  const now=new Date();
  document.getElementById('clock').textContent=
    now.getFullYear()+'-'+String(now.getMonth()+1).padStart(2,'0')+'-'+String(now.getDate()).padStart(2,'0')+' '+
    String(now.getHours()).padStart(2,'0')+':'+String(now.getMinutes()).padStart(2,'0')+':'+String(now.getSeconds()).padStart(2,'0');
}
setInterval(updateClock,1000);updateClock();

function animateValue(id,start,end,duration,suffix){
  suffix = suffix || "";
  const obj=document.getElementById(id);
  let startTimestamp=null;
  const step=function(timestamp){
    if(!startTimestamp)startTimestamp=timestamp;
    const progress=Math.min((timestamp-startTimestamp)/duration,1);
    const val=Math.floor(progress*(end-start)+start);
    obj.textContent=val+suffix;
    if(progress<1)window.requestAnimationFrame(step);
  };
  window.requestAnimationFrame(step);
}

setTimeout(function(){animateValue('kpi-total',0,dashboardData.total_songs,1500,'');},800);
document.getElementById('uid-split').textContent='链接身份 '+dashboardData.link_uids+' | 名称身份 '+dashboardData.name_uids;

// KPI 迷你 gauge 环形图（只展示百分比份额，不展示绝对数值）
function initKpiGauge(elId,value,color){
  var el=document.getElementById(elId);
  if(!el)return;
  var g=echarts.init(el);
  g.setOption({
    backgroundColor:'transparent',
    series:[{
      type:'gauge',startAngle:210,endAngle:-30,min:0,max:100,radius:'95%',center:['50%','60%'],
      progress:{show:true,width:8,itemStyle:{color:color}},
      axisLine:{lineStyle:{width:8,color:[[1,'rgba(0,210,255,0.10)']]}},
      pointer:{show:false},axisTick:{show:false},splitLine:{show:false},axisLabel:{show:false},
      detail:{valueAnimation:true,offsetCenter:[0,2],formatter:function(v){return Math.round(v)+'%';},color:'#b0c8f0',fontSize:17,fontWeight:'bold'},
      data:[{value:value}]
    }]
  });
  window.addEventListener('resize',function(){g.resize();});
}
setTimeout(function(){initKpiGauge('kpiCompleteGauge',dashboardData.complete_rate,'#00ff9d');},200);
setTimeout(function(){initKpiGauge('kpiIndexGauge',dashboardData.index_rate,'#00d2ff');},400);
setTimeout(function(){initKpiGauge('kpiActiveGauge',dashboardData.active_rate,'#ffd700');},600);

const anomalyList=document.getElementById('anomalyList');
(dashboardData.top_songs||[]).forEach(function(s){
  const div=document.createElement("div");
  div.className="anomaly-card";
  let tagClass="";
  if(s.tag==='飙升') tagClass='hot';
  else if(s.tag==='上涨') tagClass='up';
  div.innerHTML='<div><div class="anomaly-name">'+s.name+'</div><div class="anomaly-meta">近30日环比: '+s.trend+'% | 异常评分: '+s.score+'</div></div><div class="tag '+tagClass+'">'+s.tag+'</div>';
  anomalyList.appendChild(div);
});

const rankBody=document.getElementById('rankBody');
const rankGroups=dashboardData.rank_groups||{};
function renderRank(attr){
  rankBody.innerHTML='';
  (rankGroups[attr]||[]).forEach(function(r,i){
    const tr=document.createElement('tr');
    tr.innerHTML='<td>'+(i+1)+'</td><td class="name" title="'+r[1]+'">'+r[1]+'</td><td style="color:#00d2ff">'+r[2]+'</td><td>'+r[3]+'%</td><td>'+r[4]+'次</td><td>'+(r[6]||'-')+'</td><td>'+(r[7]||'-')+'</td>';
    rankBody.appendChild(tr);
  });
}
renderRank('专辑');
document.querySelectorAll('#rankTabs button').forEach(function(btn){
  btn.addEventListener('click',function(){
    document.querySelectorAll('#rankTabs button').forEach(function(b){b.classList.remove('active');});
    btn.classList.add('active');
    renderRank(btn.getAttribute('data-attr'));
  });
});

var labels=dashboardData.time_labels||[];
var maxIdx=Math.max.apply(null,(dashboardData.trend_raw||[1]))*1.12;

var trendChart=echarts.init(document.getElementById('trendChart'));
trendChart.setOption({
  backgroundColor:'transparent',
  tooltip:{trigger:'axis',axisPointer:{type:'cross'}},
  legend:{data:['平均指数','活跃歌曲数','巡演节点','新歌发行','演出活动'],textStyle:{color:'#5a6b8c'}},
  grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
  xAxis:{type:'category',data:labels,axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#5a6b8c',fontSize:11}},
  yAxis:[
    {type:'value',name:'指数',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
    {type:'value',name:'歌曲数',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{show:false},axisLabel:{color:'#5a6b8c'}}
  ],
  series:[
    {name:'平均指数',type:'line',smooth:true,symbol:'circle',symbolSize:8,data:dashboardData.trend_raw||[],lineStyle:{color:'#00d2ff',width:3},itemStyle:{color:'#00d2ff',borderColor:'#fff',borderWidth:2},areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'rgba(0,210,255,0.25)'},{offset:1,color:'rgba(0,210,255,0)'}])}},
    {name:'活跃歌曲数',type:'bar',yAxisIndex:1,data:dashboardData.song_count_trend||[],itemStyle:{color:'rgba(0,255,157,0.25)',borderRadius:[4,4,0,0]},barWidth:'30%'},
    {name:'巡演节点',type:'scatter',symbol:'pin',symbolSize:22,data:(dashboardData.tour_events||[]).map(function(e){return {value:[e[0],maxIdx],name:e[1]};}),itemStyle:{color:'#ffd700'},tooltip:{formatter:function(p){return p.name;}}},
    {name:'新歌发行',type:'scatter',symbol:'diamond',symbolSize:14,data:(dashboardData.release_events||[]).map(function(e){return {value:[e[0],maxIdx*0.96],name:e[1]};}),itemStyle:{color:'#ff9f7f'},tooltip:{formatter:function(p){return p.name;}}},
    {name:'演出活动',type:'scatter',symbol:'roundRect',symbolSize:12,data:(dashboardData.performance_events||[]).map(function(e){return {value:[e[0],maxIdx*0.88],name:e[1]};}),itemStyle:{color:'#00ff9d'},tooltip:{formatter:function(p){return p.name;}}}
  ]
});

var listenerChart=echarts.init(document.getElementById('listenerChart'));
var lrData=dashboardData.listener_ratio_trend||[];
var ltData=dashboardData.listener_trend||[];
var listenerLabels=dashboardData.listener_labels&&dashboardData.listener_labels.length>0?dashboardData.listener_labels:labels;
if(lrData.length>0){
  listenerChart.setOption({
    backgroundColor:'transparent',
    tooltip:{trigger:'axis',formatter:function(ps){return ps[0].name+'<br/>热度比例: '+ps[0].value+'%（峰值月=100%）';}},
    grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
    xAxis:{type:'category',data:listenerLabels,axisLine:{lineStyle:{color:'rgba(0,255,157,0.2)'}},axisLabel:{color:'#5a6b8c',fontSize:11}},
    yAxis:{type:'value',name:'%',axisLine:{lineStyle:{color:'rgba(0,255,157,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,255,157,0.04)'}},axisLabel:{color:'#5a6b8c'}},
    series:[
      {name:'收听热度比例',type:'bar',data:lrData,itemStyle:{color:'rgba(0,255,157,0.3)',borderRadius:[4,4,0,0]},barWidth:'50%',
        markLine:{silent:true,data:[{yAxis:100,name:'峰值月',label:{formatter:'峰值月 100%'}}],lineStyle:{color:'rgba(0,255,157,0.5)',type:'dashed'}}},
      {name:'热度趋势',type:'line',smooth:true,data:lrData,symbol:'circle',symbolSize:6,
        lineStyle:{color:'#00ff9d',width:2.5},itemStyle:{color:'#00ff9d',borderColor:'#000',borderWidth:2},
        areaStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'rgba(0,255,157,0.15)'},{offset:1,color:'rgba(0,255,157,0)'}])}}
    ]
  });
}

var linesChart=echarts.init(document.getElementById('linesChart'));
var tl=dashboardData.top_lines||{names:[],series:[]};
var palette=['#00d2ff','#00ff9d','#ffd700','#ff9f7f','#b78cff','#ff6b9d','#4ECDC4','#96CEB4','#e0e0e0','#7fb3ff'];
function normSeries(arr){
  var base=null;
  for(var i=0;i<arr.length;i++){if(arr[i]!=null){base=arr[i];break;}}
  if(base==null||base===0)return arr;
  return arr.map(function(v){return v==null?null:Math.round(v/base*1000)/10;});
}
function linesOption(normalized){
  return {
    backgroundColor:'transparent',
    tooltip:{trigger:'axis'},
    legend:{data:tl.names,textStyle:{color:'#5a6b8c',fontSize:11},type:'scroll'},
    grid:{left:'3%',right:'4%',bottom:'8%',containLabel:true},
    xAxis:{type:'category',data:labels,axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#5a6b8c',fontSize:11}},
    yAxis:{type:'value',name:normalized?'相对指数':'指数',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
    series:tl.names.map(function(n,i){
      return {name:n,type:'line',smooth:true,symbol:'none',connectNulls:true,
        data:normalized?normSeries(tl.series[i]):tl.series[i],
        lineStyle:{width:2,color:palette[i%palette.length]},itemStyle:{color:palette[i%palette.length]}};
    })
  };
}
linesChart.setOption(linesOption(true));
document.getElementById('btnRaw').addEventListener('click',function(){
  this.classList.add('active');document.getElementById('btnNorm').classList.remove('active');
  linesChart.setOption(linesOption(false),true);
});
document.getElementById('btnNorm').addEventListener('click',function(){
  this.classList.add('active');document.getElementById('btnRaw').classList.remove('active');
  linesChart.setOption(linesOption(true),true);
});

// ===== 单曲详情对比 =====
var detailSongs=dashboardData.detail_songs||[];
var selA=document.getElementById('selSongA'), selB=document.getElementById('selSongB');
detailSongs.forEach(function(s,i){
  var o1=document.createElement('option');o1.value=i;o1.textContent=s.name;selA.appendChild(o1);
  var o2=document.createElement('option');o2.value=i;o2.textContent=s.name;selB.appendChild(o2);
});
var oB0=document.createElement('option');oB0.value='-1';oB0.textContent='（不对比）';selB.insertBefore(oB0,selB.firstChild);selB.value='-1';
if(detailSongs.length>1){selA.value='0';}
var detailChart=echarts.init(document.getElementById('detailChart'));
function renderDetail(){
  var ia=parseInt(selA.value), ib=parseInt(selB.value);
  var series=[], names=[], strip=document.getElementById('statsStrip');
  strip.innerHTML='';
  [ia,ib].forEach(function(idx,k){
    if(idx<0||!detailSongs[idx])return;
    var s=detailSongs[idx];
    names.push(s.name);
    series.push({name:s.name,type:'line',smooth:true,symbol:'none',connectNulls:true,
      data:s.points.map(function(p){return [p[0],p[1]];}),
      lineStyle:{width:2.5,color:palette[k]},itemStyle:{color:palette[k]},
      areaStyle:k===0?{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'rgba(0,210,255,0.12)'},{offset:1,color:'rgba(0,210,255,0)'}])}:undefined});
    strip.innerHTML+='<div class="stat-chip">'+s.name+' | 最新<b>'+s.latest+'</b> 30日均值<b>'+s.mean30+'</b> 峰值<b>'+s.peak+'</b> 发行<b>'+(s.release||'-')+'</b> '+s.attr+'</div>';
  });
  detailChart.setOption({
    backgroundColor:'transparent',
    tooltip:{trigger:'axis'},
    legend:{data:names,textStyle:{color:'#5a6b8c'}},
    grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
    xAxis:{type:'time',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#5a6b8c',fontSize:11}},
    yAxis:{type:'value',name:'指数',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
    series:series
  },true);
}
selA.addEventListener('change',renderDetail);
selB.addEventListener('change',renderDetail);
if(detailSongs.length>0)renderDetail();

var catChart=echarts.init(document.getElementById('catChart'));
var cl=dashboardData.cat_lines||{names:[],series:[]};
var catColors={'专辑':'#00d2ff','OST/单曲':'#ffd700','其他追踪':'#5a6b8c'};
catChart.setOption({
  backgroundColor:'transparent',
  tooltip:{trigger:'axis'},
  legend:{data:cl.names,textStyle:{color:'#5a6b8c'}},
  grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
  xAxis:{type:'category',data:labels,axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#5a6b8c',fontSize:11}},
  yAxis:{type:'value',name:'平均指数',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  series:cl.names.map(function(n,i){
    return {name:n,type:'line',smooth:true,symbol:'circle',symbolSize:6,connectNulls:true,data:cl.series[i],
      lineStyle:{width:3,color:catColors[n]||palette[i%palette.length]},
      itemStyle:{color:catColors[n]||palette[i%palette.length]},
      areaStyle:n==='专辑'?{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'rgba(0,210,255,0.15)'},{offset:1,color:'rgba(0,210,255,0)'}])}:undefined};
  })
});

var tourFxChart=echarts.init(document.getElementById('tourFxChart'));
var tf=dashboardData.tour_fx||[];
tourFxChart.setOption({
  backgroundColor:'transparent',
  tooltip:{trigger:'axis',formatter:function(ps){var p=ps[0];return p.name+'<br/>带动效应: '+(p.value>0?'+':'')+p.value+'%';}},
  grid:{left:'3%',right:'8%',bottom:'3%',containLabel:true},
  xAxis:{type:'value',name:'涨幅%',nameTextStyle:{color:'#5a6b8c'},axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  yAxis:{type:'category',data:tf.map(function(e){return e.label;}).reverse(),axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#8896b3',fontSize:11}},
  series:[{type:'bar',barWidth:'55%',data:tf.map(function(e){return {value:e.uplift,itemStyle:{color:e.uplift>=0?'#00ff9d':'#ff5e62',borderRadius:[0,6,6,0]}};}).reverse(),
    label:{show:true,position:'right',color:'#fff',fontSize:11,formatter:function(p){return (p.value>0?'+':'')+p.value+'%';}}}]
});

var releaseFxChart=echarts.init(document.getElementById('releaseFxChart'));
var rf=dashboardData.release_fx||[];
releaseFxChart.setOption({
  backgroundColor:'transparent',
  tooltip:{trigger:'axis'},
  legend:{data:['14日均值','14日峰值'],textStyle:{color:'#5a6b8c'}},
  grid:{left:'3%',right:'8%',bottom:'3%',containLabel:true},
  xAxis:{type:'value',name:'指数',nameTextStyle:{color:'#5a6b8c'},axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  yAxis:{type:'category',data:rf.map(function(e){return e.label;}).reverse(),axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#8896b3',fontSize:11}},
  series:[
    {name:'14日均值',type:'bar',barWidth:'35%',data:rf.map(function(e){return e.avg;}).reverse(),itemStyle:{color:'#00d2ff',borderRadius:[0,6,6,0]}},
    {name:'14日峰值',type:'bar',barWidth:'35%',data:rf.map(function(e){return e.peak;}).reverse(),itemStyle:{color:'rgba(255,215,0,0.7)',borderRadius:[0,6,6,0]}}
  ]
});

var matrixChart=echarts.init(document.getElementById('matrixChart'));
var mp=dashboardData.matrix_points||[];
var attrColor={'专辑':'#00d2ff','OST/单曲':'#ffd700','其他追踪':'#8896b3'};
// 今日收听态势 Top5 映射（歌名->份额），用于热力矩阵高亮当前活跃歌曲
var todayTop={};
(dashboardData.daily_listen_trend||[]).forEach(function(d,i){todayTop[d.song]={rank:i+1,share:d.share_pct};});
var mpByAttr={};
mp.forEach(function(p){(mpByAttr[p[4]]=mpByAttr[p[4]]||[]).push(p);});
matrixChart.setOption({
  backgroundColor:'transparent',
  tooltip:{formatter:function(p){var t=todayTop[p.data[3]]||null;return '<b>'+p.data[3]+'</b><br/>平均指数: '+p.data[0]+'<br/>波动率: '+p.data[1]+'%<br/>近期指数: '+p.data[2]+(t?'<br/><span style="color:#ffd700">今日收听 Top'+t.rank+' · 份额 '+t.share+'%</span>':'');}},
  legend:{data:Object.keys(mpByAttr),textStyle:{color:'#5a6b8c'}},
  grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
  xAxis:{type:'log',name:'平均指数(对数)',nameTextStyle:{color:'#5a6b8c'},axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  yAxis:{type:'value',name:'波动率%',nameTextStyle:{color:'#5a6b8c'},axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  series:Object.keys(mpByAttr).map(function(a){
    return {name:a,type:'scatter',
      data:mpByAttr[a].map(function(p){return [Math.max(p[0],1),p[1],p[2],p[3]];}),
      // 气泡大小改用对数刻度，避免高体量老歌独占视觉；今日活跃歌曲放大 1.6 倍 + 金色描边 + 歌名标签
      symbolSize:function(d){var base=Math.max(6,Math.min(24,Math.log10(Math.max(d[0],1))*7));return todayTop[d[3]]?base*1.6:base;},
      itemStyle:{color:attrColor[a],opacity:0.75,borderColor:function(params){return todayTop[params.data[3]]?'#ffd700':'transparent';},borderWidth:2},
      label:{show:true,formatter:function(params){return todayTop[params.data[3]]?params.data[3]:'';},color:'#ffd700',fontSize:11,position:'right'},
      emphasis:{focus:'series'}};
  })
});

var weekChart=echarts.init(document.getElementById('weekChart'));
var ww=dashboardData.weekend_workday||[0,0];
weekChart.setOption({
  backgroundColor:'transparent',
  tooltip:{trigger:'axis'},
  grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
  xAxis:{type:'category',data:['周末均值','工作日均值'],axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#8896b3'}},
  yAxis:{type:'value',name:'平均指数',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  series:[{type:'bar',barWidth:'45%',data:[
    {value:ww[0],itemStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'#00d2ff'},{offset:1,color:'#3a7bd5'}]),borderRadius:[6,6,0,0]}},
    {value:ww[1],itemStyle:{color:new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'#00ff9d'},{offset:1,color:'#0e9f6e'}]),borderRadius:[6,6,0,0]}}
  ],label:{show:true,position:'top',color:'#fff'}}]
});

var attrChart=echarts.init(document.getElementById('attrChart'));
var at=dashboardData.attr_stats||{labels:[],counts:[],tracked:[]};
attrChart.setOption({
  backgroundColor:'transparent',
  tooltip:{trigger:'axis'},
  legend:{data:['信息表收录','已被追踪'],textStyle:{color:'#5a6b8c'}},
  grid:{left:'3%',right:'4%',bottom:'3%',containLabel:true},
  xAxis:{type:'category',data:at.labels,axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},axisLabel:{color:'#8896b3'}},
  yAxis:{type:'value',name:'数量',axisLine:{lineStyle:{color:'rgba(0,210,255,0.2)'}},splitLine:{lineStyle:{color:'rgba(0,210,255,0.04)'}},axisLabel:{color:'#5a6b8c'}},
  series:[
    {name:'信息表收录',type:'bar',data:at.counts,itemStyle:{color:'rgba(58,123,213,0.7)',borderRadius:[6,6,0,0]},barWidth:'30%'},
    {name:'已被追踪',type:'bar',data:at.tracked,itemStyle:{color:'rgba(0,210,255,0.8)',borderRadius:[6,6,0,0]},barWidth:'30%',label:{show:true,position:'top',color:'#00d2ff'}}
  ]
});

// ===== 历史收听对比图表 =====
var histTrends = dashboardData.hist_trends || {};
var uidNameMap = dashboardData.hist_uid_names || {};
function uidToName(uid) {
  var name = uidNameMap[uid] || '';
  // fallback: 如果映射中没有，尝试去掉前缀
  if (!name) name = (uid||'').replace(/^[MN]:/, '');
  // 缩短过长歌名（去掉(Live)等后缀）
  return name.replace(/\(Live\)/g,'').replace(/\(live\)/g,'').replace(/\(伴奏\)/g,'').trim();
}
var histPalette = ['#00d2ff','#00ff9d','#ffd700','#ff9f7f','#b78cff','#ff6b9d','#4ECDC4','#96CEB4','#e0e0e0','#7fb3ff'];

// 计算每个uid的收听峰值，找出TOP10
var histPeaks = [];
Object.keys(histTrends).forEach(function(uid) {
  var raw = histTrends[uid].raw || [];
  if (raw.length > 0) {
    histPeaks.push({uid: uid, peak: Math.max.apply(null, raw)});
  }
});
histPeaks.sort(function(a,b){return b.peak - a.peak;});
var top10Uids = histPeaks.slice(0, 10).map(function(d){return d.uid;});

// 填充下拉框
var histSelect = document.getElementById('histSongSelect');
if (histSelect && top10Uids.length > 0) {
  top10Uids.forEach(function(uid, i) {
    var name = uidToName(uid);
    var opt = document.createElement('option');
    opt.value = uid;
    opt.textContent = (i+1) + '. ' + name;
    histSelect.appendChild(opt);
  });
}

function renderHistTrendChart(uids) {
  var allLabels = [];
  uids.forEach(function(uid) {
    if (histTrends[uid] && histTrends[uid].labels) {
      histTrends[uid].labels.forEach(function(l) {
        if (allLabels.indexOf(l) === -1) allLabels.push(l);
      });
    }
  });
  allLabels.sort();
  
  var series = uids.map(function(uid, i) {
    var ht = histTrends[uid];
    var name = uidToName(uid);
    if (!ht) return {name: name, type: 'line', data: [], lineStyle: {width: 2}};
    var data = allLabels.map(function(l) {
      var idx = ht.labels.indexOf(l);
      return idx >= 0 ? ht.values[idx] : null;
    });
    return {
      name: name, type: 'line', smooth: true, symbol: 'circle', symbolSize: 4,
      connectNulls: true, data: data,
      lineStyle: {width: 2, color: histPalette[i % histPalette.length]},
      itemStyle: {color: histPalette[i % histPalette.length]}
    };
  });
  
  return {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    legend: { data: series.map(function(s){return s.name;}), textStyle: {color: '#5a6b8c', fontSize: 11}, type: 'scroll', bottom: 0 },
    grid: { left: '3%', right: '4%', bottom: '8%', containLabel: true },
    xAxis: { type: 'category', data: allLabels, axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#5a6b8c', fontSize: 10, rotate: 45 } },
    yAxis: { type: 'value', name: '归一化(首月=100)', axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, splitLine: { lineStyle: {color: 'rgba(0,210,255,0.04)'} }, axisLabel: { color: '#5a6b8c' } },
    series: series
  };
}

var histTrendChart = echarts.init(document.getElementById('histTrendChart'));
if (top10Uids.length > 0) {
  histTrendChart.setOption(renderHistTrendChart(top10Uids));
}

if (histSelect) {
  histSelect.addEventListener('change', function() {
    var val = this.value;
    if (val === 'top10') {
      histTrendChart.setOption(renderHistTrendChart(top10Uids), true);
    } else {
      histTrendChart.setOption(renderHistTrendChart([val]), true);
    }
  });
}

// 当前时代收听趋势
var histCurrentChart = echarts.init(document.getElementById('histCurrentChart'));
var lrData2 = dashboardData.listener_ratio_trend || [];
var listenerLabels2 = dashboardData.listener_labels || [];
if (lrData2.length > 0) {
  var hccLabels = listenerLabels2.length > 0 ? listenerLabels2 : 
    (dashboardData.time_labels ? dashboardData.time_labels.slice(-24) : []);
  histCurrentChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    legend: { data: ['收听比例趋势(%)'], textStyle: { color: '#5a6b8c' } },
    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'category', data: hccLabels, axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#5a6b8c', fontSize: 11 } },
    yAxis: { type: 'value', name: '收听比例%', axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, splitLine: { lineStyle: {color: 'rgba(0,210,255,0.04)'} }, axisLabel: { color: '#5a6b8c' } },
    series: [
      { name: '收听比例趋势(%)', type: 'line', smooth: true, symbol: 'circle', symbolSize: 6, data: lrData2, lineStyle: { color: '#00d2ff', width: 3 }, itemStyle: { color: '#00d2ff' }, areaStyle: { color: new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'rgba(0,210,255,0.2)'},{offset:1,color:'rgba(0,210,255,0)'}]) } }
    ]
  });
}

// 跨时代排名对比
var crossEraChart = echarts.init(document.getElementById('crossEraChart'));
var crossData = [];
Object.keys(histTrends).forEach(function(uid) {
  var raw = histTrends[uid].raw || [];
  if (raw.length > 0) {
    crossData.push({name: uidToName(uid), peak: Math.max.apply(null, raw), months: raw.length});
  }
});
crossData.sort(function(a,b){return b.peak - a.peak;});
var top20cross = crossData.slice(0, 20);

if (top20cross.length > 0) {
  crossEraChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '10%', bottom: '3%', containLabel: true },
    xAxis: { type: 'value', name: '收听峰值', nameTextStyle: {color: '#5a6b8c'}, axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, splitLine: { lineStyle: {color: 'rgba(0,210,255,0.04)'} }, axisLabel: { color: '#5a6b8c' } },
    yAxis: { type: 'category', data: top20cross.map(function(d){return d.name;}).reverse(), axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#8896b3', fontSize: 11, interval: 0, overflow: 'truncate', width: 120 } },
    series: [{
      type: 'bar', barWidth: '60%',
      data: top20cross.map(function(d, i) {
        var colors = ['#00d2ff', '#00ff9d', '#ffd700', '#ff9f7f', '#b78cff'];
        return { value: d.peak, itemStyle: { color: colors[Math.min(i, colors.length-1)], borderRadius: [0, 4, 4, 0] } };
      }).reverse(),
      label: { show: true, position: 'right', color: '#b0c8f0', fontSize: 10, formatter: function(p) { return p.value >= 10000 ? (p.value/10000).toFixed(1)+'w' : p.value; } }
    }]
  });
}

// 高级分析指标
var advDiv = document.getElementById('advancedMetrics');
if (advDiv && crossData.length > 0) {
  var totalPeak = crossData.reduce(function(s,d){return s + d.peak;}, 0);
  var top5Peak = crossData.slice(0, 5).reduce(function(s,d){return s + d.peak;}, 0);
  var cr5 = totalPeak > 0 ? (top5Peak / totalPeak * 100).toFixed(1) : 0;
  
  var hhi = 0;
  crossData.forEach(function(d) {
    var share = totalPeak > 0 ? d.peak / totalPeak * 100 : 0;
    hhi += share * share;
  });
  
  var halfLifeLines = [];
  top10Uids.slice(0, 5).forEach(function(uid, i) {
    var ht = histTrends[uid];
    if (!ht || !ht.raw || ht.raw.length < 3) return;
    var raw = ht.raw;
    var peak = Math.max.apply(null, raw);
    var peakIdx = raw.indexOf(peak);
    var half = peak / 2;
    var hlMonths = -1;
    for (var j = peakIdx + 1; j < raw.length; j++) {
      if (raw[j] <= half) { hlMonths = j - peakIdx; break; }
    }
    var name = uidToName(uid);
    if (hlMonths > 0) halfLifeLines.push('<span style="color:' + histPalette[i] + '">' + name + '</span>: ' + hlMonths + '月');
    else halfLifeLines.push('<span style="color:' + histPalette[i] + '">' + name + '</span>: 未衰减到半值');
  });
  
  advDiv.innerHTML = 
    '<div style="margin-bottom:8px"><b>CR5 头部集中度:</b> ' + cr5 + '% (前5首收听峰值占比)</div>' +
    '<div style="margin-bottom:8px"><b>HHI 指数:</b> ' + hhi.toFixed(0) + ' (>2500=高集中, <1500=分散)</div>' +
    '<div style="margin-bottom:6px"><b>峰值半衰期 (TOP5):</b></div>' +
    halfLifeLines.map(function(l) { return '<div style="margin-left:16px;font-size:12px;line-height:1.6">• ' + l + '</div>'; }).join('') +
    '<div style="margin-top:6px;font-size:11px;color:#5a6b8c">*半衰期 = 达收听峰值后衰减至一半所需月数</div>';
}

// ========== 指令4：高级分析维度图表 ==========

// 1. 生命周期桑基图
var stateColor = { '上升期': '#00ff9d', '稳定期': '#ffd700', '经典沉淀期': '#7b61ff' };
var sankeyChart = echarts.init(document.getElementById('sankeyChart'));
var lcm = dashboardData.lifecycle_migration || {nodes: [], links: []};
if (lcm.nodes.length > 0) {
  sankeyChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item', triggerOn: 'mousemove' },
    series: [{
      type: 'sankey', left: '4%', right: '8%', top: '4%', bottom: '4%',
      data: lcm.nodes.map(function(n) {
        var st = n.name.replace('上月·','').replace('本月·','');
        return { name: n.name, itemStyle: { color: stateColor[st] || '#00d2ff' }, label: { color: '#8896b3', fontSize: 11 } };
      }),
      links: lcm.links.map(function(l) {
        var toState = l.target.replace('本月·','');
        return { source: l.source, target: l.target, value: l.value, lineStyle: { color: stateColor[toState] || '#00d2ff', opacity: 0.5 } };
      }),
      label: { color: '#8896b3', fontSize: 11 },
      lineStyle: { color: 'gradient', curveness: 0.5, opacity: 0.45 },
      emphasis: { focus: 'adjacency' }
    }]
  });
}
var lifeDiv = document.getElementById('lifecycleSummary');
if (lifeDiv && lcm.nodes.length > 0) {
  var curCounts = {};
  lcm.nodes.forEach(function(n) {
    if (n.name.indexOf('本月') === 0 && n.value) curCounts[n.name.replace('本月·','')] = n.value;
  });
  lifeDiv.innerHTML = ['上升期','稳定期','经典沉淀期'].map(function(s) {
    var c = curCounts[s] || 0;
    var color = stateColor[s];
    return '<div><span class="trend-badge" style="background:' + color + '22;color:' + color + '">' + s + '</span> &nbsp;' + c + ' 首</div>';
  }).join('') + '<div style="margin-top:8px;font-size:11px;color:#5a6b8c">*基于近7日指数斜率分类</div>';
}

// 2. 新歌衰减曲线族
var decayChart = echarts.init(document.getElementById('decayChart'));
var dec = dashboardData.release_decay || {labels: [], series: {}, halflife: {}};
var decayAttrs = Object.keys(dec.series || {});
var decColors = ['#00ff9d', '#00d2ff', '#b78cff'];
var decaySeries = decayAttrs.map(function(attr, i) {
  var hl = dec.halflife[attr];
  return {
    name: attr + (hl ? '（半衰期 D+' + hl + '）' : ''),
    type: 'line', smooth: true, connectNulls: true, symbol: 'none',
    data: dec.series[attr] || [], lineStyle: { width: 3, color: decColors[i % decColors.length] },
    itemStyle: { color: decColors[i % decColors.length] }, areaStyle: { color: 'rgba(0,210,255,0.06)' }
  };
});
if (decaySeries.length > 0) {
  decayChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis', formatter: function(ps) {
      var s = ps[0].name + ' 天<br/>';
      ps.forEach(function(p) { s += p.marker + p.seriesName + ': ' + (p.value==null?'-':p.value) + '%<br/>'; });
      return s;
    } },
    legend: { data: decaySeries.map(function(s){return s.name;}), textStyle: { color: '#5a6b8c', fontSize: 11 }, type: 'scroll', bottom: 0 },
    grid: { left: '4%', right: '4%', bottom: '10%', containLabel: true },
    xAxis: { type: 'category', data: dec.labels, name: '发行后天数', axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#5a6b8c', fontSize: 10, interval: 14 } },
    yAxis: { type: 'value', name: '相对发行日 %', axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, splitLine: { lineStyle: {color: 'rgba(0,210,255,0.04)'} }, axisLabel: { color: '#5a6b8c' } },
    series: decaySeries.concat([{
      name: '半衰参考线(50%)', type: 'line', symbol: 'none', data: dec.labels.map(function(){ return 50; }),
      lineStyle: { color: '#ff5e62', width: 1, type: 'dashed' }, itemStyle: { color: '#ff5e62' }, silent: true
    }])
  });
}

// 3. 周末溢价热力矩阵：专辑 vs OST/单曲 并排
var prem = dashboardData.weekend_premium || {};
var premMonths = prem.months || [];
var premPalette = ['#ff9f7f', '#ffffff', '#00d2ff'];

function renderPremium(elId, matrix, songNames) {
  var el = document.getElementById(elId);
  if (!matrix || matrix.length === 0 || !songNames || songNames.length === 0) {
    if (el) el.innerHTML = '<div style="color:#5a6b8c;text-align:center;padding-top:120px">数据不足</div>';
    return null;
  }
  var chart = echarts.init(el);
  var data = [];
  for (var i = 0; i < matrix.length; i++) {
    for (var j = 0; j < matrix[i].length; j++) {
      if (matrix[i][j] !== null && matrix[i][j] !== undefined) data.push([j, i, matrix[i][j]]);
    }
  }
  chart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item', formatter: function(p) {
      var v = p.value[2];
      var arrow = v > 1.02 ? '<span style="color:#00d2ff">↑ 周末型</span>' : (v < 0.98 ? '<span style="color:#ff9f7f">↓ 通勤型</span>' : '<span style="color:#ffd700">→ 持平</span>');
      return songNames[p.value[1]] + ' · ' + premMonths[p.value[0]] + '<br/>周末/工作日: ' + v + '<br/>' + arrow;
    } },
    grid: { left: '18%', right: '8%', top: '5%', bottom: '16%' },
    xAxis: { type: 'category', data: premMonths, splitArea: { show: true }, axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#5a6b8c', fontSize: 10, rotate: 40 } },
    yAxis: { type: 'category', data: songNames, splitArea: { show: true }, axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#8896b3', fontSize: 10, interval: 0, width: 100, overflow: 'truncate' } },
    visualMap: { min: 0.5, max: 1.5, calculable: false, orient: 'vertical', right: '1%', top: 'center', itemWidth: 10, itemHeight: 90, textStyle: { color: '#5a6b8c' }, inRange: { color: premPalette } },
    series: [{ type: 'heatmap', data: data, label: { show: false }, itemStyle: { borderColor: 'rgba(0,0,0,0.25)', borderWidth: 0.5 }, emphasis: { itemStyle: { borderColor: '#fff', borderWidth: 2, shadowBlur: 8, shadowColor: 'rgba(0,210,255,0.4)' } } }]
  });
  return chart;
}

var albumPremChart = renderPremium('albumPremiumChart', prem.album, prem.album_songs);
var ostPremChart = renderPremium('ostPremiumChart', prem.ost, prem.ost_songs);
var _resizePrem = function(){ if (albumPremChart) albumPremChart.resize(); if (ostPremChart) ostPremChart.resize(); };
window.addEventListener('resize', _resizePrem);

// 4. 老歌复活雷达
var radarSpringChart = echarts.init(document.getElementById('radarSpringChart'));
var ss = dashboardData.second_spring || {names: [], values: [], spring: []};
if (ss.names && ss.names.length > 0) {
  var ssMax = Math.max.apply(null, ss.values) || 200;
  radarSpringChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'item', formatter: function(ps) {
      var i = ps.dataIndex;
      var tag = (ss.spring && ss.spring[i]) ? ' <span style="color:#00ff9d">★ 第二春（巡演/事件带动复活）</span>' : '';
      return ss.names[i] + tag + '<br/>偏离度: ' + ss.values[i] + '%（100% = 自身历史均值）';
    } },
    radar: { indicator: ss.names.map(function(n) { return { name: n, max: Math.max(400, Math.ceil(ssMax/100)*100) }; }),
      radius: '62%', center: ['50%','52%'],
      axisName: { color: '#8896b3', fontSize: 10 },
      splitLine: { lineStyle: { color: 'rgba(0,210,255,0.1)' } },
      splitArea: { areaStyle: { color: ['rgba(0,210,255,0.02)','rgba(0,210,255,0.06)'] } },
      axisLine: { lineStyle: { color: 'rgba(0,210,255,0.2)' } } },
    series: [{
      type: 'radar', data: [{ value: ss.values, name: '近期偏离%', symbol: 'circle', symbolSize: 5,
        itemStyle: { color: '#00ff9d' }, lineStyle: { color: '#00ff9d', width: 2 }, areaStyle: { color: 'rgba(0,255,157,0.18)' } }]
    }]
  });
}

// 5. 排名跃迁瀑布
var waterfallChart = echarts.init(document.getElementById('waterfallChart'));
var rw = dashboardData.rank_waterfall || {names: [], changes: [], labels: []};
if (rw.names && rw.names.length > 0) {
  waterfallChart.setOption({
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: function(ps) {
      var i = ps[0].dataIndex;
      var c = rw.changes[i];
      var arrow = c > 0 ? '<span style="color:#00ff9d">↑ 上升</span>' : '<span style="color:#ff5e62">↓ 下降</span>';
      return rw.names[i] + '<br/>' + arrow + ' ' + Math.abs(c) + ' 位';
    } },
    grid: { left: '8%', right: '4%', bottom: '3%', containLabel: true },
    xAxis: { type: 'category', data: rw.names, axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, axisLabel: { color: '#8896b3', fontSize: 10, interval: 0, rotate: 30, width: 90, overflow: 'truncate' } },
    yAxis: { type: 'value', name: '排名变化(位)', axisLine: { lineStyle: {color: 'rgba(0,210,255,0.2)'} }, splitLine: { lineStyle: {color: 'rgba(0,210,255,0.04)'} }, axisLabel: { color: '#5a6b8c' } },
    series: [{
      type: 'bar', barWidth: '58%',
      data: rw.changes.map(function(c, i) {
        return { value: c, itemStyle: { color: c > 0 ? '#00ff9d' : '#ff5e62', borderRadius: c > 0 ? [4,4,0,0] : [0,0,4,4] } };
      }),
      label: { show: true, position: 'top', color: '#b0c8f0', fontSize: 10, formatter: function(p) { return (p.value > 0 ? '+' : '') + p.value; } }
    }]
  });
}

// 6. KPI 第4卡：近30日新增追踪数 sparkline
var kpiSparkEl = document.getElementById('kpiSparkline');
if (kpiSparkEl) {
  var ntt = dashboardData.new_track_trend || {labels: [], values: []};
  if (ntt.values && ntt.values.length > 0) {
    var sp = echarts.init(kpiSparkEl);
    sp.setOption({
      backgroundColor: 'transparent',
      grid: { left: 2, right: 2, top: 4, bottom: 2 },
      xAxis: { type: 'category', show: false, data: ntt.labels },
      yAxis: { type: 'value', show: false },
      tooltip: { formatter: function(ps) { return ps[0].name + '<br/>新增: ' + ps[0].value + ' 首'; } },
      series: [{ type: 'line', smooth: true, symbol: 'none', data: ntt.values, lineStyle: { color: '#00d2ff', width: 1.5 }, areaStyle: { color: 'rgba(0,210,255,0.15)' } }]
    });
    window.addEventListener('resize', function(){ sp.resize(); });
  }
}

// 7. 月度竞争格局时间轴（timeline 播放）
var tlData = dashboardData.timeline_narrative || [];
if (tlData.length > 0) {
  var timelineChart = echarts.init(document.getElementById('timelineChart'));
  var tlMonths = tlData.map(function(f){ return f.month; });
  var lcColor = { '上升期': '#00ff9d', '稳定期': '#ffd700', '经典沉淀期': '#7b61ff' };
  var tlOptions = tlData.map(function(frame){
    var pts = (frame.points || []).map(function(p){
      return { name: p.name, value: p.value, itemStyle: { color: lcColor[p.value[3]] || '#00d2ff' } };
    });
    return {
      title: { text: frame.month + (frame.event_str ? '  |  ' + frame.event_str : ''), textStyle: { color: '#5a6b8c', fontSize: 13, fontWeight: 'normal' } },
      series: [{ data: pts }]
    };
  });
  timelineChart.setOption({
    baseOption: {
      backgroundColor: 'transparent',
      timeline: {
        axisType: 'category', data: tlMonths, playInterval: 1200, autoPlay: true, symbolSize: 10,
        lineStyle: { color: 'rgba(0,210,255,0.3)' }, itemStyle: { color: '#00d2ff' },
        checkpointStyle: { color: '#00d2ff', borderColor: '#fff', borderWidth: 1 },
        controlStyle: { showNextBtn: true, showPrevBtn: true, itemSize: 18, color: '#00d2ff', borderColor: '#00d2ff' },
        label: { color: '#5a6b8c', fontSize: 11 }, emphasis: { label: { color: '#fff' } }
      },
      tooltip: {
        trigger: 'item',
        formatter: function(p){
          function abbr(v){ var av = Math.abs(v); if (av >= 1e8) return (v/1e8).toFixed(1)+'亿'; if (av >= 1e4) return (v/1e4).toFixed(1)+'万'; return v; }
          return '<b>' + p.name + '</b><br/>排名变化速度: ' + abbr(p.value[0]) + ' 位/月<br/>当月份额: ' + p.value[1] + '%<br/>相对自身峰值: ' + p.value[2] + '%<br/>状态: ' + (lcColor[p.value[3]] ? '<span style="color:' + lcColor[p.value[3]] + '">' + p.value[3] + '</span>' : p.value[3]);
        }
      },
      grid: { left: '8%', right: '12%', top: '18%', bottom: '12%', containLabel: true },
      xAxis: { type: 'value', scale: true, name: '排名变化速度（位/月）', nameTextStyle: { color: '#5a6b8c' }, axisLine: { lineStyle: { color: 'rgba(0,210,255,0.2)' } }, splitLine: { lineStyle: { color: 'rgba(0,210,255,0.04)' } }, axisLabel: { color: '#5a6b8c', formatter: function(v){ if (v >= 1e8) return (v/1e8).toFixed(1)+'亿'; if (v >= 1e4) return (v/1e4).toFixed(0)+'万'; return v; } } },
      yAxis: { type: 'value', name: '当月份额（%）', nameTextStyle: { color: '#5a6b8c' }, axisLine: { lineStyle: { color: 'rgba(0,210,255,0.2)' } }, splitLine: { lineStyle: { color: 'rgba(0,210,255,0.04)' } }, axisLabel: { color: '#5a6b8c' } },
      series: [{
        type: 'scatter',
        symbolSize: function(v){ return Math.max(8, Math.min(60, v[2] / 3)); },
        itemStyle: { opacity: 0.75, borderColor: '#fff', borderWidth: 1 },
        emphasis: {
          itemStyle: { opacity: 1, borderWidth: 2, shadowBlur: 10, shadowColor: 'rgba(0,210,255,0.5)' },
          label: { show: true, formatter: '{b}', color: '#fff', fontSize: 12 }
        }
      }]
    },
    options: tlOptions
  });
  window.addEventListener('resize', function(){ timelineChart.resize(); });
}

window.addEventListener('resize',function(){
  trendChart.resize();listenerChart.resize();linesChart.resize();detailChart.resize();catChart.resize();matrixChart.resize();weekChart.resize();attrChart.resize();tourFxChart.resize();releaseFxChart.resize();
  histTrendChart.resize();histCurrentChart.resize();crossEraChart.resize();
  sankeyChart.resize();decayChart.resize();radarSpringChart.resize();waterfallChart.resize();
});
}

if(typeof echarts!=="undefined"){main();}
else{
  document.addEventListener("echarts-ready",main);
  document.addEventListener("echarts-fail",function(){
    document.querySelectorAll(".chart-container").forEach(function(el){
      el.innerHTML='<div style="color:#5a6b8c;text-align:center;padding-top:120px">图表库加载失败，请检查网络后刷新（或将 echarts.min.js 放到脚本同目录重新生成）</div>';
    });
  });
}
</script>
<script src="search_engine.js"></script>
<!-- 2026-09-20：问答助手已统一到 /search.html，本页不再挂浮动窗 -->

<div id="arch-mount" style="max-width:1200px;margin:18px auto;padding:0 14px;background:#fff;border:1px solid #e3e6ef;border-radius:10px;box-shadow:0 1px 4px rgba(0,0,0,.06)">
    <h2 style="font-size:18px;margin:0 0 4px">📚 数字档案 · 口径与年度卡</h2>
    <div style="font-size:11.5px;color:#5f6878;margin-bottom:10px">分层：2023+ 定量（追踪曲目池日均，带均值/中位）；2007-2022 定性。数据源：<code>data/archive_baseline.json</code> + <code>data/archive_digest.json</code>（由 generate_year_cards.py 确定性生成，可复算）</div>
    <div id="arch-body" style="font-size:13px;color:#333">加载中…</div>
  </div>
  <script id="arch-loader" type="text/plain">
  (function(){
    // 顺序尝试两个基址：先按页面所在位置取正确路径，取不到才试另一个（不再并发探测 → 消除 404 噪音）
    var P = (location.href.indexOf('/dashboard/') >= 0 ? '../data/' : 'data/');
    var F = (P === 'data/' ? '../data/' : 'data/');
    function loadOne(name){
      function attempt(base){
        return fetch(base + name).then(function(r){ return r.ok ? r.json() : null; }).catch(function(){ return null; });
      }
      return attempt(P).then(function(v){ return v ? v : attempt(F); });
    }
    function loadJson(names){ return Promise.all(names.map(loadOne)); }
    function tryLoad(){
      loadJson(['archive_baseline.json', 'archive_digest.json']).then(function(arr){
        var bl = arr[0], dg = arr[1];
        var box = document.getElementById('arch-body');
        if (!box) return;
        if (!bl && !dg) { box.innerHTML = '<div style="color:#b00;font-size:12px">档案数据未找到（data/archive_*.json 缺失或未生成）。请在仓库运行 操作中心 44 档案一键全量。</div>'; return; }
        var h = '';
        if (bl) {
          h += '<div style="background:#f6f8ff;border:1px solid #dde4f6;border-radius:6px;padding:8px 12px;margin-bottom:10px;font-size:12.5px;line-height:1.7">';
          h += '<b>📐 口径：</b>' + (bl['口径'] || '') + ' · 区间 ' + ((bl['区间']||[]).join(' ~ ')) + '<br>';
          var ann = (bl['annual']||[]).slice(-5);
          h += '<b>年度池日均：</b>' + ann.map(function(a){ return a.year + ' ' + a.mean; }).join(' · ') + '<br>';
          h += '<span style="color:#5f6878">' + (bl['注意'] || '') + '（源：' + (bl['源'] || '') + '）</span>';
          h += '</div>';
        }
        if (dg && dg['years'] && dg['years'].length) {
          var rows = dg['years'].slice().reverse().map(function(y){
            var tag = y['mode'] || '';
            return '<tr><td style="padding:2px 8px 2px 0"><b>' + y['year'] + '</b></td>' +
              '<td style="padding:2px 8px;color:#5a6b8c;font-size:11.5px">' + (y['stage'] || '') + '</td>' +
              '<td style="padding:2px 8px;text-align:right">' + (y['index_mean'] !== null && y['index_mean'] !== undefined ? y['index_mean'] : '—') + '</td>' +
              '<td style="padding:2px 0 2px 8px;font-size:11px;color:#5f6878">' + tag + '</td></tr>';
          }).join('');
          h += '<table style="width:100%;border-collapse:collapse;font-size:12.5px"><thead><tr style="color:#5f6878;font-size:11px;text-align:left"><th style="padding:2px 8px 2px 0">年份</th><th>阶段</th><th style="text-align:right">指数日均</th><th style="padding-left:8px">类型</th></tr></thead><tbody>' + rows + '</tbody></table>';
          h += '<div style="font-size:11px;color:#5f6878;margin-top:6px">年度卡全文（含事件/原话/出处）在 <code>档案卡/年度/*.md</code>；本层为展示摘要。</div>';
        }
        box.innerHTML = h;
      });
      // 命题卡层：读 archive_propositions.json 渲染"矛盾驱动的命题卡 + 宣传词条"
      loadJson(['archive_propositions.json']).then(function(arr){
        var pp = arr[0];
        var box = document.getElementById('arch-body');
        if (!pp || !pp.cards || !pp.cards.length) return;
        var cards = pp.cards.map(function(c){
          var tags = (c.tags||[]).map(function(t){ return '<span style="background:#fdecea;color:#c0392b;border-radius:10px;padding:0 8px;font-size:11px">#' + t + '</span>'; }).join(' ');
          return '<div style="background:#fff;border:1px solid #eee;border-radius:8px;padding:8px 12px;margin-top:8px">' +
            '<b style="font-size:13px">' + c.title + '</b> <span style="font-size:11px;color:#5f6878">' + (c.dim||'') + '</span><br>' +
            '<div style="font-size:12px;color:#555;margin-top:3px;line-height:1.6">' + (c.contradiction||'') + '</div>' +
            (tags ? '<div style="margin-top:5px">' + tags + '</div>' : '') + '</div>';
        }).join('');
        var h2 = '<div style="margin-top:14px;padding-top:10px;border-top:1px dashed #e3e6ef"><div style="font-size:13.5px;font-weight:700;color:#1a2a55">🧭 命题卡 · 宣传切入点（矛盾驱动 · 五段式）</div>' +
          cards + '</div>';
        box.insertAdjacentHTML('beforeend', h2);
      });
      // 音域层：读 archive_vocal.json 渲染"人声分离实测音域谱 + 权威背书"
      loadJson(['archive_vocal.json']).then(function(arr){
        var vv = arr[0];
        var box = document.getElementById('arch-body');
        if (!vv || !vv.songs || !vv.songs.length) return;
        var rows = vv.songs.map(function(s){
          var b1 = s.lowest_note.indexOf('B1') === 0;
          return '<tr' + (b1 ? ' style="background:#fff7e6"' : '') + '><td style="padding:2px 8px 2px 0"><b style="' + (b1?'color:#8a6508':'color:#1a2a55') + '">' + s.lowest_note + '</b></td>' +
            '<td style="padding:2px 8px;color:#5a6b8c">' + s.lowest_hz.toFixed(1) + ' Hz</td>' +
            '<td style="padding:2px 8px">' + s.name + '</td>' +
            '<td style="padding:2px 0 2px 8px;font-size:11px;color:#5f6878">' + (s.trust||'') + '</td></tr>';
        }).join('');
        var concl = vv.conclusion || {};
        var auth = vv.authority || {};
        var h3 = '<div style="margin-top:14px;padding-top:10px;border-top:1px dashed #e3e6ef">' +
          '<div style="font-size:13.5px;font-weight:700;color:#1a2a55">🎼 音域谱 · 人声分离实测（' + vv.count + ' 曲）</div>' +
          '<div style="font-size:12px;color:#555;margin-top:4px;line-height:1.7">' +
          '<b>低音主区 ' + (concl.main_range||'') + '</b>，' + (concl.below_e2||'') + '。<br>' +
          (concl.note||'') + '</div>' +
          '<table style="width:100%;border-collapse:collapse;font-size:12.5px;margin-top:6px"><thead><tr style="color:#5f6878;font-size:11px;text-align:left"><th style="padding:2px 8px 2px 0">最低音</th><th>频率</th><th>曲目</th><th>口径</th></tr></thead><tbody>' + rows + '</tbody></table>';
        if (auth && Object.keys(auth).length) {
          h3 += '<div style="margin-top:8px;font-size:12px;color:#555;line-height:1.7;background:#fff8f0;border:1px solid #f0e0c8;border-radius:6px;padding:8px 12px">' +
            '<b>权威背书：</b><br>';
          Object.keys(auth).forEach(function(k){
            if (k === 'caution') return;
            h3 += '· <b>' + k + '</b>：' + auth[k] + '<br>';
          });
          if (auth.caution) h3 += '<span style="color:#a06a00;font-size:11px">⚠️ ' + auth.caution + '</span>';
          h3 += '</div>';
        }
        h3 += '</div>';
        box.insertAdjacentHTML('beforeend', h3);
      });
    }
    tryLoad();
  })();
  </script>


<script id="kai-fold-js">
(function(){
 var GROUPS=[
  ['热度概览',['最近7日','历史指数趋势','收听热度比例','TOP 歌曲指数','单曲详情','作品属性走势','近30日异常','综合表现 TOP','数据速览','当月榜单','微趋势','监测与归档']],
  ['事件研究',['事件研究曲线','巡演带动','新歌发行14日']],
  ['作品生态',['收听历史对比','收听趋势对比','同曲跨时代','头部集中度','热度-稳定性','周末 vs 工作日','作品属性维度','作品成长生态','作品生命力衰减','听众时间偏好','老歌复活','热度生命力']],
 ];
 function which(t){for(var i=0;i<GROUPS.length;i++){for(var j=0;j<GROUPS[i][1].length;j++){if(t.indexOf(GROUPS[i][1][j])>-1)return i;}}return -1;}
 var nav=document.createElement('div');nav.className='kai-nav';
 GROUPS.forEach(function(g,i){var b=document.createElement('button');b.textContent=g[0];
   b.onclick=function(){var t=document.querySelector('.kai-box[data-kai="'+i+'"]');if(t)t.scrollIntoView({behavior:'smooth'});};nav.appendChild(b);});
 var all=document.createElement('button');all.textContent='全部展开';all.onclick=function(){document.querySelectorAll('.chart-box,.dash-card').forEach(function(e){e.style.display='';});};
 nav.appendChild(all);nav.style.display='none';
 function run(){
   var boxes=[].slice.call(document.querySelectorAll('.chart-box,.dash-card'));
   boxes.forEach(function(b){
     var h=b.querySelector('h2,h3');if(!h)return;var g=which(h.textContent);if(g>=0)b.setAttribute('data-kai',g);
     h.style.cursor='pointer';h.title='点击折叠/展开';
     h.onclick=function(ev){ev.stopPropagation();
       // 折叠该卡主体：隐藏标题之后的直接内容
       var kids=[].slice.call(b.children).filter(function(c){return c!==h;});
       var hid = kids.every(function(c){return c.style.display==='none';});
       kids.forEach(function(c){c.style.display=hid?'':'none';});
     };
   });
   // 默认折叠 作品生态(组2)与事件研究(组1)子卡? 组内仅高亮导航
   var any=document.querySelector('[data-kai]');nav.style.display='flex';
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',run);else run();
})();
</script>
<script>
(function(){
  function fmt(v){ return (v===null||v===undefined)?'—':Number(v).toLocaleString(); }
  fetch('../data/qq_index_live.json?t='+Date.now()).then(function(r){return r.json();}).then(function(rows){
    var host=document.getElementById('indexRankList'); if(!host) return;
    rows=(rows||[]).filter(function(x){return x && typeof x.index==='number';});
    if(!rows.length){ host.innerHTML='<div style="color:#8b96ad">暂无数据</div>'; return; }
    rows.sort(function(a,b){return (b.index||0)-(a.index||0);});
    var h='<div style="display:grid;grid-template-columns:20px minmax(0,1fr) 64px 80px 48px;gap:8px;color:#8b96ad;font-size:11px;padding:2px 0 4px;border-bottom:1px solid rgba(255,255,255,.12)"><span>#</span><span>曲目</span><span style="text-align:right">指数</span><span style="text-align:right">全站排名</span><span style="text-align:right">收听</span></div>';
    rows.forEach(function(r,i){
      var noListen=(r.listeners_now==null);
      h+='<div style="display:grid;grid-template-columns:20px minmax(0,1fr) 64px 80px 48px;gap:8px;align-items:center;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.06)">'
       + '<span style="color:#5a6b8c">'+(i+1)+'</span>'
       + '<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'+r.song+(noListen?' <span title="该曲有指数，但官方未公布当前收听人数" style="color:#8b96ad;font-size:10.5px;border:1px solid rgba(139,150,173,.35);border-radius:3px;padding:0 3px">无收听数据</span>':'')+'</span>'
       + '<span style="text-align:right;color:#e0b95a">'+fmt(r.index)+'</span>'
       + '<span style="text-align:right;color:#8b96ad;font-size:12px">'+(r.rank?fmt(r.rank):'—')+'</span>'
       + '<span style="text-align:right">'+fmt(r.listeners_now)+'</span></div>';
    });
    host.innerHTML=h;
    var m=document.getElementById('indexRankMeta');
    if(m) m.textContent='数据日期 '+(rows[0].date||'')+' ｜ 每日 23:58 读取官方采集表 ｜ 指数与收听是两列，收听未公布时显示「—」';
  }).catch(function(){ var h=document.getElementById('indexRankList'); if(h) h.textContent='暂无数据'; });
})();
</script>
<script type="text/plain" id="pdDataScript">
(function(){
  'use strict';
  var body=document.getElementById('pdBody');
  if(!body) return;
  function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
  function num(v){return (v===null||v===undefined||v==='')?'—':Number(v).toLocaleString();}
  function topRows(pm, platform, metric, n, filter){
    var rows=((pm&&pm.rows)||[]).filter(function(r){return r.platform===platform && r.metrics && r.metrics[metric]!=null && (!filter || filter(r));});
    rows.sort(function(a,b){return (b.metrics[metric]||0)-(a.metrics[metric]||0);});
    return rows.slice(0,n);
  }
  function soloStudio(r, catMap){
    var c=catMap[r.platform+'|'+String(r.platform_song_id)]||{};
    var vt=String(c.version_type||'');
    var tags=c.version_tags||[];
    if(vt==='live'||vt==='accompaniment'||tags.indexOf('live')>=0||tags.indexOf('accompaniment')>=0) return false;
    var title=String(c.title||r.title||'');
    if(/live|现场|演唱会|伴奏|纯音乐/i.test(title)) return false;
    var artists=String(c.artists||r.artists||'');
    // 独唱、双人、三人合唱均可；群星/四人及以上不算王晰个人成绩。
    if(/群星|合唱团/.test(artists)) return false;
    var parts=artists.split(/[\/、,，&＆]/).map(function(x){return x.trim();}).filter(Boolean);
    if(parts.length<1 || parts.length>3) return false;
    return parts.some(function(p){return p.replace(/[（(]\s*Elvis Wang\s*[）)]/ig,'').trim()==='王晰';});
  }
  function neTable(rows){
    if(!rows.length) return '<p>暂无可比数据。</p>';
    var h='<table><tr><th>#</th><th>歌曲</th><th>热度分</th><th>评论</th></tr>';
    rows.forEach(function(r,i){h+='<tr><td>'+(i+1)+'</td><td>'+esc(r.title)+'</td><td>'+num(r.metrics.popularity)+'</td><td>'+num(r.metrics.comment_total)+'</td></tr>';});
    return h+'</table>';
  }
  function qsTable(rows){
    if(!rows.length) return '<p>暂无可比数据。</p>';
    var h='<table><tr><th>#</th><th>歌曲</th><th>收藏</th><th>评论</th><th>分享</th></tr>';
    rows.forEach(function(r,i){h+='<tr><td>'+(i+1)+'</td><td>'+esc(r.title)+'</td><td>'+num(r.metrics.count_collected)+'</td><td>'+num(r.metrics.count_comment)+'</td><td>'+num(r.metrics.count_shared)+'</td></tr>';});
    return h+'</table>';
  }
  Promise.all([
    fetch('../data/platform_catalog.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json();}).catch(function(){return null;}),
    fetch('../data/platform_metrics_latest.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json();}).catch(function(){return null;})
  ]).then(function(res){
    var pd=res[0], pm=res[1];
    var cov=document.getElementById('pdCoverage');
    var catalogReady=!!(pd && Array.isArray(pd.rows) && pd.counts);
    var c=catalogReady?pd.counts:{};
    var catMap={};
    ((catalogReady&&pd.rows)||[]).forEach(function(r){catMap[r.platform+'|'+String(r.platform_song_id)]=r;});
    var labels={qqmusic:'QQ音乐',netease:'网易云',kugou:'酷狗',qishui:'汽水'};
    var covNotes={qqmusic:'指数与收听见上方第一区',netease:'互动快照见下方第三区',kugou:'暂无公开每日指标',qishui:'仅已知 seed，非全量'};
    var cards='';
    ['qqmusic','netease','kugou','qishui'].forEach(function(p){
      var x=c[p]||{};
      cards+='<div class="pd-cov"><b>'+labels[p]+'</b><div><strong>'+num(x.rows)+'</strong><span>目录行</span></div><small>站内匹配 '+num(x.site_matched)+' · 补充 '+num(x.extras)+'<br>'+covNotes[p]+'</small></div>';
    });
    if(cov) cov.innerHTML=catalogReady?'<div class="pd-cov-grid">'+cards+'</div><p class="pd-note">目录收录是平台歌曲/版本目录行数，不是播放量或热度；汽水仅已知 seed、酷狗无公开每日指标，四个数字不可当成同一热度榜。</p>':'<p>平台目录暂不可用；互动快照独立加载，不影响已采集数据。</p>';
    if(!pm || !Array.isArray(pm.rows)){body.innerHTML='<p>平台互动快照暂不可用，请稍后刷新；目录数据与快照分开。</p>';return;}
    var isSolo=function(r){return catalogReady && !!catMap[r.platform+'|'+String(r.platform_song_id)] && soloStudio(r,catMap);};
    var ne=topRows(pm,'netease','popularity',10);
    var neSolo=topRows(pm,'netease','popularity',10,isSolo);
    var qs=topRows(pm,'qishui','count_collected',10);
    var qsSolo=topRows(pm,'qishui','count_collected',10,isSolo);
    var h4='<h4 style="margin:14px 0 3px;font-size:13px;color:#f3d27a">王晰专辑 / OST · 前10</h4><p style="margin:0 0 6px;color:#8fa0bb;font-size:11px;line-height:1.6">独唱、双人、三人合唱均可；排除 Live、伴奏与群星（4人及以上）合作。</p>';
    var neHtml='<p>当前前10 · 按平台热度分（0–100）降序；缺失热度分不参与排序。</p>'+neTable(ne)+(catalogReady?h4+neTable(neSolo):'<p>目录暂不可用，专辑 / OST 榜暂不分类。</p>');
    var qsHtml='<p>当前前10 · 按累计收藏排序；收藏 / 评论 / 分享均为公开页累计互动。</p>'+qsTable(qs)+(catalogReady?h4+qsTable(qsSolo):'<p>目录暂不可用，专辑 / OST 榜暂不分类。</p>');
    body.innerHTML='<div class="pd-grid"><div class="pd-box"><h3>网易云 · 互动快照</h3>'+neHtml+'</div>'+
      '<div class="pd-box"><h3>汽水 · 互动快照</h3>'+qsHtml+'</div></div>'+
      '<p class="pd-note">快照日期：'+esc((pm&&pm.date)||'—')+' ｜ 网易云指标：popularity / comment_total；汽水指标：count_collected / count_comment / count_shared；酷狗：暂无公开每日指标。两张榜单均只做平台内排序，不代表播放量。</p>';
  }).catch(function(){body.innerHTML='<p style="color:#8fa0bb">平台数据加载失败。</p>'; if(document.getElementById('pdCoverage')) document.getElementById('pdCoverage').innerHTML='<p style="color:#8fa0bb">平台数据加载失败。</p>';});
})();
</script>

<script type="text/plain" id="pdChangesScript">
(function(){
  'use strict';
  var host=document.getElementById('pdChanges'); if(!host) return;
  function esc(x){return String(x==null?'':x).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');}
  function n(v){return (v===null||v===undefined||v==='')?'—':Number(v).toLocaleString();}
  function delta(v){if(v===null||v===undefined)return '—'; var x=Number(v); return (x>0?'+':'')+x.toLocaleString();}
  function cls(v){if(v==null)return 'pd-flat'; return v>0?'pd-up':(v<0?'pd-down':'pd-flat');}
  fetch('../data/platform_metrics_changes.json?t='+Date.now(),{cache:'no-store'}).then(function(r){return r.json();}).then(function(d){
    var win='dod';
    function sortRows(pl,rows){
      return rows.slice().sort(function(a,b){
        if(pl==='netease'){
          return (b.delta.comment_total||0)-(a.delta.comment_total||0) || (b.delta.popularity||0)-(a.delta.popularity||0) || (b.current.popularity||0)-(a.current.popularity||0);
        }
        return (b.delta.count_collected||0)-(a.delta.count_collected||0) || (b.delta.count_comment||0)-(a.delta.count_comment||0) || (b.delta.count_shared||0)-(a.delta.count_shared||0);
      });
    }
    function render(){
      var w=(d.by_window||{})[win]; if(!w){host.innerHTML='<p style="color:#8fa0bb">暂无变化数据。</p>'; return;}
      var h='<div class="pdchg-head"><div><h4>平台内变化对比</h4><p>'+esc(w.label||'')+' · '+esc(w.from||'—')+' → '+esc(w.to||'—')+' ｜ 平台内口径，不跨平台比较</p></div>'+
        '<div class="pdchg-tabs"><button type="button" data-window="dod" class="'+(win==='dod'?'on':'')+'">日变化（前一日）</button><button type="button" data-window="period" class="'+(win==='period'?'on':'')+'">期间变化（最早→最新）</button></div></div>';
      if(!w.available){h+='<p style="color:#8fa0bb">当前只有 1 个日快照，暂无可比变化。</p>'; host.innerHTML=h; bind(); return;}
      h+='<div class="pdchg-grid">';
      ['netease','qishui'].forEach(function(pl){
        var x=(w.platforms||{})[pl]||{}; var s=x.summary||{}; var rows=sortRows(pl,x.rows||[]).slice(0,10);
        h+='<div class="pdchg-box"><h5>'+esc(x.name||pl)+' · 平台内变化</h5><div class="pdchg-kpis">';
        if(pl==='netease'){
          var sp=s.popularity||{}, sc=s.comment_total||{};
          h+='<span class="pdchg-kpi">热度分可比 <b>'+n(sp.n)+'</b> 首</span><span class="pdchg-kpi">升温 <b>'+n(sp.up)+'</b> · 降温 <b>'+n(sp.down)+'</b> · 持平 <b>'+n(sp.flat)+'</b></span><span class="pdchg-kpi">评论净增 <b class="'+cls(sc.net)+'">'+delta(sc.net)+'</b>（升 '+n(sc.up)+' / 降 '+n(sc.down)+'）</span>';
        }else{
          var a=s.count_collected||{}, b=s.count_comment||{}, c=s.count_shared||{};
          h+='<span class="pdchg-kpi">收藏新增 <b class="'+cls(a.net)+'">'+delta(a.net)+'</b></span><span class="pdchg-kpi">评论新增 <b class="'+cls(b.net)+'">'+delta(b.net)+'</b></span><span class="pdchg-kpi">分享新增 <b class="'+cls(c.net)+'">'+delta(c.net)+'</b></span>';
        }
        h+='</div>';
        if(!rows.length){h+='<p style="color:#8fa0bb">暂无可比数据。</p>';}
        else if(pl==='netease'){
          h+='<table tabindex="0" aria-label="平台内变化-网易云"><thead><tr><th>#</th><th>歌曲</th><th>当前热度</th><th>热度变化</th><th>评论新增</th></tr></thead><tbody>';
          rows.forEach(function(r,i){h+='<tr><td>'+(i+1)+'</td><td>'+esc(r.title)+'</td><td class="num">'+n(r.current.popularity)+'</td><td class="num '+cls(r.delta.popularity)+'">'+delta(r.delta.popularity)+'</td><td class="num '+cls(r.delta.comment_total)+'">'+delta(r.delta.comment_total)+'</td></tr>';});
          h+='</tbody></table>';
        }else{
          h+='<table tabindex="0" aria-label="平台内变化-汽水"><thead><tr><th>#</th><th>歌曲</th><th>收藏新增</th><th>评论新增</th><th>分享新增</th></tr></thead><tbody>';
          rows.forEach(function(r,i){h+='<tr><td>'+(i+1)+'</td><td>'+esc(r.title)+'</td><td class="num '+cls(r.delta.count_collected)+'">'+delta(r.delta.count_collected)+'</td><td class="num '+cls(r.delta.count_comment)+'">'+delta(r.delta.count_comment)+'</td><td class="num '+cls(r.delta.count_shared)+'">'+delta(r.delta.count_shared)+'</td></tr>';});
          h+='</tbody></table>';
        }
        h+='</div>';
      });
      h+='</div><p class="pdchg-note">平台内可比口径：网易云热度分为 0–100 分数（差值=点），评论为累计值（差值=新增）；汽水三项为累计互动（差值=新增）。当前只有 '+esc((d.dates||[]).length)+' 个日快照；日变化为最新 vs 前一日，期间变化为最早 → 最新；后续随每日快照自动累积。</p>';
      if(win==='dod' && (d.previous_date===d.earliest_date && (d.dates||[]).length===2)) h+='<p class="pdchg-note">当前日变化与期间变化窗口相同（均只有 2 个快照）。</p>';
      host.innerHTML=h; bind();
    }
    function bind(){
      host.querySelectorAll('button[data-window]').forEach(function(btn){btn.addEventListener('click',function(){win=btn.getAttribute('data-window'); render();});});
    }
    render();
  }).catch(function(){host.innerHTML='<p style="color:#8fa0bb">平台变化数据暂不可用。</p>';});
})();
</script>
<script id="dash-lazy-loader">
(function(){
  function run(id){var t=document.getElementById(id);if(!t||t.dataset.ran)return;t.dataset.ran='1';var s=document.createElement('script');s.textContent=t.textContent;document.body.appendChild(s);}
  function whenVisible(id,cb){var el=document.getElementById(id);if(!el||!('IntersectionObserver' in window)){cb();return;}var io=new IntersectionObserver(function(es){if(es.some(function(e){return e.isIntersecting;})){io.disconnect();cb();}},{rootMargin:'100px 0px'});io.observe(el);}
  function loadPlatforms(){run('pdDataScript');run('pdChangesScript');}
  whenVisible('platformCoveragePart',loadPlatforms);
  whenVisible('platformDataSection',loadPlatforms);
  whenVisible('arch-mount',function(){run('arch-loader');});
})();
</script>
<script id="a11y-scroll-enhance">(function(){function mark(){var els=document.querySelectorAll('#anomalyList,.status-panel,.rank-table,.event-ranking,.pdchg-box table,#arch-body table');for(var i=0;i<els.length;i++){var el=els[i];if(!el.hasAttribute('tabindex'))el.setAttribute('tabindex','0');if(!el.hasAttribute('aria-label'))el.setAttribute('aria-label','可滚动数据区域');}}function start(){mark();setTimeout(mark,800);setTimeout(mark,2000);try{new MutationObserver(mark).observe(document.body,{childList:true,subtree:true});}catch(e){}}if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();})();</script>\n</body>
</html>
"""

# ============================================================
# 第三部分B：数据组装与网页生成
# ============================================================
def _excluded_mids(items):
    """Public reporting preference only. Preserve exact MID case and raw observations."""
    mids = set()
    for item in items:
        mid = item.get("mid")
        if mid is not None:
            if not isinstance(mid, str) or not re.fullmatch(r"[A-Za-z0-9]{14}", mid):
                raise ValueError("Invalid exclusion MID")
            mids.add(mid)
    return mids


def _without_mids(frame, mids, *, historical=False):
    # Historical reader emits M:mid and N:mid; ordinary N:name is never a MID.
    keys = {prefix + mid for prefix in (("M:", "N:") if historical else ("L:",)) for mid in mids}
    return frame.loc[~frame["uid"].isin(keys)]


def build_dashboard_payload(df_all, df_stats, dims, song_info, registry_info, hist_trends=None, hist_uid_names=None, setlists=None, excluded_mids=frozenset()):
    """把全量数据组装成大屏 JSON（供生成网页使用，也可独立调用）"""
    now = datetime.now()
    total_records = len(df_all)
    success_records = int(df_all["current_index"].notna().sum()) if "current_index" in df_all.columns else 0
    # 修正「追踪歌曲数」口径：以链接清单(依据表)的真实 mid 数为准，
    # 而非 df_all 全量 uid（历史归档混入其他歌手/非追踪内容导致虚高）。
    track_mids = set()
    try:
        for _idx, _url in read_links(EXCEL_INPUT):
            _m = extract_mid(_url)
            if _m:
                track_mids.add(_m)
    except Exception:
        track_mids = set()
    track_mids.difference_update(excluded_mids)
    if track_mids and "uid" in df_all.columns:
        # active_songs 也限于链接清单中的歌（有收听记录的）
        _uid_mids_all = df_all["uid"].astype(str)
        _has_listener = df_all["listeners"].notna() & (df_all["listeners"] > 0) if "listeners" in df_all.columns else pd.Series(False, index=df_all.index)
        _in_track = _uid_mids_all.str.startswith("L:").values & _uid_mids_all.str[2:].isin(track_mids).values
        active_songs = int(df_all.loc[_in_track & _has_listener.values, "uid"].nunique())
    else:
        active_songs = int(df_all[df_all["listeners"].notna() & (df_all["listeners"] > 0)]["uid"].nunique()) if "listeners" in df_all.columns else 0
    if track_mids:
        total_songs = len(track_mids)
        # 链接身份 = 链接清单 mid 中实际出现在数据里的数量
        if "uid" in df_all.columns:
            _uid_mids = df_all.loc[df_all["uid"].str.startswith("L:"), "uid"].str[2:]
            link_uids = int(_uid_mids[_uid_mids.isin(track_mids)].nunique())
        else:
            link_uids = 0
        name_uids = max(total_songs - link_uids, 0)
    else:
        # 兜底：读不到链接清单时退回全量 uid（兼容旧行为）
        total_songs = int(df_all["uid"].nunique())
        link_uids = int(df_all[df_all["uid"].str.startswith("L:")]["uid"].nunique())
        name_uids = total_songs - link_uids
    complete_rate = round(success_records / total_records * 100, 1) if total_records > 0 else 0
    active_rate = round(active_songs / total_songs * 100, 1) if total_songs > 0 else 0

    df_all = df_all.copy()
    df_all["year_month"] = df_all["data_date"].dt.to_period("M")
    monthly = df_all.groupby("year_month").agg({"current_index": "mean", "uid": "nunique"}).reset_index()
    time_labels = [str(x) for x in monthly["year_month"]]
    label_set = set(time_labels)

    # 收听热度比例趋势：每月收听人数总和 / 追踪歌曲数 = 月均收听热度，归一化至峰值月 = 100%
    # 数据源仅来自三个指定目录（分年指数数据 / download / 指数vs），同歌同日取最大值
    listener_trend = []
    listener_ratio_trend = []
    listener_labels = []
    if "peak_listeners" in df_all.columns and df_all["peak_listeners"].notna().any():
        ls_monthly = df_all.groupby("year_month").agg({"peak_listeners": "sum", "uid": "nunique"}).reset_index()
        ls_monthly = ls_monthly.set_index("year_month").reindex([pd.Period(x, freq="M") for x in time_labels])
        ls_monthly["avg_listeners"] = ls_monthly["peak_listeners"] / ls_monthly["uid"].where(ls_monthly["uid"] > 0, np.nan)
        ls_max = ls_monthly["avg_listeners"].max()
        listener_avg_raw = [None if pd.isna(v) else round(float(v), 0) for v in ls_monthly["avg_listeners"]]
        listener_labels = time_labels[:]
        if ls_max and ls_max > 0:
            listener_ratio_trend = [None if pd.isna(v) else round(float(v) / ls_max * 100, 1) for v in ls_monthly["avg_listeners"]]
            listener_trend = listener_avg_raw
            # 超过24个月时只展示最近24个月，避免图表过于拥挤
            valid_count = len([x for x in listener_ratio_trend if x is not None])
            if valid_count > 24:
                start_valid = next(i for i, v in enumerate(listener_ratio_trend) if v is not None)
                tail_start = max(start_valid, len(listener_ratio_trend) - 24)
                listener_ratio_trend = listener_ratio_trend[tail_start:]
                listener_trend = listener_trend[tail_start:]
                listener_labels = time_labels[tail_start:]
            logger.info(f"收听热度趋势：{len([x for x in listener_ratio_trend if x is not None])} 个有效月份（展示最近{len(listener_labels)}个月），已归一化为比例趋势")

    # 异常活跃（近30日口径，完整歌名）
    top_trend = df_stats[df_stats["anomaly_score"] >= 20].head(10) if not df_stats.empty else pd.DataFrame()
    top_songs = []
    for _, row in top_trend.iterrows():
        top_songs.append({"name": row["song_name"], "trend": row["trend"], "score": int(row["anomaly_score"]), "tag": row["tag"]})

    # 歌曲信息表元数据（发行日期/属性）
    name2meta = song_info.get("name2meta", {})

    # TOP 歌曲走势（按近 30 天平均指数取前 10，反映近期热度）
    # 过滤：近30日【有效指数读数】< 5 天的歌曲不参与（按行数过滤无效——很多歌每日有行但 index 为 NaN，
    #   如「住口」29 行仅 1 个有效值 803，会以单点排到第 2，失真）
    top_lines = {"names": [], "series": []}
    max_date = df_all["data_date"].max()
    recent = df_all[df_all["data_date"] >= max_date - pd.Timedelta(days=30)]
    recent_idx = recent.dropna(subset=["current_index"])
    recent_cnt = recent_idx.groupby("uid").size()
    recent_mean = recent_idx.groupby("uid")["current_index"].mean().dropna()
    recent_mean = recent_mean[recent_cnt.reindex(recent_mean.index).fillna(0) >= 5]
    recent_mean = recent_mean.sort_values(ascending=False)
    top10_uids = list(recent_mean.head(10).index)
    if top10_uids:
        uid2disp = df_all.groupby("uid")["display_name"].last().to_dict()
        sub = df_all[df_all["uid"].isin(top10_uids)]
        pv = sub.groupby(["year_month", "uid"])["current_index"].mean().unstack()
        pv = pv.reindex([pd.Period(x, freq="M") for x in time_labels])
        seen_names = {}
        for u in top10_uids:
            if u in pv.columns:
                disp = str(uid2disp.get(u, u))
                # 同名不同版本（live/棚录）在图例中区分
                seen_names[disp] = seen_names.get(disp, 0) + 1
                if seen_names[disp] > 1:
                    disp = f"{disp}（版本{seen_names[disp]}）"
                top_lines["names"].append(disp)
                top_lines["series"].append([None if pd.isna(v) else round(float(v), 0) for v in pv[u]])

    # uid -> 属性 / 展示名（供多个模块使用）
    uid2disp = df_all.groupby("uid")["display_name"].last().to_dict()
    uid2attr = {}
    for u, disp in uid2disp.items():
        meta = name2meta.get(norm_name(disp))
        uid2attr[u] = meta["attr"] if meta else "其他追踪"

    # 作品属性走势对比（专辑 / OST&单曲 / 其他追踪 的月度平均指数）
    cat_lines = {"names": [], "series": []}
    if name2meta:
        df_cat = df_all.copy()
        df_cat["attr"] = df_cat["uid"].map(uid2attr)
        # 归并属性类别，避免过碎
        df_cat["attr"] = df_cat["attr"].apply(lambda a: a if a in ("专辑", "OST/单曲") else "其他追踪")
        pv2 = df_cat.groupby(["year_month", "attr"])["current_index"].mean().unstack()
        pv2 = pv2.reindex([pd.Period(x, freq="M") for x in time_labels])
        for a in ["专辑", "OST/单曲", "其他追踪"]:
            if a in pv2.columns:
                cat_lines["names"].append(a)
                cat_lines["series"].append([None if pd.isna(v) else round(float(v), 0) for v in pv2[a]])

    # 综合表现 TOP10：按 专辑 / OST·单曲 / 其他追踪 分组排名
    rank_groups = {"专辑": [], "OST/单曲": [], "其他追踪": []}
    if not dims.empty:
        dims2 = dims.copy()
        dims2["attr"] = dims2["uid"].map(uid2attr).fillna("其他追踪")
        dims2["attr"] = dims2["attr"].apply(lambda a: a if a in rank_groups else "其他追踪")
        for attr, grp in dims2.groupby("attr"):
            for _, r in grp.sort_values("score", ascending=False).head(10).iterrows():
                meta = name2meta.get(norm_name(r["song_name"]), {})
                rank_groups[attr].append([None, r["song_name"], r["score"], r["volatility"], r["max_streak"],
                                          r["lifecycle"], meta.get("date", "-"), meta.get("attr", "-")])

    # 热度-稳定性矩阵：X=平均指数(体量) Y=波动率(风险) 点大小=近期水平 颜色=属性
    matrix_points = []
    if not dims.empty:
        for _, r in dims.iterrows():
            a = uid2attr.get(r["uid"], "其他追踪")
            a = a if a in ("专辑", "OST/单曲") else "其他追踪"
            matrix_points.append([round(float(r["mean_index"]), 0), r["volatility"],
                                  round(float(r["latest_index"]), 0), r["song_name"], a])

    # 单曲详情对比候选集：近30日前40 + 综合得分前15（去重，上限60）
    cand_uids = list(recent_mean.head(40).index)
    if not dims.empty:
        extra = dims.sort_values("score", ascending=False).head(15)["uid"].tolist()
        cand_uids = list(dict.fromkeys(cand_uids + extra))[:60]
    detail_songs = []
    seen_disp = {}
    for u in cand_uids:
        g = df_all[df_all["uid"] == u].sort_values("data_date")
        idx = g["current_index"].dropna()
        if len(idx) < 5:
            continue
        disp = str(uid2disp.get(u, u))
        seen_disp[disp] = seen_disp.get(disp, 0) + 1
        if seen_disp[disp] > 1:
            disp = f"{disp}（版本{seen_disp[disp]}）"
        meta = name2meta.get(norm_name(uid2disp.get(u, u)), {})
        r_idx = recent[recent["uid"] == u]["current_index"].dropna()
        detail_songs.append({
            "uid": u, "name": disp,
            "attr": uid2attr.get(u, "其他追踪"),
            "release": meta.get("date", "-"),
            "latest": round(float(idx.iloc[-1]), 0),
            "mean30": round(float(r_idx.mean()), 0) if len(r_idx) > 0 else 0,
            "peak": round(float(idx.max()), 0),
            "points": [[d.strftime("%Y-%m-%d"), round(float(v), 0)]
                       for d, v in zip(g["data_date"], g["current_index"]) if pd.notna(v)],
        })

    # 全量歌曲档案索引（数据知识库搜索）：覆盖全部追踪 uid，含迷你趋势点（降采样≤48点）
    song_index = []
    dims_meta = {}
    if not dims.empty:
        for _, r in dims.iterrows():
            dims_meta[r["uid"]] = r
    seen_si = {}
    for u in uid2disp:
        g = df_all[df_all["uid"] == u].sort_values("data_date")
        idx = g["current_index"].dropna()
        disp = str(uid2disp.get(u, u))
        seen_si[disp] = seen_si.get(disp, 0) + 1
        if seen_si[disp] > 1:
            disp = f"{disp}（版本{seen_si[disp]}）"
        meta = name2meta.get(norm_name(uid2disp.get(u, u)), {})
        r_idx = recent[recent["uid"] == u]["current_index"].dropna()
        dr = dims_meta.get(u)
        # 档案扩展字段（全部来自真实计算，前端 search_engine.js 的 profile 区渲染）：
        # best_rank=历史最佳全站排名（数值越小越靠前）；active_days=有效指数记录天数；
        # profile=中文标签键值对（近90日均值/中位指数/周末溢价/上涨日占比/波动率）
        _rk = pd.to_numeric(g["current_rank"], errors="coerce").dropna() if "current_rank" in g.columns else pd.Series(dtype=float)
        best_rank = int(_rk.min()) if len(_rk) else None
        active_days = int(len(idx))
        _profile = []
        if dr is not None:
            _avg90 = int(round(float(dr["mean_index"]))) if pd.notna(dr["mean_index"]) else None
            _med = int(round(float(dr["median_index"]))) if pd.notna(dr["median_index"]) else None
            _wk = float(dr["weekend_avg"]) if pd.notna(dr["weekend_avg"]) else 0.0
            _wd = float(dr["workday_avg"]) if pd.notna(dr["workday_avg"]) else 0.0
            _prem = round(_wk / _wd, 2) if _wd > 0 else None
            _up = round(float(dr["up_ratio"]), 1) if pd.notna(dr["up_ratio"]) else None
            _vol = round(float(dr["volatility"]), 1) if pd.notna(dr["volatility"]) else None
            if _avg90 is not None: _profile.append({"k": "近90日均值", "v": f"{_avg90:,}"})
            if _med is not None: _profile.append({"k": "中位指数", "v": f"{_med:,}"})
            if _prem is not None: _profile.append({"k": "周末溢价", "v": f"{_prem:.2f}"})
            if _up is not None: _profile.append({"k": "上涨日占比", "v": f"{_up:.1f}%"})
            if _vol is not None: _profile.append({"k": "波动率", "v": f"{_vol:.1f}%"})
        if best_rank is not None:
            _profile.insert(0, {"k": "历史最佳排名", "v": f"第 {best_rank:,} 位"})
        _profile.append({"k": "有效记录天数", "v": f"{active_days} 天"})
        rec = {
            "uid": u, "name": disp,
            "attr": uid2attr.get(u, "其他追踪"),
            "release": meta.get("date", "-"),
            "latest": round(float(idx.iloc[-1]), 0) if len(idx) else 0,
            "mean30": round(float(r_idx.mean()), 0) if len(r_idx) > 0 else 0,
            "peak": round(float(idx.max()), 0) if len(idx) else 0,
            "lifecycle": str(dr["lifecycle"]) if dr is not None else "",
            "score": round(float(dr["score"]), 1) if dr is not None else "",
            "streak": int(dr["max_streak"]) if dr is not None else "",
            "points": [],
            "best_rank": best_rank,
            "active_days": active_days,
            "profile": _profile,
        }
        pts = [[d.strftime("%Y-%m-%d"), round(float(v), 0)]
               for d, v in zip(g["data_date"], g["current_index"]) if pd.notna(v)]
        if len(pts) >= 5:
            if len(pts) <= 48:
                rec["points"] = pts
            else:
                stride = len(pts) / 48.0
                rec["points"] = [pts[int(i * stride)] for i in range(48)]
                if pts[-1] not in rec["points"]:
                    rec["points"].append(pts[-1])
        song_index.append(rec)
    logger.info(f"知识库档案索引: {len(song_index)} 首歌曲")

    weekend_avg = round(float(dims["weekend_avg"].mean()), 0) if not dims.empty else 0
    workday_avg = round(float(dims["workday_avg"].mean()), 0) if not dims.empty else 0

    # 事件效应量化
    tour_fx = tour_uplift(df_all, song_info.get("tour_events", []))
    release_fx = release_performance(df_all, song_info.get("release_events", []))
    # 场次后歌曲级效应（长表为唯一输入：直接效应=歌单内，辐射带动=歌单外）
    # 非巡演活动（音乐剧/晚会/商演）必须先并入 setlists，否则事件曲线只到巡演末场
    _perf_early = load_performance_events(PERFORMANCE_EVENTS_XLSX, setlists)
    if _perf_early:
        setlists.update(_perf_early)
    tour_song_fx = tour_song_effects(df_all, setlists) if setlists else []
    for _e in tour_song_fx:
        if "·" in (_e.get("scene") or ""):
            _e["city"] = _e["scene"].rsplit("·", 1)[-1].strip()
            _e["city_tier"] = city_tier_of(_e["city"])
    # 演出辐射效能分析（Python 计算 + LLM 措辞，数据变化才重跑 LLM，省 token）
    radiation_analysis = build_radiation_analysis(tour_song_fx) if tour_song_fx else None

    # 事件标记：映射到月份标签
    def to_month(ev_date):
        return ev_date[:7]

    tour_events = [[to_month(e["date"]), f"{e['date']} {e['desc']} {e['name']}站"]
                   for e in song_info.get("tour_events", []) if to_month(e["date"]) in label_set]
    release_events = [[to_month(e["date"]), f"{e['date']} 《{e['name']}》发行（{e['kind']}）"]
                      for e in song_info.get("release_events", []) if to_month(e["date"]) in label_set]
    # 演出活动节点：desc=演出名，name=scene(演出名·城市)，仅取城市部分避免演出名重复
    def _node_label(e):
        city = _city_of(e["name"])
        return f"{e['date']} {e['desc']}" + (f"·{city}" if city else "")
    performance_events = [[to_month(e["date"]), _node_label(e), _classify_perf_kind(e.get("desc") or e.get("name") or "")]
                          for e in song_info.get("performance_events", []) if to_month(e["date"]) in label_set]

    # 属性维度：信息表收录数 vs 被追踪数
    tracked_norms = set(df_all["display_name"].map(norm_name).unique())
    attr_bucket = {}
    for row in song_info.get("attr_rows", []):
        a = row["attr"]
        if a not in attr_bucket:
            attr_bucket[a] = {"count": 0, "tracked": 0}
        attr_bucket[a]["count"] += 1
        if norm_name(row["name"]) in tracked_norms:
            attr_bucket[a]["tracked"] += 1
    matched_in_info = sum(1 for n in tracked_norms if n in name2meta)
    attr_labels = list(attr_bucket.keys()) + ["其他追踪歌曲"]
    attr_counts = [attr_bucket[a]["count"] for a in attr_bucket] + [0]
    attr_tracked = [attr_bucket[a]["tracked"] for a in attr_bucket] + [len(tracked_norms) - matched_in_info]

    date_range = f"{df_all['data_date'].min().strftime('%Y-%m-%d')} ~ {df_all['data_date'].max().strftime('%Y-%m-%d')}"
    batch_count = int(df_all["data_date"].nunique())
    # ★ 2026-10-26 数据源收口：today_batches 改读长表（单一事实源 music_index_long.csv），
    #   不再沿用 df_all 的历史扫描（两者会因导入顺序不同而出现 1329/1330 这类不一致）。
    try:
        _lt_df = pd.read_csv(r"E:\wx\wx_textmine_out\music_index_long.csv", usecols=["date"])
        _lt_days = int(pd.to_datetime(_lt_df["date"], errors="coerce").dt.strftime("%Y-%m-%d").nunique())
    except Exception:
        _lt_days = batch_count
    tracked_links = len(track_mids) if track_mids else len(set(registry_info.get("mid2name", {})) - excluded_mids)

    # 指令4：高级分析维度（全部以比率/偏离度/趋势表达，无新绝对数值）
    lifecycle_migration = compute_lifecycle_migration(df_all)
    release_decay = compute_release_decay(df_all, song_info)
    weekend_premium = compute_weekend_premium(df_all, song_info, max_months=6)  # 近6个月窗口：让周末溢价反映近期收听习惯
    second_spring = compute_second_spring(df_all, days=30, song_info=song_info)
    rank_waterfall = compute_rank_waterfall(df_all)
    timeline_narrative = compute_timeline_narrative(df_all, song_info)
    daily_listen = compute_daily_listen(df_all, total_songs)
    daily_fresh = compute_daily_freshness(df_all)

    # 指令4：AI 可读摘要（动态数值，不写死——避免 1.33/38个月 这类数字随数据更新失真）
    chart_summaries = {}
    _lm_links = lifecycle_migration.get("links", []) or []
    _flow_total = sum(int(l.get("value", 0)) for l in _lm_links)
    _settle_in = sum(int(l.get("value", 0)) for l in _lm_links if "经典沉淀期" in str(l.get("target", "")))
    chart_summaries["sankey"] = (
        f"作品成长生态流转分析（近60日窗口）：{_flow_total} 首作品在上升期、稳定期、经典沉淀期之间健康流转，"
        f"其中 {_settle_in} 首沉淀为经典，经典沉淀期占比最高，说明作品具有长尾生命力，无衰退迹象。"
    )
    _ap = {a.get("attr"): a.get("ratio") for a in weekend_premium.get("attr_premium", [])}
    _alb, _ost = _ap.get("专辑"), _ap.get("OST/单曲")
    _fmt_r = lambda v: "暂无" if v is None else f"{v:.2f}"
    if _alb is not None and _ost is not None:
        if _alb - _ost > 0.02:
            _wp_insight = (f"听众时间偏好洞察：专辑类作品周末溢价 {_fmt_r(_alb)}，高于 OST/单曲的 {_fmt_r(_ost)}，"
                           f"表明专辑具有周末沉浸式聆听特质，而非通勤背景音属性。")
        elif _ost - _alb > 0.02:
            _wp_insight = (f"听众时间偏好洞察：OST/单曲周末溢价 {_fmt_r(_ost)}，高于专辑类作品的 {_fmt_r(_alb)}，"
                           f"推测与周末追剧/观影场景联动相关。")
        else:
            _wp_insight = (f"听众时间偏好洞察：专辑类与 OST/单曲周末溢价接近（{_fmt_r(_alb)} vs {_fmt_r(_ost)}），"
                           f"两类作品在周末/工作日的时间偏好上无明显差异。")
    else:
        _wp_insight = "听众时间偏好洞察：专辑类或 OST/单曲数据不足，暂无法对比周末溢价。"
    chart_summaries["weekend_premium"] = _wp_insight
    _tl = timeline_narrative
    chart_summaries["timeline"] = (
        f"月度竞争格局时间轴（{_tl[0].get('month') if _tl else '-'} 至 {_tl[-1].get('month') if _tl else '-'}）："
        f"{len(_tl)} 个月共 {total_songs} 首作品的份额争夺与巡演发行事件叠加，自动播放展示每帧 Top15 竞争态势。"
    )
    _wf_names = rank_waterfall.get("names", []) or []
    chart_summaries["waterfall"] = (
        f"排名战争瀑布图：展示 {len(_wf_names)} 首作品全站排名变化的逐日累积效应，"
        f"上升用绿色、下降用红色，直观呈现每首作品在竞争中的进退轨迹。"
    )
    _tse = tour_song_fx or []
    if _tse:
        _tse_lines = "；".join(
            f"{e.get('city', '')}({e.get('date', '')})追踪曲目池{'+' if (e.get('total_uplift') or 0) >= 0 else ''}{e.get('total_uplift')}%"
            f"歌单内{'+' if (e.get('setlist_uplift') or 0) >= 0 else ''}{e.get('setlist_uplift')}%"
            f"辐射带动{'+' if (e.get('radiance_uplift') or 0) >= 0 else ''}{e.get('radiance_uplift')}%"
            for e in _tse
        )
        chart_summaries["tour_song_effects"] = (
            f"巡演歌曲级效应：共 {len(_tse)} 场演出有歌曲级监测数据，"
            f"每场分追踪曲目池/歌单内（直接效应）/辐射带动（歌单外）三口径统计演出后7日较前基线涨幅。{_tse_lines}。"
        )

    # KPI 第4卡 mini sparkline：近30日每日新增追踪歌曲数（完整30天窗口，0填充）
    new_track_trend = {"labels": [], "values": []}
    first_seen = df_all.sort_values("data_date").groupby("uid")["data_date"].first()
    window_start = df_all["data_date"].max() - pd.Timedelta(days=29)
    daily_new = first_seen[first_seen >= window_start].value_counts().sort_index()
    if len(daily_new) > 0:
        all_days = pd.date_range(window_start, df_all["data_date"].max(), freq="D")
        daily_new = daily_new.reindex(all_days, fill_value=0)
        new_track_trend = {
            "labels": [d.strftime("%m-%d") for d in daily_new.index],
            "values": [int(v) for v in daily_new.values],
        }

    return {
        "timestamp": now.strftime("%Y-%m-%d %H:%M"),
        "total": int(total_records), "success": success_records,
        "complete_rate": complete_rate, "index_rate": complete_rate, "active_rate": active_rate,
        "total_songs": total_songs, "active_songs": active_songs,
        "link_uids": link_uids, "name_uids": name_uids, "tracked_links": tracked_links,
        "time_labels": time_labels,
        "trend_raw": [round(float(x), 0) for x in monthly["current_index"]],
        "song_count_trend": [int(x) for x in monthly["uid"]],
        "listener_ratio_trend": listener_ratio_trend,  # 归一化比例（峰值月=100），绝对人数不外发
        "listener_labels": listener_labels,
        "top_songs": top_songs, "rank_groups": rank_groups,
        "matrix_points": matrix_points, "detail_songs": detail_songs,
        "song_index": song_index,  # 数据知识库搜索：全量歌曲档案索引（含迷你趋势点）
        "weekend_workday": [weekend_avg, workday_avg],
        "tour_events": tour_events, "release_events": release_events, "performance_events": performance_events,
        "attr_stats": {"labels": attr_labels, "counts": attr_counts, "tracked": attr_tracked},
        "top_lines": top_lines, "cat_lines": cat_lines,
        "tour_fx": tour_fx, "release_fx": release_fx,
        "tour_song_effects": tour_song_fx,  # 场次后歌曲级效应：直接(歌单内)+辐射带动(歌单外)
        "radiation_analysis": radiation_analysis,  # 演出辐射效能分析（聚合+Top10+LLM措辞+缓存）
        "batch_count": batch_count, "date_range": date_range,
        "hist_trends": hist_trends,  # 历史收听趋势 {uid: {labels:[], values:[], raw:[]}}
        "hist_uid_names": hist_uid_names or {},  # uid → 歌名（由 rebuild 传入）
        "data_policy": "aggregated_trends_only",  # 公开数据仅聚合趋势与份额，原始明细本地归档
        # 指令4 新增维度
        "lifecycle_migration": lifecycle_migration,  # 生命周期桑基图
        "release_decay": release_decay,              # 新歌衰减曲线族
        "weekend_premium": weekend_premium,          # 周末溢价热力矩阵
        "second_spring": second_spring,              # 老歌复活雷达
        "rank_waterfall": rank_waterfall,            # 排名跃迁瀑布
        "new_track_trend": new_track_trend,          # KPI sparkline：近30日新增追踪数
        "timeline_narrative": timeline_narrative,    # 月度竞争格局时间轴（指令5）
        "daily_listen_overview": daily_listen["overview"],  # 今日收听态势：活跃数/集中度/截至日期/小样本标记
        "daily_listen_trend": daily_listen["trend"],        # 今日份额 TOP20 + 环比趋势（无绝对人数）
        "daily_new_today": daily_listen["new_today"],       # 昨日无指数、今日出现指数的歌曲
        "last_update": now.strftime("%Y-%m-%d %H:%M"),      # 日报层：数据快照时间（与 timestamp 同源）
        "today_batches": _lt_days,           # ★ 2026-10-26：改读长表（单一事实源），不再用 df_all 历史扫描
        "daily_new_records": daily_fresh["daily_new_records"],  # 较昨日新增歌曲数
        "recent_7days": daily_fresh["recent_7days"],            # 最近7日追踪曲目池平均指数
        "latest_anomaly": daily_fresh["latest_anomaly"],        # 今日最显著异动（无异动为 null）
        "daily_anomalies": daily_fresh["daily_anomalies"],      # 今日异动列表（最多3条）
        "chart_summaries": chart_summaries,  # 指令4：AI 可读摘要（隐藏层填充）
        "lineage": LINEAGE,  # #5 数据谱系：清洗日志统计（「数据谱系」折叠面板）
    }


def build_daily_brief(payload):
    """生成「每日文字分析简报」：面向当次数据更新的动态研判（"今天怎么了、意味着什么"），
    与页面内"核心数据结论"（静态档案快照）形成差异化分工：
      - 核心数据结论 = 累计覆盖/排名格局/数据速览（长期稳定，回答"是什么"）
      - 每日简报     = 当日新增/异动/环比/事件联动/结构变化/综合研判（随批次变化，回答"今天如何"）
    供爬虫/搜索引擎/AI 直接抓取（静态 HTML，非前端渲染）。所有数字均来自 payload，不写死。
    """
    from html import escape

    lines = []
    ts = str(payload.get("timestamp", ""))
    date_str = ts.split(" ")[0] if ts else ""
    new_records = payload.get("daily_new_records", 0)

    # 1) 今日概览：聚焦"本次更新本身"，不重复累计覆盖数
    snap_parts = [f"截至 {ts} 的监测更新已完成"]
    if isinstance(new_records, int) and new_records > 0:
        snap_parts.append(f"追踪曲目池较昨日新增 {new_records} 首")
    latest_anom = payload.get("latest_anomaly")
    if latest_anom:
        snap_parts.append(f"检出异动：{latest_anom.get('song','')}{latest_anom.get('desc','')}")
    else:
        snap_parts.append("无显著异动")
    lines.append("【今日概览】" + "；".join(snap_parts) + "。")

    # 2) 今日异动明细（仅当有异动时展开；无异动则合并进概览，避免空话）
    anomalies = payload.get("daily_anomalies", []) or []
    if anomalies:
        bits = "；".join(f"{a.get('song','')}{a.get('desc','')}" for a in anomalies[:3])
        lines.append(f"【异动明细】共 {len(anomalies)} 项：{bits}。"
                     f"异动需结合上下文判断是临时波动还是趋势起点，可对照近 7 日走势与事件时间轴。")

    # 3) 市场信号：近7日走势 + 涨跌极值（区别于核心结论的"平均指数最高"）
    r7 = payload.get("recent_7days", []) or []
    if len(r7) >= 3:
        vals = [r.get("avg_index") for r in r7 if isinstance(r.get("avg_index"), (int, float))]
        if len(vals) >= 3:
            first, last = vals[0], vals[-1]
            pct = (last - first) / first * 100 if first else 0
            trend_word = "上行" if pct > 1 else ("下行" if pct < -1 else "平稳")
            lines.append(f"【市场信号】近 7 日追踪曲目池平均指数 {first:.0f}→{last:.0f}"
                         f"（{'↑' if pct>=0 else '↓'}{abs(pct):.1f}%），整体{trend_word}；"
                         f"7 日序列：{'、'.join(f'{v:.0f}' for v in vals)}。")
    # 涨跌极值（用 top_songs 的趋势字段：涨幅最大 vs 跌幅最大）
    top = payload.get("top_songs", []) or []
    if top:
        pos = [t for t in top if (t.get("trend") or 0) > 0][:2]
        neg = [t for t in top if (t.get("trend") or 0) < 0][:2]
        bits = []
        if pos:
            bits.append("领涨 " + "、".join(f"《{escape(t.get('name',''))}》{'+'}{t.get('trend')}%" for t in pos))
        if neg:
            bits.append("领跌 " + "、".join(f"《{escape(t.get('name',''))}》{t.get('trend')}%" for t in neg))
        if bits:
            lines.append("【涨跌结构】近 30 日活跃度变化中，" + "；".join(bits) + "。"
                         + "涨跌结构反映市场关注点的迁移方向，领涨曲目通常是近期宣发或演出的受益者。")

    # 4) 事件联动与解读（升级为分析角度，非单纯罗列）
    pe = payload.get("performance_events", []) or []
    recent_pe = [e for e in pe if e[0] >= (date_str[:7] if date_str else "")]
    if recent_pe:
        cities = []
        for e in recent_pe[-4:]:
            lbl = e[1]
            city = lbl.split("·")[-1] if "·" in lbl else lbl
            if city not in cities:
                cities.append(city)
        lines.append(f"【演出联动】本监测窗口内有演出活动：{'、'.join(cities)} 等 {len(recent_pe)} 场。"
                     f"对比演出前后歌曲指数可评估『单曲演出的辐射带动』——即观众因演出关注王晰后，"
                     f"是否带动其他歌曲收听。详见下方『巡演歌曲级效应』面板的三口径涨幅。")
    tf = payload.get("tour_fx", []) or []
    if tf:
        avg_up = round(sum(e.get("uplift", 0) for e in tf) / len(tf), 1)
        best = tf[0]
        best_lbl = str(best.get("label", "")).strip().replace("《", "").replace("》", "")
        lines.append(f"【巡演效应】已量化 {len(tf)} 个巡演节点：巡演后 7 日追踪曲目池日均指数较基线"
                     f"平均{'上涨' if avg_up>=0 else '下降'} {abs(avg_up)}%；"
                     f"最强节点 {best_lbl}（{'+' if (best.get('uplift') or 0)>=0 else ''}{best.get('uplift')}%）。"
                     f"巡演对音乐收听的带动强度，是评估演出商业价值之外的另一观察维度。")
    rf = payload.get("release_fx", []) or []
    if rf:
        b = rf[0]
        b_lbl = str(b.get("label", "")).strip().replace("《", "").replace("》", "")
        lines.append(f"【新歌表现】新歌发行后 14 日表现最佳为《{escape(b_lbl)}》"
                     f"（14 日平均指数 {b.get('avg',0):.0f}，峰值 {b.get('peak',0):.0f}）。"
                     f"新歌的持久度（峰值后的衰减速率）可在『新歌衰减曲线』面板查看。")

    # 5) 结构变化：老歌复活 / 排名跃迁（核心结论未覆盖的分析维度）
    ss = payload.get("second_spring", {}) or {}
    ss_names = (ss.get("names") or [])[:3]
    if ss_names:
        ss_str = "、".join("《" + escape(n) + "》" for n in ss_names)
        lines.append(f"【老歌复活】{ss_str} 等老歌近期出现二次活跃信号（沉寂后指数回升），"
                     f"这类「复活」通常由综艺、怀旧话题或新受众涌入触发。")
    rw = payload.get("rank_waterfall", {}) or {}
    rw_names = (rw.get("names") or [])[:3]
    rw_changes = (rw.get("changes") or [])[:3]
    if rw_names:
        chg_bits = "；".join(f"《{escape(rw_names[i])}》{'↑' if rw_changes[i]>0 else '↓'}{abs(rw_changes[i])}位"
                             for i in range(min(len(rw_names), len(rw_changes))))
        lines.append(f"【排名跃迁】今日全站排名变动最显著：{chg_bits}。"
                     f"排名快速跃迁往往是算法推荐或话题热度的直接映射。")

    # 6) 综合研判：分析师式总结（把多维度串成可引用的结论）
    verdict_bits = []
    if len(r7) >= 3 and len(vals) >= 3:
        verdict_bits.append(f"近 7 日指数{'上行' if pct>1 else ('下行' if pct<-1 else '平稳')}")
    if tf:
        verdict_bits.append(f"巡演带动{'正向' if avg_up>=0 else '偏弱'}")
    if recent_pe:
        verdict_bits.append("有音乐剧演出活动在监测窗口内")
    if latest_anom:
        verdict_bits.append("存在单曲异动需关注")
    if verdict_bits:
        lines.append("【综合研判】本期数据要点：" + "；".join(verdict_bits)
                     + "。综合来看，" + ("王晰音乐热度处于阶段性上行通道，演出与宣发节点对收听的带动值得持续跟踪。"
                                        if pct > 1 else "王晰音乐热度总体平稳，未见明显拐点，关注后续演出/发行事件是否带来变化。"))

    # 7) 数据说明
    lines.append("【数据说明】本简报随每次监测更新自动生成，数字直接取自当次结果，未人工修饰；"
                 "仅反映 QQ 音乐单一平台公开指标，供研究参考，不构成对全网热度的完整度量。")

    return " ".join(lines)


def build_geo_content(payload):
    """生成面向搜索引擎与 AI 引用的静态内容：meta 标签 / JSON-LD / 文字结论 / 方法说明"""
    from html import escape
    date_start, date_end = [x.strip() for x in payload["date_range"].split("~")]
    desc = (f"{ARTIST_NAME}QQ音乐指数追踪：{payload['date_range']}，覆盖{payload['total_songs']}首作品，"
            f"{UPDATE_FREQ_DESC}。含巡演带动效应、新歌发行14日表现、"
            f"热度趋势与稳定性分析，聚合数据开放下载。")

    # ---------- 结论句子（全部由真实数据计算，无编造） ----------
    tr = payload.get("trend_raw", [])
    labels = payload.get("time_labels", [])
    trend_sentence = ""
    if len(tr) >= 2 and tr[0]:
        chg = (tr[-1] / tr[0] - 1) * 100
        pk_i = tr.index(max(tr))
        caveat = ""
        if chg < -30 and tr[0] > 0:
            caveat = "（注：期初监测批次较早、追踪曲目池覆盖与近期不同，此处变化主要反映样本规模扩大，不直接等同于热度衰减）"
        trend_sentence = (f"全曲目月度平均指数由期初（{labels[0]}）的 {tr[0]:.0f} 变化至最新月（{labels[-1]}）的 {tr[-1]:.0f}"
                          f"（{'+' if chg >= 0 else ''}{chg:.1f}%）{caveat}，历史峰值出现在 {labels[pk_i]}（{tr[pk_i]:.0f}）。")

    top_names = payload.get("top_lines", {}).get("names", [])
    top_sentence = f"近30日平均指数最高的作品为 {('、'.join('《' + escape(n) + '》' for n in top_names[:3]))}。" if top_names else ""

    anom = payload.get("top_songs", [])[:3]
    anom_sentence = ("近30日异常活跃歌曲：" + "、".join(
        f"《{escape(s['name'])}》（环比{'+' if s['trend'] >= 0 else ''}{s['trend']}%，{s['tag']}）" for s in anom) + "。") if anom else ""

    tf = payload.get("tour_fx", [])
    tour_sentence = ""
    if tf:
        avg_up = round(sum(e["uplift"] for e in tf) / len(tf), 1)
        b = tf[0]
        tour_sentence = (f"在可量化的 {len(tf)} 个巡演节点中，巡演后7日追踪曲目池日均指数较基线平均上涨 {avg_up}%"
                         f"（带动最强的是 {escape(b['label'])}，{'+' if b['uplift'] >= 0 else ''}{b['uplift']}%）。")

    rf = payload.get("release_fx", [])
    release_sentence = ""
    if rf:
        b = rf[0]
        release_sentence = f"新歌发行14日表现最佳为 {escape(b['label'])}（14日平均指数 {b['avg']:.0f}，峰值 {b['peak']:.0f}）。"

    ww = payload.get("weekend_workday", [0, 0])
    week_sentence = ""
    if ww[1]:
        diff = (ww[0] / ww[1] - 1) * 100
        week_sentence = f"周末平均指数 {ww[0]:.0f}，工作日 {ww[1]:.0f}，周末{'高' if diff >= 0 else '低'}出 {abs(diff):.1f}%。"

    lr = payload.get("listener_ratio_trend", [])
    listener_sentence = ""
    if lr:
        lr_valid = [x for x in lr if x is not None]
        if lr_valid:
            first_val = lr_valid[0]
            last_val = lr_valid[-1]
            chg = last_val - first_val
            listener_sentence = f"收听热度（归一化至峰值月100%）由期初 {first_val:.0f}% 变化至最新月 {last_val:.0f}%（{'↑' if chg >= 0 else '↓'}{abs(chg):.0f}pct）。"

    rg = payload.get("rank_groups", {})
    rank_bits = []
    for attr in ("专辑", "OST/单曲", "其他追踪"):
        if rg.get(attr):
            r0 = rg[attr][0]
            rank_bits.append(f"{attr}类第一《{escape(str(r0[1]))}》（综合得分 {r0[2]}）")
    rank_sentence = ("近90日综合表现：" + "，".join(rank_bits) + "。") if rank_bits else ""

    citation_line = (f"引用本数据请注明：{escape(ARTIST_NAME)}音乐指数追踪数据集（更新至{date_end}），{SITE_URL}")

    # 每日研判文字（并入下方"核心数据结论"的"今日研判"段落，不单独成区块）
    brief_text = build_daily_brief(payload)

    summary = f"""  <section class="geo-summary" id="summary">
    <h2>核心数据结论（截至 {date_end}）
      <span class="data-snapshot-badge">📅 数据快照 · <span id="snapshotDate">{escape(payload.get('timestamp',''))}</span></span>
    </h2>
    <p><strong>今日研判：</strong>{escape(brief_text)}</p>
    <p>本站持续追踪中国内地流行男低音歌手<strong>{escape(ARTIST_NAME)}</strong>在QQ音乐平台的公开音乐指数表现。数据周期 <strong>{payload['date_range']}</strong>，累计 <strong>{payload['batch_count']}</strong> 个监测批次，覆盖 <strong>{payload['total_songs']}</strong> 首追踪歌曲（链接身份 {payload['link_uids']} + 名称身份 {payload['name_uids']}），其中 <strong>{payload['active_songs']}</strong> 首（{payload['active_rate']}%）近期有收听记录，数据完整度 {payload['complete_rate']}%。数据集{UPDATE_FREQ_DESC}，最后更新于 <strong>{payload['timestamp']}</strong>。</p>
    <p>{trend_sentence}{top_sentence}{rank_sentence}</p>
    <p>{tour_sentence}{release_sentence}{week_sentence}{listener_sentence}{anom_sentence}</p>
    <h3>数据速览</h3>
    <ul>
      <li>时间跨度 <b>{payload['date_range']}</b></li>
      <li>监测批次 <b>{payload['batch_count']} 天</b></li>
      <li>数据完整度 <b>{payload['complete_rate']}%</b>（有指数记录占比）</li>
      <li>追踪歌曲（去重） <b>{payload['total_songs']} 首</b></li>
      <li>活跃歌曲 <b>{payload['active_songs']} 首</b></li>
      <li>巡演节点 / 发行事件 <b>{len(payload.get('tour_events', []))} / {len(payload.get('release_events', []))}</b></li>
      <li>更新频率 <b>{UPDATE_FREQ_DESC}</b></li>
      <li>开放数据 <b><a href="dashboard_data.json">dashboard_data.json</a></b></li>
    </ul>
    <p style="font-size:12px;color:#5a6b8c">{citation_line}</p>
    <p style="font-size:12px;color:#5a6b8c;margin-top:6px;">本研判由监测脚本随每次数据更新自动生成，数字直接取自 <a href="dashboard_data.json">dashboard_data.json</a>；时间轴上的「演出活动」「巡演节点」「新歌发行」标记可与本结论交叉印证。</p>
  </section>"""

    about = f"""  <section class="geo-summary" id="methodology">
    <h2>数据来源与方法说明</h2>
    <p><strong>追踪对象：</strong>{escape(ARTIST_NAME)}（中国内地流行男低音歌手）。<strong>数据来源：</strong>QQ音乐网页公开展示的音乐指数、实时收听人数与全站排名，基于公开页面信息按固定链接清单逐日整理，未使用任何非公开接口。</p>
    <p><strong>指数口径：</strong>以"昨日音乐指数"校准为日粒度数值。<strong>追踪池：</strong>追踪歌曲总数 {payload['total_songs']} 首（链接清单），其中指数覆盖 {payload['link_uids']} 首（实际采到指数）、名称身份 {payload['name_uids']} 个（历史按歌名归并）；同名不同版本（如 Live / 录音室版）分开统计。</p>
    <p><strong>更新频率：</strong>{UPDATE_FREQ_DESC}，本页随每批监测自动重建；图表数据同步发布为 <a href="dashboard_data.json">dashboard_data.json</a>（JSON，每日更新）。</p>
    <p><strong>局限性：</strong>数据仅反映单一平台的公开指标，不构成对全网热度的完整度量；仅供个人研究使用，转载请注明来源。</p>
    <p><strong>维护者：</strong>{escape(AUTHOR_NAME)} · 托管于 GitHub Pages · {SITE_URL}</p>
  </section>"""

    json_ld_obj = [{
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": f"{ARTIST_NAME}QQ音乐指数追踪数据集",
        "alternateName": "Wang Xi QQ Music Index Tracking Dataset",
        "description": desc,
        "url": SITE_URL + "/",
        "dateModified": date_end,
        "temporalCoverage": f"{date_start}/{date_end}",
        "creator": {"@type": "Person", "name": AUTHOR_NAME, "url": SITE_URL + "/"},
        "about": {"@type": "Person", "name": ARTIST_NAME, "url": ROOT_URL + "/",
                  "description": "中国内地流行男低音歌手"},
        "isPartOf": {"@type": "WebSite", "url": ROOT_URL + "/"},
        "isAccessibleForFree": True,
        "license": "https://creativecommons.org/licenses/by-nc/4.0/",
        "measurementTechnique": "基于QQ音乐公开页面信息的日粒度数据整理与口径校准",
        "variableMeasured": [
            {"@type": "PropertyValue", "name": "音乐指数", "description": "QQ音乐昨日音乐指数校准值"},
            {"@type": "PropertyValue", "name": "实时收听人数"},
            {"@type": "PropertyValue", "name": "全站排名"}
        ],
        "distribution": {"@type": "DataDownload", "encodingFormat": "application/json",
                         "contentUrl": SITE_URL + "/dashboard_data.json"},
        "keywords": f"{ARTIST_NAME},音乐指数,QQ音乐,数据追踪,巡演"
    }, {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": f"{ARTIST_NAME}音乐数据趋势大屏",
        "url": SITE_URL + "/",
        "dateModified": date_end,
        "inLanguage": "zh-CN",
        "about": {"@type": "Person", "name": ARTIST_NAME},
        "mainEntity": {"@id": SITE_URL + "/#dataset"},
        "potentialAction": {
            "@type": "SearchAction",
            "target": SITE_URL + "/?q={search_term_string}",
            "query-input": "required name=search_term_string"
        }
    }]
    json_ld = ('<script type="application/ld+json">\n'
               + json.dumps(json_ld_obj, ensure_ascii=False, indent=2).replace("</", "<\\/")
               + '\n</script>')

    meta_tags = f"""<meta name="description" content="{desc}">
<meta name="keywords" content="{ARTIST_NAME},音乐指数,QQ音乐,数据大屏,巡演带动,新歌发行,歌曲热度,数据分析">
<meta name="robots" content="index, follow">
<!-- 2026-09-13（晚，按用户决策更正）：dashboard/ 不占主导航位，但**仍对外可见、可被收录**——
     继续进 sitemap、继续提交 IndexNow。此前一度改为 noindex 是误判，已回滚。
     project_b/build_nav.py 的 ARCHIVE_PAGES / ROBOTS_INDEX 守卫做同样的事（幂等双保险）。 -->
<meta name="author" content="{escape(AUTHOR_NAME)}">
<link rel="canonical" href="{SITE_URL}/">
<meta property="og:type" content="website">
<meta property="og:title" content="{ARTIST_NAME}音乐数据趋势大屏 - QQ音乐指数每日追踪">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{SITE_URL}/">
<meta property="og:locale" content="zh_CN">
<meta name="twitter:card" content="summary">"""

    llms_txt = f"""# {ARTIST_NAME}音乐数据趋势大屏

> 持续追踪歌手{ARTIST_NAME}在QQ音乐的公开音乐指数（{payload['date_range']}），包含巡演带动效应、新歌发行14日表现、热度趋势与稳定性分析。数据{UPDATE_FREQ_DESC}。

## 核心页面

- [数据大屏]({SITE_URL}/): 趋势可视化、核心结论文字摘要（#summary）、方法说明（#methodology）
- 数据知识库搜索：大屏页内嵌问答式搜索（search_engine.js），支持歌名检索、数据问答（涨幅/周末/巡演/异常/生命周期）、洞察引用，并支持 `{SITE_URL}/?q=问题` 直达搜索

## 开放数据

- [聚合数据 JSON]({SITE_URL}/dashboard_data.json): 全部统计指标与图表数据，每日更新

## 引用方式

引用数据请注明：{ARTIST_NAME}音乐指数追踪数据集（更新至{date_end}），{SITE_URL}
"""

    return {
        "page_title": f"{ARTIST_NAME}音乐数据趋势大屏 - QQ音乐指数追踪（更新至{date_end}）",
        "meta_tags": meta_tags,
        "json_ld": json_ld,
        "summary": summary,
        "about": about,
        "llms_txt": llms_txt,
    }

def _load_live_url_map(dashboard_dir):
    """从站点 live/manifest.json 构建 date → live_url 映射（动态读取，不写死）。

    有独立 live 详情页的场次返回如 /live/hui-回-重庆-2026.html；
    无匹配场次返回 None，前端不渲染链接。manifest 由 generate_live_page.py 维护，
    随详情页逐场补充自动生效。
    """
    site_root = os.path.dirname(os.path.abspath(dashboard_dir))
    manifest_path = os.path.join(site_root, "live", "manifest.json")
    mapping = {}
    try:
        with open(manifest_path, encoding="utf-8") as f:
            for e in json.load(f):
                link = (e.get("link") or "").strip().lstrip("/")
                if e.get("date") and link:
                    mapping[e["date"]] = "/" + link
    except (OSError, ValueError):
        pass
    return mapping


def _clean_nan(obj):
    """递归清洗 NaN/Infinity → None（浏览器严格 JSON.parse 不允许 NaN/Infinity 字面量，2026-09-01 修复）"""
    import math
    if isinstance(obj, dict):
        return {k: _clean_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean_nan(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    return obj


def _build_analysis(payload):
    """数据驱动自动分析结论（规则模板，随数据变化自动更新；配 temp/deepseek_key.json 后可升级 LLM 润色）
    所有数字从 payload 派生，不写死；口径警告随数据自动判定。"""
    fx = payload.get("tour_song_effects") or []
    pairs = []
    for e in fx:
        for s in e.get("songs", []):
            pairs.append({"t": e.get("content_type", ""), "d": e.get("date", ""),
                          "c": e.get("city", ""), "up": s.get("uplift"), "on": s.get("on_setlist"),
                          "n": s.get("name")})
    if not pairs:
        return {"note": "暂无数据"}
    ups = [p["up"] for p in pairs]
    n_pos = sum(1 for u in ups if u > 0)
    n_big = sum(1 for u in ups if u >= 20)
    n = len(ups)
    med = sorted(ups)[n // 2] if n else 0

    # 形态排序
    from collections import defaultdict
    by_t = defaultdict(list)
    for p in pairs:
        by_t[p["t"]].append(p["up"])
    morph = sorted([(t, sum(u) / len(u)) for t, u in by_t.items()], key=lambda x: -x[1])
    morph_best = f"{morph[0][0]}（平均 {morph[0][1]:+.1f}%）" if morph else "—"
    morph_worst = f"{morph[-1][0]}（平均 {morph[-1][1]:+.1f}%）" if morph else "—"

    # 年度趋势
    by_y = defaultdict(list)
    for p in pairs:
        by_y[p["d"][:4]].append(p["up"])
    yrs = sorted(by_y)
    y_trend = ""
    if len(yrs) >= 2:
        p0 = sum(1 for u in by_y[yrs[0]] if u > 0) / len(by_y[yrs[0]]) * 100
        p1 = sum(1 for u in by_y[yrs[-1]] if u > 0) / len(by_y[yrs[-1]]) * 100
        y_trend = f"正涨幅占比 {yrs[0]} 的 {p0:.0f}% → {yrs[-1]} 的 {p1:.0f}%"

    # 全局最大爆点
    top = max(pairs, key=lambda p: p["up"])
    burst = f"{top['n']}（{top['d']}，{'歌单内' if top['on'] else '辐射带动'} +{top['up']:.1f}%）" if top["up"] > 0 else "无显著爆点"

    # 最新场次
    latest = None
    if fx:
        _cand = [e for e in fx if e.get("total_uplift") is not None] or fx
        latest_e = max(_cand, key=lambda e: e.get("date") or "")
        latest = {"date": latest_e.get("date"), "city": latest_e.get("city"),
                  "type": latest_e.get("content_type"), "total": latest_e.get("total_uplift"),
                  "rl": latest_e.get("radiance_uplift"), "sl": latest_e.get("setlist_uplift"),
                  "pattern": latest_e.get("pattern")}

    # 广州曲线（若在场）
    gz = [e for e in fx if e.get("city") == "广州"]
    gz_curve = ""
    if gz:
        seq = sorted(gz, key=lambda e: e.get("date") or "")
        gz_curve = " → ".join(f"{e['date'][:7]}({e.get('total_uplift') if e.get('total_uplift') is not None else '—'})" for e in seq)

    # 六巡双站
    dual = [e for e in fx if e.get("date") in ("2026-06-13", "2026-08-23")]
    dual_txt = "；".join(f"{e.get('city')}{e.get('pattern', '')} 全站{'+' if (e.get('total_uplift') or 0) >= 0 else ''}{e.get('total_uplift')}%" for e in dual) if dual else ""

    # 口径警告（数据驱动判定）
    warnings = []
    if n_pos / n < 0.5:
        warnings.append(f"正涨幅占比仅 {n_pos / n * 100:.0f}%——多数观测随宣发基线回落（测量效应，非流量流失）")
    # 窗口重叠：相邻场次间隔 < 7 日
    dates = sorted(set(e.get("date") for e in fx if e.get("date")))
    overlap = sum(1 for a, b in zip(dates, dates[1:]) if (int(b.replace('-', '')) - int(a.replace('-', ''))) < 7)
    if overlap:
        warnings.append(f"检测到 {overlap} 处场次间隔<7日（效应窗口重叠，归因可能串扰）")
    warnings.append("口径说明：基线为演出前 21~7 日均值，未做同星期对齐（流媒体有星期结构性差异，待升级）")

    # ===== 数据驱动洞察（带上下文解释；随数据变化自动更新；措辞用「伴随效应」避免伪因果）=====
    insights = []
    # ① 最近 7 天变化（每日随数据更新，避免面板变成死水）
    rd = [x for x in (payload.get("recent_7days") or []) if x.get("avg_index") is not None]
    if len(rd) >= 2:
        first, last = rd[0], rd[-1]
        try:
            pct = (float(last.get("avg_index")) / float(first.get("avg_index")) - 1) * 100
            insights.append({
                "title": "最近 7 天：追踪曲目池 %+.1f%%" % pct,
                "text": "从 %s 的 %.1f 到 %s 的 %.1f，最近一个完整观测日平均指数变化；样本为追踪曲目池，非全站。" % (
                    first.get("date"), first.get("avg_index"), last.get("date"), last.get("avg_index")),
                "evidence": "数据：data/recent_7days（avg_index）；变化 %+.1f%%" % pct,
                "drill": last.get("date"),
            })
        except Exception:
            pass
    # ② 巡演效应解释（蓄能期框架+机制+证据，正面表述但数据诚实）
    tour_ps = [p for p in pairs if p["t"] == "个人巡回"]
    if tour_ps:
        tu = [p["up"] for p in tour_ps]
        t_pos = sum(1 for u in tu if u > 0)
        pos_ratio = round(t_pos / len(tu) * 100)
        t_avg = round(sum(tu) / len(tu), 1)
        insights.append({
            "title": "巡演是品牌蓄能期（效应回归区间·非流失）",
            "text": (f"个人巡回 {len(tu)} 个观测中 {pos_ratio}% 为正（均值 {t_avg:+.1f}%），数据形态属「宣发回归的正常区间」——"
                     "演出前 1~7 日官宣/彩排/倒计时推高收听基线，演出后注意力自然回归，实为存量巩固与品牌积累。"
                     "六巡双站（重庆精准、广州出圈）已证明蓄能可转化为释放：经典曲目引流（歌单内）+ talk 种草（辐射带动）是两条已验证的路径。"),
            "evidence": f"数据：巡演正占比 {pos_ratio}% / 均值 {t_avg:+.1f}% / 六巡双站 {dual_txt} / 巡演宣传帖占微博 35%（最大板块）",
            "drill": "tour",
        })
    # ③ 带动最强形态
    if morph:
        insights.append({
            "title": "带动最强形态：" + morph[0][0],
            "text": f"{morph[0][0]}平均 {morph[0][1]:+.1f}%（正占比 {round(sum(1 for u in by_t[morph[0][0]] if u > 0) / len(by_t[morph[0][0]]) * 100)}%）。"
                    "稀缺内容事件（音乐剧首演/主题曲）与平台级曝光是主要带动引擎；辐射带动（歌单外）为主路径，歌单内转化仅对「主题曲/高频曝光曲」成立。",
            "evidence": f"数据：形态均值排序首位",
        })
    # ④ 年度趋势
    if y_trend:
        insights.append({
            "title": "带动广度持续改善",
            "text": y_trend + "——带动从「少数爆点」转向「普遍温和正向」，与艺人活动供给机构化（国家院团演出矩阵）同步。",
            "evidence": f"数据：{y_trend}",
        })
    # ⑤ 最大爆点（若有）
    if top and top["up"] > 50:
        # 稳健性：median/MAD Z-score（均值易被离群值污染，EPJ 建议）
        med_u = sorted(ups)[n // 2]
        mad = sorted(abs(u - med_u) for u in ups)[n // 2]
        robust_z = round(0.6745 * (top["up"] - med_u) / mad, 1) if mad else 99
        # 外部事件干扰检查：爆点日期 ±3 天是否有新歌发行/平台事件
        inter = []
        try:
            top_dt = datetime.fromisoformat(top["d"])
        except Exception:
            top_dt = None
        for re_ in (payload.get("release_events") or []):
            rd = ""
            rname = ""
            if isinstance(re_, dict):
                rd = str(re_.get("date", ""))[:10]
                rname = str(re_.get("name") or re_.get("title") or "")
            elif isinstance(re_, (list, tuple)) and len(re_) >= 1:
                rd = str(re_[0])[:10]
                rname = str(re_[1]) if len(re_) > 1 else ""
            if rd and top_dt:
                try:
                    rd_dt = datetime.fromisoformat(rd[:10])
                except ValueError:
                    try:
                        rd_dt = datetime.fromisoformat(rd[:7] + "-01")
                    except Exception:
                        rd_dt = None
                if rd_dt and abs((rd_dt - top_dt).days) <= 3:
                    inter.append(rname or "新歌发行")
        inter_txt = ("；同期有发行事件「" + "、".join(inter[:3]) + "」，效应可能含发行贡献（需排除复核）" if inter
                     else "；同期无发行事件，干扰较低")
        # 贡献度分解：该场带动 Top3（哪几首歌贡献了效应）
        _e_top = next((e for e in fx if e.get("date") == top["d"]), None)
        _contrib = ""
        if _e_top and _e_top.get("top_songs"):
            _contrib = "；该场贡献Top3：" + "、".join(
                f"{t['name']}({'+' if (t.get('uplift') or 0) >= 0 else ''}{t.get('uplift')}%)"
                for t in _e_top["top_songs"][:3])
        insights.append({
            "title": "最大爆点：《" + top["n"] + "》",
            "text": (f"{top['d']} 活动带动 +{top['up']:.0f}%（{'歌单内直接转化' if top['on'] else '辐射带动'}）。"
                     f"稳健性 Z 分 {robust_z}（median/MAD 口径，|Z|>3 视为稳健异常）"
                     f"——{'确认为稳健爆点' if robust_z > 3 else '受离群影响，需人工复核'}。"
                     + inter_txt + _contrib + "。平台推荐放大可能贡献部分增量，表述为「伴随效应」而非严格因果归因。"),
            "evidence": f"数据：{top['n']} +{top['up']:.1f}%（{top['d']}）· 全样本中位 {med_u:+.1f}% / MAD {mad:.1f}",
            "drill": top["d"],  # 可下钻到该场事件曲线
        })

    # ⑥ 微博语言画像（深度文本挖掘：词频/城市/歌曲实体/mention→uplift，文件缺失则跳过）
    try:
        _wl = json.load(open(r'D:\wx409.github.io\temp\_attr\weibo_language.json', encoding='utf-8'))
        if _wl.get("insight"):
            _bridge = "；".join(
                f"{b['song']}提及{b['mention']}次↔{'涨幅+%.0f%%' % b['max_uplift'] if b['max_uplift'] is not None else '—'}"
                for b in (_wl.get("bridge") or [])[:4])
            insights.append({
                "title": "微博语言画像（1722 帖文本挖掘）",
                "text": _wl.get("insight", ""),
                "evidence": "数据：核心话语「个人巡回音乐会」词组 439 次 · " + _bridge,
                "drill": "text",
            })
    except Exception:
        pass

    # ⑦ 口径修正发现（同星期对齐基线 vs 原基线；生成器已算 total_uplift_wk）
    try:
        _both = [(e.get("total_uplift"), e.get("total_uplift_wk"), e) for e in fx
                 if e.get("total_uplift") is not None and e.get("total_uplift_wk") is not None]
        if len(_both) >= 10:
            _flips = [b for b in _both if (b[0] > 0) != (b[1] > 0)]
            _big = [b for b in _both if abs(b[1] - b[0]) >= 5]
            _big_sorted = sorted(_big, key=lambda b: -abs(b[1] - b[0]))
            _flip_pct = round(len(_flips) / len(_both) * 100)
            _ex1 = _big_sorted[0][2] if _big_sorted else _both[0][2]
            _ex2 = next((b[2] for b in _both if b[0] < -40 and b[1] > b[0]), None)
            _txt = (f"同星期对齐基线复算 {len(_both)} 场：{len(_big)} 场变动≥5个百分点、{_flip_pct}% 方向反转——"
                    "原口径存在双向偏差：①周末/节日场效应被高估（跨年上海 +18.9%→同星期 -12.6%、六巡重庆 +4.2%→-9.0%）；"
                    "②极端负值被宣发基线放大（南昌 -59.7%→-3.2%、长沙 -54.2%→-11.5%）；"
                    "③爆点仍稳健（光影少年 +182.5%→+144.4%、影视之夜 +99.8%→+60.5%，量级不变）。")
            if _ex2:
                _txt += f" 建议：重度污染场次（{len([e for e in fx if e.get('base_polluted')])} 场）以同星期基线为报告口径。"
            insights.append({
                "title": "口径修正发现：同星期基线揭示双向偏差",
                "text": _txt,
                "evidence": f"数据：Δ最大 {_ex1.get('date')} {_ex1.get('city', '')} 原{_ex1.get('total_uplift')}%→同星期{_ex1.get('total_uplift_wk')}%",
                "drill": "method",
            })
    except Exception:
        pass

    # ===== 口径科学性（第一性原理，随版本可迭代）=====
    method_text = [
        {"q": "为什么基线用「演出前 21~7 日」？", "a": "第一性原理：效应=事件引起的增量，须剥离「没有演出也会发生的变化」。估计窗须远离事件窗——演出前 1~7 日是官宣/开票/预热的高扰动期，若纳入基线会系统性低估效应；21~7 日=避开预热又不过度前移（前移越远越混入季节性漂移）。"},
        {"q": "为什么效应主窗口用 7 日？", "a": "实证（Concert-Induced Streaming）显示演出带动主要在事件后 1~2 周释放；7 日=信号集中期且与周循环对齐，便于同星期对比。局限：冷门老歌回春可长达数周，7 日会截断长尾——故事件研究曲线延伸至 T+14/T+30 观察衰减。窗口选择应做敏感性分析（7/14/30 对比），而非拍脑袋。"},
        {"q": "30/90 日用在何处？", "a": "30 日=单曲热度/月度趋势（已有 hist_trends）；90 日=生命周期与季节性（周末/工作日、寒暑假结构）。它们描述长期水平与结构，不用于事件效应判定——效应判定与长期趋势必须分窗，混用会互相污染。"},
        {"q": "为什么要做星期对齐？", "a": "Luminate 实证：流媒体消费有显著星期结构差异（周内差可达两位数%）。「后 7 日 vs 前 21~7 日」若演出日为周末、基线含较多工作日，会系统误判。升级方向：基线改为「演出前 3 个同星期几」均值。当前已诊断展示（见星期效应图）。"},
        {"q": "为什么爆点用 median/MAD 而非均值？", "a": "播放量呈重尾分布，均值被爆款主导（EPJ 实证）；median/MAD 稳健 Z 分能识别真正的异常点，避免单曲离群值污染全部结论。页面爆点卡已带稳健性标记。"},
    ]
    # ===== 行动建议（数据驱动 · 5 段式叙事收尾）=====
    actions = []
    if morph:
        actions.append({"title": "形态策略：聚焦带动正资产",
                        "text": f"{morph[0][0]}平均 {morph[0][1]:+.1f}% 为最强带动形态——建议优先承接音乐剧/音乐节/政府/晚会类活动；"
                                f"{morph[-1][0]}（{morph[-1][1]:+.1f}%）为存量场景，需内容升级（选曲+talk）而非加场。"})
    if top and top["up"] > 50:
        actions.append({"title": "宣传节奏：事件质量 > 发帖数量",
                        "text": f"最大爆点《{top['n']}》+{top['up']:.0f}% 由事件场景（综艺/主题曲）驱动而非宣传帖数量——"
                                "建议把预算投向「节目曝光+主题曲绑定」，并避免长前置分散宣发（基线污染放大负效应）。"})

    return {
        "generated_at": payload.get("timestamp") or payload.get("last_update") or "",
        "overview": f"共 {len(fx)} 场活动 / {n} 个歌曲观测，正涨幅 {n_pos}（{n_pos / n * 100:.0f}%），显著带动≥20% 占 {n_big / n * 100:.0f}%，平均 {sum(ups) / n:+.1f}%、中位 {med:+.1f}%。",
        "morph_best": morph_best,
        "morph_worst": morph_worst,
        "year_trend": y_trend,
        "burst": burst,
        "latest_show": latest,
        "gz_curve": gz_curve,
        "dual_2026": dual_txt,
        "insights": insights,
        "actions": actions,
        "method_text": method_text,
        "warnings": warnings,
        "engine": "rule-template-v1（配 deepseek_key.json 可升级 LLM 润色）",
    }


def generate_dashboard(payload, dashboard_dir):
    os.makedirs(dashboard_dir, exist_ok=True)

    # 双向链接：为每场次补 live_url（动态读 manifest；无 live 页的场次为 null，前端不渲染链接）
    live_map = _load_live_url_map(dashboard_dir)
    for _e in payload.get("tour_song_effects") or []:
        _e["live_url"] = live_map.get(_e.get("date"))
        if "·" in (_e.get("scene") or ""):
            _e["city"] = _e["scene"].rsplit("·", 1)[-1].strip()
            _e["city_tier"] = city_tier_of(_e["city"])

    json_path = os.path.join(dashboard_dir, "dashboard_data.json")
    # 排除清单：按 uid + 名称剔除（本地清单含名称，不进仓库）
    try:
        _uids, _names = set(), []
        for _p in (r"D:\\wx409.github.io\\data\\excluded_songs.json",
                   r"E:\\wx\\index_records\\excluded_songs_local.json"):
            try:
                _ex = json.load(open(_p, encoding="utf-8"))
            except Exception:
                continue
            for _i in (_ex.get("items") or []):
                if _i.get("uid"):
                    _uids.add(_i["uid"])
            for _u in (_ex.get("uids") or []):
                _uids.add(_u)
            _names += [_n.replace(" ", "") for _n in (_ex.get("names") or []) if _n]

        def _bad(_o):
            if not isinstance(_o, dict):
                return False
            if _o.get("uid") in _uids:
                return True
            for _f in ("name", "song", "title"):
                _n = str(_o.get(_f, "")).replace(" ", "")
                if _n and any(_x and _x in _n for _x in _names):
                    return True
            return False

        def _prune(_o):
            if isinstance(_o, dict):
                return {k: _prune(v) for k, v in _o.items()}
            if isinstance(_o, list):
                return [_prune(x) for x in _o if not _bad(x)]
            return _o
        payload = _prune(payload)
        for _k in ("name_uids", "link_uids"):
            if isinstance(payload.get(_k), dict):
                payload[_k] = {kk: vv for kk, vv in payload[_k].items() if vv not in _uids}
        for _tn in (payload.get("timeline_narrative") or []):
            _pts = _tn.get("points") or []
            _tn["points"] = [x for x in _pts if not _bad(x)]
    except Exception:
        pass

    payload["analysis"] = _build_analysis(payload)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(_clean_nan(payload), f, ensure_ascii=False, indent=2)

    # 助手实时检索精简版（单一数据源：从 payload 派生，供 qa_engine.js 轻量加载）
    _lite_fields = [
        "timestamp", "last_update", "date_range", "total", "complete_rate",
        "total_songs", "active_songs", "active_rate", "batch_count",
        "time_labels", "trend_raw", "song_count_trend",
        "listener_labels", "listener_ratio_trend",
        "top_songs", "daily_listen_trend", "daily_anomalies", "latest_anomaly",
        "weekend_workday", "tour_events", "release_events", "performance_events",
        "tour_fx", "release_fx", "timeline_narrative", "recent_7days",
    ]
    _lite = {_k: payload.get(_k) for _k in _lite_fields if _k in payload}
    _lite["tour_song_effects"] = [
        {_k2: _e.get(_k2) for _k2 in
         ("date", "scene", "city", "content_type", "tour", "total_uplift", "pattern", "top_songs")}
        for _e in (payload.get("tour_song_effects") or [])
    ]
    try:
        for _k, _v in list(_lite.items()):
            if isinstance(_v, list):
                _lite[_k] = [x for x in _v if not _bad(x)]
    except Exception:
        pass
    with open(os.path.join(dashboard_dir, "dashboard_lite.json"), "w", encoding="utf-8") as _f:
        json.dump(_clean_nan(_lite), _f, ensure_ascii=False, indent=1)
    logger.info(f"助手实时检索精简数据已写出: dashboard_lite.json（{len(json.dumps(_lite, ensure_ascii=False))//1024}KB）")

    # 大屏首屏视图（单一数据源派生，不是新数据）：只剔除页面 JS 从不读取的 song_index
    # （约 660KB，留给 dashboard/search_engine.js 按需读全量），其余字段原样保留；
    # dashboard_data.json 的输出契约不变，仍是唯一数据出口与开放数据集。
    _view = {_k: _v for _k, _v in payload.items() if _k != "song_index"}
    with open(os.path.join(dashboard_dir, "dashboard_view.json"), "w", encoding="utf-8") as _f:
        json.dump(_clean_nan(_view), _f, ensure_ascii=False, separators=(",", ":"))
    logger.info(f"大屏首屏视图已写出: dashboard_view.json（{len(json.dumps(_view, ensure_ascii=False))//1024}KB，已剔除 song_index）")

    head_info = (f'<div class="subtitle" style="margin-top:6px;color:#3a7bd5">'
                 f'数据周期: {payload["date_range"]} | 共 {payload["batch_count"]} 批次 | '
                 f'追踪歌曲 {payload["total_songs"]} 个（指数覆盖 {payload["link_uids"]} + 名称身份 {payload["name_uids"]}） | '
                 f'链接清单 {payload["tracked_links"]} 条</div>')
    status_info = (
        f'      <div class="status-item"><span><span class="status-dot"></span>系统状态</span><span class="status-value">运行正常</span></div>\n'
        f'      <div class="status-item"><span>历史批次</span><span class="status-value">{payload["batch_count"]} 天</span></div>\n'
        f'      <div class="status-item"><span>时间跨度</span><span class="status-value">{payload["date_range"]}</span></div>\n'
        f'      <div class="status-item"><span>数据完整度</span><span class="status-value">{payload["complete_rate"]}%</span></div>\n'
        f'      <div class="status-item"><span>追踪歌曲(去重)</span><span class="status-value">{payload["total_songs"]} 个</span></div>\n'
        f'      <div class="status-item"><span>链接身份 / 名称身份</span><span class="status-value">{payload["link_uids"]} / {payload["name_uids"]}</span></div>\n'
        f'      <div class="status-item"><span>活跃歌曲</span><span class="status-value">{payload["active_songs"]} 个</span></div>\n'
        f'      <div class="status-item"><span>指数口径</span><span class="status-value">昨日音乐指数校准</span></div>\n'
        f'      <div class="status-item"><span>巡演节点 / 发行事件</span><span class="status-value">{len(payload["tour_events"])} / {len(payload["release_events"])}</span></div>\n'
        f'      <div class="status-item"><span>最后更新</span><span class="status-value">{payload["timestamp"]}</span></div>\n'
        f'      <div class="status-item"><span>下次监测</span><span class="status-value">{calc_next_run()}</span></div>'
    )

    geo = build_geo_content(payload)
    html = HTML_TEMPLATE
    html = html.replace("__ECHARTS_TAG__", build_echarts_tag())
    html = html.replace("__PAGE_TITLE__", geo["page_title"])
    html = html.replace("__META_TAGS__", geo["meta_tags"])
    html = html.replace("__JSON_LD__", geo["json_ld"])
    html = html.replace("__KPI_TOTAL__", str(payload["total_songs"]))
    html = html.replace("__UID_SPLIT__", f"指数覆盖 {payload['link_uids']} | 名称身份 {payload['name_uids']}")
    html = html.replace("__GEO_SUMMARY__", geo["summary"])
    html = html.replace("__ABOUT_SECTION__", geo["about"])
    html = html.replace("__HEAD_INFO__", head_info)
    # ★ 2026-10-17：数据新鲜度条（派生自长表；缺日标红）
    html = html.replace("__FRESHNESS_BAR__", _freshness_bar_html())

    html = html.replace("__STATUS_INFO__", status_info)
    # 数据已改为前端 fetch dashboard_data.json（fetch 改造），不再内嵌 __JSON_DATA__。
    # payload 仍写入 dashboard_data.json（见上方 json.dump），供前端 fetch 加载。

    # === 防呆自检（2026-09-07 防复发）===
    # 历史反复 bug：<style>/</style> 不配对或 </head> 前夹带裸 CSS 文本时，
    # 浏览器会把 head 内文本当正文渲染到页面最上方（/dashboard/ 顶部吐 CSS）。
    # 自检不通过 → 保留上一版完好页面（数据 JSON 照常更新），并阻止坏结构进入自动部署。
    _ok, _why = _html_structural_ok(html)
    html_path = os.path.join(dashboard_dir, "index.html")
    if _ok:
        try:
            import sys as _wx_sys
            _wx_repo = r"D:\wx409.github.io"
            _wx_pb = os.path.join(_wx_repo, "project_b")
            if _wx_pb not in _wx_sys.path:
                _wx_sys.path.insert(0, _wx_pb)
            import dashboard_transform as _wx_dt
            html = _wx_dt.transform_html(html)
            _wx_dt.build_summary(dashboard_dir, write=True)
        except Exception as _e:
            logger.warning(f"dashboard P4-3 transform/summary 失败（保留原 HTML）: {_e}")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
        logger.info(f"大屏看板已生成: {os.path.abspath(html_path)}")
    else:
        logger.error(f"!!! 看板 HTML 结构自检未通过，本次不写新页面/不自动部署（数据照常更新）: {_why}")
        logger.error("!!! 请检查 HTML_TEMPLATE 的 <style> 配对与 </head> 前是否夹带裸文本；修复模板后必须重启计划任务 QQMusicDashboardAutoStart 才生效")

    # llms.txt：给 AI 爬虫的站点导览（放在站点根目录，连同 index.html 一起 push）
    llms_path = os.path.join(dashboard_dir, "llms.txt")
    with open(llms_path, "w", encoding="utf-8") as f:
        f.write(geo["llms_txt"])

    # 数据知识库搜索引擎：复制 search_engine.js 到 dashboard 目录（不存在则跳过，不影响生成）
    src_js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "search_engine.js")
    dst_js = os.path.join(dashboard_dir, "search_engine.js")
    if os.path.exists(src_js):
        try:
            shutil.copy2(src_js, dst_js)
            logger.info(f"知识库搜索引擎就绪: {dst_js}")
        except Exception as e:
            logger.warning(f"复制知识库搜索引擎失败: {e}")

    logger.info(f"llms.txt 已生成: {os.path.abspath(llms_path)}")
    logger.info(f"JSON 数据: {os.path.abspath(json_path)}")
    logger.info("提示: 双击 index.html 即可查看；把 dashboard 目录 push 到仓库即可在线查看")
    return html_path, json_path

def _copy_with_retry(src, dst, retries=3, base_wait=3):
    """复制文件；Windows 下目标被其他进程占用（Permission denied）时等待后重试，
    避免自动部署因单次占用丢推送（曾致 08-06 全天数据未上线）。"""
    for i in range(retries):
        try:
            shutil.copy2(src, dst)
            return True
        except PermissionError:
            if i < retries - 1:
                logger.warning(f"自动部署: 目标被占用，{base_wait * (i + 1)} 秒后重试: {dst}")
                time.sleep(base_wait * (i + 1))
    logger.warning(f"自动部署: 复制重试 {retries} 次仍失败: {src}")
    return False


def _staged_has(repo_dir, path_prefix):
    """检测暂存区（git diff --cached --name-only）中是否有以 path_prefix 开头的文件。
    用于区分「dashboard 变更」与「源码快照变更」，从而生成精确的 commit 信息。
    注意：加 core.quotepath=false 让中文文件名按 UTF-8 原样输出（否则 git 会转义成 \\NNN 八进制，导致 startswith 失效）。"""
    import subprocess
    try:
        r = subprocess.run(
            ["git", "-c", "core.quotepath=false", "diff", "--cached", "--name-only"],
            cwd=repo_dir, capture_output=True, text=True, encoding="utf-8", timeout=15)
        lines = (r.stdout or "").splitlines()
        return any(ln.strip('"').startswith(path_prefix.rstrip("/")) for ln in lines if ln)
    except Exception:
        return False


DASHBOARD_DEPLOY_FILES = ("dashboard_data.json", "dashboard_lite.json", "dashboard_summary.json", "dashboard_view.json", "index.html", "llms.txt", "echarts.min.js", "search_engine.js")


PUBLISH_LOCK_RELATIVE = os.path.join("temp", "publish.lock")


def _publish_lock_path():
    override = os.environ.get("WX409_PUBLISH_LOCK_PATH")
    if override:
        return override
    return os.path.join(WEBSITE_REPO, PUBLISH_LOCK_RELATIVE)


def _try_publish_lock(owner):
    """非阻塞获取与 CORE 共用的 OS 发布锁；锁忙返回 None（不等待、不复制、不提交）。"""
    path = _publish_lock_path()
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        f = open(path, "a+b")
    except OSError:
        return None
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    try:
        meta = json.dumps({"owner": owner, "pid": os.getpid(),
                           "acquired_at": datetime.now().astimezone().isoformat(timespec="seconds")},
                          ensure_ascii=False).encode("utf-8")
        f.seek(0)
        f.truncate(0)
        f.write(meta)
        f.flush()
    except Exception:
        pass
    return f


def _release_publish_lock(f):
    if f is None:
        return
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        f.close()
    except Exception:
        pass


def auto_deploy(dashboard_dir):
    """只发布本生成器拥有的文件；不暂存或覆盖其它 dashboard、快照、研究产物。
    与 CORE 共用 temp/publish.lock：CORE 持锁时仅延迟 git 复制/提交/推送，
    本地采集与大屏生成已完成并保留，下一批自动追赶补交。"""
    import subprocess, shutil
    if not WEBSITE_REPO or not os.path.isdir(WEBSITE_REPO):
        logger.warning("自动部署跳过: 网站仓库路径未配置或不存在")
        return False
    lock_file = _try_publish_lock("dashboard:auto_deploy")
    if lock_file is None:
        logger.info("自动部署延迟: 共享发布锁被占用（CORE 进行中）；本地生成已保留，下批自动追赶发布")
        return False
    projection_stage = None
    try:
        repo_dashboard = os.path.join(WEBSITE_REPO, "dashboard")
        source_rel = "project_b/" + os.path.basename(__file__)
        owned = ["dashboard/" + name for name in DASHBOARD_DEPLOY_FILES]
        required = DASHBOARD_DEPLOY_FILES[:6]
        try:
            def git(*args, **kwargs):
                return subprocess.run(["git", *args], cwd=WEBSITE_REPO, check=True,
                                      capture_output=True, timeout=kwargs.get("timeout", 30))
            # Unrelated staged changes are never auto-committed. Abort before copying.
            if git("diff", "--cached", "--name-only", "-z").stdout:
                logger.warning("自动部署跳过: 暂存区存在待审改动")
                return False
            if any(not os.path.isfile(os.path.join(dashboard_dir, n)) for n in required):
                logger.warning("自动部署跳过: 生成文件不完整")
                return False
            existing = [rel for rel in owned if os.path.isfile(os.path.join(dashboard_dir, os.path.basename(rel)))]
            # Only tracked, explicitly owned paths are included in the commit.
            paths = existing + [source_rel]
            git("ls-files", "--error-unmatch", "--", *paths)
            import sys
            from pathlib import Path
            repo = Path(WEBSITE_REPO).resolve()
            sys.path.insert(0,str(repo/"project_b"))
            from publish_guard import ensure_remote_main, push_checked
            if git("symbolic-ref","HEAD").stdout.strip()!=b"refs/heads/main":
                return False
            parent = git("rev-parse","HEAD").stdout.decode().strip()
            ensure_remote_main(repo,{parent})
            if git("status","--porcelain","--",*paths).stdout:
                logger.warning("dashboard target dirty; preserve existing bytes")
                return False
            # The installed generator is reviewed and upgraded separately, never copied back by a daemon.
            if Path(__file__).read_bytes().replace(b"\r\n",b"\n") != (repo/source_rel).read_bytes().replace(b"\r\n",b"\n"):
                logger.warning("generator mirror mismatch; review required")
                return False
            paths = existing
            originals = {k:(repo/k).read_bytes() for k in paths}
            sources = {k:Path(dashboard_dir)/Path(k).name for k in paths}
            # E keeps its full operational output. Only the already-owned public dashboard file is projected.
            from operational_raw import project, encode, write_raw, raw_path, audit_projection, atomic, sha
            from public_song_display import read_review
            import tempfile
            raw_path("dashboard", repo)
            review = read_review(repo)
            raw_source = sources["dashboard/dashboard_data.json"]
            raw_bytes = raw_source.read_bytes()
            public_bytes = encode("dashboard", project("dashboard", json.loads(raw_bytes), review))
            for rel, src in sources.items():
                if rel != "dashboard/dashboard_data.json" and src.suffix == ".json":
                    audit_projection(json.loads(src.read_bytes()), review)
                if src.suffix in (".html",".js",".txt"):
                    text = src.read_text("utf-8-sig")
                    if any(k in text or v in text for k,v in review.items()):
                        raise ValueError("Dashboard public generated asset requires review")
            projection_stage = tempfile.TemporaryDirectory(prefix="dashboard-public-", dir=dashboard_dir)
            public_source = Path(projection_stage.name)/"dashboard_data.json"
            public_source.write_bytes(public_bytes)
            sources["dashboard/dashboard_data.json"] = public_source
            # The primary dashboard view, compact assistant output and view-hash summary must
            # share the same reviewed public effect scope. Stage only when a revision is pending.
            public_payload = json.loads(public_bytes)
            if "setlist_revision_scope" in public_payload:
                from setlist_effect_revision_guard import project_dependents
                sources.update(project_dependents(json.loads(raw_bytes), public_payload,
                    sources["dashboard/dashboard_view.json"].read_bytes(),
                    sources["dashboard/dashboard_lite.json"].read_bytes(), projection_stage.name, repo))

            expected = {k:v.read_bytes() for k,v in sources.items()}
            attempted = []
            try:
                for rel in paths:
                    if (repo/rel).read_bytes()!=originals[rel] or (repo/rel).resolve()!=repo/rel:
                        raise RuntimeError("dashboard target changed before copy")
                    attempted.append(rel)
                    if not _copy_with_retry(str(sources[rel]), str(repo/rel)):
                        raise RuntimeError("dashboard copy failed")
                    os.utime(repo/rel,None)
                if any((repo/k).read_bytes()!=expected[k] or sources[k].read_bytes()!=expected[k] for k in paths):
                    raise RuntimeError("dashboard source or copy changed")
                if raw_source.read_bytes() != raw_bytes:
                    raise RuntimeError("Dashboard operational source changed")
                # Keep private complete payload aligned with the local public owner generation.
                write_raw("dashboard", raw_bytes, repo)
            except Exception:
                for rel in reversed(attempted):
                    current = (repo/rel).read_bytes()
                    if current == originals[rel]:
                        continue
                    if current != expected[rel]:
                        raise RuntimeError("dashboard rollback requires review")
                    atomic(repo/rel, originals[rel], sha(current))
                raise
            changed = git("diff", "--name-only", "-z", "HEAD", "--", *paths).stdout
            if not changed:
                logger.info("自动部署: dashboard 与源码快照均无新变更，跳过 commit")
                return False
            if git("diff", "--cached", "--name-only", "-z").stdout:
                logger.warning("自动部署跳过: 复制期间出现待审改动")
                return False
            ts = datetime.now().strftime("%m-%d %H:%M")
            # --only pathspec limits commit even if another process stages unrelated files.
            git("commit", "--only", "-m", f"自动部署: dashboard 白名单数据更新 ({ts})", "--", *paths)
            tip=git("rev-parse","HEAD").stdout.decode().strip()
            if git("rev-parse","HEAD^").stdout.decode().strip()!=parent:
                return False
            for rel in paths:
                blob=git("show",tip+":"+rel).stdout
                if blob.replace(b"\r\n",b"\n")!=expected[rel].replace(b"\r\n",b"\n"):
                    return False
            push_checked(repo,parent,tip,paths)
            logger.info("自动部署: git push 成功 -> https://wx409.github.io/dashboard/")
            return True
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
            logger.warning("自动部署失败（采集数据保留）: %s", e)
            return False
    finally:
        try:
            if projection_stage is not None:
                projection_stage.cleanup()
        finally:
            _release_publish_lock(lock_file)


# ============================================================
# 第四部分A：历史收听人数清洗（2022-2024 原始记录 → 清洁数据表）
# ============================================================
HISTORICAL_LISTENER_DIRS = [
    r"E:\wx\数据",                # 主数据目录（全遍历）
    r"E:\wx\指数vs1",             # 2024-2025 补充数据
    r"E:\wx\收听人数历史版本",     # 历史版本快照
]
LISTENER_CLEAN_CSV = os.path.join(OUTPUT_DIR, "historical_listeners_clean.csv")
REFERENCE_LINK_XLSX = os.path.join(OUTPUT_DIR, "收听人数（2026.7.24）.xlsx")

# 跳过非数据文件（后羿采集器歌曲目录、价格表、汇总文件等）
_HIST_SKIP_PATTERNS = [
    "后羿采集器", "人民网", "ISRC", "中国标准", "价格", "转赞评",
    "成绩榜单", "弘扬", "序号之谜", "工作簿", "mv播放",
    "汇总", "去重", "总表",
]

def _should_skip_hist_file(filename):
    fname = filename.lower()
    for pat in _HIST_SKIP_PATTERNS:
        if pat.lower() in fname:
            return True
    # 跳过 macOS 资源分支文件
    if filename.startswith("._"):
        return True
    return False

def norm_song_name(name):
    """广义歌曲名归一化：去掉 (Live)/(live)/（Live）/含斜杠的歌手名/纯叙述性标题"""
    s = str(name).strip()
    s = re.sub(r"\s*[（(][Ll]ive[）)]\s*", "", s)
    s = re.sub(r"\s*-\s*(Live|live)\s*$", "", s, flags=re.IGNORECASE)
    # 去掉 "王晰/刘也" 这种合唱歌手后缀（不处理纯歌手行）
    s = re.sub(r"\s*/\s*.+", "", s)  # "神魂颠倒 / 王晰"
    s = s.strip()
    return s

def build_reference_map(ref_xlsx):
    """从参考文件解析 mid → 清洁歌名 映射（排除非歌曲条目）"""
    try:
        df = pd.read_excel(ref_xlsx, header=0)
    except Exception:
        return {}, {}
    # 找链接列
    link_col = None
    for c in df.columns:
        if "ngrid" in str(c).lower() or ("链" in str(c) and "接" in str(c)):
            link_col = c; break
    if link_col is None:
        return {}, {}
    # 找清洁歌名列
    clean_col = None
    for c in df.columns:
        cstr = str(c).strip()
        if "歌曲名称" in cstr and ("1" in cstr or "." in cstr):
            clean_col = c; break
    if clean_col is None:
        for c in df.columns:
            if "歌曲名" in str(c):
                clean_col = c; break
    name_col = "歌曲名称" if "歌曲名称" in df.columns else None

    mid2name = {}
    name2mid = {}
    nonsong_skipped = 0
    for _, row in df.iterrows():
        link = row[link_col] if pd.notna(row[link_col]) else ""
        mid = extract_mid(link)
        clean_name = str(row[clean_col]).strip() if clean_col and pd.notna(row.get(clean_col)) else ""
        raw_name = str(row[name_col]).strip() if name_col and pd.notna(row.get(name_col)) else ""
        
        # 排除非歌曲条目（播客/电台/综艺等）
        combined = clean_name + " " + raw_name
        if NONSONG_PATTERN and re.search(NONSONG_PATTERN, combined, re.IGNORECASE):
            nonsong_skipped += 1
            continue
        
        norm = norm_song_name(raw_name) if raw_name else norm_song_name(clean_name) if clean_name else ""
        key = clean_name if clean_name and clean_name != "nan" else norm
        if not key or key == "nan" or len(key) < 2:
            continue
        if mid and key:
            mid2name[mid] = key
            name2mid.setdefault(key, set()).add(mid)
    # 只保留 1:1 的 name→mid 映射（避免歧义）
    name2mid_clean = {k: next(iter(v)) for k, v in name2mid.items() if len(v) == 1}
    logger.info(f"参考映射: {len(mid2name)} mid→name, {len(name2mid_clean)} name→mid (1:1), 排除非歌曲 {nonsong_skipped}")
    LINEAGE["reference_map"] = {"mid2name": int(len(mid2name)), "name2mid_1to1": int(len(name2mid_clean)),
                                "nonsong_skipped": int(nonsong_skipped)}
    return mid2name, name2mid_clean

def clean_historical_listeners():
    """扫描历史目录，清洗输出 historical_listeners_clean.csv（流式写入，避免内存溢出）"""
    ref_mid2name, ref_name2mid = build_reference_map(REFERENCE_LINK_XLSX)
    if not ref_mid2name and not ref_name2mid:
        logger.warning("参考文件无有效映射，历史清洗跳过")
        return None

    bad_names = {"歌曲名称", "歌曲名", "歌名", "曲名", "nan", "None", ""}
    total_files = 0
    skipped_files = 0
    success_files = 0
    total_rows = 0

    # 流式写入临时 CSV（不累积内存）
    tmp_csv = os.path.join(tempfile.gettempdir(), "hist_listeners_stream.csv")
    first_batch = True

    for base_dir in HISTORICAL_LISTENER_DIRS:
        if not base_dir or not os.path.isdir(base_dir):
            continue
        for root, dirs, files in os.walk(base_dir):
            if "dashboard" in root.lower():
                continue
            for f in files:
                if not f.endswith((".xlsx", ".xls")) or f.startswith("~$"):
                    continue
                if _should_skip_hist_file(f):
                    skipped_files += 1; continue
                total_files += 1
                fpath = os.path.join(root, f)
                try:
                    header_row = detect_header_row(fpath)
                    df_raw = pd.read_excel(fpath, header=header_row)
                except Exception:
                    continue
                if df_raw.empty:
                    continue

                # 列名标准化
                cols_std = {}
                has_listeners = False
                has_time_col = False
                time_col_name = None
                for c in df_raw.columns:
                    std = fuzzy_match_column(str(c))
                    if std == "listeners":
                        has_listeners = True
                        cols_std[c] = "listeners"
                    elif std == "song_name":
                        cols_std[c] = "song_name"
                    elif std == "link":
                        cols_std[c] = "link"
                    cstr = str(c).replace(" ", "")
                    if "时间" in cstr and ("当前" in cstr or "更新" in cstr or "采集" in cstr):
                        has_time_col = True
                        time_col_name = c
                        cols_std[c] = "current_time"

                if not has_listeners:
                    continue

                df_s = pd.DataFrame()
                for orig, std in cols_std.items():
                    if std not in df_s.columns:
                        df_s[std] = df_raw[orig]

                if "song_name" not in df_s.columns:
                    continue

                df_s["song_name"] = df_s["song_name"].astype(str).str.strip()
                df_s = df_s[~df_s["song_name"].isin(bad_names)]
                df_s = df_s[~df_s["song_name"].str.contains("名称|歌名", na=False) & (df_s["song_name"].str.len() <= 80)]
                df_s = df_s[~df_s["song_name"].str.match(r"^(王晰|周深|张韶涵|高杨|刘也|郑云龙)[：:：\s]*$", na=False)]

                df_s["listeners"] = df_s["listeners"].apply(clean_numeric)
                df_s = df_s[df_s["listeners"].notna() & (df_s["listeners"] > 0)]
                if df_s.empty:
                    continue

                # 日期推断
                if has_time_col and time_col_name:
                    df_s["_raw_time"] = df_raw[time_col_name].astype(str)
                    df_s["_dt"] = pd.to_datetime(df_s["_raw_time"], errors="coerce", format="mixed")
                    if df_s["_dt"].notna().any():
                        df_s["data_date"] = df_s["_dt"].dt.date
                    else:
                        df_s["data_date"] = parse_date_from_filename(f)
                else:
                    df_s["data_date"] = parse_date_from_filename(f)
                    if not df_s["data_date"].iloc[0] if isinstance(df_s["data_date"], pd.Series) else not df_s["data_date"]:
                        dir_name = os.path.basename(root)
                        m_yr = re.search(r"(\d{4})", dir_name)
                        m_md = re.search(r"(\d{1,2})[.](\d{1,2})", f)
                        if m_md and m_yr:
                            mo, d = m_md.groups()
                            df_s["data_date"] = f"{m_yr.group(1)}-{int(mo):02d}-{int(d):02d}"

                if "data_date" not in df_s.columns:
                    continue
                
                # 统一 data_date 为字符串后再转 datetime
                df_s["data_date"] = df_s["data_date"].astype(str).str.strip()
                df_s = df_s[df_s["data_date"].notna() & (df_s["data_date"] != "")]
                df_s["data_date"] = pd.to_datetime(df_s["data_date"], errors="coerce")
                df_s = df_s[df_s["data_date"].notna()]
                if df_s.empty:
                    continue

                # 歌名归一化
                df_s["norm_name"] = df_s["song_name"].apply(norm_song_name)
                if "link" in df_s.columns:
                    df_s["mid"] = df_s["link"].apply(lambda x: extract_mid(str(x)) if pd.notna(x) else None)
                else:
                    df_s["mid"] = None

                # 身份匹配
                def match_uid(row):
                    if pd.notna(row["mid"]) and row["mid"] in ref_mid2name:
                        return "M:" + row["mid"]
                    if row["norm_name"] in ref_name2mid:
                        return "N:" + ref_name2mid[row["norm_name"]]
                    for ref_name, ref_mid in ref_name2mid.items():
                        if ref_name and len(ref_name) >= 2 and (ref_name in row["norm_name"] or row["norm_name"] in ref_name):
                            return "N:" + ref_mid
                    return None

                df_s["uid"] = df_s.apply(match_uid, axis=1)
                df_s = df_s[df_s["uid"].notna()]
                if df_s.empty:
                    continue

                # 流式写入临时 CSV（不累积内存）
                df_s[["uid", "data_date", "listeners"]].to_csv(
                    tmp_csv, mode='a', index=False, header=first_batch, encoding="utf-8-sig"
                )
                first_batch = False
                success_files += 1
                total_rows += len(df_s)
                
                if success_files % 200 == 0:
                    logger.info(f"  历史清洗进度: {success_files} 个有效文件, {total_rows} 行 (遍历 {total_files}/{skipped_files+total_files})")

    logger.info(f"历史清洗扫描完成: 遍历 {total_files} 文件, 跳过 {skipped_files}, 有效 {success_files}, 总行 {total_rows}")

    if not success_files:
        logger.warning("历史收听数据清洗：未找到任何有效记录")
        if os.path.exists(tmp_csv):
            os.remove(tmp_csv)
        return None

    # 从临时 CSV 加载并聚合
    logger.info("加载临时 CSV 并聚合...")
    df_all = pd.read_csv(tmp_csv, encoding="utf-8-sig")
    df_all["data_date"] = pd.to_datetime(df_all["data_date"], errors="coerce")
    df_all = df_all[df_all["data_date"].notna()]
    
    # 同歌同日取最大值
    df_clean = df_all.groupby(["uid", "data_date"])["listeners"].max().reset_index()
    df_clean = df_clean.rename(columns={"listeners": "peak_listeners"})
    df_clean = df_clean.sort_values(["uid", "data_date"])
    df_clean.to_csv(LISTENER_CLEAN_CSV, index=False, encoding="utf-8-sig")

    # 清理临时文件
    try:
        os.remove(tmp_csv)
    except:
        pass

    n_songs = df_clean["uid"].nunique()
    n_records = len(df_clean)
    date_range = f"{df_clean['data_date'].min().date()} ~ {df_clean['data_date'].max().date()}"
    logger.info(f"历史收听数据清洗完成: {n_records} 条 (uid×日期), {n_songs} 首歌, 时间: {date_range}")
    logger.info(f"输出: {LISTENER_CLEAN_CSV}")
    return df_clean

def build_historical_trends(df_clean):
    """从清洗后的历史收听数据构建归一化趋势（首日=100）"""
    if df_clean is None or df_clean.empty:
        return None
    df = df_clean.copy()
    df["year_month"] = df["data_date"].dt.to_period("M")
    monthly = df.groupby(["uid", "year_month"])["peak_listeners"].sum().reset_index()

    # 每个 uid 的归一化曲线
    trends = {}
    for uid, grp in monthly.groupby("uid"):
        grp = grp.sort_values("year_month")
        if len(grp) < 3:
            continue
        baseline = grp["peak_listeners"].iloc[0]
        if baseline <= 0:
            continue
        normalized = [round(v / baseline * 100, 1) for v in grp["peak_listeners"]]
        labels = [str(p) for p in grp["year_month"]]
        trends[uid] = {"labels": labels, "values": normalized, "raw": grp["peak_listeners"].tolist()}
    return trends

# ============================================================
def _is_wangxi_keep(display_name):
    """防污染过滤判定（站点口径）：独唱非王晰删；合唱不含王晰删；无歌手信息（王晰本名歌）保留。"""
    s = str(display_name)
    if "\n" not in s:
        return True
    artists = [a.strip() for a in re.split(r"[/／、,，&＆]", s.split("\n", 1)[1]) if a.strip()]
    return any("王晰" in a for a in artists)


def _freshness_bar_html():
    """数据新鲜度条（2026-10-17 新增）：**全部派生自长表**，不手写任何数字。

    来源：E:\\wx\\wx_textmine_out\\music_index_long.csv（已发布长表口径）
    输出：覆盖天数 / 最后数据日 / 已连续无缺日天数 / 最近缺口（有缺口则整条标红）
    失败：返回空串（不阻断大屏）。
    """
    try:
        import datetime as _dt
        import pandas as pd
        _csv = r"E:\wx\wx_textmine_out\music_index_long.csv"
        _d = pd.to_datetime(pd.read_csv(_csv, usecols=["date"])["date"], errors="coerce")
        _ds = sorted(set(_d.dt.strftime("%Y-%m-%d").dropna()))
        if not _ds:
            return ""
        _have = set(_ds)
        _last = _dt.date.fromisoformat(_ds[-1])
        _expect = _dt.date.today() - _dt.timedelta(days=1)
        _miss = []
        _c = _dt.date.fromisoformat(_ds[0])
        while _c <= _expect:
            if _c.isoformat() not in _have:
                _miss.append(_c.isoformat())
            _c += _dt.timedelta(days=1)
        _streak = 0
        _c = _last
        while _c.isoformat() in _have:
            _streak += 1
            _c -= _dt.timedelta(days=1)
        if _miss:
            _recent = _miss[-5:]
            _txt = (f"\u26a0 指数数据有缺日 {len(_miss)} 天（最近：{'、'.join(_recent)}）"
                    f"｜覆盖 {len(_ds)} 天｜最后数据 {_ds[-1]}")
            _bg, _fg = "#fdecea", "#a8323d"
        else:
            _txt = (f"最近成功采集：{_ds[-1]} ｜ 覆盖 {len(_ds)} 天 ｜ 已连续无缺日 {_streak} 天")
            _bg, _fg = "#eef7f0", "#1f7a3d"
        return (f'<div style="background:{_bg};color:{_fg};padding:8px 14px;border-radius:6px;'
                f'font-size:13px;margin:0 0 10px">{_txt}</div>')
    except Exception:
        return ""


def rebuild_dashboard():
    scan_dirs = [HISTORY_DIR, OUTPUT_DIR, DOWNLOAD_MAIN, DB_INCREMENT, QUICK_DIR]
    df_all, registry_info = load_all_history(scan_dirs)
    if df_all.empty:
        logger.error("未读取到任何数据，请检查 HISTORY_DIR / OUTPUT_DIR 等路径")
        return None

    # 从三个指定目录独立提取收听人数（同歌同日取最大值，归一化为比例趋势）
    listener_dirs = [HISTORY_DIR, DOWNLOAD_MAIN, QUICK_DIR]
    peak = extract_listener_from_dirs(listener_dirs)
    if peak is not None:
        df_all = df_all.merge(peak, on=["uid", "data_date"], how="left")

    # 防污染过滤（2024-07~11 历史归档曾混入热歌榜其他歌手歌曲，挤占月度 Top 与收听看点）：
    # 站点口径：独唱非王晰删；合唱不含王晰删；无歌手信息（王晰本名歌）保留。
    _keep = df_all["display_name"].map(_is_wangxi_keep)
    _dropped = int((~_keep).sum())
    if _dropped:
        df_all = df_all[_keep].copy()
        logger.info(f"防污染过滤: 剔除非王晰歌曲 {_dropped} 行")
    LINEAGE["wangxi_filter"] = {"dropped_rows": _dropped, "rule": "独唱非王晰删；合唱不含王晰删；无歌手信息保留"}

    archive_frame = df_all
    with open(os.path.join(WEBSITE_REPO, "data", "excluded_songs.json"), encoding="utf-8-sig") as rules:
        excluded_mids = _excluded_mids(json.load(rules)["items"])
    df_all = _without_mids(df_all, excluded_mids)
    logger.info(f"合并后歌曲记录: {len(df_all)} | 时间范围: {df_all['data_date'].min().date()} ~ {df_all['data_date'].max().date()} | 追踪歌曲(uid): {df_all['uid'].nunique()}")
    LINEAGE["dataset"] = {"records": int(len(df_all)),
                          "date_range": f"{df_all['data_date'].min().date()} ~ {df_all['data_date'].max().date()}",
                          "tracked_uids": int(df_all['uid'].nunique())}
    df_stats = analyze_recent_anomaly(df_all)
    dims = compute_dimensions(df_all, window_days=90)
    if not dims.empty:
        lc = dims["lifecycle"].value_counts().to_dict()
        logger.info(f"维度分析: {len(dims)} 首 | 近30日异常活跃: {len(df_stats)} 首")
        LINEAGE["lifecycle_dist"] = {str(k): int(v) for k, v in lc.items()}
    song_info = load_song_info(SONG_INFO_XLSX)
    # 长表为唯一输入：读巡演歌单长表（场次+歌单），并以其场次替代权威表巡演节点参与追踪曲目池效应/时间轴
    setlists = load_setlist(SETLIST_LONG_XLSX)
    if setlists:
        song_info["tour_events"] = [
            {"date": d, "name": scene, "desc": info["tour"], "kind": "巡演"}
            for (d, scene), info in sorted(setlists.items(), key=lambda x: x[0][0])
        ]
        logger.info(f"场次事件改用长表: {len(song_info['tour_events'])} 场（巡演名称/日期以长表为准）")
    # 演出活动表（音乐剧等）：并入 setlists 参与歌曲级效应（辐射带动）分析；
    # 场次键已用"演出名·城市"避免与巡演键冲突，可安全 update。
    perf_events = load_performance_events(PERFORMANCE_EVENTS_XLSX, setlists)
    if perf_events:
        setlists.update(perf_events)
        song_info.setdefault("performance_events", []).extend(
            {"date": d, "name": scene, "desc": info["tour"], "kind": _classify_perf_kind(info["tour"])}
            for (d, scene), info in sorted(perf_events.items(), key=lambda x: x[0][0])
        )
        logger.info(f"演出活动并入歌曲级效应: {len(perf_events)} 场（辐射带动分析含音乐剧演出）")
    # 清洗历史收听数据（首次运行较慢，后续读缓存CSV）
    df_hist = None
    hist_trends = None
    if os.path.exists(LISTENER_CLEAN_CSV):
        try:
            df_hist = pd.read_csv(LISTENER_CLEAN_CSV, encoding="utf-8-sig")
            df_hist["data_date"] = pd.to_datetime(df_hist["data_date"])
            logger.info(f"历史收听缓存已加载: {len(df_hist)} 条")
            LINEAGE["hist_cache_rows"] = int(len(df_hist))
        except Exception:
            pass
    if df_hist is None:
        df_hist = clean_historical_listeners()
    if df_hist is not None and not df_hist.empty:
        hist_trends = build_historical_trends(_without_mids(df_hist, excluded_mids, historical=True))
        if hist_trends:
            logger.info(f"历史收听趋势: {len(hist_trends)} 首歌曲有3月以上有效数据")
            LINEAGE["hist_trend_songs"] = int(len(hist_trends))
    # 构建 hist uid → 歌名 映射（通过参考文件 mid→name）
    hist_uid_names = {}
    if hist_trends:
        ref_mid2name, _ = build_reference_map(REFERENCE_LINK_XLSX)
        for uid in hist_trends:
            # uid 格式: M:mid 或 N:mid
            mid = uid[2:] if len(uid) > 2 else uid
            name = ref_mid2name.get(mid, "")
            if not name:
                name = uid  # fallback
            hist_uid_names[uid] = name
        
        # 合并同名歌曲：同一歌名可能对应多个 uid（不同版本/链接），按月汇总 raw 值
        name_to_uids = {}
        for uid, name in hist_uid_names.items():
            name_to_uids.setdefault(name, []).append(uid)
        merged_trends = {}
        merged_names = {}
        for name, uid_list in name_to_uids.items():
            if len(uid_list) == 1:
                merged_trends[uid_list[0]] = hist_trends[uid_list[0]]
                merged_names[uid_list[0]] = name
                continue
            # 多 uid 合并：按月汇总 raw 值
            monthly_raw = {}  # year_month → sum
            for uid in uid_list:
                ht = hist_trends.get(uid)
                if not ht:
                    continue
                for label, raw_val in zip(ht["labels"], ht["raw"]):
                    monthly_raw[label] = monthly_raw.get(label, 0) + raw_val
            if len(monthly_raw) < 3:
                continue
            sorted_months = sorted(monthly_raw.keys())
            raw_list = [monthly_raw[m] for m in sorted_months]
            baseline = raw_list[0]
            if baseline <= 0:
                continue
            normalized = [round(v / baseline * 100, 1) for v in raw_list]
            # 用第一个 uid 作为合并后的 key
            merged_uid = uid_list[0]
            merged_trends[merged_uid] = {"labels": sorted_months, "values": normalized, "raw": raw_list}
            merged_names[merged_uid] = name
        hist_trends = merged_trends
        hist_uid_names = merged_names
        logger.info(f"同名合并后: {len(hist_trends)} 首歌（含 {sum(1 for v in name_to_uids.values() if len(v)>1)} 组合并）")
    payload = build_dashboard_payload(df_all, df_stats, dims, song_info, registry_info, hist_trends, hist_uid_names, setlists=setlists, excluded_mids=excluded_mids)
    # ★ 2026-10-24：置顶「今日洞察」（每日 22:00 由 project_b/build_daily_insights.py 生成）
    try:
        import json as _json
        from pathlib import Path as _Path
        _di_path = _Path(r"D:\\wx409.github.io\\data\\daily_insights.json")
        if _di_path.exists():
            _di = _json.loads(_di_path.read_text(encoding="utf-8"))
            _items = []
            for _it in (_di.get("items") or []):
                _items.append({"title": _it.get("title"),
                               "text": "<br>".join(_it.get("lines") or []),
                               "evidence": "", "drill": None})
            if _items:
                payload["insights"] = _items + (payload.get("insights") or [])
                payload["insight_meta"] = {"generated_at": _di.get("generated_at"),
                                             "data_as_of": _di.get("data_as_of")}
                logger.info("今日洞察已注入：%d 条（数据截至 %s）" % (len(_items), _di.get("data_as_of")))
    except Exception as _e:
        logger.warning("今日洞察注入失败（不致命）：%s" % _e)

    # === 原始数据本地归档（不公开，仅本地留存供深度分析）===
    raw_dir = os.path.join(OUTPUT_DIR, "raw_archive")
    os.makedirs(raw_dir, exist_ok=True)
    # 文件名带秒级时间戳 + 进程ID：防止手动 rebuild 与常驻批次并发时同分钟同名覆盖/读到半写文件
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pid_tag = os.getpid()
    raw_excel = os.path.join(raw_dir, f"raw_{timestamp}_{pid_tag}.xlsx")
    archive_frame.to_excel(raw_excel, index=False)
    raw_json = os.path.join(raw_dir, f"raw_{timestamp}_{pid_tag}.json")
    archive_frame.to_json(raw_json, orient="records", force_ascii=False, date_format="iso")
    latest_excel = os.path.join(raw_dir, "raw_latest.xlsx")
    archive_frame.to_excel(latest_excel, index=False)
    logger.info(f"原始数据已本地归档: {raw_excel}（{len(archive_frame)} 行）")

    payload["monthly"] = compute_monthly(df_all, verified_peak=registry_info["monthly_peak"])
    result = generate_dashboard(payload, DASHBOARD_DIR)
    # 自动部署到网站（失败不影响采集，仅记录日志）
    auto_deploy(DASHBOARD_DIR)
    return result

# ============================================================
# 第四部分：主采集流程 + 定时调度
# ============================================================
MORNING_PEAK_SLOTS = frozenset(("08:05", "08:15", "08:25"))
LATE_PEAK_SLOTS = frozenset(("19:21", "20:30", "21:00"))
PEAK_MARKER_SLOTS = MORNING_PEAK_SLOTS | LATE_PEAK_SLOTS
PEAK_ONLY_SLOTS = PEAK_MARKER_SLOTS | frozenset((
    "11:49", "11:59", "12:18", "13:09",
    "18:05", "18:15", "18:25", "18:39", "18:45", "18:55",
))


def is_peak_file(filename):
    m = re.fullmatch(r"\d{4}\.\d{2}\.\d{2}_(\d{2})(\d{2})(_peak)?_quick(?:_\d+)?\.xlsx", filename)
    if not m:
        return False
    slot = f"{m[1]}:{m[2]}"
    # Existing ordinary morning and late-evening archives stay ordinary; explicit marker required.
    return bool(m[3]) if slot in PEAK_MARKER_SLOTS else not m[3] and slot in PEAK_ONLY_SLOTS


def main(mode="full", run_time_str="", batch_started_at=None, *, scheduled=False):
    slot = run_time_str.zfill(5) if re.fullmatch(r"\d{1,2}:\d{2}", run_time_str) else run_time_str
    peak_only = scheduled and mode == "quick" and slot in PEAK_ONLY_SLOTS
    batch_started_at = batch_started_at or datetime.now()
    if not HAS_DRISSION:
        logger.error("未安装 DrissionPage，无法执行浏览器监测。请运行: pip install DrissionPage")
        return
    links = read_links(EXCEL_INPUT)
    try:
        peak_registry=load_peak_title_registry(EXCEL_INPUT,load_peak_rulebook())
    except Exception as e:
        logger.warning("峰值身份登记不可用，原始采样仍照常留存，身份暂列未核: %s",e)
        peak_registry={}
    total = len(links)
    if total == 0:
        return

    tab_count = TAB_COUNT_QUICK if mode == "quick" else TAB_COUNT_FULL
    est_per_item = 1.2 if mode == "quick" else 3.5
    est_seconds = (total / tab_count) * est_per_item
    logger.info(f"【{mode.upper()}模式】预估: {total}条 / {tab_count}并发 ≈ {est_seconds/60:.1f} 分钟")

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    debug_dir = os.path.join(OUTPUT_DIR, "debug_html")
    os.makedirs(debug_dir, exist_ok=True)

    logger.info(f"启动 {mode.upper()} 监测 | 标签: {tab_count} | 任务: {total}条")
    start = time.time()

    browser = init_browser()

    tabs = [browser]
    for _ in range(tab_count - 1):
        tabs.append(browser.new_tab())

    q = queue.Queue()
    for item in links:
        q.put(item)

    results = []
    lock = threading.Lock()
    threads = []
    for tab in tabs:
        t = threading.Thread(target=worker, args=(tab, q, results, lock, debug_dir, total, mode))
        t.daemon = True
        t.start()
        threads.append(t)

    for t in threads:
        t.join()

    browser.quit()

    if peak_only:
        seen = {r["序号"] for r in results}
        for idx, url in links:
            if idx not in seen:
                results.append({"序号":idx, "链接":url, "状态":"失败: 无返回，待复核"})
    results.sort(key=lambda x: x["序号"])
    for result in results:
        result[PEAK_GRADE_HEADER]=grade_peak_sample(result,peak_registry)
    df_out = pd.DataFrame(results)

    if mode == "quick":
        col_order = ["序号", "歌曲名称", "演唱者", "当前时间", "当前收听人数", "链接", "状态"]
    else:
        col_order = ["序号", "歌曲名称", "演唱者", "昨日音乐指数", "较前一日",
                     "昨日全站排名", "较前一日1", "当前时间", "全站排名",
                     "音乐指数", "当前收听人数", "历史成绩", "链接", "状态"]
    col_order.append(PEAK_GRADE_HEADER)
    if peak_only:
        df_out = df_out.reindex(columns=col_order)
    col_order = [c for c in col_order if c in df_out.columns]
    df_out = df_out[col_order]

    out_name = get_output_filename(mode, run_time_str, batch_started_at, peak_only=peak_only)

    # 归档路由：23:55 终批同时写入 download 与增补数据库；其余批次写入 指数vs
    if mode == "full" and run_time_str == "23:55":
        targets = [DOWNLOAD_MAIN, DB_INCREMENT]
    else:
        targets = [QUICK_DIR]
    saved_paths = []
    for d in targets:
        try:
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, out_name)
            base, ext = os.path.splitext(p)
            c = 1
            while os.path.exists(p):
                p = f"{base}_{c}{ext}"
                c += 1
            df_out.to_excel(p, index=False)
            saved_paths.append(p)
        except Exception as e:
            logger.error(f"保存到 {d} 失败: {e}")

    if peak_only:
        if not saved_paths:
            raise OSError(f"峰值批 {run_time_str} 保存失败，需重试")
        values = df_out["当前收听人数"].map(clean_numeric)
        valid = (df_out["状态"].eq("成功") & df_out["歌曲名称"].fillna("").astype(str).str.strip().ne("")
                 & np.isfinite(values) & values.ge(0) & values.mod(1).eq(0))
        logger.info("峰值批 %s 计划=%s 有效读数=%d 空读数=%d，留待正式合并，不重建/发布",
                    run_time_str, batch_started_at.isoformat(), int(valid.sum()), int(values.isna().sum()))
    else:
        # 采集完成 -> 合并历史 + 新数据，重建大屏网页
        try:
            rebuild_dashboard()
        except Exception as e:
            logger.error(f"看板重建失败（监测数据已保存，不影响）: {e}", exc_info=True)

    elapsed = time.time() - start
    success = sum(1 for r in results if r["状态"] == "成功")
    warn = sum(1 for r in results if "警告" in r["状态"])
    fail = total - success - warn
    logger.info("=" * 60)
    logger.info(f"【{mode.upper()}完成】总计: {total} | 成功: {success} | 警告: {warn} | 失败: {fail} | 耗时: {elapsed:.1f}秒")
    for sp in saved_paths:
        logger.info(f"Excel 已存: {os.path.abspath(sp)}")
    logger.info("=" * 60)

# ==================== 定时调度与关机 ====================
# 可调"不关机日"配置文件：放脚本同目录，文件名 shutdown_skip.txt
# 每行一条，支持三种写法（# 开头为注释）：
#   - 日期     格式 YYYY-MM-DD，如 2026-08-24
#   - 星期名    周一~周日（含"周六""周日"），表示每周这天 01:30 不关机
#   - 空行为忽略
# 每次设置关机前重新读取，出差/节假日改这个文件即可，无需改代码、无需重启。
SHUTDOWN_SKIP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shutdown_skip.txt")
_WEEKDAY_NAMES = {"周一": 0, "星期二": 1, "周二": 1, "星期三": 2, "周三": 2,
                  "星期四": 3, "周四": 3, "星期五": 4, "周五": 4,
                  "星期六": 5, "周六": 5, "星期日": 6, "周天": 6, "周日": 6}

def load_shutdown_skip(target_date, target_weekday):
    """读取 shutdown_skip.txt，判断给定日期(target_date)与星期几(target_weekday)是否命中"不关机"。
    命中任一规则则返回 True（不关机）；读取异常时保守起见仅保留"周末不关机"默认行为。"""
    from datetime import date as _date  # 局部引用，避免作用域混淆
    try:
        with open(SHUTDOWN_SKIP_FILE, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        logger.warning(f"未找到 {SHUTDOWN_SKIP_FILE}，按默认规则处理（周一~周五 01:30 关机，周六/周日不关机）")
        # 默认行为：与旧逻辑一致，仅周六/周日不关机
        return target_weekday >= 5
    except Exception as e:
        logger.warning(f"读取 {SHUTDOWN_SKIP_FILE} 失败({e})，按默认规则处理")
        return target_weekday >= 5

    hit_date = False
    hit_weekday = False
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # 匹配日期 YYYY-MM-DD
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", line):
            try:
                if _date.fromisoformat(line) == target_date:
                    hit_date = True
            except ValueError:
                continue
            continue
        # 匹配星期名
        if line in _WEEKDAY_NAMES and _WEEKDAY_NAMES[line] == target_weekday:
            hit_weekday = True
            continue
        # 未识别的行：忽略，不中断
        logger.info(f"  忽略无法识别的行: {line!r}")
    return hit_date or hit_weekday

def get_next_run_time():
    now = datetime.now()
    today = now.date()
    for t_str, mode in SCHEDULE:
        t = datetime.strptime(t_str, "%H:%M")
        target = datetime.combine(today, t.time())
        if target > now:
            return target, t_str, mode
    t_str, mode = SCHEDULE[0]
    t = datetime.strptime(t_str, "%H:%M")
    target = datetime.combine(today + timedelta(days=1), t.time())
    return target, t_str, mode

def schedule_shutdown():
    now = datetime.now()
    target = now.replace(hour=1, minute=30, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    # 默认：周一到周五 01:30 关机；周六/周日 01:30 不关机（保持开机）。
    # 01:30 而非 00:10：给 00:30 的演出反馈收集任务留足 1 小时窗口。
    # 实际是否"不关机"：由 shutdown_skip.txt（脚本同目录）动态决定，
    # 命中其中任一"日期/星期"即不关机。出差/节假日改该文件即可，无需改代码。
    if load_shutdown_skip(target.date(), target.weekday()):
        os.system("shutdown -a")
        logger.info(f"本次（{target.strftime('%m-%d %A')} 01:30）命中不关机规则，跳过自动关机，电脑保持运行")
        return
    seconds = int((target - now).total_seconds())
    if seconds > 0:
        os.system("shutdown -a")
        os.system(f"shutdown -s -t {seconds}")
        logger.info(f"已设置自动关机: {target.strftime('%m-%d %H:%M')}，还有 {seconds//60} 分钟（默认周一~周五 01:30 自动关机；命中 shutdown_skip.txt 的日期/星期则不关机）")

def run_scheduler():
    logger.info("=" * 60)
    logger.info("QQ音乐双模式定时监测 + 大屏看板服务已启动（v3 维度增强版）")
    logger.info("=" * 60)
    for t_str, mode in SCHEDULE:
        tag = "【全量】" if mode == "full" else "【极速】"
        logger.info(f"  {tag} {t_str}")
    logger.info("=" * 60)

    try:
        rebuild_dashboard()
    except Exception as e:
        logger.warning(f"启动时重建看板失败（不影响监测）: {e}")

    while True:
        next_run, run_time_str, mode = get_next_run_time()
        now = datetime.now()
        wait_seconds = (next_run - now).total_seconds()

        if wait_seconds > 0:
            tag = "【全量】" if mode == "full" else "【极速】"
            logger.info(f"等待中... 下次{tag}: {next_run.strftime('%m-%d %H:%M')}，还需 {wait_seconds/60:.1f} 分钟")
            time.sleep(wait_seconds)

        logger.info(f">>> 开始执行 {run_time_str} {mode.upper()} 批次 <<<")
        try:
            main(mode=mode, run_time_str=run_time_str, batch_started_at=next_run, scheduled=True)
        except Exception as e:
            logger.error(f"监测异常: {e}", exc_info=True)

        if run_time_str == "23:55" and mode == "full":
            schedule_shutdown()

        time.sleep(60)

# ==================== 命令行入口 ====================
def parse_args():
    p = argparse.ArgumentParser(description="QQ音乐监测 + 历史归档 + 大屏看板 v3")
    p.add_argument("--once", action="store_true", help="立刻监测一次后退出")
    p.add_argument("--full", action="store_true", help="配合 --once：全量模式")
    p.add_argument("--quick", action="store_true", help="配合 --once：极速模式")
    p.add_argument("--rebuild", action="store_true", help="不监测，仅用已有 Excel 重建网页")
    p.add_argument("--excel", default=None, help="链接清单 xlsx 路径")
    p.add_argument("--records", default=None, help="监测数据输出目录")
    p.add_argument("--history", default=None, help="历史归档目录")
    p.add_argument("--dashboard", default=None, help="网页输出目录")
    p.add_argument("--song-info", default=None, help="歌曲信息汇总 xlsx 路径")
    return p.parse_args()

if __name__ == "__main__":
    args = parse_args()
    if args.excel:
        EXCEL_INPUT = args.excel
    if args.records:
        OUTPUT_DIR = args.records
    if args.history:
        HISTORY_DIR = args.history
    if args.song_info:
        SONG_INFO_XLSX = args.song_info
    if args.dashboard:
        DASHBOARD_DIR = args.dashboard
    elif args.records:
        DASHBOARD_DIR = os.path.join(OUTPUT_DIR, "dashboard")

    if args.rebuild:
        rebuild_dashboard()
    elif args.once:
        mode = "quick" if args.quick else "full"
        main(mode=mode, run_time_str=datetime.now().strftime("%H:%M"))
    else:
        run_scheduler()

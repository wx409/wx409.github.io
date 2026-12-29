#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成歌曲库页 songs.html —— 433 首歌曲元数据（歌词/专辑/演唱/试听）。

数据源：data/songs_meta.json（build_songs_meta.py 产出）
前端动态渲染 + 搜索过滤；歌曲可页面内试听（PlayerEmbed）。
用法：python project_b/build_songs_page.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "songs_meta.json"
OUT = ROOT / "songs.html"
SITE = "https://wx409.github.io"


def build_page(meta: dict) -> str:
    songs = meta["songs"]
    # ★ 2026-10-24：只渲染有王晰参与的曲目（独唱/合唱）；他人独唱仅保留在数据层
    _ex = ROOT / "data" / "songs_page_exclusions.json"
    _excluded = set()
    if _ex.exists():
        try:
            _excluded = set(json.loads(_ex.read_text(encoding="utf-8")).get("excluded") or [])
        except Exception:
            _excluded = set()
    _before = len(songs)
    songs = {k: v for k, v in songs.items() if k not in _excluded}
    _filtered = _before - len(songs)
    n_all = len(songs)
    n_lyrics = sum(1 for v in songs.values() if v.get("lyric_tags") or v.get("lyric_frags"))
    n_album = sum(1 for v in songs.values() if v.get("album"))
    n_shows = sum(1 for v in songs.values() if v.get("show_count"))
    n_play = sum(1 for v in songs.values() if v.get("mid"))
    n_lyr = n_lyrics
    # 可播清单（QQ 接口实测）
    playable_path = ROOT / "data" / "playable_songs.json"
    n_playable = 0
    playable_list = []
    if playable_path.exists():
        try:
            pj = json.loads(playable_path.read_text(encoding="utf-8"))
            playable_list = sorted(pj.get("playable", {}).values(), key=lambda x: x["name"])
            n_playable = len(playable_list)
        except Exception:
            pass

    # 小酒馆音频清单
    n_tavern = 0
    tavern_path = ROOT / "data" / "tavern_audio.json"
    if tavern_path.exists():
        try:
            tj = json.loads(tavern_path.read_text(encoding="utf-8"))
            n_tavern = tj.get("count", 0) or len(tj.get("items", []))
        except Exception:
            pass

    # 歌迷赏析摘录（每曲「赏析」入口；全文仅本地留存）
    # 匹配规则（前后端一致）：去《》「」与空白、小写 → 精确；再去掉冠词 the → 精确；
    # 「A+B」型拆成两部分分别挂载。命中不了的（曲库未收录）单列成块，保证一条不丢。
    import re as _re
    essay_path = ROOT / "data" / "essay_quotes.json"
    essay_items, essay_unmatched = [], []
    if essay_path.exists():
        try:
            essay_items = json.loads(essay_path.read_text(encoding="utf-8")).get("items") or []
        except Exception:
            essay_items = []

    def _en(s) -> str:
        return _re.sub(r"\s+", "", _re.sub(r"[《》「」]", "", str(s or ""))).lower()

    _names = set()
    for v in songs.values():
        if v.get("name"):
            _names.add(_en(v["name"]))
            _names.add(_re.sub(r"^the", "", _en(v["name"])))
    for it in essay_items:
        parts = [p for p in _re.split(r"[+＋]", str(it.get("song") or "")) if p.strip()]
        cands = [_en(it["song"])] + [_en(p) for p in parts]
        ok = any(c in _names or _re.sub(r"^the", "", c) in _names for c in cands)
        if not ok:
            essay_unmatched.append(it)
    _keys = set()
    for it in essay_items:
        for _k in [_en(it.get("song"))] + [_en(x) for x in _re.split(r"[+＋]", str(it.get("song") or ""))]:
            if _k:
                _keys.add(_k)
                _keys.add(_re.sub(r"^the", "", _k))
    n_essay = sum(1 for v in songs.values()
                  if v.get("name") and (_en(v["name"]) in _keys
                                        or _re.sub(r"^the", "", _en(v["name"])) in _keys))

    _rows = []
    for it in essay_unmatched:
        _pub = f' · {it["published"]}' if it.get("published") else ""
        _rows.append(
            f'<li>《{it["song"]}》—— «{it["quote"]}»<br>'
            f'<span class="song-essay-src">摘自《{it["source_title"]}》，{it["author"]}{_pub}；全文仅本地留存</span></li>')
    essay_extra_html = (
        '<details class="song-essay" style="margin-top:16px;"><summary>📖 曲库未收录曲目的赏析摘录（'
        + str(len(essay_unmatched)) + ' 条）</summary><ul style="line-height:1.8;">' + "".join(_rows)
        + '</ul></details>') if essay_unmatched else ''


    ld = {
        "@context": "https://schema.org",
        "@type": "MusicGroup",
        "name": "王晰 歌曲库",
        "description": f"王晰作品歌曲库：{len(songs)} 首歌曲元数据，含歌词片段、专辑、发行与巡演演唱记录。",
        "url": f"{SITE}/songs.html",
        "member": {"@type": "Person", "name": "王晰"},
    }

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>王晰歌曲库 | {len(songs)}首 · 歌词/专辑/演唱记录</title>
<meta name="description" content="王晰歌曲库：{len(songs)} 首歌曲元数据（{n_lyrics} 首含歌词片段、{n_album} 首有专辑关联、{n_shows} 首有现场歌单记录），支持搜索与页面内试听。">
<link rel="canonical" href="{SITE}/songs.html">
<meta property="og:title" content="王晰歌曲库 | {len(songs)}首">
<meta property="og:description" content="歌词 / 专辑 / 巡演演唱记录 / 页面内试听。">
<meta property="og:url" content="{SITE}/songs.html">
<meta property="og:type" content="website">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif;line-height:1.8;max-width:960px;margin:0 auto;padding:20px;color:#333;}}
h1{{color:#1a1a1a;border-bottom:3px solid #c41e3a;padding-bottom:10px;}}
.nav{{background:#f8f9fa;padding:15px;border-radius:8px;margin-bottom:20px;}}
.nav a{{color:#c41e3a;margin-right:16px;text-decoration:none;font-weight:500;}}
.search-box{{display:flex;gap:10px;margin:16px 0;}}
.search-box input{{flex:1;padding:10px 14px;font-size:14px;border:1px solid #ccc;border-radius:8px;outline:none;}}
.search-box input:focus{{border-color:#c41e3a;}}
.song-list{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px;}}
.song-card{{background:#fafafa;border:1px solid #eee;border-radius:10px;padding:12px 14px;}}
  .song-essay{{margin-top:8px;font-size:13px;color:#444;}}
  .song-essay summary{{cursor:pointer;color:#8a6d3b;font-weight:600;}}
  .song-essay blockquote{{margin:6px 0 4px 0;padding:6px 10px;border-left:3px solid #e8d5a8;background:#fffdf6;color:#333;line-height:1.75;}}
  .song-essay-src{{font-size:12px;color:#999;}}
.song-head{{display:flex;align-items:center;justify-content:space-between;gap:8px;}}
.song-name{{font-size:15px;font-weight:700;color:#1a1a1a;}}
.song-meta{{font-size:12px;color:#888;margin-top:4px;}}
.tag{{display:inline-block;font-size:11px;padding:1px 8px;border-radius:10px;margin-left:6px;}}
.tag.album{{background:#fdecea;color:#c41e3a;}}
.tag.lyric{{background:#e8f0fe;color:#1a56c4;}}
.tag.live{{background:#e6f7ee;color:#0a7a5a;}}
.tag.tavern{{background:#f3e8ff;color:#7c3aed;}}
.platform-links{{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;}}
.platform-links a{{font-size:11px;text-decoration:none;border:1px solid #ddd;border-radius:10px;padding:2px 7px;color:#555;background:#fff;}}
.platform-links a:hover{{border-color:#c41e3a;color:#c41e3a;}}
.platform-extras{{margin-top:18px;border-top:1px dashed #ddd;padding-top:10px;}}
.platform-extras summary{{cursor:pointer;color:#8a6d1b;font-weight:600;}}
.platform-table{{width:100%;border-collapse:collapse;font-size:12px;margin-top:8px;}}
.platform-table th,.platform-table td{{border-bottom:1px solid #eee;padding:5px 6px;text-align:left;vertical-align:top;}}
.platform-table th{{background:#fafafa;color:#666;}}
.song-lyrics{{font-size:13px;color:#555;margin-top:8px;border-left:2px solid #ddd;padding-left:10px;}}
.song-credits{{font-size:12px;color:#888;margin-top:6px;}}
.lyr-toggle{{background:none;border:none;color:#c41e3a;font-size:12px;cursor:pointer;padding:0;margin-left:4px;text-decoration:underline;}}
.lyr-full{{display:block;line-height:1.9;margin-top:4px;}}
.pe-btn{{background:#c41e3a;color:#fff;border:none;border-radius:14px;padding:3px 14px;font-size:12px;cursor:pointer;}}
.pe-btn:hover{{filter:brightness(1.1);}}
.pe-btn.pe-playing{{background:#0a7a5a;}}
.no-play{{font-size:11px;color:#bbb;}}
#playerStatus{{display:none;margin:8px 0;padding:8px 12px;background:#f0f4ff;border-left:3px solid #3a7bd5;border-radius:6px;font-size:13px;}}
.empty{{color:#888;text-align:center;padding:30px;}}
.filter-bar{{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 14px;}}
.chip{{background:#f8f9fa;border:1px solid #ddd;border-radius:16px;padding:4px 14px;font-size:13px;cursor:pointer;color:#555;}}
.chip:hover{{border-color:#c41e3a;color:#c41e3a;}}
.chip.on{{background:#c41e3a;color:#fff;border-color:#c41e3a;}}
.playable-top{{background:#e6f7ee;border:1px solid #b7e0cc;border-radius:8px;padding:8px 14px;margin:8px 0;font-size:13px;color:#0a7a5a;}}
/* 左右布局：左侧可播歌单侧栏 */
.layout{{display:flex;gap:20px;align-items:flex-start;}}
.sidebar{{flex:0 0 240px;position:sticky;top:20px;max-height:calc(100vh - 40px);overflow:auto;background:#f8faf8;border:1px solid #dce8e0;border-radius:10px;padding:12px;}}
.sidebar h3{{margin:0 0 8px;font-size:14px;color:#0a7a5a;}}
.sidebar .side-item{{display:block;width:100%;text-align:left;background:none;border:none;border-bottom:1px dashed #e5ece6;padding:6px 4px;font-size:13px;color:#333;cursor:pointer;}}
.sidebar .side-item:hover{{color:#c41e3a;}}
.sidebar .side-item.playing{{color:#0a7a5a;font-weight:700;}}
.main{{flex:1;min-width:0;}}
.side-note{{font-size:11px;color:#8aa;margin-top:8px;}}
@media (max-width:760px){{.layout{{flex-direction:column;}}.sidebar{{flex:none;position:static;max-height:200px;width:100%;}}}}
.footnote{{color:#888;font-size:12px;margin-top:30px;border-top:1px solid #eee;padding-top:12px;}}
</style>
</head>
<body>
<div class="nav">
<a href="index.html">首页</a>
<a href="discography.html">作品百科</a>
<a href="songs.html">歌曲库</a>
<a href="live/setlists.html">全部歌单</a>
<a href="live-reviews.html">现场实录</a>
<a href="tavern/">深夜小酒馆</a>
<a href="search.html">🔍 全站搜索</a>
</div>
<h1>🎵 王晰歌曲库</h1>
<p style="color:#666;font-size:14px;">共 <strong>{len(songs)}</strong> 首：{n_lyrics} 首含歌词片段 · {n_album} 首有专辑关联 · {n_shows} 首有现场歌单记录。数据来源 <code>data/songs_meta.json</code>。</p>
<p id="platformSummary" style="color:#666;font-size:13px;">多平台曲目目录加载中…</p>
<p style="font-size:14px;margin:6px 0 10px"><a href="works-registry.html" style="color:#c41e3a;font-weight:600">🧭 按作品查版本入口（preferred 版本 + 来源行）→</a></p>
<div class="layout">
<div class="sidebar">
<h3>🎧 曲库试听（{n_all}）</h3>
<div id="sideList"></div>
<p class="side-note">点击即播：自动探测 QQ音乐 → 网易云音乐，哪个能听用哪个；再点暂停。</p>
</div>
<div class="main">
<div class="search-box" role="search">
<input type="search" id="songSearch" placeholder="搜索歌曲 / 专辑 / 歌词…" autocomplete="off" aria-label="搜索歌曲库">
</div>
<div class="filter-bar">
<button type="button" class="chip chip-all" id="chipAll">全部（{n_all}）</button>
<button type="button" class="chip" id="chipPlayable">🎧 可试听（{n_play}）</button>
<button type="button" class="chip" id="chipLyric">📝 有歌词（{n_lyr}）</button>
<button type="button" class="chip" id="chipTavern">🍷 日木斤深夜小酒馆（{n_tavern}）</button>
<button type="button" class="chip" id="chipEssay">📖 有赏析（{n_essay}）</button>
</div>
<div id="playerStatus"></div>
<div class="song-list" id="songList"></div>
<details id="platformExtrasBox" class="platform-extras">
<summary>🌐 跨平台补充曲目（QQ / 网易云 / 酷狗 / 汽水）</summary>
<p class="src" style="color:#888;font-size:12px;">平台目录只保存元数据；汽水音乐目前只有已知 song_id 种子，不是全量目录。</p>
<div id="platformExtras"><p style="color:#999">加载中…</p></div>
</details>
<details id="platformMetricsBox" class="platform-extras">
<summary>📊 平台官方互动快照（分平台排名，不可相加）</summary>
<p class="src" style="color:#888;font-size:12px;">网易云为 popularity 热度分 + 累计评论；汽水为收藏/评论/分享累计互动；酷狗暂无公开每日指标。均不是播放量，不可与 QQ 指数相加。</p>
<div id="platformMetrics"><p style="color:#999">加载中…</p></div>
</details>
{essay_extra_html}
</div>
</div>
<p class="footnote">🎧 试听为多平台聚合：先试 QQ音乐（vkey 直链），失败自动切网易云音乐（搜索+直链）——哪个能听用哪个，不写死。VIP 锁曲需本地代理或登录。试听均为公开直链（不下载不托管）。多平台曲目目录只保存歌名/艺人/专辑/平台链接，不下载音频。生成时间 {meta["generated_at"]}。</p>
<script src="assets/player_embed.js?v=3"></script>
<script>
(function () {{
  'use strict';
  var songs = null;
  var statusEl = document.getElementById('playerStatus');
  var filter = 'all';
  var PLAYABLE = {json.dumps(playable_list, ensure_ascii=False)};
  var ESSAY = {{}};
  var PLATFORM_CN = {{ qqmusic: 'QQ音乐', netease: '网易云', kugou: '酷狗', qishui: '汽水' }};
  var PLATFORM_ROWS = [];
  var PLATFORM_MAP = {{}};
  function esc(s) {{ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }}
  function norm(s) {{ return String(s == null ? '' : s).replace(/[《》「」]/g,'').replace(/\\s+/g,'').toLowerCase(); }}
  // Reviewed work-level release evidence. This is not the preferred recording/MID date.
  var WORK_DATES = null;
  var WORK_DATE_ALBUMS = {{'玫瑰':'以爱为营 电视剧原声带','盲':'山河令 网剧音乐原声大碟','罗辑':'罗辑','如翡':'有翡 电视剧原声带','你是青山':'绿水青山带笑颜 电视剧原声带'}};
  function validWorkDate(v) {{
    if(typeof v!=='string' || !/^\d{{4}}-\d{{2}}-\d{{2}}$/.test(v))return false;
    var d=new Date(v+'T00:00:00Z');return !isNaN(d.getTime())&&d.toISOString().slice(0,10)===v;
  }}
  function validateWorkDateRows(doc) {{
    if(!doc || doc.schema!=='song-release-date-roles/v2' || !Array.isArray(doc.records) || doc.records.length!==5)return null;
    var seen=Object.create(null);
    for(var i=0;i<doc.records.length;i++) {{
      var r=doc.records[i], o=r&&r.earlier, a=r&&r.qa_anchor;
      if(!r || !Object.prototype.hasOwnProperty.call(WORK_DATE_ALBUMS,r.title) || seen[r.title] ||
         r.work_id!=='work:'+r.title || !a || a.name!==r.title || a.attr!=='OST/单曲' || a.legacy_lite_release!=='-' ||
         !o || !validWorkDate(o.date) || !r.legacy || r.legacy.role!=='legacy_confirmed_digital' || r.legacy.date!==o.date ||
         !Array.isArray(o.sources) || !o.sources.length || !o.sources[0] || !/^https:\/\/weibo\.com\/7215995153\/[A-Za-z0-9]+$/.test(o.sources[0].url))return null;
      seen[r.title]={{date:o.date,url:o.sources[0].url}};
    }}
    return seen;
  }}
  function workDateHtml(s) {{
    if(!WORK_DATES || !s || s._key!==s.name || s.release!=='-' ||
       !Object.prototype.hasOwnProperty.call(WORK_DATE_ALBUMS,s.name) || s.album!==WORK_DATE_ALBUMS[s.name] || !WORK_DATES[s.name])return '';
    var o=WORK_DATES[s.name];
    return '<div class="song-meta" data-work-release-evidence="1">作品数字上线日（中国内地）：<time datetime="'+esc(o.date)+'">'+esc(o.date)+'</time> · <a href="'+esc(o.url)+'" rel="noopener noreferrer">工作室公告</a><br>不代表当前录音/MID的发行日</div>';
  }}
  function optionalWorkDateRows() {{
    var timeout=new Promise(function(resolve){{setTimeout(function(){{resolve(null);}},800);}});
    return Promise.race([fetch('data/song_release_date_roles.json',{{cache:'no-store'}}).then(function(r){{return r.ok?r.json():null;}}).catch(function(){{return null;}}),timeout]);
  }}
  function platformName(p) {{ return PLATFORM_CN[p] || p; }}
  function platformFor(s) {{
    var key = (s && s._key) || norm(s && s.name);
    return PLATFORM_MAP[key] || PLATFORM_MAP[norm(s && s.name)] || null;
  }}
  function platformLinksHtml(s) {{
    var pl = platformFor(s);
    if (!pl) return '';
    var parts = [];
    ['qqmusic','netease','kugou','qishui'].forEach(function (p) {{
      var r = pl[p];
      if (r && r.url) parts.push('<a href="' + esc(r.url) + '" target="_blank" rel="noopener nofollow" title="' + esc(r.title || '') + '">' + esc(platformName(p)) + '</a>');
    }});
    return parts.length ? '<div class="platform-links">' + parts.join('') + '</div>' : '';
  }}
  function renderPlatformExtras(pd) {{
    var box = document.getElementById('platformExtras');
    var sum = document.getElementById('platformSummary');
    if (!pd || !pd.rows) {{ if (box) box.innerHTML=''; if (sum) sum.textContent='多平台目录暂不可用'; return; }}
    PLATFORM_ROWS = pd.rows || [];
    PLATFORM_MAP = {{}};
    var extras = [];
    PLATFORM_ROWS.forEach(function (r) {{
      if (r.include_site && r.site_key) {{
        PLATFORM_MAP[r.site_key] = PLATFORM_MAP[r.site_key] || {{}};
        if (!PLATFORM_MAP[r.site_key][r.platform]) PLATFORM_MAP[r.site_key][r.platform] = r;
      }}
      if (r.include_site && !r.site_key) extras.push(r);
    }});
    if (sum) {{
      var c = pd.counts || {{}};
      sum.textContent = '多平台曲目目录：QQ ' + ((c.qqmusic||{{}}).rows||0) + ' · 网易云 ' + ((c.netease||{{}}).rows||0) + ' · 酷狗 ' + ((c.kugou||{{}}).rows||0) + ' · 汽水 ' + ((c.qishui||{{}}).rows||0) + '（汽水仅已知种子，非全量）';
    }}
    if (box) {{
      if (!extras.length) {{ box.innerHTML = '<p style="color:#999">没有未匹配的跨平台补充曲目。</p>'; return; }}
      var rows = extras.slice().sort(function(a,b) {{ return (a.platform + a.title).localeCompare(b.platform + b.title); }}).map(function (r) {{
        return '<tr><td>' + esc(platformName(r.platform)) + '</td><td>' + esc(r.title) + '</td><td>' + esc(r.artists) + '</td><td>' + esc(r.album) + '</td><td>' + esc(r.release_date || '—') + '</td><td>' + esc(r.version_type || '') + '</td><td><a href="' + esc(r.url) + '" target="_blank" rel="noopener nofollow">打开</a></td></tr>';
      }}).join('');
      box.innerHTML = '<p style="font-size:12px;color:#888">未匹配到站内主曲库的平台条目：' + extras.length + ' 条（含 Live/翻唱/伴奏，需人工判断）</p><table class="platform-table"><tr><th>平台</th><th>歌名</th><th>艺人</th><th>专辑</th><th>发行</th><th>类型</th><th>链接</th></tr>' + rows + '</table>';
    }}
  }}
  function renderPlatformMetrics(pm) {{
    var box = document.getElementById('platformMetrics');
    if (!box) return;
    if (!pm || !pm.rows) {{ box.innerHTML = '<p style="color:#999">平台互动快照暂不可用。</p>'; return; }}
    var groups = {{}};
    (pm.rows || []).forEach(function (r) {{ if (r.platform) (groups[r.platform] = groups[r.platform] || []).push(r); }});
    function rowsHtml(platform, cols) {{
      var list = (groups[platform] || []).slice().sort(function (a, b) {{
        var ca = cols[0], cb = cols[0];
        var va = (a.metrics || {{}})[ca] || 0, vb = (b.metrics || {{}})[cb] || 0;
        return vb - va;
      }}).slice(0, 20);
      if (!list.length) return '<p style="color:#999">暂无数据。</p>';
      return '<table class="platform-table"><tr>' + cols.map(function (c) {{ return '<th>' + esc(({{popularity:'热度分',comment_total:'累计评论',count_collected:'收藏',count_comment:'评论',count_shared:'分享'}})[c] || c) + '</th>'; }}).join('') + '</tr>' +
        list.map(function (r) {{
          var cell = cols.map(function (c) {{ return '<td>' + esc((r.metrics || {{}})[c] == null ? '—' : (r.metrics || {{}})[c]) + '</td>'; }}).join('');
          return '<tr><td>' + esc(r.title) + '</td>' + cell + '</tr>';
        }}).join('') + '</table>';
    }}
    box.innerHTML = '<p style="font-size:12px;color:#888">快照日期：' + esc(pm.date || '') + '。仅平台内部排序，不是播放量，不可跨平台相加或与 QQ 指数混算。</p>' +
      '<h4>网易云音乐</h4>' + rowsHtml('netease', ['popularity', 'comment_total']) +
      '<h4>汽水音乐</h4>' + rowsHtml('qishui', ['count_collected', 'count_comment', 'count_shared']) +
      '<p style="font-size:12px;color:#888">酷狗音乐：暂无公开每日可用指标。</p>';
  }}
  function regEssay(key, it) {{
    var k = norm(key);
    if (!k) return;
    ESSAY[k] = it;
    ESSAY[k.replace(/^the/, '')] = it;   // 冠词差异（The sound of silence ↔ Sound of Silence）
  }}
  function essayFor(name) {{ return ESSAY[norm(name)] || ESSAY[norm(name).replace(/^the/, '')] || null; }}
  if (window.PlayerEmbed && window.PlayerEmbed.setStatusFn) {{
    window.PlayerEmbed.setStatusFn(function (kind, title) {{
      if (!statusEl) return;
      if (kind === 'fail') {{ statusEl.style.display=''; statusEl.textContent = '⚠️ 试听失败：' + (title || '该曲可能为 VIP 或需登录 QQ音乐'); }}
      else if (kind === 'load') {{ statusEl.style.display=''; statusEl.textContent = '⏳ ' + (title || '正在查找可播版本…'); }}
      else if (kind === 'play' && title) {{ statusEl.style.display=''; statusEl.textContent = '🎵 正在试听：' + title; }}
      else if (kind === 'pause') {{ statusEl.style.display=''; statusEl.textContent = '⏸ 已暂停'; }}
    }});
  }}
  function cardHtml(s) {{
    var tags = '';
    if (s.tavern) tags += '<span class="tag tavern">🍷 日木斤深夜小酒馆</span>';
    if (s.album) tags += '<span class="tag album">专辑《' + esc(s.album) + '》</span>';
    if (s.lyric_tags && s.lyric_tags.length) tags += '<span class="tag lyric">歌词</span>';
    if (s.show_count) tags += '<span class="tag live">巡演 ' + s.show_count + ' 场</span>';
    var lyrics = '';
    // 合规：只展示合理引用片段(≤80字) + 关键词标签 + 官方歌词外链，不渲染完整歌词
    if (s.lyric_tags && s.lyric_tags.length) {{
      var fragHtml = '';
      if (s.lyric_frags && s.lyric_frags.length) {{
        var seenFrag = {{}}; var frags = [];
        s.lyric_frags.forEach(function (f) {{
          var t = eva_norm(f.text);
          if (t && !seenFrag[t]) {{ seenFrag[t] = 1; frags.push(f.text); }}
        }});
        fragHtml = '<div class="song-lyrics"><strong>歌词片段：</strong>' +
          frags.map(function (t) {{ return '<span class="lyr-frag">' + esc(t) + '</span>'; }}).join('') + '</div>';
      }}
      var tagHtml = '<div class="song-lyrics lyric-tags"><strong>关键词：</strong>' +
        s.lyric_tags.map(function (t) {{ return '<span class="tag lyric">' + esc(t) + '</span>'; }}).join('') + '</div>';
      var refHtml = s.lyric_ref
        ? '<div class="song-lyrics"><a href="' + esc(s.lyric_ref) + '" target="_blank" rel="noopener nofollow">▶ 查看完整歌词（官方来源）</a></div>'
        : '';
      lyrics = fragHtml + tagHtml + refHtml;
    }}
    var credits = '';
    if (s.credits) {{
      var cp = [];
      if (s.credits.lyricist) cp.push('词：' + s.credits.lyricist);
      if (s.credits.composer) cp.push('曲：' + s.credits.composer);
      if (s.credits.arranger) cp.push('编曲：' + s.credits.arranger);
      if (s.credits.producer) cp.push('制作人：' + s.credits.producer);
      if (s.credits.original) cp.push('原唱：' + s.credits.original);
      if (cp.length) credits = '<div class="song-credits">' + cp.map(esc).join(' · ') + '</div>';
    }}
    var meta = [s.attr, s.release !== '-' ? s.release : ''].filter(Boolean).join(' · ');
    /* 歌迷赏析入口（摘录 + 出处；全文仅本地留存，不上站） */
    var essay = '';
    var eq = essayFor(s.name);
    if (eq) {{
      essay = '<details class="song-essay"><summary>📖 赏析摘录（' + esc(eq.author) + '，全文 ' + eq.chars + ' 字）</summary>' +
        '<blockquote>' + esc(eq.quote) + '</blockquote>' +
        '<div class="song-essay-src">摘自《' + esc(eq.source_title) + '》'
        + (eq.published ? '· ' + esc(eq.published) : '· 歌迷赏析（民间评论）')
        + '；全文仅本地留存，本站不转载</div></details>';
    }}
    /* 多平台试听：有 mid 用 mid（QQ→网易云），无 mid 用歌名（网易云） */
    var play = '<button type="button" class="pe-btn" data-mid="' + esc(s.mid || '') + '" data-title="' + esc(s.name) + '">▶ 试听</button>';
    var pLinks = platformLinksHtml(s);
    return '<div class="song-card" id="song-' + esc(s.name) + '">' +
      '<div class="song-head"><span class="song-name">《' + esc(s.name) + '》</span>' + play + '</div>' +
      (meta ? '<div class="song-meta">' + esc(meta) + tags + '</div>' : '<div class="song-meta">' + tags + '</div>') +
      workDateHtml(s) + pLinks + credits + lyrics + essay + '</div>';
  }}
  function eva_norm(t) {{ return (t || '').replace(/[\\s\\W_]+/g, '').toLowerCase(); }}
  function applyFilter(list) {{
    if (filter === 'playable') return list.filter(function (s) {{ return !!s.mid; }});
    if (filter === 'essay') return list.filter(function (s) {{ return !!essayFor(s.name); }});
    if (filter === 'lyric') return list.filter(function (s) {{ return (s.lyric_tags && s.lyric_tags.length) || (s.lyric_frags && s.lyric_frags.length); }});
    if (filter === 'tavern') return list.filter(function (s) {{ return s.tavern; }});
    return list;
  }}
  function render() {{
    var box = document.getElementById('songList');
    var q = norm(document.getElementById('songSearch').value);
    var list = songs || [];
    if (q) {{
      list = list.filter(function (s) {{
        return norm(s.name).indexOf(q) >= 0 ||
          (s.album || '').indexOf(q) >= 0 ||
          (s.attr || '').indexOf(q) >= 0 ||
          (s.lyric_tags || []).some(function (t) {{ return norm(t).indexOf(q) >= 0; }}) ||
          (s.lyric_frags || []).some(function (f) {{ return norm(f.text).indexOf(q) >= 0; }}) ||
          norm(s.lyric_snippet || '').indexOf(q) >= 0;
      }});
    }}
    list = applyFilter(list);
    /* 可试听置顶 */
    list = list.slice().sort(function (a, b) {{ return (b.mid ? 1 : 0) - (a.mid ? 1 : 0); }});
    if (!list.length) {{ box.innerHTML = '<div class="empty">没有匹配的歌曲</div>'; return; }}
    box.innerHTML = list.map(cardHtml).join('');
    if (window.PlayerEmbed && window.PlayerEmbed.attach) {{
      box.querySelectorAll('.pe-btn').forEach(function (b) {{
        window.PlayerEmbed.attach(b, {{ mid: b.getAttribute('data-mid'), title: b.getAttribute('data-title') }});
      }});
    }}
  }}
  function setFilter(f) {{
    filter = f;
    ['chipAll','chipPlayable','chipLyric','chipTavern','chipEssay'].forEach(function (id) {{
      var el = document.getElementById(id);
      if (el) el.classList.toggle('on', id === ('chip' + f.charAt(0).toUpperCase() + f.slice(1)));
    }});
    render();
  }}
  /* 左侧试听栏：全部歌曲，点击时动态探测 QQ→网易云 */
  function renderSide() {{
    var box = document.getElementById('sideList');
    if (!box || !songs) return;
    box.innerHTML = songs.map(function (s) {{
      return '<button type="button" class="side-item" data-mid="' + esc(s.mid || '') + '" data-title="' + esc(s.name) + '">▶ ' + esc(s.name) + '</button>';
    }}).join('');
    if (window.PlayerEmbed && window.PlayerEmbed.attach) {{
      box.querySelectorAll('.side-item').forEach(function (b) {{
        window.PlayerEmbed.attach(b, {{ mid: b.getAttribute('data-mid'), title: b.getAttribute('data-title') }});
      }});
    }}
  }}
  /* 播放高亮：当前播放的侧栏项/卡片标绿 */
  function highlightPlaying() {{
    var playingMid = window.PlayerEmbed && window.PlayerEmbed.currentMid ? window.PlayerEmbed.currentMid.replace(/^L:/, '') : '';
    document.querySelectorAll('.side-item').forEach(function (b) {{
      var mid = (b.getAttribute('data-mid') || '').replace(/^L:/, '');
      b.classList.toggle('playing', !!playingMid && mid === playingMid);
      b.textContent = (mid === playingMid ? '⏸ ' : '▶ ') + b.textContent.replace(/^[▶⏸] /, '');
    }});
  }}
  setInterval(highlightPlaying, 800);
  /* 展开/收起完整歌词（事件委托） */
  document.getElementById('songList').addEventListener('click', function (e) {{
    var btn = e.target && e.target.closest ? e.target.closest('.lyr-toggle') : null;
    if (!btn) return;
    var card = btn.closest('.song-card');
    if (!card) return;
    var full = card.querySelector('.lyr-full');
    var preview = card.querySelector('.lyr-preview');
    if (full && full.style.display === 'none') {{
      full.style.display = 'block';
      if (preview) preview.style.display = 'none';
      btn.textContent = '▲ 收起歌词';
    }} else if (full) {{
      full.style.display = 'none';
      if (preview) preview.style.display = '';
      btn.textContent = '展开完整歌词';
    }}
  }});
  document.getElementById('chipAll').addEventListener('click', function () {{ setFilter('all'); }});
  document.getElementById('chipPlayable').addEventListener('click', function () {{ setFilter('playable'); }});
  document.getElementById('chipLyric').addEventListener('click', function () {{ setFilter('lyric'); }});
  document.getElementById('chipTavern').addEventListener('click', function () {{ setFilter('tavern'); }});
  document.getElementById('chipEssay').addEventListener('click', function () {{ setFilter('essay'); }});
  /* 加载歌曲库 + 小酒馆音频清单，按歌名合并 mid */
  Promise.all([
    fetch('data/songs_meta.json', {{ cache: 'no-store' }}).then(function (r) {{ return r.json(); }}),
    fetch('data/tavern_audio.json', {{ cache: 'no-store' }}).then(function (r) {{ return r.json(); }}).catch(function () {{ return null; }}),
    fetch('data/essay_quotes.json', {{ cache: 'no-store' }}).then(function (r) {{ return r.json(); }}).catch(function () {{ return null; }}),
    fetch('data/platform_catalog.json', {{ cache: 'no-store' }}).then(function (r) {{ return r.json(); }}).catch(function () {{ return null; }}),
    fetch('data/platform_metrics_latest.json', {{ cache: 'no-store' }}).then(function (r) {{ return r.json(); }}).catch(function () {{ return null; }}),
    optionalWorkDateRows()
  ]).then(function (res) {{
    var j = res[0];
    var t = res[1];
    var eq = res[2];
    var pd = res[3];
    var pm = res[4];
    WORK_DATES = validateWorkDateRows(res[5]);
    if (eq && eq.items) {{
      eq.items.forEach(function (it) {{
        if (!it.song) return;
        regEssay(it.song, it);
        it.song.split(/[+＋]/).forEach(function (p) {{ regEssay(p, it); }});
      }});
    }}
    var songObj = j.songs || {{}};
    Object.keys(songObj).forEach(function (k) {{ if (songObj[k]) songObj[k]._key = k; }});
    var hiddenTitles = {json.dumps(sorted(_excluded),ensure_ascii=True)};
    hiddenTitles.forEach(function(k) {{ delete songObj[k]; }});
    songs = Object.values(songObj);
    var byName = {{}};
    songs.forEach(function (s) {{ if (s.name) byName[norm(s.name)] = s; }});
    var tavern = [];
    if (t && t.items) {{
      t.items.forEach(function (it) {{
        if (hiddenTitles.indexOf(it.name) >= 0) return;
        var key = norm(it.name);
        var exist = byName[key];
        if (exist) {{
          if (!exist.mid && it.mid) exist.mid = it.mid;
          exist.tavern = true;
          exist.tavernEpisode = it.episode;
          if (!exist.album && it.album) exist.album = it.album;
        }} else {{
          tavern.push({{ name: it.name, mid: it.mid, album: it.album || '日木斤深夜小酒馆',
            attr: '小酒馆音频', release: '-', tavern: true, tavernEpisode: it.episode,
            lyrics: [], show_count: 0 }});
        }}
      }});
    }}
    songs = songs.concat(tavern);
    renderPlatformExtras(pd);
    renderPlatformMetrics(pm);
    render();
    renderSide();
  }})
  .catch(function () {{ document.getElementById('songList').innerHTML = '<div class="empty">数据加载失败</div>'; }});
  document.getElementById('songSearch').addEventListener('input', render);
}})();
</script>
</body>
</html>
"""


def main() -> None:
    meta = json.loads(DATA.read_text(encoding="utf-8"))
    OUT.write_text(build_page(meta), encoding="utf-8")
    print(f"[OK] 已生成 -> {OUT}")
    print(f"  歌曲: {meta['song_count']}")


if __name__ == "__main__":
    main()

/* VNext interactions — classic script, no fetch, works directly with data/vnext_data.js loaded first. */
(function () {
  'use strict';
  var D = window.VNEXT || null;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function node(id) { return D && D.pr ? D.pr.nodes.filter(function (n) { return n.id === id; })[0] : null; }
  function relsFrom(id) { return D && D.pr ? D.pr.relations.filter(function (r) { return r.from === id; }) : []; }
  function relsTo(id) { return D && D.pr ? D.pr.relations.filter(function (r) { return r.to === id; }) : []; }
  function source(id) { return D && D.pr ? D.pr.sources.filter(function (s) { return s.id === id; })[0] : null; }

  /* ---------------- header / mobile menu ---------------- */
  var head = $('.site-head');
  if (head && !head.classList.contains('solid')) {
    var onScroll = function () { head.classList.toggle('scrolled', window.scrollY > 24); };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }
  var menuBtn = $('.menu-btn'), mobile = $('#mobileMenu'), lastFocus = null;
  function openMenu() {
    if (!mobile) return;
    lastFocus = document.activeElement;
    mobile.hidden = false;
    document.documentElement.style.overflow = 'hidden';
    if (menuBtn) menuBtn.setAttribute('aria-expanded', 'true');
    var closeBtn = $('.mm-close', mobile);
    if (closeBtn) closeBtn.focus();
  }
  function closeMenu() {
    if (!mobile) return;
    mobile.hidden = true;
    document.documentElement.style.overflow = '';
    if (menuBtn) menuBtn.setAttribute('aria-expanded', 'false');
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  if (menuBtn && mobile) {
    menuBtn.addEventListener('click', openMenu);
    var mmClose = $('.mm-close', mobile);
    if (mmClose) mmClose.addEventListener('click', closeMenu);
    $$('a', mobile).forEach(function (a) { a.addEventListener('click', closeMenu); });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !mobile.hidden) closeMenu();
      if (e.key === 'Tab' && !mobile.hidden) {
        var f = $$('a,button', mobile).filter(function (el) { return el.offsetParent !== null; });
        if (!f.length) return;
        var first = f[0], last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    });
  }

  /* ---------------- home: interactive path ---------------- */
  var pathTabs = $('#pathTabs');
  if (pathTabs && D && D.pr) {
    var pathDefs = [
      {
        key: 'flower', tab: '花儿为什么这样红', label: '从一首歌，走到两个开场',
        work: 'work:花儿为什么这样红',
        shows: ['show:2020-11-14-hangzhou', 'show:2026-08-23-guangzhou'],
        note: '2020 年二巡首场与 2026 年六巡广州，歌单都把《花儿为什么这样红》列在第 1 位。序号按原字段，不能由此认定两个版本相同。',
        links: [['看 G007 作品样板', 'work-g007.html'], ['观众怎么听', 'people.html#audience'], ['打开这首作品的索引', 'works.html#work-flower']]
      },
      {
        key: 'horizon', tab: '跟着你到天边', label: '从一首歌，走到一场首演',
        work: 'work:跟着你到天边',
        shows: ['show:2019-06-07-hangzhou'],
        note: '2019 年 6 月 7 日，一巡从杭州剧院启程；歌单把《跟着你到天边》列在第 4 位。同一场还有一条观众拍摄记录，二者只作为同一场次下的两类材料。',
        links: [['看杭州首场', 'career.html#stop-2019-06-07'], ['看观众记录', 'people.html#audience'], ['打开这首作品的索引', 'works.html#work-horizon']]
      },
      {
        key: 'moscow', tab: '莫斯科郊外的晚上', label: '从一首歌，走到一次合唱',
        work: 'work:莫斯科郊外的晚上',
        shows: ['show:2026-11-16-shenzhen'],
        note: '2026 年 11 月 16 日深圳 CMG 媒体之夜，央视新闻报道王晰与李佳薇合唱亚太歌曲串烧，《莫斯科郊外的晚上》在列。这里只写“参与串烧”，不能写成独唱全曲；场馆待核。',
        links: [['看深圳这一场', 'career.html#other-stages'], ['看媒体怎么说', 'people.html#media'], ['打开这首作品的索引', 'works.html#work-moscow']]
      },
      {
        key: 'chile', tab: '敕勒歌', label: '从一首歌，走到一段合奏',
        work: 'work:敕勒歌',
        shows: ['show:2026-10-09-beijing'],
        note: '北京《沉响与长歌》的整理歌单第六段把《敕勒歌》和《乌兰巴托的夜》列在一起，仍待官方节目单核对；不能据此拆成两首独唱，也不把报道算成对首晚某一曲的专评。',
        links: [['看北京这一场', 'career.html#other-stages'], ['看媒体视角', 'people.html#media'], ['打开这首作品的索引', 'works.html#work-chile']]
      }
    ];
    function showPath(key) {
      var def = pathDefs.filter(function (d) { return d.key === key; })[0] || pathDefs[0];
      $$('.path-tab', pathTabs).forEach(function (b) {
        var on = b.getAttribute('data-key') === def.key;
        b.setAttribute('aria-selected', on ? 'true' : 'false');
        b.tabIndex = on ? 0 : -1;
      });
      var w = node(def.work);
      var showNodes = def.shows.map(node).filter(Boolean);
      var showText = showNodes.map(function (s) { return s.title + '（' + (s.date || '') + '）'; }).join('；');
      var relations = relsTo(def.work).filter(function (r) { return r.type === 'listed_in_setlist' || r.type === 'performed_in_medley' || r.type === 'about_work'; });
      var statusText = relations.map(function (r) {
        var ev = r.evidence_level;
        var map = { setlist: '歌单登记', reported_performance: '公开报道', single: '观众单源' };
        return (map[ev] || ev) + '：' + r.public_summary;
      }).join(' ');
      var html = '<p class="step">从歌到现场 · 只按公开关系连接</p>' +
        '<h3>' + esc(def.label) + '</h3>' +
        '<p>' + esc(def.note) + '</p>' +
        '<dl class="path-facts">' +
        '<div class="path-fact"><dt>作品</dt><dd>' + esc(w ? w.title : def.tab) + ' <span class="muted">· ' + esc(w ? w.uncertainty : '') + '</span></dd></div>' +
        '<div class="path-fact"><dt>相关现场</dt><dd>' + esc(showText || '待补') + '</dd></div>' +
        '<div class="path-fact"><dt>材料性质</dt><dd>' + esc(statusText || '仅目录身份') + '</dd></div>' +
        '</dl><div class="path-links">' + def.links.map(function (l) { return '<a class="btn btn-sm btn-line" href="' + l[1] + '">' + esc(l[0]) + ' <span class="arr">→</span></a>'; }).join('') + '</div>';
      $('#pathPanel').innerHTML = html;
    }
    pathTabs.addEventListener('click', function (e) {
      var b = e.target.closest('.path-tab'); if (!b) return; showPath(b.getAttribute('data-key'));
    });
    pathTabs.addEventListener('keydown', function (e) {
      var tabs = $$('.path-tab', pathTabs); var i = tabs.indexOf(document.activeElement); if (i < 0) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowRight') { e.preventDefault(); tabs[(i + 1) % tabs.length].focus(); tabs[(i + 1) % tabs.length].click(); }
      if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') { e.preventDefault(); tabs[(i - 1 + tabs.length) % tabs.length].focus(); tabs[(i - 1 + tabs.length) % tabs.length].click(); }
    });
    showPath('flower');
  }

  /* ---------------- G007 dossier: relation + sources from validated PR ---------------- */
  var g007Rel = $('#g007RelationList');
  if (g007Rel && D && D.pr) {
    var relIds = ['guide:G007:work', 'setlist:hz20:flower', 'setlist:gz26:flower', 'audience:gz26:about_work', 'audience:gz26:about_show'];
    var relHtml = relIds.map(function (id) {
      var r = D.pr.relations.filter(function (x) { return x.id === id; })[0]; if (!r) return '';
      return '<div class="rel-row"><div class="rel-edge"><span class="rel-from">' + esc(r.from) + '</span><span class="rel-type">' + esc(r.type) + '</span><span>→</span><span class="rel-to">' + esc(r.to) + '</span></div><div class="rel-sum">' + esc(r.public_summary) + ' <span class="muted">· 证据：' + esc(D.pr.evidence_levels[r.evidence_level] || r.evidence_level) + '</span></div></div>';
    }).join('');
    g007Rel.innerHTML = relHtml;
  }
  var g007Src = $('#g007SourceList');
  if (g007Src && D && D.pr) {
    var ids = ['guide', 'review-count', 'flower', 'hz20-list', 'gz26-list', 'gz26-held', 'gz26-audience', 'strict'];
    g007Src.innerHTML = ids.map(function (id) {
      var s = D.pr.sources.filter(function (x) { return x.id === id; })[0]; if (!s) return '';
      var ptr = s.pointer ? '<span class="src-pointer">data: ' + esc((s.data_url || '').replace('https://wx409.github.io/', '')) + ' · pointer ' + esc(s.pointer) + ' · fields: ' + esc((s.fields || []).join(', ')) + '</span>' : '<span class="src-pointer">页面定位：' + esc((s.fields || []).join(', ')) + '</span>';
      var url = s.original_url || s.url;
      return '<div class="source-item"><span class="src-id">' + esc(s.id) + '</span><span class="src-link"><a href="' + esc(url) + '" target="_blank" rel="noopener noreferrer">' + esc(url) + ' ↗</a></span>' + ptr + '</div>';
    }).join('');
  }

  /* ---------------- career: milestones, phases, full tour exhibition ---------------- */
  var msRoot = $('#milestoneList');
  if (msRoot && D && D.pr) {
    var milestones = D.pr.nodes.filter(function (n) { return n.type === 'milestone'; });
    milestones.sort(function (a, b) { return String(a.date || '').localeCompare(String(b.date || '')); });
    msRoot.innerHTML = milestones.map(function (n) {
      var y = n.date || '待补'; var precision = n.date_precision === 'year' ? '年' : n.date_precision === 'month' ? '月' : n.date_precision === 'day' ? '日' : '';
      return '<div class="tl-item" id="ms-' + esc(n.id.split(':')[1]) + '"><div class="tl-date">' + esc(y) + '<small>' + esc(precision || '生涯记录') + '</small></div><div><h3>' + esc(n.title) + '</h3><p>' + esc(n.public_summary) + '</p><div class="tl-tags"><span class="tag tag-red">' + esc(D.pr.evidence_levels[n.evidence_level] || n.evidence_level) + '</span><span class="muted small">' + esc(n.uncertainty) + '</span></div></div></div>';
    }).join('');
  }
  var phaseRoot = $('#phaseGrid');
  if (phaseRoot && D && D.pr) {
    var phases = D.pr.nodes.filter(function (n) { return n.type === 'phase'; });
    phaseRoot.innerHTML = phases.map(function (p) {
      var linked = relsFrom(p.id).filter(function (r) { return r.type === 'contains_milestone'; }).map(function (r) { var m = node(r.to); return m ? m.title : r.to; });
      return '<div class="phase-card"><div class="pc-top">阅读主题 · 可交叠</div><h3>' + esc(p.title) + '</h3><p>' + esc(p.public_summary) + '</p><p class="small" style="margin-top:8px">收在下面的节点：' + esc(linked.join(' / ')) + '</p></div>';
    }).join('');
  }
  var tourRoot = $('#tourGroups');
  // Progressive enhancement: static exhibition must never be overwritten.
  if (tourRoot && tourRoot.hasAttribute('data-static-tours')) {
    $$('[data-expand-songs]', tourRoot).forEach(function (button) {
      button.hidden = false;
      button.addEventListener('click', function () {
        var group = button.closest('.tour-group');
        var details = $$('.career-song-detail', group);
        var expand = details.some(function (item) { return !item.open; });
        details.forEach(function (item) { item.open = expand; });
        button.textContent = expand ? '收起本组全部歌单' : '展开本组全部歌单';
      });
    });
  } else if (tourRoot && D && D.tours) {
    var td = D.tours, sm = td.summary;
    var summaryEl = $('#tourSummary'), controls = $('#tourControls');
    if (summaryEl) {
      summaryEl.innerHTML = '<span>有歌单记录 <strong>' + sm.shows_all + '</strong> 场</span><span>六轮个人巡演 <strong>' + sm.tour + '</strong> 场</span><span>签唱会 <strong>' + sm.signing + '</strong> 场</span><span>其他有歌单演出 <strong>' + sm.other + '</strong> 场</span><span><strong>' + sm.cities + '</strong> 城</span><span>巡次拆分：' + Object.keys(sm.tour_split).map(function (k) { return k + ' ' + sm.tour_split[k]; }).join(' · ') + '</span>';
    }
    var tourBtns = [{ key: 'all', label: '全部 · ' + sm.shows_all + ' 场' }, { key: 'tour', label: '六轮巡演 · ' + sm.tour + ' 场' }];
    td.groups.filter(function (g) { return g.type === 'tour'; }).forEach(function (g) {
      tourBtns.push({ key: g.key, label: g.key + ' · ' + g.count + ' 场' + (g.status === '进行中' ? ' · 进行中' : '') });
    });
    td.groups.filter(function (g) { return g.type !== 'tour'; }).forEach(function (g) { tourBtns.push({ key: g.key, label: g.title + ' · ' + g.count + ' 场' }); });
    if (controls) {
      controls.innerHTML = tourBtns.map(function (b, i) { return '<button type="button" class="filter-btn" data-tour-filter="' + esc(b.key) + '" aria-pressed="' + (i === 0 ? 'true' : 'false') + '">' + esc(b.label) + '</button>'; }).join('');
    }
    var lvlMap = { official: '官方', official_external: '官方外链', verified: '已核', archive_index: '索引', single: '单源' };
    function tourLinksHtml(links) {
      if (!links || !links.length) return '<div class="ts-empty">暂无已核公开外链 · 以歌单登记为准，不猜链接</div>';
      return '<div class="ts-links">' + links.map(function (l) {
        return '<a href="' + esc(l.url) + '" target="_blank" rel="noopener noreferrer"><span class="lvl">' + esc(lvlMap[l.level] || l.level) + '</span>' + esc(l.platform) + ' · ' + esc(l.title) + ' ↗</a>';
      }).join('') + '</div>';
    }
    function renderTourGroups(filter) {
      tourRoot.innerHTML = td.groups.filter(function (g) {
        if (filter === 'all') return true;
        if (filter === 'tour') return g.type === 'tour';
        return g.key === filter;
      }).map(function (g) {
        var badge = g.status === '进行中' ? 'tag tag-red' : 'tag';
        var stops = g.shows.map(function (s) {
          var songs = s.songs.map(function (x, i) { return '<li><span class="so">' + esc(String((x.order == null || x.order === 0) ? '待核' : x.order)) + '</span><span><span class="sn">' + esc(x.title) + '</span>' + (x.note ? ' <span class="snote">· ' + esc(x.note) + '</span>' : '') + '</span></li>'; }).join('');
          return '<article class="tour-stop" id="stop-' + esc(s.date) + '"><div class="ts-main"><span class="ts-date">' + esc(s.date) + '</span><span class="ts-city">' + esc(s.city) + (s.note ? ' · ' + esc(s.note) : '') + '</span><span class="ts-venue">' + esc(s.venue) + '</span><span class="ts-meta">' + s.song_count + ' 条 · ' + (s.first_listed_status === '首曲待核' ? '首曲待核 · ' : '') + '歌单首条《' + esc(s.first_listed) + '》</span></div>' + tourLinksHtml(s.links) + '<details><summary>本场歌单（' + s.song_count + ' 条） · 末条《' + esc(s.last_listed) + '》</summary><ol class="song-list">' + songs + '</ol></details></article>';
        }).join('');
        return '<section class="tour-group" id="tour-' + esc(g.key) + '" data-group="' + esc(g.key) + '" data-type="' + esc(g.type) + '"><div class="tour-head"><div class="th-top"><span class="' + badge + '">' + esc(g.status) + '</span><span class="th-dates">' + esc(g.date_start) + ' → ' + esc(g.date_end) + '</span></div><h3>' + esc(g.title) + '</h3><div class="tour-stats"><span><b>' + g.count + '</b> 场</span><span><b>' + g.city_count + '</b> 城</span><span>主题：<b>' + esc(g.theme) + '</b></span></div><p class="th-note">' + esc(g.status_note) + '</p></div><div class="tour-stop-list">' + stops + '</div></section>';
      }).join('');
    }
    if (controls) {
      controls.addEventListener('click', function (e) {
        var b = e.target.closest('[data-tour-filter]'); if (!b) return;
        $$('[data-tour-filter]', controls).forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        renderTourGroups(b.getAttribute('data-tour-filter'));
      });
    }
    renderTourGroups('all');
  }
  var otherRoot = $('#otherStages');
  if (otherRoot && D && D.tours && D.tours.otherStages) {
    otherRoot.innerHTML = D.tours.otherStages.map(function (s) {
      return '<article class="other-stage"><div class="badges"><span class="tag tag-gold">其他演出 · 非六巡</span><span class="tag">' + (s.url ? '官方外链' : '公开资料') + '</span></div><h3>' + esc(s.date) + ' · ' + esc(s.title) + '</h3><p>' + esc(s.note) + '</p><p>' + esc(s.platform) + (s.title_online ? ' · ' + esc(s.title_online) : '') + '</p>' + (s.url ? '<p><a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">查看官方原帖（仅外链，不搬运演出照）↗</a></p>' : '<p class="small">外链待补；仅保留公开报道线索。</p>') + '<p class="small">' + esc(s.permission) + (s.verified_at ? ' 外链核对：' + esc(s.verified_at) + ' HTTP 200；' : ' ') + '与六巡分开，不计入场次。</p></article>';
    }).join('');
  }

  /* ---------------- search ---------------- */
  var searchForm = $('#searchForm');
  if (searchForm && D && D.pr) {
    var items = [];
    var workAnchors = { 'work:花儿为什么这样红': 'work-g007.html', 'work:跟着你到天边': 'works.html#work-horizon', 'work:莫斯科郊外的晚上': 'works.html#work-moscow', 'work:敕勒歌': 'works.html#work-chile' };
    var curatedSongs = { '花儿为什么这样红': 'work-g007.html', '跟着你到天边': 'works.html#work-horizon', '莫斯科郊外的晚上': 'works.html#work-moscow', '敕勒歌': 'works.html#work-chile', '是你': 'works.html#shi-ni', 'Come to Me': 'works.html#come-to-me' };
    D.pr.nodes.forEach(function (n) {
      var cat = '', link = '';
      if (n.type === 'work') { cat = '作品'; link = workAnchors[n.id] || 'works.html'; }
      else if (n.type === 'milestone') { cat = '年表'; link = 'career.html#milestones'; }
      else if (n.type === 'performance') { cat = '舞台'; link = 'career.html#tours'; }
      else if (n.type === 'guide') { cat = '听赏'; link = 'work-g007.html'; }
      else if (n.type === 'reception') { cat = n.source_type === 'press' ? '媒体' : '观众'; link = n.source_type === 'press' ? 'people.html#media' : 'people.html#audience'; }
      if (!cat) return;
      items.push({ cat: cat, type: n.type, title: n.title, text: [n.public_summary, n.uncertainty, n.date, n.notice_date, D.pr.evidence_levels[n.evidence_level] || ''].filter(Boolean).join(' '), link: link, badge: n.evidence_level });
    });
    if (D.tours) {
      D.tours.groups.forEach(function (g) {
        items.push({ cat: '舞台', type: 'tour', title: g.title + '（' + g.date_start + ' → ' + g.date_end + '）', text: [g.status, g.status_note, g.theme, g.cities.join(' '), '共 ' + g.count + ' 场', '巡次 ' + g.key].join(' '), link: 'career.html#tour-' + g.key, badge: g.status === '进行中' ? '进行中' : 'setlist' });
        g.shows.forEach(function (s) {
          var songsText = s.songs.map(function (x) { return x.title; }).join(' ');
          items.push({ cat: '舞台', type: 'show', title: s.date + ' · ' + s.city + ' · ' + s.venue, text: [g.key, g.title, s.note, s.theme, s.song_count + ' 条', s.first_listed_status, '歌单首条 ' + s.first_listed, '末条 ' + s.last_listed, songsText].join(' '), link: 'career.html#stop-' + s.date, badge: 'setlist' });
        });
      });
      (D.tours.otherStages || []).forEach(function (s) {
        items.push({ cat: '舞台', type: 'other_stage', title: s.date + ' · ' + s.title, text: ['其他演出 非六巡', s.platform, s.note, s.title_online].join(' '), link: s.url, badge: 'other', external: true });
      });
    }
    if (D.catalog) {
      D.catalog.songs.forEach(function (s) {
        if (!s.name) return;
        if (curatedSongs[s.name] && ['花儿为什么这样红', '跟着你到天边', '莫斯科郊外的晚上', '敕勒歌'].indexOf(s.name) >= 0) return;
        var link = curatedSongs[s.name] || 'https://wx409.github.io/songs.html';
        var liveText = (s.live || []).map(function (x) { return x[0] + ' ' + x[1] + ' ' + x[2]; }).join(' ');
        items.push({ cat: '作品', type: 'song', title: s.name, text: [s.album, s.release, s.attr, (s.show_count || 0) + ' 场歌单记录', liveText, '完整曲库'].join(' '), link: link, badge: 'catalog', external: !curatedSongs[s.name] });
      });
      D.catalog.timeline.forEach(function (e) {
        items.push({ cat: '年表', type: 'event', title: e.date + ' · ' + e.title, text: [e.type, e.stage, e.source, e.date].join(' '), link: 'career.html#milestones', badge: 'registry' });
      });
      D.catalog.quotes.forEach(function (q) {
        var c = q.evidence_level === '权威点评' ? '专业' : q.evidence_level === '媒体' ? '媒体' : '其他';
        items.push({ cat: c, type: 'quote', title: q.source, text: [q.text, q.context, q.theme, q.evidence_level, q.date].join(' '), link: c === '专业' ? 'people.html#professional' : c === '媒体' ? 'people.html#media' : 'people.html#audience', badge: q.evidence_level || '引语' });
      });
      (D.catalog.press || []).forEach(function (p) {
        items.push({ cat: '媒体', type: 'press', title: p.media + ' · ' + p.title, text: [(p.quotes || []).join(' '), p.related_conclusion, p.date, p.reporter].join(' '), link: 'people.html#media', badge: '媒体' });
      });
    }
    D.listen.items.forEach(function (g) {
      if (g.id === 'G007') return; // already from PR guide node
      items.push({ cat: '听赏', type: 'guide', title: g.id + ' · ' + g.song, text: [g.prompt, g.public_label, g.source_type, g.playback_note].filter(Boolean).join(' '), link: 'works.html#listen', badge: g.level || 'L1' });
    });
    var topicData = (D && D.topics) || window.VNEXT_TOPICS || null;
    if (topicData && topicData.topics) {
      topicData.topics.forEach(function (t) {
        var parts = [];
        (t.sections || []).forEach(function (s) {
          parts.push(s.heading);
          (s.paragraphs || []).forEach(function (p) { parts.push(p.text); });
        });
        items.push({ cat: '专题', type: 'topic', title: t.title, text: [t.question, t.summary, t.lead, parts.join(' ')].filter(Boolean).join(' '), link: 'topics/' + t.id + '.html', badge: '音乐专题' });
      });
    }
    var input = $('#searchInput'), root = $('#searchResults'), statusEl = $('#searchStatus'), chipsRoot = $('#searchChips'), filterRoot = $('#searchFilters');
    var state = { q: '', cat: '全部' };
    var cats = ['全部', '作品', '舞台', '年表', '观众', '媒体', '专业', '听赏', '专题', '其他'];
    var EV_CN = { catalog: '曲目目录', registry: '年表登记', completed_record: '档案明载已举办', reported_performance: '公开报道', setlist: '歌单登记', single: '观众单源', media: '媒体视角', L1: 'L1 选题参考', editorial: '编辑分组', other: '其他演出', '进行中': '进行中' };
    function norm(s) { return String(s || '').toLowerCase(); }
    function highlight(text, terms) {
      var s = esc(text);
      if (!terms.length) return s;
      try {
        var re = new RegExp('(' + terms.map(function (t) { return t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')', 'gi');
        return s.replace(re, '<mark>$1</mark>');
      } catch (e) { return s; }
    }
    function renderChips() {
      chipsRoot.innerHTML = '<span>试试：</span>' + ['花儿为什么这样红', '六巡', '2026 广州', '重游往昔', '微光之名', '哑光', '音乐专题', '古诗词', '低音', '新华网', '姚峰', '收官'].map(function (q) { return '<button type="button" class="chip" data-q="' + esc(q) + '">' + esc(q) + '</button>'; }).join('');
      filterRoot.innerHTML = cats.map(function (c) { return '<button type="button" class="filter-btn" data-cat="' + esc(c) + '" aria-pressed="' + (c === state.cat ? 'true' : 'false') + '">' + esc(c) + '</button>'; }).join('');
    }
    function render() {
      var q = state.q.trim(); var terms = q ? q.split(/\s+/).filter(Boolean).map(norm) : [];
      var groups = q ? q.split('|').map(function (g) { return g.trim().split(/\s+/).filter(Boolean).map(norm); }).filter(function (g) { return g.length; }) : [];
      var out = items.filter(function (it) {
        if (state.cat !== '全部' && it.cat !== state.cat) return false;
        if (!groups.length) return true;
        var hay = norm([it.title, it.text, it.cat, it.badge].join(' '));
        return groups.some(function (g) { return g.every(function (t) { return hay.indexOf(t) >= 0; }); });
      });
      statusEl.textContent = q ? ('找到 ' + out.length + ' 条公开材料' + (state.cat !== '全部' ? ' · 限「' + state.cat + '」' : '') + ' · 排序只作阅读顺序') : ('共收录 ' + items.filter(function (it) { return state.cat === '全部' || it.cat === state.cat; }).length + ' 条可检索公开条目；输入关键词，空格表示同时包含，竖线 | 表示任选。');
      if (!out.length) {
        var mc = (D && D.meta && D.meta.counts) ? D.meta.counts : {}; root.innerHTML = '<div class="result-empty">没有找到匹配项。试着缩短关键词、换一种写法，或清空分类。这里检索的是新版公开索引（' + (mc.songs || '全部') + ' 首作品目录、' + (mc.shows_all || '全部') + ' 场歌单、' + (mc.timeline || '全部') + ' 条年表、来源与听赏线索），不是全站全文库。</div>';
        return;
      }
      var limit = 80;
      root.innerHTML = out.slice(0, limit).map(function (it) {
        return '<a class="result-item" href="' + esc(it.link) + '"' + (it.external ? ' target="_blank" rel="noopener noreferrer"' : '') + '><span class="ri-meta"><span>' + esc(it.cat) + '</span><span class="tag">' + esc(EV_CN[it.badge] || it.badge) + '</span></span><h2>' + highlight(it.title, terms) + '</h2><p>' + highlight(it.text, terms) + '</p></a>';
      }).join('') + (out.length > limit ? '<div class="search-status">只显示前 ' + limit + ' 条，请加关键词缩小范围。</div>' : '');
    }
    function syncUrl() {
      try {
        var p = new URLSearchParams(); if (state.q) p.set('q', state.q); if (state.cat !== '全部') p.set('cat', state.cat);
        var qs = p.toString(); history.replaceState(null, '', qs ? ('?' + qs) : location.pathname);
      } catch (e) {}
    }
    chipsRoot.addEventListener('click', function (e) { var b = e.target.closest('[data-q]'); if (!b) return; input.value = b.getAttribute('data-q'); state.q = input.value; syncUrl(); render(); });
    filterRoot.addEventListener('click', function (e) { var b = e.target.closest('[data-cat]'); if (!b) return; state.cat = b.getAttribute('data-cat'); $$('[data-cat]', filterRoot).forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); }); syncUrl(); render(); });
    input.addEventListener('input', function () { state.q = input.value; syncUrl(); render(); });
    searchForm.addEventListener('submit', function (e) { e.preventDefault(); state.q = input.value; syncUrl(); render(); input.focus(); });
    document.addEventListener('keydown', function (e) {
      if (e.key === '/' && document.activeElement !== input && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); input.focus(); }
    });
    // read q/cat from URL
    try {
      var sp = new URLSearchParams(location.search);
      if (sp.get('q')) { input.value = sp.get('q'); state.q = sp.get('q'); }
      if (sp.get('cat') && cats.indexOf(sp.get('cat')) >= 0) state.cat = sp.get('cat');
    } catch (e) {}
    renderChips(); render();
  }
})();

/* 首页：统计、继续学习、标准法规更新速览、三段课程目录、全文搜索（data/search.js 用到时才加载）。 */
(() => {
  const { $, h, mmss, store, lawCard } = window.JY;
  const C = window.CATALOG, U = window.UPDATES || [];
  const progress = store.get('progress', {});
  const TRACKS = [
    ['law', '法律法规体系', '食品法律法规的地位、我国的法律体系、食品安全法，以及国外和国际食品法规。'],
    ['standard', '标准化与食品标准', '标准化原理、食品标准体系、食品安全国家标准，以及标准怎样制定。'],
    ['supervision', '分领域监督管理', '应急与召回、许可、保健食品、农产品、包装材料、进出口、餐饮和风险分析。'],
  ];
  const pct = (id) => { const p = progress[id], c = C.find((x) => x.id === id); if (!p) return 0; const n = c.sections.length; return n ? Math.round(100 * p.seen.length / n) : 0; };

  const total = C.reduce((a, c) => a + c.duration, 0);
  const lines = C.reduce((a, c) => a + c.lines, 0);
  $('#stats').append(
    h('div', {}, h('b', {}, String(C.length)), '堂整课'),
    h('div', {}, h('b', {}, (total / 3600).toFixed(1) + ' 小时'), '视频'),
    h('div', {}, h('b', {}, String(U.length)), '条标准法规更新'),
    h('div', {}, h('b', {}, String(C.reduce((a, c) => a + c.questions, 0))), '道练习题'));

  const last = store.get('last', null);
  if (last && C.find((c) => c.id === last.id)) {
    const c = C.find((x) => x.id === last.id);
    $('#continue').append(h('div', { class: 'card continue' },
      h('div', {}, h('span', { class: 'eyebrow' }, '继续学习'), h('div', { style: 'font:700 18px var(--serif)' }, `${c.id} ${c.title}`)),
      h('div', { class: 'bar' }, h('div', { class: 'progress' }, h('i', { style: `width:${Math.min(100, 100 * last.t / c.duration)}%` })), h('small', { class: 'muted' }, `上次看到 ${mmss(last.t)} / ${mmss(c.duration)}`)),
      h('a', { class: 'btn primary', href: `${c.id}/#t=${Math.floor(last.t)}` }, '接着看 ▶')));
  }

  // 更新速览：优先展示已核实的替代/修订/新发布
  $('#upd-count').textContent = U.length;
  const rank = { 替代: 0, 新发布: 1, 修订: 2, 废止: 3, 更名: 4 };
  const byLesson = new Map();
  U.filter((u) => u.verified !== false && u.status !== '更名' && u.old).sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9))
    .forEach((u) => { if (!byLesson.has(u.lesson)) byLesson.set(u.lesson, u); });
  [...byLesson.values()].slice(0, 8)
    .forEach((u) => $('#upd-strip').append(h('a', { href: `${u.lesson}/#s=${u.sec + 1}`, style: 'text-decoration:none;color:inherit' }, lawCard({ ...u, note: `${u.lesson} ${u.lessonTitle}` }))));

  TRACKS.forEach(([key, name, desc], i) => {
    const list = C.filter((c) => c.track === key);
    if (!list.length) return;
    $('#lessons').append(h('section', { class: 'track' },
      h('div', { class: 'track-head' }, h('span', { class: 'num' }, `0${i + 1}`), h('h2', {}, name), h('span', { class: 'muted', style: 'font-size:14.5px' }, desc)),
      h('div', { class: 'grid' }, list.map((c) => h('a', { class: 'card lesson-card featured', href: `${c.id}/` },
        h('div', { class: 'top' }, h('span', {}, `${c.id} · ${c.chapter}`), c.updates ? h('span', { class: 'chip amber' }, `${c.updates} 项更新`) : null),
        h('h3', {}, c.title),
        h('p', {}, c.summary),
        h('div', { class: 'foot' }, h('span', {}, `${Math.round(c.duration / 60)} 分钟`), h('div', { class: 'progress' }, h('i', { style: `width:${pct(c.id)}%` })),
          progress[c.id]?.quiz != null ? h('span', {}, `小测 ${Math.round(progress[c.id].quiz * 100)}%`) : null))))));
  });
  $('#lessons').id = 'lessons';

  // ---------- 全文搜索 ----------
  const q = $('#q'), res = $('#results');
  let S = null;
  const load = () => S ? Promise.resolve() : new Promise((ok) => { const s = document.createElement('script'); s.src = 'data/search.js?v=' + (window.V || 1); s.onload = () => { S = window.SEARCH; ok(); }; document.head.append(s); });
  ['食品安全法', 'GB 2760', '召回', '生产许可', '保健食品', '风险评估', '标签', '进口食品'].forEach((w) => $('#tips').append(h('button', { onclick: () => { q.value = w; run(); } }, w)));
  q.addEventListener('focus', load);
  let timer; q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 120); });
  async function run() {
    const w = q.value.trim();
    if (!w) { res.replaceChildren(); return; }
    await load();
    const hits = S.filter((r) => r[3].includes(w));
    const esc = (s) => s.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);
    res.replaceChildren(h('p', { class: 'muted', style: 'font-size:13px;margin:4px 10px' }, hits.length ? `${hits.length} 句提到“${w}”${hits.length > 60 ? '，显示前 60 句' : ''}` : `没有找到“${w}”。换个说法试试。`),
      ...hits.slice(0, 60).map(([id, , t, zh]) => {
        const c = C.find((x) => x.id === id);
        return h('a', { class: 'result', href: `${id}/#t=${Math.max(0, Math.floor(t))}` },
          h('small', {}, `${id} ${c.title} · ${mmss(t)}`), h('span', { html: esc(zh).split(esc(w)).join(`<mark>${esc(w)}</mark>`) }));
      }));
  }
})();

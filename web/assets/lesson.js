/* 课程页：视频 + 逐句讲稿同步 + 小节讲义 + 互动练习 + 标准法规更新 + 小测 + 课后习题。数据在 data/LNN.js（pipeline/build_lesson.py 生成）。 */
(() => {
  const L = window.LESSON;
  const { $, h, md, mmss, store } = window.JY;

  document.title = `${L.id} ${L.title} · 食品标准与法规`;
  const sceneMap = Object.fromEntries(L.scenes.map((s) => [s.name, s]));
  const sections = L.sections.map((sec, i) => {
    const sc = sec.scenes.map((n) => sceneMap[n]);
    return { ...sec, i, start: sc[0].start, sentences: sc.flatMap((s) => s.sentences) };
  });
  sections.forEach((s, i) => { s.end = i + 1 < sections.length ? sections[i + 1].start : L.duration; });
  const allLines = sections.flatMap((s) => s.sentences.map((x) => ({ ...x, sec: s.i })));

  // ---------- 骨架 ----------
  const root = $('#app');
  root.append(
    h('section', { class: 'wrap lesson-hero' },
      h('div', {},
        h('a', { href: '../', class: 'chip' }, '← 课程目录'), ' ',
        h('span', { class: 'eyebrow' }, `${L.id} · ${L.chapter}`),
        h('h1', {}, L.title),
        h('p', { class: 'summary' }, L.summary),
        h('p', { class: 'muted', style: 'font-size:14px;margin:8px 0 0' },
          `整课视频 ${Math.round(L.duration / 60)} 分钟 · ${sections.length} 个小节 · ${allLines.length} 句讲稿`)),
      L.objectives ? h('div', { class: 'card goals' }, h('h2', {}, '学完这一课，你能'), h('ol', {}, L.objectives.map((o) => h('li', { html: md(o) })))) : null),
    h('nav', { class: 'secnav', 'aria-label': '小节' }, h('div', { class: 'wrap', id: 'secnav' })),
    h('div', { class: 'wrap stage' },
      h('div', { class: 'player' },
        h('div', { class: 'player-box' },
          h('video', { id: 'video', controls: true, preload: 'metadata', playsinline: true, src: '../' + L.video },
            h('track', { kind: 'subtitles', srclang: 'zh', label: '中文', src: '../' + L.zh }),
            h('track', { kind: 'subtitles', srclang: 'en', label: 'English', src: '../' + L.en }))),
        h('div', { class: 'player-tools' },
          h('button', { class: 'toggle', id: 'ask-toggle', 'aria-pressed': 'false', title: '讲到提问时自动暂停，先写下你的想法' }, '⏸ 提问暂停'),
          h('button', { class: 'toggle', id: 'en-toggle', 'aria-pressed': 'false' }, '中 / EN 讲稿'),
          h('button', { class: 'toggle', id: 'follow-toggle', 'aria-pressed': 'true', title: '讲义跟着视频滚动' }, '↕ 讲义跟随'),
          h('span', { class: 'time', id: 'time' }, '0:00')),
        h('div', { class: 'card transcript', id: 'transcript', 'aria-label': '逐句讲稿，点击跳转' })),
      h('div', { id: 'notes' })),
  );
  const video = $('#video');
  const notes = $('#notes');
  const secnav = $('#secnav');

  // ---------- 讲稿 ----------
  const tr = $('#transcript');
  const lineEls = [];
  for (const s of sections) {
    tr.append(h('h4', {}, s.title));
    for (const x of s.sentences) {
      const el = h('button', { class: 'line' + (x.ask ? ' ask' : ''), onclick: () => seek(x.t, true) },
        h('span', { class: 'ts' }, mmss(x.t)), x.zh, h('span', { class: 'en', hidden: true }, x.en));
      lineEls.push(el); tr.append(el);
    }
  }

  // ---------- 小节 ----------
  const progress = store.get('progress', {});
  const mine = progress[L.id] ||= { seen: [], quiz: null };
  const secEls = [];
  for (const s of sections) {
    secnav.append(h('button', { onclick: () => goSection(s.i, true), class: mine.seen.includes(s.i) ? 'done' : '' }, `${s.i + 1}. ${s.title.replace(/^第.节 /, '')}`));
    const card = h('article', { class: 'card section', id: `s${s.i + 1}` },
      h('div', { class: 'section-head' },
        h('div', {}, h('div', { class: 'eyebrow' }, `${String(s.i + 1).padStart(2, '0')} · ${mmss(s.start)}–${mmss(s.end)}`), h('h2', {}, s.title)),
        h('button', { class: 'btn small play', onclick: () => seek(s.start, true) }, '▶ 看这段')));
    if (s.points) card.append(h('ul', { class: 'points' }, s.points.map((p) => h('li', { html: md(p) }))));
    else card.append(h('ul', { class: 'points' }, s.sentences.map((x) => h('li', {}, x.zh))));
    if (s.timeline) card.append(block('时间线', h('ol', { class: 'timeline' }, s.timeline.map((t) => h('li', {}, h('b', {}, t.year), t.text)))));
    if (s.laws) card.append(block('教材第三版 → 现行规定', h('div', { class: 'laws' }, s.laws.map(lawCard))));
    if (s.flow) card.append(block(s.flow.title, flow(s.flow.steps)));
    for (const id of s.demos || []) {
      const spec = L.demos?.[id];
      const make = spec && window.DEMOS?.[spec.type];
      if (make) card.append(h('div', { class: 'block' }, make(spec, { seek })));
    }
    if (s.terms) card.append(block('术语卡（点一下翻面）', h('div', { class: 'terms' }, s.terms.map(termCard))));
    if (s.check) card.append(block('随堂一问', checkCard(s.check)));
    if (s.points) card.append(h('details', { class: 'sec-tr' }, h('summary', {}, `逐句讲稿（${s.sentences.length} 句，点一句跳到那里）`),
      s.sentences.map((x) => h('button', { class: 'line' + (x.ask ? ' ask' : ''), onclick: () => seek(x.t, true) }, h('span', { class: 'ts' }, mmss(x.t)), x.zh))));
    notes.append(card); secEls.push(card);
  }
  if (!L.authored) notes.prepend(h('div', { class: 'notice' }, '这一课的讲义要点和互动还在整理，先放出逐句讲稿：点任意一句，视频跳到那里。'));

  // ---------- 课末 ----------
  const asks = allLines.filter((x) => x.ask);
  const final = h('section', { class: 'card final', id: 'final' }, h('span', { class: 'eyebrow' }, '课末'), h('h2', {}, '综合小测'));
  if (L.quiz) {
    let right = 0, answered = 0;
    const scoreEl = h('p', { class: 'muted' }, `共 ${L.quiz.length} 题，选完立即看解析。`);
    final.append(scoreEl);
    for (const q of L.quiz) final.append(h('div', { class: 'quiz-q' }, checkCard(q, (ok) => {
      answered++; if (ok) right++;
      scoreEl.textContent = `已答 ${answered} / ${L.quiz.length}，答对 ${right} 题。`;
      if (answered === L.quiz.length) { mine.quiz = right / L.quiz.length; save(); }
    })));
  }
  if (asks.length) final.append(h('div', { class: 'think' }, h('b', {}, '课后思考'), h('ul', {}, asks.map((x) => h('li', {}, x.zh, ' ', h('a', { href: '#', onclick: (e) => { e.preventDefault(); seek(x.t, true); } }, `（${mmss(x.t)}）`))))));
  if (L.quiz || asks.length) notes.append(final);
  if (L.exercises?.length) {
    const ex = h('section', { class: 'card final', id: 'exercises' }, h('span', { class: 'eyebrow' }, '课后'), h('h2', {}, '教材思考题与参考要点'),
      h('p', { class: 'muted' }, '先自己作答，再展开参考要点。参考要点已按现行标准法规更新。'));
    L.exercises.forEach((x, i) => ex.append(h('details', { class: 'exercise' },
      h('summary', {}, h('span', { class: 'chip' }, x.kind || '简答'), ' ', h('span', { html: md(`${i + 1}. ${x.q}`) })),
      h('ol', {}, (Array.isArray(x.answer) ? x.answer : [x.answer]).map((a) => h('li', { html: md(a) }))))));
    notes.append(ex);
  }

  // ---------- 小部件 ----------
  function block(title, body) { return h('div', { class: 'block' }, h('h3', {}, title), body); }
  function lawCard(l) { return window.JY.lawCard(l); }
  function termCard(t) {
    const b = h('button', { class: 'term', onclick: () => b.classList.toggle('flip') },
      h('div', { class: 'in' }, h('div', { class: 'f' }, t.term, h('small', {}, '点我看定义')), h('div', { class: 'b' }, t.def)));
    return b;
  }
  function flow(steps) {
    const detail = h('div', { class: 'flow-detail' }, '点每一步看要做什么。');
    const bar = h('div', { class: 'flow' });
    steps.forEach((st, i) => bar.append(h('button', {
      onclick: (e) => { bar.querySelectorAll('button').forEach((b) => b.classList.remove('on')); e.currentTarget.classList.add('on'); detail.textContent = `${i + 1}. ${st.label}：${st.detail}`; },
    }, st.label)));
    return h('div', {}, bar, detail);
  }
  function checkCard(c, onDone) {
    const why = h('div', { class: 'why', hidden: true });
    const opts = h('div', { class: 'opts' });
    c.options.forEach((o, i) => opts.append(h('button', {
      class: 'opt', html: md(o),
      onclick: () => {
        const ok = i === c.answer;
        opts.querySelectorAll('button').forEach((b, j) => { b.disabled = true; if (j === c.answer) b.classList.add('right'); });
        if (!ok) opts.children[i].classList.add('wrong');
        why.hidden = false; why.className = 'why ' + (ok ? 'good' : 'bad'); why.innerHTML = md(c.why);
        onDone?.(ok);
      },
    })));
    return h('div', { class: 'check' }, h('p', { html: md(c.q) }), opts, why);
  }

  // ---------- 视频同步 ----------
  let follow = true, askPause = false, curLine = -1, curSec = -1, pausedAt = new Set();
  function seek(t, play) {
    if (video.readyState === 0) video.addEventListener('loadedmetadata', () => { video.currentTime = t; }, { once: true });
    else video.currentTime = t;
    if (play) video.play().catch(() => {});
    if (matchMedia('(max-width: 900px)').matches) window.scrollTo({ top: 0, behavior: 'smooth' });
  }
  function goSection(i, play) { seek(sections[i].start + 0.05, play); secEls[i].scrollIntoView({ behavior: 'smooth', block: 'start' }); }
  function save() { progress[L.id] = mine; store.set('progress', progress); store.set('last', { id: L.id, t: video.currentTime || 0 }); }

  video.addEventListener('timeupdate', () => {
    const t = video.currentTime;
    $('#time').textContent = `${mmss(t)} / ${mmss(L.duration)}`;
    let li = -1;
    for (let i = 0; i < allLines.length && allLines[i].t <= t + 0.05; i++) li = i;
    if (li !== curLine) {
      lineEls[curLine]?.classList.remove('now');
      curLine = li;
      const el = lineEls[li];
      if (el) { el.classList.add('now'); if (!tr.matches(':hover')) tr.scrollTo({ top: el.offsetTop - tr.clientHeight / 3, behavior: 'smooth' }); }
    }
    const si = sections.findIndex((s) => t >= s.start && t < s.end);
    if (si !== curSec && si >= 0) {
      secEls[curSec]?.classList.remove('on'); secnav.children[curSec]?.classList.remove('on');
      curSec = si; secEls[si].classList.add('on'); secnav.children[si].classList.add('on');
      secnav.children[si].scrollIntoView({ block: 'nearest', inline: 'center' });
      if (follow && !video.paused && !matchMedia('(max-width: 900px)').matches) secEls[si].scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    // 看过 85% 的小节记为完成
    if (si >= 0 && !mine.seen.includes(si) && t > sections[si].start + 0.85 * (sections[si].end - sections[si].start)) {
      mine.seen.push(si); secnav.children[si].classList.add('done'); save();
    }
    if (Math.abs(t - (save.last || 0)) > 10) { save.last = t; save(); }
    // 提问暂停
    if (askPause && li >= 0) {
      const x = allLines[li];
      if (x.ask && t >= x.e - 0.1 && !pausedAt.has(li)) { pausedAt.add(li); video.pause(); showPause(x); }
    }
  });
  function showPause(x) {
    $('.pause-card')?.remove();
    const key = `think:${L.id}:${x.t}`;
    const ta = h('textarea', { placeholder: '先写下你的判断，再继续看视频（只存在这台设备上）' });
    ta.value = store.get(key, '');
    const card = h('div', { class: 'pause-card' }, h('b', { style: 'color:var(--amber)' }, '想一想 '), x.zh, ta,
      h('button', { class: 'btn small primary', onclick: () => { store.set(key, ta.value); card.remove(); video.play(); } }, '继续播放 ▶'));
    $('.player-box').append(card); ta.focus();
  }
  const tg = (id, fn) => $(id).addEventListener('click', (e) => { const on = e.currentTarget.getAttribute('aria-pressed') !== 'true'; e.currentTarget.setAttribute('aria-pressed', on); fn(on); });
  tg('#ask-toggle', (on) => { askPause = on; pausedAt.clear(); store.set('askPause', on); });
  tg('#en-toggle', (on) => { tr.querySelectorAll('.en').forEach((e) => { e.hidden = !on; }); });
  tg('#follow-toggle', (on) => { follow = on; });
  if (store.get('askPause', false)) $('#ask-toggle').click();

  // 网址 #t=秒 或 #s=小节号 直接定位
  const m = location.hash.match(/t=([\d.]+)/), ms = location.hash.match(/s=(\d+)/);
  if (m) seek(+m[1], false);
  else if (ms) setTimeout(() => goSection(+ms[1] - 1, false), 50);
  else { const last = store.get('last', null); if (last?.id === L.id && last.t > 5) seek(last.t, false); }
  if (m) { const si = sections.findIndex((s) => +m[1] >= s.start && +m[1] < s.end); setTimeout(() => secEls[si]?.scrollIntoView({ block: 'start' }), 50); }
})();

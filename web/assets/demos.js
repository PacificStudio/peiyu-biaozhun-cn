/* 检疫现场互动：每种 type 一个工厂函数，课程数据（site-src/LNN.json 的 demos）只给参数。
   case    情景决策（关员视角，分支 + 回退）
   sort    分拣台（拖拽或点选，手机上点选）
   xray    X 光判图（canvas 随机生成行李，点色块判断类别）
   petdesk 宠物证件核验台（按 2019 年第 5 号公告要点的简化规则） */
(() => {
  const { h, md } = window.JY;
  const shell = (spec, ...body) => h('div', { class: 'demo' },
    h('div', { class: 'demo-head' }, h('h3', {}, spec.title)),
    spec.hint ? h('p', { class: 'hint' }, spec.hint) : null, ...body);
  const shuffle = (a) => { for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };

  // ---------------- 情景决策 ----------------
  function caseDemo(spec) {
    const box = h('div', {});
    const log = h('div', { class: 'case-log' });
    const path = [];
    function show(id) {
      const n = spec.nodes[id];
      box.replaceChildren(h('div', { class: 'case-text' + (n.end ? ' ' + n.end : '') }, n.text));
      if (n.choices) box.append(h('div', { class: 'case-choices' }, n.choices.map((c) =>
        h('button', { class: 'opt', onclick: () => { path.push(c.label); log.textContent = '你的决定：' + path.join(' → '); show(c.to); } }, c.label))));
      if (n.end === 'bad' && n.retry) box.append(h('div', { class: 'case-choices' }, h('button', { class: 'btn small', onclick: () => { path.pop(); log.textContent = path.length ? '你的决定：' + path.join(' → ') : ''; show(n.retry); } }, '↺ 退回去重新选')));
      if (n.end === 'good') box.append(h('div', { class: 'case-choices' }, h('button', { class: 'btn small', onclick: () => { path.length = 0; log.textContent = ''; show('start'); } }, '再来一遍')));
    }
    show('start');
    return shell(spec, h('p', { class: 'case-text', style: 'border-left-color:var(--amber)' }, spec.intro), log, box);
  }

  // ---------------- 分拣台 ----------------
  function sortDemo(spec) {
    const items = shuffle(spec.items.map((x, i) => ({ ...x, i })));
    const tray = h('div', { class: 'sort-tray' });
    const why = h('div', { class: 'sort-why muted' }, '提示：电脑上可直接拖；手机上先点物品，再点去向。');
    const score = h('span', { class: 'score' });
    let done = 0, tries = 0, sel = null;
    const bins = spec.bins.map((b, k) => h('div', { class: `bin b${k}`, 'data-k': k, onclick: () => sel && drop(sel, k) }, h('h4', {}, b)));
    const upd = () => { score.textContent = `${done} / ${items.length} 件 · 尝试 ${tries} 次`; };
    function drop(el, k) {
      const it = items.find((x) => x.i === +el.dataset.i);
      tries++;
      if (it.bin === k) {
        el.classList.remove('sel'); el.classList.add('right'); bins[k].append(el); done++;
        why.className = 'sort-why'; why.innerHTML = `<b>${it.text}</b>：${md(it.why)}`;
        if (done === items.length) why.innerHTML += `<br><b>全部分完。</b>${tries === items.length ? '一次都没错！' : `共尝试 ${tries} 次。`}`;
      } else {
        el.classList.remove('wrong'); void el.offsetWidth; el.classList.add('wrong');
        why.className = 'sort-why'; why.innerHTML = `“${it.text}”不该去「${spec.bins[k]}」，再想想。`;
      }
      sel = null; upd();
    }
    for (const it of items) {
      const el = h('div', { class: 'sort-item', 'data-i': it.i }, it.text);
      el.addEventListener('click', (e) => { e.stopPropagation(); if (el.classList.contains('right')) return; tray.querySelectorAll('.sel').forEach((x) => x.classList.remove('sel')); sel = el; el.classList.add('sel'); });
      el.addEventListener('pointerdown', (e) => startDrag(e, el));
      tray.append(el);
    }
    function startDrag(e, el) {
      if (el.classList.contains('right') || e.pointerType === 'touch') return;
      const sx = e.clientX, sy = e.clientY; let ghost = null, over = null;
      const move = (ev) => {
        if (!ghost && Math.hypot(ev.clientX - sx, ev.clientY - sy) < 6) return;
        if (!ghost) { ghost = el.cloneNode(true); ghost.classList.add('dragging'); document.body.append(ghost); el.style.opacity = .35; }
        ghost.style.left = ev.clientX - 20 + 'px'; ghost.style.top = ev.clientY - 14 + 'px';
        const b = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('.bin');
        if (b !== over) { over?.classList.remove('hover'); over = b; over?.classList.add('hover'); }
      };
      const up = () => {
        removeEventListener('pointermove', move); removeEventListener('pointerup', up);
        if (ghost) { ghost.remove(); el.style.opacity = ''; over?.classList.remove('hover'); if (over) drop(el, +over.dataset.k); }
      };
      addEventListener('pointermove', move); addEventListener('pointerup', up);
    }
    upd();
    return shell(spec, tray, h('div', { class: 'bins' + (spec.neutral ? ' neutral' : ''), style: `--n:${spec.bins.length}` }, bins), why,
      h('div', { style: 'display:flex;justify-content:space-between;margin-top:6px' }, score,
        h('button', { class: 'btn small', onclick: (e) => { const d = sortDemo(spec); e.currentTarget.closest('.demo').replaceWith(d); } }, '↺ 重来')));
  }

  // ---------------- X 光判图 ----------------
  // 颜色约定（本课讲稿）：橙 = 有机物，蓝 = 无机物，绿 = 混合物
  const XR = {
    0: { name: '有机物', color: '#F08A24', things: ['一袋芒果', '一包腊肉', '几袋种子', '一块奶酪', '一盒鲜花球茎', '一包肉干', '冰鲜海鱼'] },
    1: { name: '无机物', color: '#3D8BEA', things: ['奶粉铁罐', '金属玩具车', '剃须刀', '一串钥匙', '保温杯'] },
    2: { name: '混合物', color: '#3DBA6A', things: ['一袋含盐海参', '一件象牙摆件'] },
  };
  function xrayDemo(spec) {
    const W = 640, H = 380;
    const cv = h('canvas', { width: W * 2, height: H * 2, 'aria-label': 'X 光行李图像' });
    const ctx = cv.getContext('2d'); ctx.scale(2, 2);
    const ask = h('div', { class: 'xray-ask' }, '点图像里的一个色块。');
    const score = h('div', { class: 'score' });
    let blobs = [], found = 0, right = 0, wrong = 0;
    function pack() {
      blobs = []; found = right = wrong = 0;
      const kinds = shuffle([0, 0, 0, 1, 1, 1, 2, ...(Math.random() < .5 ? [0] : [1])]);
      for (const k of kinds) {
        for (let tries = 0; tries < 60; tries++) {
          const w = 60 + Math.random() * 70, hh = 40 + Math.random() * 55;
          const x = 70 + Math.random() * (W - 140 - w), y = 60 + Math.random() * (H - 120 - hh);
          if (blobs.some((b) => x < b.x + b.w + 10 && b.x < x + w + 10 && y < b.y + b.h + 10 && b.y < y + hh + 10)) continue;
          const things = XR[k].things;
          blobs.push({ k, x, y, w, h: hh, r: 8 + Math.random() * 20, seed: Math.random(), name: things[Math.floor(Math.random() * things.length)], done: false });
          break;
        }
      }
      draw(); upd(); ask.replaceChildren('点图像里的一个色块。');
    }
    function draw(sel) {
      ctx.fillStyle = '#0d1416'; ctx.fillRect(0, 0, W, H);
      // 行李箱外壳、拉杆和轮子
      ctx.strokeStyle = 'rgba(120,170,230,.55)'; ctx.lineWidth = 5; rr(40, 40, W - 80, H - 80, 22); ctx.stroke();
      ctx.lineWidth = 2; ctx.strokeStyle = 'rgba(120,170,230,.35)'; rr(52, 52, W - 104, H - 104, 16); ctx.stroke();
      ctx.fillStyle = 'rgba(61,139,234,.55)'; for (const x of [W / 2 - 60, W / 2 + 50]) ctx.fillRect(x, 18, 10, 26);
      for (const b of blobs) {
        const c = XR[b.k].color;
        ctx.globalAlpha = .82; ctx.fillStyle = c; rr(b.x, b.y, b.w, b.h, b.r); ctx.fill();
        ctx.globalAlpha = .35; ctx.fillStyle = '#ffffff';
        for (let i = 0; i < 5; i++) { const t = (b.seed * 97 + i * 13.7) % 1; ctx.beginPath(); ctx.ellipse(b.x + b.w * (.2 + .6 * t), b.y + b.h * (.25 + .5 * ((t * 7) % 1)), 4 + 6 * t, 3 + 4 * t, t * 3, 0, 7); ctx.fill(); }
        ctx.globalAlpha = 1;
        if (b.done) { ctx.lineWidth = 2.5; ctx.strokeStyle = '#fff'; rr(b.x - 3, b.y - 3, b.w + 6, b.h + 6, b.r + 2); ctx.stroke(); ctx.fillStyle = '#fff'; ctx.font = '600 13px -apple-system, PingFang SC, sans-serif'; ctx.fillText(b.name, b.x + 4, b.y - 8); }
        if (b === sel) { ctx.setLineDash([6, 4]); ctx.lineWidth = 2.5; ctx.strokeStyle = '#F3E2C0'; rr(b.x - 5, b.y - 5, b.w + 10, b.h + 10, b.r + 4); ctx.stroke(); ctx.setLineDash([]); }
      }
      ctx.fillStyle = 'rgba(255,255,255,.5)'; ctx.font = '12px ui-monospace, monospace'; ctx.fillText('CH-2 · 双能 X 射线 · 判图练习', 52, H - 14);
    }
    function rr(x, y, w, hh, r) { ctx.beginPath(); ctx.roundRect(x, y, w, hh, r); }
    cv.addEventListener('click', (e) => {
      const rc = cv.getBoundingClientRect(); const x = (e.clientX - rc.left) * W / rc.width, y = (e.clientY - rc.top) * H / rc.height;
      const b = blobs.find((b) => !b.done && x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
      if (!b) return;
      draw(b);
      ask.replaceChildren(h('b', {}, '这一块是？'), h('div', { class: 'opts', style: 'margin-top:6px' }, [0, 1, 2].map((k) => h('button', {
        class: 'opt', onclick: () => {
          b.done = true; found++;
          const ok = k === b.k; ok ? right++ : wrong++;
          const tip = b.k === 0 ? '有机物——动植物检疫最关心的，要通知开箱查验。' : b.k === 1 ? '无机物，一般不是检疫重点。' : '混合物；象牙这类还涉及濒危物种管理。';
          ask.replaceChildren(h('div', { class: 'why ' + (ok ? 'good' : 'bad') }, `${XR[b.k].name}（${b.name}）。${tip}`));
          draw(); upd();
          if (found === blobs.length) {
            const n = blobs.filter((x) => x.k === 0).length;
            ask.append(h('p', { style: 'margin:8px 0 0' }, h('b', {}, `这箱判完了：`), `答对 ${right} / ${blobs.length}。其中 ${n} 块橙色有机物需要开箱。`));
          }
        },
      }, h('span', { class: 'legend' }, h('span', { style: `background:${XR[k].color}` })), XR[k].name))));
    });
    function upd() { const n = blobs.filter((x) => x.k === 0).length, got = blobs.filter((x) => x.k === 0 && x.done).length; score.textContent = `已判 ${found} / ${blobs.length} · 橙色有机物 ${got} / ${n}`; }
    pack();
    return shell(spec, h('div', { class: 'xray-wrap' }, cv,
      h('div', { class: 'xray-side' },
        h('div', { class: 'legend' }, [0, 1, 2].map((k) => h('div', {}, h('span', { style: `background:${XR[k].color}` }), `${['橙', '蓝', '绿'][k]}色 = ${XR[k].name}`))),
        ask, score, h('button', { class: 'btn small', onclick: pack }, '↻ 换一箱行李'))));
  }

  // ---------------- 宠物证件核验台 ----------------
  const DAY = 864e5;
  const iso = (d) => new Date(d).toISOString().slice(0, 10);
  function judgePet(p) {
    const reasons = [], fails = [];
    const no = (r) => fails.push(r);
    if (p.species === 'other') no('只有犬或猫可以作为携带入境宠物。');
    if (p.count > 1) no('每人每次只限一只，超过限额的限期退回或者销毁。');
    if (!p.cert) no('缺少输出国家或地区官方动物检疫机构出具的有效检疫证书。');
    if (!p.vaccine) no('缺少狂犬病疫苗接种证书。');
    const arr = +new Date(p.arrive), vacUntil = +new Date(p.vacUntil);
    if (p.vaccine && arr > vacUntil) no('抵境时疫苗接种已过有效期，视为不能提供有效的狂犬病疫苗接种证书（本练习的认定，实际以海关认定为准）。');
    if (fails.length) return { v: 'no', big: '限期退回或销毁', items: fails.map((t) => [t, 'x']) };
    const needIso = [];
    reasons.push('犬或猫一只，官方检疫证书和疫苗接种证书齐全，抵境日在疫苗有效期内。');
    if (!p.chip) needIso.push('未植入符合要求、可读取的电子芯片 → 隔离检疫 30 天。');
    else reasons.push('芯片可读，号码与证书一致。');
    if (p.region === 'non') {
      if (!p.report) needIso.push('非指定来源，没有采信实验室的狂犬病抗体检测报告 → 隔离 30 天。');
      else {
        const blood = +new Date(p.blood), dose2 = +new Date(p.dose2);
        const bad = [];
        if (p.titer < 0.5) bad.push(`抗体 ${p.titer} IU/mL，低于 0.5 IU/mL。`);
        if (blood < dose2) bad.push('采血日期早于第二次疫苗接种日期。');
        if (arr > blood + 365 * DAY) bad.push('抵境时已超过自采血日起一年的检测有效期。');
        if (bad.length) needIso.push(...bad.map((b) => b + '报告不合格，按无合格报告处理。'));
        else reasons.push(`抗体 ${p.titer} IU/mL ≥ 0.5，采血在第二针之后，抵境在检测有效期内。`);
      }
    } else reasons.push('指定国家或地区，不需要抗体检测报告。');
    if (p.sick) needIso.push('现场临床检查发现传染病或寄生虫病症状 → 隔离检疫。');
    if (needIso.length) {
      if (!p.port) return { v: 'no', big: '限期退回或销毁', items: [...needIso.map((t) => [t, 'x']), ['需要隔离检疫，但入境口岸不具备隔离检疫设施。', 'x']] };
      return { v: 'iso', big: '隔离检疫 30 天', items: [...needIso.map((t) => [t, 'x']), ['口岸具备隔离设施，在海关指定隔离场隔离 30 天（截留期限计入）。', 'v']] };
    }
    return { v: 'ok', big: '现场检疫合格，免于隔离', items: reasons.map((t) => [t, 'v']) };
  }
  function petDemo(spec) {
    const today = new Date('2026-11-04');
    const base = () => ({ species: 'cat', count: 1, region: 'non', cert: true, vaccine: true, chip: true, report: true, titer: 1.2,
      dose2: iso(+today - 200 * DAY), blood: iso(+today - 150 * DAY), vacUntil: iso(+today + 160 * DAY), arrive: iso(today), sick: false, port: true });
    let p = base(), quiz = null;
    const form = h('div', { class: 'pet-form' });
    const out = h('div', { class: 'verdict-slot' });
    const seg = (key, opts) => h('span', { class: 'seg' }, opts.map(([v, t]) => h('button', { class: p[key] === v ? 'on' : '', onclick: () => { p[key] = v; render(); } }, t)));
    const chk = (key, t) => h('label', {}, h('input', { type: 'checkbox', checked: p[key], onchange: (e) => { p[key] = e.target.checked; render(); } }), t);
    const date = (key, t) => h('label', {}, t, h('input', { type: 'date', value: p[key], onchange: (e) => { p[key] = e.target.value; render(); } }));
    function dateline() {
      const pts = [['第二针', p.dose2], ['采血', p.blood], ['抵境', p.arrive, 'arr']];
      const ts = [...pts.map((x) => +new Date(x[1])), +new Date(p.vacUntil), +new Date(p.blood) + 365 * DAY];
      const lo = Math.min(...ts) - 20 * DAY, hi = Math.max(...ts) + 20 * DAY, X = (t) => ((t - lo) / (hi - lo) * 100).toFixed(2) + '%';
      const band = (a, b, c, top) => h('div', { class: 'band', style: `left:${X(a)};width:calc(${X(b)} - ${X(a)});background:${c};top:${top}px` });
      return h('div', { class: 'dateline', title: '琥珀线是抵境日；绿条是疫苗有效期，蓝条是抗体检测有效期' }, h('div', { class: 'axis' }),
        band(+new Date(p.dose2), +new Date(p.vacUntil), 'var(--green)', 18),
        p.region === 'non' && p.report ? band(+new Date(p.blood), +new Date(p.blood) + 365 * DAY, 'var(--sea)', 28) : null,
        pts.filter((x) => p.region === 'non' || x[0] !== '采血').map(([n, d, c]) => h('div', { class: 'pin' + (c ? ' ' + c : ''), style: `left:${X(+new Date(d))}` }, h('span', {}, n))));
    }
    function render() {
      form.replaceChildren(
        h('fieldset', {}, h('legend', {}, '这只宠物'),
          h('label', {}, '种类 ', seg('species', [['cat', '猫'], ['dog', '狗'], ['other', '兔子等']])),
          h('label', {}, '同一人带了 ', seg('count', [[1, '1 只'], [2, '2 只']])),
          h('label', {}, '来源 ', seg('region', [['yes', '指定国家/地区'], ['non', '非指定']]))),
        h('fieldset', {}, h('legend', {}, '材料'),
          chk('cert', '官方动物检疫证书'), chk('vaccine', '狂犬病疫苗接种证书'), chk('chip', '电子芯片（ISO 11784/11785，可读，号码一致）'),
          p.region === 'non' ? chk('report', '采信实验室的抗体检测报告') : null,
          p.region === 'non' && p.report ? h('label', {}, '抗体滴度 ', h('input', { type: 'range', min: 0.1, max: 3, step: 0.1, value: p.titer, oninput: (e) => { p.titer = +e.target.value; out.replaceChildren(verdict()); e.target.nextSibling.textContent = ` ${p.titer} IU/mL`; } }), h('span', {}, ` ${p.titer} IU/mL`)) : null),
        h('fieldset', {}, h('legend', {}, '日期'),
          date('dose2', '第二次接种 '), p.region === 'non' && p.report ? date('blood', '采血 ') : null, date('vacUntil', '疫苗有效期至 '), date('arrive', '抵境 '), dateline()),
        h('fieldset', {}, h('legend', {}, '口岸现场'), chk('sick', '临床检查发现疫病症状'), chk('port', '入境口岸具备隔离检疫设施')));
      out.replaceChildren(verdict());
    }
    function verdict() {
      const r = judgePet(p);
      if (quiz && !quiz.shown) {
        return h('div', { class: 'verdict' }, h('b', {}, '来了一位旅客。'), h('p', { style: 'margin:6px 0' }, '看下面的材料，你判断结果是？'),
          h('div', { class: 'pet-guess' }, [['ok', '免于隔离'], ['iso', '隔离 30 天'], ['no', '退回或销毁']].map(([v, t]) => h('button', { class: 'btn small', onclick: () => { quiz.shown = true; quiz.right = v === r.v; out.replaceChildren(verdict()); } }, t))));
      }
      const head = quiz?.shown ? h('div', { class: 'why ' + (quiz.right ? 'good' : 'bad') }, quiz.right ? '判断正确。' : '和规则的结论不一样，看下面的理由。') : null;
      return h('div', { class: 'verdict ' + r.v }, head, h('div', { class: 'big' }, r.big), h('ul', {}, r.items.map(([t, c]) => h('li', { class: c }, t))));
    }
    function randomCase() {
      p = base();
      const r = Math.random;
      p.region = r() < .5 ? 'yes' : 'non'; p.species = r() < .5 ? 'cat' : 'dog';
      const twist = Math.floor(r() * 9);
      if (twist === 0) p.count = 2; if (twist === 1) p.vaccine = false; if (twist === 2) p.chip = false;
      if (twist === 3) p.report = false; if (twist === 4) p.titer = 0.3;
      if (twist === 5) p.blood = iso(+new Date(p.dose2) - 10 * DAY);
      if (twist === 6) p.arrive = iso(+new Date(p.blood) + 400 * DAY), p.vacUntil = iso(+new Date(p.arrive) + 30 * DAY);
      if (twist === 7) p.chip = false, p.port = false;
      quiz = { shown: false }; render();
    }
    render();
    return shell(spec, h('div', { style: 'display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px' },
      h('button', { class: 'btn small primary', onclick: randomCase }, '🧳 来一位旅客'),
      h('button', { class: 'btn small', onclick: () => { p = base(); quiz = null; render(); } }, '↺ 恢复默认')),
    h('div', { class: 'pet' }, out, form, h('div', {}, h('p', { class: 'hint', style: 'margin:0' }, '规则来源：海关总署公告 2019 年第 5 号及附件（本课 PetSpecified—PetDisposition 段）。实际办理以海关现行规定和最新名单为准。'))));
  }

  window.DEMOS = { case: caseDemo, sort: sortDemo, xray: xrayDemo, petdesk: petDemo };
})();

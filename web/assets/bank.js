/* 题库：选择题（随堂一问 + 课末小测）、教材思考题、随机组卷。数据在 data/bank.js。 */
(() => {
  const { $, h, md, store } = window.JY;
  const B = window.BANK;
  const lessons = [...new Map([...B.choice, ...B.exercises].map((x) => [x.lesson, x.lessonTitle])).entries()].sort();
  lessons.forEach(([id, t]) => $('#b-ch').append(h('option', { value: id }, `${id} ${t}`)));
  let mode = 'choice';
  const box = $('#bank');
  const shuffle = (a) => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  function choiceCard(c, i, onDone) {
    const why = h('div', { class: 'why', hidden: true });
    const opts = h('div', { class: 'opts' });
    c.options.forEach((o, k) => opts.append(h('button', { class: 'opt', html: md(o), onclick: () => {
      const ok = k === c.answer;
      opts.querySelectorAll('button').forEach((b, j) => { b.disabled = true; if (j === c.answer) b.classList.add('right'); });
      if (!ok) opts.children[k].classList.add('wrong');
      why.hidden = false; why.className = 'why ' + (ok ? 'good' : 'bad'); why.innerHTML = md(c.why);
      onDone?.(ok);
    } })));
    return h('div', { class: 'bank-q' }, h('div', { class: 'src' }, `${i + 1} · ${c.lesson} ${c.lessonTitle}${c.from ? ' · ' + c.from : ''}`), h('div', { class: 'check' }, h('p', { html: md(c.q) }), opts, why));
  }
  function draw(exam) {
    const ch = $('#b-ch').value;
    box.replaceChildren();
    if (mode === 'choice') {
      let list = B.choice.filter((x) => !ch || x.lesson === ch);
      if (exam) list = shuffle(list).slice(0, 10);
      let right = 0, done = 0;
      const score = h('p', { class: 'muted' }, exam ? `随机小测：共 ${list.length} 题。` : `共 ${list.length} 题，选完即看解析。`);
      box.append(h('h2', {}, exam ? '随机小测' : '选择题'), score);
      list.forEach((c, i) => box.append(choiceCard(c, i, (ok) => {
        done++; if (ok) right++;
        score.textContent = `已答 ${done} / ${list.length}，答对 ${right} 题。`;
        if (exam && done === list.length) { score.textContent += ` 得分 ${Math.round(100 * right / list.length)}。`; store.set('exam-last', { right, n: list.length, at: Date.now() }); }
      })));
      $('#b-n').textContent = '';
    } else {
      const list = B.exercises.filter((x) => !ch || x.lesson === ch);
      box.append(h('h2', {}, '教材思考题'), h('p', { class: 'muted' }, `共 ${list.length} 题。先自己作答，再展开参考要点。`));
      let cur = '';
      list.forEach((x, i) => {
        if (x.lesson !== cur) { cur = x.lesson; box.append(h('h3', { style: 'margin-top:18px' }, `${x.lesson} ${x.lessonTitle}`)); }
        box.append(h('details', { class: 'exercise' }, h('summary', {}, h('span', { class: 'chip' }, x.kind || '简答'), ' ', h('span', { html: md(x.q) })),
          h('ol', {}, (Array.isArray(x.answer) ? x.answer : [x.answer]).map((a) => h('li', { html: md(a) })))));
      });
    }
  }
  const setMode = (m) => { mode = m; $('#b-mode-choice').setAttribute('aria-pressed', m === 'choice'); $('#b-mode-ex').setAttribute('aria-pressed', m === 'ex'); $('#b-exam').hidden = m !== 'choice'; draw(); };
  $('#b-mode-choice').onclick = () => setMode('choice');
  $('#b-mode-ex').onclick = () => setMode('ex');
  $('#b-exam').onclick = () => draw(true);
  $('#b-ch').oninput = () => draw();
  if (new URLSearchParams(location.search).get('mode') === 'ex') setMode('ex'); else draw();
})();

/* 标准法规更新对照页：汇总各课 sections[].laws，可按章、状态、关键词筛选。 */
(() => {
  const { $, h } = window.JY;
  const U = window.UPDATES || [];
  const STATUS = { 修订: 'amend', 替代: 'replace', 废止: 'repeal', 新发布: 'new', 更名: 'rename' };
  const chs = [...new Map(U.map((u) => [u.lesson, u.lessonTitle])).entries()];
  chs.forEach(([id, t]) => $('#f-ch').append(h('option', { value: id }, `${id} ${t}`)));
  Object.keys(STATUS).forEach((s) => $('#f-st').append(h('option', { value: s }, s)));
  const params = new URLSearchParams(location.search);
  if (params.get('ch')) $('#f-ch').value = params.get('ch');
  function draw() {
    const q = $('#f-q').value.trim(), ch = $('#f-ch').value, st = $('#f-st').value;
    const rows = U.filter((u) => (!ch || u.lesson === ch) && (!st || u.status === st) && (!q || [u.old, u.now, u.note].join(' ').includes(q)));
    $('#f-n').textContent = `${rows.length} 条（已核实 ${rows.filter((u) => u.verified !== false).length}）`;
    $('#rows').replaceChildren(...rows.map((u) => h('tr', {},
      h('td', {}, h('a', { href: `../${u.lesson}/#s=${u.sec + 1}` }, u.lesson)),
      h('td', { class: 'old' }, u.old || '—'),
      h('td', {}, h('b', {}, u.now)),
      h('td', {}, h('span', { class: 'chip st-' + (STATUS[u.status] || 'amend') }, u.status), ' ', h('div', { style: 'font-size:13px' }, u.date)),
      h('td', { class: 'note' }, u.note || '', ' ', u.src ? h('a', { href: u.src, target: '_blank', rel: 'noopener' }, '来源') : null, ' ',
        u.verified === false ? h('span', { class: 'chip st-todo' }, '待核实') : null))));
  }
  ['#f-q', '#f-ch', '#f-st'].forEach((s) => $(s).addEventListener('input', draw));
  draw();
})();

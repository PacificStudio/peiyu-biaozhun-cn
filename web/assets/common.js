/* 公用小工具：DOM、简易 Markdown 加粗、时间格式、本机存储。 */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const h = (tag, attrs = {}, ...kids) => {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'html') el.innerHTML = v;
      else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(kid));
    return el;
  };
  const md = (s) => String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem('fsl:' + k)) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem('fsl:' + k, JSON.stringify(v)); } catch { /* 隐私模式 */ } },
  };
  // 标准法规更新卡：教材第三版写法 → 现行规定（状态、日期、来源、是否已核实）
  const STATUS = { 修订: 'amend', 替代: 'replace', 废止: 'repeal', 新发布: 'new', 更名: 'rename' };
  const lawCard = (l) => h('div', { class: 'law' },
    h('div', { class: 'old' + (l.old === '—' || l.status === '新发布' ? ' none' : '') }, l.old || '—'),
    h('div', { class: 'arrow' }, '→'),
    h('div', { class: 'now' }, h('b', {}, l.now),
      l.status ? h('span', { class: 'chip st-' + (STATUS[l.status] || 'amend') }, l.status) : null, ' ',
      h('span', { class: 'chip amber' }, l.date)),
    h('div', { class: 'note' }, l.note || '', ' ',
      l.src ? h('a', { href: l.src, target: '_blank', rel: 'noopener' }, '来源') : null, ' ',
      l.verified === false ? h('span', { class: 'chip st-todo', title: '尚未找到可靠来源确认，使用前请核对' }, '待核实') : null));
  window.JY = { $, h, md, mmss, store, lawCard };
})();

/* 深浅色切换，记在本机。 */
document.getElementById('theme')?.addEventListener('click', () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('fsl:theme', JSON.stringify(root.dataset.theme)); } catch { /* 隐私模式 */ }
});

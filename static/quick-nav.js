(() => {
  const nav = document.createElement('nav');
  nav.id = 'quick-nav';
  nav.hidden = true;
  nav.setAttribute('aria-label', '浏览快捷导航');
  const icons = {
    normal: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    random: '<path d="M3 6h3c5 0 7 12 12 12h3m-4-4 4 4-4 4M3 18h3c2 0 4-3 6-6s4-6 6-6h3m-4-4 4 4-4 4"/>',
    folders: '<path d="M3 7V5a2 2 0 0 1 2-2h5l3 4h6a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    top: '<path d="M5 3h14M12 21V8m-6 6 6-6 6 6"/>'
  };
  const top = () => window.scrollTo({top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
  let choosingFolder = false;
  for (const [mode, label] of [['normal', '普通'], ['random', '随机'], ['folders', '按目录'], ['top', '回顶部']]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.mode = mode;
    button.setAttribute('aria-label', label);
    button.title = label;
    button.innerHTML = `<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[mode]}</svg><span>${label}</span>`;
    button.onclick = () => {
      if (mode === 'top') return top();
      if (mode === 'folders') choosingFolder = true;
      document.getElementById(mode + '-mode').click();
      if (mode !== 'folders') top();
    };
    nav.append(button);
  }
  document.body.append(nav);
  const sync = () => {
    for (const button of nav.querySelectorAll('button:not([data-mode="top"])')) {
      button.setAttribute('aria-pressed', document.getElementById(button.dataset.mode + '-mode').getAttribute('aria-pressed') === 'true');
    }
  };
  new MutationObserver(sync).observe(document.querySelector('.mode-switch'), {subtree: true, attributes: true, attributeFilter: ['aria-pressed']});
  sync();
  new IntersectionObserver(([entry]) => {
    nav.hidden = entry.boundingClientRect.bottom >= 0;
  }).observe(document.querySelector('.toolbar'));
  document.getElementById('folder-confirm').addEventListener('click', () => {
    if (choosingFolder && !document.getElementById('folder-dialog').open) {
      top();
      choosingFolder = false;
    }
  });
  document.getElementById('folder-dialog').addEventListener('close', () => { choosingFolder = false; });
})();

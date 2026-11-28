(() => {
  const viewer = document.getElementById('viewer');
  let timer;
  let keyboardMode = false;
  const pressed = new Set();
  const active = () => viewer.open && viewer.classList.contains('immersive');
  function reveal() {
    clearTimeout(timer);
    viewer.classList.remove('hud-hidden');
    if (active()) timer = setTimeout(hide, 3000);
  }
  function hide() {
    if (!active()) return;
    if (pressed.size || (keyboardMode && viewer.querySelector(':focus-visible')) ||
        [...document.querySelectorAll('dialog[open]')].some(dialog => dialog !== viewer)) {
      timer = setTimeout(hide, 3000);
      return;
    }
    viewer.classList.add('hud-hidden');
  }
  viewer.addEventListener('pointermove', () => { keyboardMode = false; reveal(); }, {passive: true});
  viewer.addEventListener('pointerdown', event => { keyboardMode = false; pressed.add(event.pointerId); reveal(); }, {passive: true});
  for (const event of ['pointerup', 'pointercancel']) {
    window.addEventListener(event, e => { pressed.delete(e.pointerId); if (active()) reveal(); }, {passive: true});
  }
  viewer.addEventListener('wheel', reveal, {passive: true});
  viewer.addEventListener('focusin', reveal);
  document.addEventListener('keydown', () => { if (active()) { keyboardMode = true; reveal(); } });
  window.addEventListener('blur', () => { pressed.clear(); reveal(); });
  viewer.addEventListener('close', () => { pressed.clear(); reveal(); });
  let wasActive = false;
  new MutationObserver(() => {
    const enabled = active();
    if (enabled !== wasActive) {
      wasActive = enabled;
      pressed.clear();
      reveal();
    }
  }).observe(viewer, {attributes: true, attributeFilter: ['class', 'open']});
})();

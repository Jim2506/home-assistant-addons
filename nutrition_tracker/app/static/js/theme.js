// Home Assistant theme (decision 0019). Behind ingress the app runs in an iframe on HA's own
// origin, so the parent page's theme variables can be read and copied onto this document.
// HA sets them on its <html> (default theme in a stylesheet, user themes and dark mode inline),
// so a MutationObserver on that element follows theme switches live. Outside HA (local dev,
// tests) nothing is copied and app.css falls back to HA's default light/dark colors.

// Variables app.css uses, with HA's names.
const VARS = [
  '--primary-color', '--accent-color', '--primary-background-color', '--secondary-background-color',
  '--card-background-color', '--primary-text-color', '--secondary-text-color', '--disabled-text-color',
  '--divider-color', '--text-primary-color', '--error-color', '--warning-color', '--success-color',
  '--ha-card-border-radius', '--ha-font-family-body', '--paper-font-body1_-_font-family',
];

function haRoot() {
  try {
    if (window.parent === window) return null;
    const root = window.parent.document.documentElement; // throws if cross-origin
    return getComputedStyle(root).getPropertyValue('--primary-color') ? root : null;
  } catch {
    return null;
  }
}

// Any CSS color → [r, g, b] via the browser's own parser.
function rgb(color) {
  const probe = document.createElement('span');
  probe.style.color = color;
  document.body.append(probe);
  const parts = getComputedStyle(probe).color.match(/[\d.]+/g)?.map(Number) || [255, 255, 255];
  probe.remove();
  return parts;
}
export const isDark = (color) => {
  const [r, g, b] = rgb(color);
  return 0.299 * r + 0.587 * g + 0.114 * b < 128;
};

export function applyTheme(root) {
  const theirs = getComputedStyle(root);
  const ours = document.documentElement.style;
  for (const name of VARS) {
    const value = theirs.getPropertyValue(name).trim();
    if (value) ours.setProperty(name, value);
    else ours.removeProperty(name);
  }
  const background = theirs.getPropertyValue('--primary-background-color').trim();
  // Native controls (select, scrollbars) and the fallbacks in app.css follow HA's mode, not the OS.
  document.documentElement.dataset.theme = background && isDark(background) ? 'dark' : 'light';
}

// Safe areas: env(safe-area-inset-*) is 0 inside an iframe, so in the iOS Companion app the nav
// would sit under the home indicator. HA's page knows its insets (its own --safe-area-inset-*
// variables, else env()); the part of them this frame overlaps becomes --safe-top/--safe-bottom.
function haInsets(win) {
  const probe = win.document.createElement('div');
  probe.style.cssText = 'position: fixed; visibility: hidden; pointer-events: none; '
    + 'padding-top: var(--safe-area-inset-top, env(safe-area-inset-top)); '
    + 'padding-bottom: var(--safe-area-inset-bottom, env(safe-area-inset-bottom))';
  win.document.body.append(probe);
  const style = win.getComputedStyle(probe);
  const insets = { top: parseFloat(style.paddingTop) || 0, bottom: parseFloat(style.paddingBottom) || 0 };
  probe.remove();
  return insets;
}

export function applySafeAreas(win, frame) {
  const insets = haInsets(win);
  const rect = frame.getBoundingClientRect();
  const ours = document.documentElement.style;
  ours.setProperty('--safe-top', `${Math.max(0, insets.top - rect.top)}px`);
  ours.setProperty('--safe-bottom', `${Math.max(0, insets.bottom - (win.innerHeight - rect.bottom))}px`);
}

export function followHaTheme() {
  const root = haRoot();
  if (!root) return false;
  applyTheme(root);
  new MutationObserver(() => applyTheme(root)).observe(root, { attributes: true, attributeFilter: ['style', 'class'] });
  const win = window.parent, frame = window.frameElement;
  if (frame) {
    const update = () => applySafeAreas(win, frame);
    update();
    win.addEventListener('resize', update);
    window.addEventListener('resize', update);
  }
  return true;
}

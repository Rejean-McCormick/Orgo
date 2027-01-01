// Facet navigation for keyboard and assistive technology. Each document owns its content.
const messages = {
  fr: {
    skip: 'Aller au contenu principal', explore: 'Explorer la page', close: 'Fermer',
    search: 'Rechercher dans la page', filter: 'Afficher', all: 'Tout',
    heading: 'Titres', action: 'Actions', link: 'Liens', field: 'Champs',
    region: 'Régions', frame: 'Applications', empty: 'Aucun résultat',
    count: 'Résultats', expanded: 'Développé', collapsed: 'Réduit', selected: 'Sélectionné',
    checked: 'Coché', unchecked: 'Non coché', current: 'Actuel', invalid: 'Invalide',
    changed: 'La page a changé. Choisissez une autre destination.',
  },
  en: {
    skip: 'Skip to main content', explore: 'Explore page', close: 'Close',
    search: 'Search this page', filter: 'Show', all: 'All',
    heading: 'Headings', action: 'Actions', link: 'Links', field: 'Fields',
    region: 'Regions', frame: 'Applications', empty: 'No results',
    count: 'Results', expanded: 'Expanded', collapsed: 'Collapsed', selected: 'Selected',
    checked: 'Checked', unchecked: 'Unchecked', current: 'Current', invalid: 'Invalid',
    changed: 'The page changed. Choose another destination.',
  },
};

const stylesheet = `
  :host { display: block; height: 0; font: 1rem/1.5 system-ui, sans-serif; }
  * { box-sizing: border-box; }
  dialog, button, input, select, a {
    color: var(--koa-text, CanvasText); background: var(--koa-surface, Canvas);
    font: inherit; border: 1px solid var(--koa-control-line, currentColor);
    border-radius: .5rem; padding: .5rem .75rem; overflow-wrap: anywhere;
  }
  button, a { cursor: pointer; min-height: 2.75rem; }
  :focus-visible { outline: 3px solid var(--koa-focus, Highlight); outline-offset: 3px; }
  nav { position: fixed; inset: .5rem auto auto .5rem; z-index: 2147483647; }
  nav:not(:focus-within) {
    clip-path: inset(50%); position: fixed; height: 1px; width: 1px; overflow: hidden;
  }
  nav:focus-within { display: flex; flex-wrap: wrap; max-width: calc(100vw - 1rem); gap: .5rem; }
  dialog { width: min(36rem, 94vw); max-height: 88dvh; padding: 1rem; }
  dialog::backdrop { background: rgb(0 0 0 / .45); }
  header { display: flex; justify-content: space-between; flex-wrap: wrap; align-items: center; }
  h2 { margin: 0; font-size: 1.25rem; }
  label { display: block; margin-top: .75rem; }
  input, select, li button { display: block; width: 100%; text-align: start; }
  ul { list-style: none; padding: 0; margin: .5rem 0; }
  li { margin: .5rem .25rem; }
  small { display: block; font-size: .875rem; }
`;

const selectors = {
  heading: 'h1,h2,h3,h4,h5,h6,[role=heading]',
  region: 'main,nav,aside,[role=main],[role=navigation],[role=region]',
  link: 'a[href],[role=link]',
  action: 'button,summary,[role=button],[role=tab],[role=switch]',
  field: 'input:not([type=hidden]),select,textarea,[role=combobox],[role=checkbox],[role=radio]',
  frame: 'iframe',
};
const candidates = Object.values(selectors).join(',');

function available(element) {
  return element.isConnected && !element.closest('[inert],[hidden],[aria-hidden="true"],[aria-disabled="true"],[data-koa-private]')
    && !element.matches(':disabled') && element.getClientRects().length > 0
    && getComputedStyle(element).visibility === 'visible';
}

function nameOf(element) {
  const refs = element.getAttribute('aria-labelledby')?.split(/\s+/) ?? [];
  const labels = refs.map(id => document.getElementById(id))
    .filter(label => label && !label.closest('[data-koa-private]'))
    .map(label => label.textContent).join(' ').trim();
  const formLabels = Array.from(element.labels ?? [], label => label.innerText).join(' ').trim();
  const name = labels || element.getAttribute('aria-label') || formLabels
    || element.getAttribute('title') || element.getAttribute('alt')
    || (element.matches(selectors.region + ',input,textarea,select,iframe,[contenteditable]')
      || element.querySelector('[data-koa-private]') ? '' : element.innerText);
  return name?.replace(/\s+/g, ' ').trim();
}

function describe(element, text) {
  const kind = Object.keys(selectors).find(key => element.matches(selectors[key]));
  const name = nameOf(element) || (element.matches('main,[role=main]') ? text.skip : '');
  if (!name) return null;
  const state = [];
  if (kind === 'heading') state.push(element.getAttribute('aria-level') || element.tagName.slice(1));
  const expanded = element.getAttribute('aria-expanded');
  if (expanded !== null) state.push(expanded === 'true' ? text.expanded : text.collapsed);
  if (element.getAttribute('aria-selected') === 'true') state.push(text.selected);
  const current = element.getAttribute('aria-current');
  if (current && current !== 'false') state.push(text.current);
  const checked = element.getAttribute('aria-checked');
  if (checked === 'true' || element.matches(':checked')) state.push(text.checked);
  else if (checked === 'false' || element.matches('input[type=checkbox],input[type=radio]')) state.push(text.unchecked);
  if (element.getAttribute('aria-invalid') === 'true') state.push(text.invalid);
  return { element, name, kind, detail: [text[kind], ...state].join(' · ') };
}

function moveTo(element) {
  if (!available(element)) return false;
  const temporary = !element.hasAttribute('tabindex') && element.tabIndex < 0;
  if (temporary) {
    element.tabIndex = -1;
    element.addEventListener('blur', () => {
      if (element.getAttribute('tabindex') === '-1') element.removeAttribute('tabindex');
    }, { once: true });
  }
  element.focus({ preventScroll: true });
  if (document.activeElement !== element) {
    if (temporary) element.removeAttribute('tabindex');
    return false;
  }
  element.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  return true;
}

function normalize(value) {
  return value.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

export function installAccessibility({ container = document.body, main = 'main, [role=main]' } = {}) {
  if (document.querySelector('[data-koa-accessibility]')) return () => {};
  const host = document.createElement('div');
  host.dataset.koaAccessibility = '';
  const root = host.attachShadow({ mode: 'open' });
  function add(parent, tag, attributes = {}) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    parent.append(element);
    return element;
  }
  const nav = add(root, 'nav');
  add(nav, 'button', { type: 'button', id: 'skip' });
  add(nav, 'button', { type: 'button', id: 'open' });
  const dialog = add(root, 'dialog', { 'aria-labelledby': 'title' });
  const header = add(dialog, 'header');
  add(header, 'h2', { id: 'title' });
  add(header, 'button', { type: 'button', id: 'close' });
  const searchLabel = add(dialog, 'label');
  add(searchLabel, 'span', { id: 'search' });
  const query = add(searchLabel, 'input', { type: 'search', autocomplete: 'off', autofocus: '' });
  const filterLabel = add(dialog, 'label');
  add(filterLabel, 'span', { id: 'filter' });
  const filter = add(filterLabel, 'select');
  const status = add(dialog, 'p', { role: 'status' });
  const list = add(dialog, 'ul');
  if (typeof CSSStyleSheet.prototype.replaceSync === 'function' && 'adoptedStyleSheets' in root) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(stylesheet);
    root.adoptedStyleSheets = [sheet];
  } else {
    const sheet = document.createElement('style');
    sheet.textContent = stylesheet;
    root.append(sheet);
  }
  const find = selector => root.querySelector(selector);
  let text;
  let entries = [];
  let moved = false;

  function localize() {
    text = document.documentElement.lang.toLowerCase().startsWith('en') ? messages.en : messages.fr;
    for (const id of ['skip', 'open', 'title', 'close', 'search', 'filter']) {
      find('#' + id).textContent = text[id === 'open' || id === 'title' ? 'explore' : id];
    }
    find('nav').setAttribute('aria-label', text.explore);
  }

  function collect() {
    entries = Array.from(document.querySelectorAll(candidates)).filter(available)
      .map(element => describe(element, text)).filter(Boolean);
  }

  function showResults() {
    const term = normalize(query.value.trim());
    const results = entries.filter(entry => (filter.value === 'all' || entry.kind === filter.value)
      && normalize(entry.name).includes(term));
    list.replaceChildren();
    for (const entry of results) {
      const row = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = entry.name;
      const detail = document.createElement('small');
      detail.textContent = entry.detail;
      button.append(detail);
      button.onclick = () => {
        if (available(entry.element) && describe(entry.element, text)?.name === entry.name) {
          dialog.close();
          moved = moveTo(entry.element);
          if (moved) return;
          dialog.showModal();
        }
        collect();
        showResults();
        status.textContent = text.changed;
        query.focus();
      };
      row.append(button);
      list.append(row);
    }
    status.textContent = results.length ? text.count + ' ' + results.length : text.empty;
  }

  find('#skip').onclick = () => {
    const target = Array.from(document.querySelectorAll(main)).find(available);
    if (!target || !moveTo(target)) find('#open').focus();
  };
  find('#open').onclick = () => {
    moved = false;
    localize();
    collect();
    query.value = '';
    filter.replaceChildren(...['all', ...Object.keys(selectors)].map(key => new Option(text[key], key)));
    showResults();
    dialog.showModal();
    query.focus();
  };
  query.oninput = showResults;
  filter.onchange = showResults;
  dialog.onkeydown = event => {
    if (event.key === 'Escape' && !event.isComposing) {
      event.preventDefault();
      event.stopPropagation();
      dialog.close();
    }
  };
  find('#close').onclick = () => dialog.close();
  dialog.onclose = () => {
    if (dialog.open) return;
    if (!moved) find('#open').focus();
    entries = [];
    list.replaceChildren();
    query.value = '';
  };
  const observer = new MutationObserver(localize);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  const updateSkip = () => {
    find('#skip').hidden = !Array.from(document.querySelectorAll(main)).some(available);
  };
  const content = new MutationObserver(updateSkip);
  content.observe(document.body, { subtree: true, childList: true, attributes: true,
    attributeFilter: ['hidden', 'aria-hidden', 'inert', 'role'] });
  container.prepend(host);
  localize();
  updateSkip();
  return () => {
    observer.disconnect();
    content.disconnect();
    if (dialog.open) dialog.close();
    host.remove();
  };
}

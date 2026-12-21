// The frame around every screen: side menu on computers, bottom bar on phones.
import { A, Icon, Logo, html, t, useStore } from './core.js';

const MENU = [['home', 'home', 'Home'], ['findings', 'list', 'Findings'], ['review', 'flag', 'Check first'], ['unknowns', 'group', 'Unknown groups'], ['map', 'map', 'Map and trends'], ['ghost', 'search', 'Ghost population'], ['ask', 'chat', 'Ask Kurinji']];
const ADMIN = [['people', 'people', 'People'], ['data', 'db', 'Data and model']];
const TABS = [['home', 'home', 'Home'], ['findings', 'list', 'Findings'], ['add', 'plus'], ['unknowns', 'group', 'Unknown'], ['ask', 'chat', 'Ask']];

export const Bell = ({ fill = 'fill' }) => {
  const { fresh } = useStore();
  return html`<${A} to="alerts" class=${`iconbtn ${fill} ${fresh ? 'dot' : ''}`} aria-label=${t('Alerts')}><${Icon} name="bell" size=${23}/><//>`;
};
export function Frame({ at, children, class: c = '' }) {
  const { me } = useStore();
  const link = ([to, icon, name]) => html`<${A} to=${to} class=${at === to ? 'on' : ''} aria-current=${at === to ? 'page' : null}><${Icon} name=${icon}/>${t(name)}<//>`;
  return html`<div class=${`page ${c} ${me.prefs.big ? 'big' : ''}`}>
    <nav class="rail" aria-label=${t('Main menu')}>
      <${A} to="home" class="brand"><${Logo} size=${46} light/>Kurinji<//>
      <${A} to="add" class="btn"><${Icon} name="plus" w=${2.2}/>${t('Add a finding')}<//>
      ${MENU.map(link)}
      ${me.role === 'admin' && html`<hr/>${ADMIN.map(link)}`}
      <div class="end">${link(['profile', 'user', 'Profile'])}${link(['settings', 'gear', 'Settings'])}</div>
    </nav>
    <div class="body" style="position:relative;flex:1;display:flex;flex-direction:column;min-width:0">${children}
      <nav class="tabbar" aria-label=${t('Main menu')}>${TABS.map(([to, icon, name]) => html`<${A} to=${to} class=${name ? (at === to ? 'on' : '') : 'plus'} aria-label=${name ? null : t('Add a finding')}><${Icon} name=${icon} size=${name ? 24 : 30} w=${at === to ? 2.2 : 1.8}/>${name && t(name)}<//>`)}</nav>
    </div></div>`;
}
// A normal screen: hills behind a title, then the content.
export const Screen = ({ at, title, sub, back, side, up, children, plain }) => html`<${Frame} at=${at}>
  <picture><source media="(min-width:960px)" srcset="/assets/bg/w_assistant.jpg?v=3"/><img class=${`sky ${up ? 'up' : ''}`} src="/assets/bg/assistant.jpg?v=3" alt=""/></picture>
  <main class="main">
    ${!plain && html`<header class="head"><div class="row only-phone">${back && html`<${A} to=${back} class="iconbtn" style="margin-left:-12px" aria-label=${t('Back')}><${Icon} name="back" size=${26} w=${2.2}/><//>`}<span class="grow"></span><${Bell}/></div>
      <div class="row between wrap"><div class="grow"><h1>${title}</h1>${sub && html`<p>${sub}</p>`}</div>${side}<span class="wide"><${Bell}/></span></div></header>`}
    ${children}
  </main><//>`;
export const Full = ({ bg, class: c, children }) => html`<div class=${`full ${c}`}><picture><source media="(min-width:960px)" srcset=${`/assets/bg/w_${bg[1]}.jpg?v=3`}/><img src=${`/assets/bg/${bg[0]}.jpg?v=3`} alt=""/></picture><div class="in">${children}</div></div>`;

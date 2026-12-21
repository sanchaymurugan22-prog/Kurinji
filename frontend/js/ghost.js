// The Ghost Population (bonus mission): what is really disappearing, and what is only no longer being detected.
import { A, Btn, Fact, Icon, Meter, Note, Pair, Panel, Wait, api, html, say, t, useLoad, useStore, when } from './core.js';
import { useEffect, useState } from '/assets/vendor/preact-htm.js';
import { Screen } from './frame.js';

const LABEL = {
  real_loss: ['Real loss', 'Was there, and is really gone now', '#b5452f', '#fff'],
  ghost: ['Ghost', 'Looks lost in the data, but is still there', '#5e51c9', '#fff'],
  false_gain: ['False increase', 'Looks new in the data, but is not there', '#f5bd4a', '#12261b'],
  real_gain: ['Real gain', 'Was not there, and has really arrived', '#1d6b45', '#fff'],
  unsure: ['Not sure yet', 'Needs a field visit to be sure', '#fff', '#12261b'],
  steady_there: ['Still there', 'No change', '#dbe6d8', '#12261b'],
  steady_absent: ['Not there', 'No change', '#eef4eb', '#4b5f52'],
};
const GUILD = { canopy_bird: 'Canopy bird', ground_mammal: 'Ground mammal', amphibian: 'Amphibian', nocturnal_mammal: 'Night mammal', understory_bird: 'Undergrowth bird' };
const REGION = { NORTH: 'North', CENTRAL: 'Central', SOUTH: 'South' };
const TABS = [['', 'What is really happening'], ['sites', 'Sites and animals'], ['plan', 'Field visit plan'], ['sure', 'How sure we are']];
const pc = (n) => `${Math.round(n * 100)}%`;
export const Tag = ({ k, small }) => { const [name, , bg, fg] = LABEL[k]; return html`<span class="gtag" style=${`background:${bg};color:${fg};${k === 'unsure' ? 'border:1.5px solid #64806d;' : ''}${small ? 'font-size:14px;min-height:28px;padding:0 10px' : ''}`}>${t(name)}</span>`; };

export function Ghost({ id }) {
  const { me } = useStore();
  const [d, error, again] = useLoad('/api/ghost');
  const [busy, setBusy] = useState('');
  useEffect(() => { if (!d?.busy) return; const i = setInterval(again, 8000); return () => clearInterval(i); }, [d?.busy]);
  const tab = id && id.startsWith('SITE-') ? 'sites' : id || '';
  const head = (body) => html`<${Screen} at="ghost" title=${t('Ghost population')} back="home" sub=${t('Which animals are really disappearing, and which are only no longer being detected.')}>
    <div class="tabs ink" role="tablist">${TABS.map(([k, n]) => html`<${A} to=${k ? `ghost/${k}` : 'ghost'} role="tab" aria-selected=${tab === k} class=${tab === k ? 'on' : ''}>${t(n)}<//>`)}</div>${body}<//>`;
  if (!d) return head(html`<${Wait} error=${error} again=${again}/>`);
  if (!d.ready) return head(html`<${Panel}><div class="empty">${d.busy ? html`<span class="spin"></span>${t('Kurinji is working out the results. This takes a few minutes.')}<small>${t(d.step)}</small>` : t(d.error || 'The results are not ready yet. Start Kurinji on its computer first.')}</div><//>`);
  const ask = async (what) => {
    setBusy(what);
    try {
      if (what === 'run') { await api('/api/ghost/run', { method: 'POST' }); say(t('Kurinji is working out the results again.')); await again(); }
      if (what === 'lock') { await api('/api/ghost/lock', { method: 'POST' }); say(t('The results are locked on Polygon.')); await again(); }
      if (what === 'check') { const r = await api('/api/ghost/chain'); say(t(r.record === 'same' ? 'Polygon has the same code' : r.record === 'different' ? 'Polygon has a different code' : 'Not locked yet')); }
    } catch (e) { say(e.message); }
    setBusy('');
  };
  const staff = me.role !== 'officer';
  const body = tab === 'sites' ? html`<${Sites} d=${d} id=${id && id.startsWith('SITE-') ? id : null}/>` : tab === 'plan' ? html`<${Plan} d=${d}/>` : tab === 'sure' ? html`<${Sure} d=${d} staff=${staff} busy=${busy} ask=${ask}/>` : html`<${Overview} d=${d}/>`;
  return head(html`${d.busy && html`<${Note} icon="clock">${t('Kurinji is working out the results again.')} ${t(d.step)}<//>`}${body}`);
}

// ---------- the big picture
function Overview({ d }) {
  const sum = (k) => d.regions.reduce((s, r) => s + r[k], 0);
  return html`<div class="cols"><div>
    <${Panel} tone="night"><h2>${t('The raw data says one thing. The forest says another.')}</h2>
      <div class="gbig">${[['losses', 'real_loss'], ['ghosts', 'ghost'], ['false_gains', 'false_gain']].map(([k, l]) => html`<div><b>${sum(k)}</b><${Tag} k=${l}/><small>${t(LABEL[l][1])}</small></div>`)}</div>
      <p class="soft" style="margin-top:14px">${t('Counted over {n} sites and 10 animals, from the first wave (W0) to the last (W3).', { n: d.data.sites })}</p><//>
    <${Panel} title=${t('Animals per site, in each region')}>
      <p class="soft">${t('The dashed line is what the detectors reported. The green line is what Kurinji works out is really there, with its range.')}</p>
      <div class="gregions">${[...d.regions].sort((a, b) => a.rank - b.rank).map((r) => html`<div><div class="gname"><b>${t(REGION[r.region])}</b><span class="gtag" style="background:#12261b;color:#fff;font-size:14px;min-height:28px;padding:0 10px">${t('Priority {n}', { n: r.rank })}</span>
        <small class="soft">${t('{a} real losses, {b} ghosts, {c} false increases', { a: r.losses, b: r.ghosts, c: r.false_gains })}</small></div>
        <${Lines} raw=${r.raw} real=${r.real} low=${r.low} high=${r.high}/></div>`)}</div>
      <div class="legend" style="margin-top:12px"><span><i style="background:#c99a2e"></i>${t('Reported by detectors')}</span><span><i style="background:#1d6b45"></i>${t('Really there')}</span></div><//>
    <${Panel} title=${t('The animals')}><div class="rows">${d.species.map((s) => html`<div class="item"><span class="round" style="width:52px;height:52px;font-weight:700;font-size:15px">${s.species}</span><span class="text"><b>${t(GUILD[s.guild] || s.guild)}</b>
      <small>${t('Reported at {a} sites, then {b}. Really there at {c}, then {d}.', { a: s.raw[0], b: s.raw[3], c: Math.round(s.real[0]), d: Math.round(s.real[3]) })}</small>
      <small>${t('{a} real losses, {b} ghosts, {c} false increases', { a: s.losses, b: s.ghosts, c: s.false_gains })}. ${t('Protection weight {n}', { n: s.weight })}</small></span></div>`)}</div><//></div>
  <div><${Panel} title=${t('Why the raw data misleads')}><div class="facts">
      <${Fact} icon="clock" title=${t('Detectors were switched off')} text=${t('Off: {a} in W0, {b} in W3. Fewer working minutes means more animals are missed.', { a: pc(d.waves[0].off), b: pc(d.waves[3].off) })}/>
      <${Fact} icon="wave" title=${t('New firmware gives false alarms')} text=${t('From W2, {a} of detectors run firmware F2. It reports an absent animal {b} of the time, against {c} before.', { a: pc(d.waves[2].new_firmware), b: pc(d.machines.F2_absent), c: pc(d.machines.F1_absent) })}/>
      <${Fact} icon="map" title=${t('The forest is really changing')} text=${t('Tree cover fell from {a} to {b}. This causes the real losses.', { a: pc(d.waves[0].canopy), b: pc(d.waves[3].canopy) })}/></div><//>
    <${Panel} title=${t('Check these regions first')}><div class="facts">${[...d.regions].sort((a, b) => a.rank - b.rank).map((r) => html`<${Meter} name=${`${r.rank}. ${t(REGION[r.region])}`} value=${t('Loss risk {a}, doubt {b}', { a: r.loss_risk.toFixed(1), b: r.doubt.toFixed(1) })} part=${r.priority / 2}/>`)}</div>
      <p class="soft" style="margin-top:12px">${t('Priority joins the risk of real losses of protected animals with how unsure the answers still are.')}</p><//>
    <${Panel} tone="warm"><div class="row"><${Icon} name="flag"/><b class="grow">${t('{n} sites chosen for field visits, using {a} of {b} units.', { n: d.plan.sites.length, a: d.plan.used, b: d.plan.budget })}</b></div><${A} to="ghost/plan" class="link">${t('See the plan')}<//><//></div></div>`;
}

// A small line chart: reported (dashed) against really there (with range), for W0..W3.
function Lines({ raw, real, low, high }) {
  const all = [...raw, ...low, ...high], lo = Math.floor(Math.min(...all) - 0.5), hi = Math.ceil(Math.max(...all) + 0.5);
  const x = (i) => 40 + i * 95, y = (v) => 112 - ((v - lo) / (hi - lo)) * 96;
  const path = (a) => a.map((v, i) => `${i ? 'L' : 'M'}${x(i)} ${y(v)}`).join(' ');
  const band = `${high.map((v, i) => `${i ? 'L' : 'M'}${x(i)} ${y(v)}`).join(' ')} ${[3, 2, 1, 0].map((i) => `L${x(i)} ${y(low[i])}`).join(' ')}Z`;
  return html`<svg viewBox="0 0 360 136" role="img" aria-label=${`${t('Reported by detectors')}: ${raw.join(', ')}. ${t('Really there')}: ${real.join(', ')}`} style="width:100%;height:auto">
    ${[lo, (lo + hi) / 2, hi].map((v) => html`<line x1="30" x2="335" y1=${y(v)} y2=${y(v)} stroke="#d5e0d3"/><text x="24" y=${y(v) + 4} text-anchor="end" font-size="12" fill="#4b5f52">${+v.toFixed(1)}</text>`)}
    <path d=${band} fill="#8fbf9f" opacity=".45"/><path d=${path(raw)} fill="none" stroke="#c99a2e" stroke-width="3" stroke-dasharray="7 6"/>
    <path d=${path(real)} fill="none" stroke="#1d6b45" stroke-width="3.5"/>${real.map((v, i) => html`<circle cx=${x(i)} cy=${y(v)} r="4.5" fill="#1d6b45"/><text x=${x(i)} y="132" text-anchor="middle" font-size="13" fill="#4b5f52">W${i}</text>`)}</svg>`;
}

// ---------- every site and animal
function Sites({ d, id }) {
  const [show, setShow] = useState('real_loss'), [region, setRegion] = useState('all'), [many, setMany] = useState(25);
  const site = (i) => d.sites[i];
  const list = d.cells.filter((c) => (show === 'all' || d.labels[c[2]] === show) && (region === 'all' || site(c[0]).region === region));
  const one = id && d.sites.find((s) => s.site === id);
  const order = list.sort((a, b) => b[6] - a[6] || a[0] - b[0]).slice(0, many);
  useEffect(() => setMany(25), [show, region]);
  return html`<div class="cols"><div>
    <div class="chips" role="group" aria-label=${t('Show')}>${['real_loss', 'ghost', 'false_gain', 'unsure', 'all'].map((k) => html`<button type="button" class=${`chip ${k === show ? 'on' : ''}`} aria-pressed=${k === show} onClick=${() => setShow(k)}>${t(k === 'all' ? 'All' : LABEL[k][0])}</button>`)}</div>
    <div class="chips" role="group" aria-label=${t('Region')}>${['all', 'NORTH', 'CENTRAL', 'SOUTH'].map((k) => html`<button type="button" class=${`chip edge ${k === region ? 'on' : ''}`} aria-pressed=${k === region} onClick=${() => setRegion(k)}>${t(k === 'all' ? 'All regions' : REGION[k])}</button>`)}</div>
    <${Panel} tone="list">${order.length ? html`<div class="rows">${order.map((c) => { const s = site(c[0]); return html`<${A} to=${`ghost/${s.site}`} class="item"><span class="text"><span class="row wrap tight"><b>${s.site} · ${d.species_names[c[1]]}</b><${Tag} k=${d.labels[c[2]]} small/></span>
      <small>${t(REGION[s.region])}, ${s.set}. ${t('Chance it is there: {a} in W0, {b} in W3.', { a: `${c[3][0]}%`, b: `${c[3][3]}%` })} ${t('Chance of a real loss: {n}', { n: `${c[6]}%` })}</small></span><${Icon} name="next" w=${2}/><//>`; })}</div>
      ${list.length > many && html`<button type="button" class="link" style="width:100%;justify-content:center" onClick=${() => setMany(many + 25)}>${t('Show more ({n} left)', { n: list.length - many })}</button>`}` : html`<div class="empty">${t('Nothing here.')}</div>`}<//></div>
  <div class=${one ? 'gfirst' : ''}>${one ? html`<${OneSite} d=${d} s=${one}/>` : html`<${Panel} title=${t('How to read this')}><div class="facts">${Object.keys(LABEL).slice(0, 5).map((k) => html`<div class="row" style="align-items:flex-start"><${Tag} k=${k} small/><span class="soft">${t(LABEL[k][1])}</span></div>`)}</div>
    <p class="soft" style="margin-top:14px">${t('Open a site to see every animal, wave by wave.')}</p><//>`}</div></div>`;
}

function OneSite({ d, s }) {
  const i = d.sites.indexOf(s), cells = d.cells.filter((c) => c[0] === i);
  return html`<${Panel} title=${s.site} side=${s.visit && html`<span class="gtag" style="background:#f7e7b5;color:#12261b;font-size:14px;min-height:28px;padding:0 10px">${t('Field visit')}</span>`}>
    <div class="rows"><${Pair} name=${t('Region and set')}>${t(REGION[s.region])}, ${s.set === 'CAL' ? t('CAL (answers known, used to learn)') : t('BLIND (no answers, judged later)')}<//>
      <${Pair} name=${t('Total working minutes of its 12 detectors, W0 to W3')}>${s.minutes.join(' · ')}<//><${Pair} name=${t('Tree cover, W0 to W3')}>${s.canopy.map(pc).join(' · ')}<//><${Pair} name=${t('Cost of a field visit')}>${s.cost} ${t('units')}<//></div>
    <div class="gsite">${cells.map((c) => html`<div><div class="row between"><b>${d.species_names[c[1]]}</b><${Tag} k=${d.labels[c[2]]} small/></div>
      <div class="gwaves">${c[3].map((p, w) => html`<div title=${`W${w}: ${p}% (${c[4][w]}–${c[5][w]}%)`}><span class="gbar"><i style=${`height:${p}%`}></i><u style=${`bottom:${c[4][w]}%;height:${Math.max(c[5][w] - c[4][w], 2)}%`}></u></span><small>W${w}</small><em class=${c[9][w] === 1 ? 'yes' : c[9][w] === 0 ? 'no' : ''}>${c[9][w] === 1 ? '●' : c[9][w] === 0 ? '○' : '–'}</em></div>`)}</div>
      <small class="soft">${t('Chance of a real loss: {n}', { n: `${c[6]}% (${c[7][0]}–${c[7][1]}%)` })}</small></div>`)}</div>
    <p class="soft" style="margin-top:12px">${t('Bars: chance the animal is there, with its range. ● reported by detectors, ○ not reported.')}</p><//>`;
}

// ---------- field visits
function Plan({ d }) {
  const by = (r) => d.sites.filter((s) => s.visit && s.region === r);
  return html`<div class="cols"><div>
    <${Panel} tone="night"><h2>${t('{n} sites, {a} of {b} units', { n: d.plan.sites.length, a: d.plan.used, b: d.plan.budget })}</h2><p class="soft">${t('At least {n} sites in each region. Chosen so the visits fix the most likely mistakes, weighted by how protected each animal is.', { n: d.plan.least })}</p><//>
    ${['NORTH', 'CENTRAL', 'SOUTH'].map((r) => html`<${Panel} title=${t(REGION[r])} side=${html`<span class="soft">${by(r).reduce((n, s) => n + s.cost, 0)} ${t('units')}</span>`}><div class="rows">${by(r).sort((a, b) => b.value - a.value).map((s) => html`<${A} to=${`ghost/${s.site}`} class="item"><span class="round" style="width:46px;height:46px;font-weight:700">${s.cost}</span><span class="text"><b>${s.site}</b><small>${t('{a} real losses, {b} not sure. Value {c}.', { a: s.losses, b: s.unsure, c: s.value.toFixed(1) })}</small></span><${Icon} name="next" w=${2}/><//>`)}</div><//>`)}</div>
  <div><${Panel} title=${t('How the sites were chosen')}><div class="facts">
      <${Fact} icon="search" title=${t('Only BLIND sites')} text=${t('CAL sites already have answers, so a visit there teaches nothing new.')}/>
      <${Fact} icon="q" title=${t('Value of a visit')} text=${t('For every animal: the chance our answer is wrong, now and for the loss, times its protection weight.')}/>
      <${Fact} icon="check" title=${t('The best mix, worked out exactly')} text=${t('Every possible mix within the budget was compared, with at least 2 sites per region.')}/></div><//>
    <${Panel} title=${t('Download')}><div class="stack tight">${DOWNLOADS.map(([n, f]) => html`<${Btn} kind="line" icon="doc" onClick=${() => save(n, f(d))}>${n}<//>`)}</div><//></div></div>`;
}

// ---------- how sure
function Sure({ d, staff, busy, ask }) {
  const c = d.check, fx = Object.entries(d.data.fixes).filter(([k]) => k !== 'Rows read');
  return html`<div class="cols"><div>
    <${Panel} title=${t('Tested on CAL sites it never saw')}><p class="soft">${t('The 60 CAL sites were split in 5 parts. Each part was answered by a model that learned only from the other parts.')}</p>
      <div class="facts" style="margin-top:14px"><${Meter} name=${t('Kurinji: right about presence')} value=${pc(c.ours.accuracy)} part=${c.ours.accuracy}/><${Meter} name=${t('Raw detections: right about presence')} value=${pc(c.raw.accuracy)} part=${c.raw.accuracy} pale/>
        <${Meter} name=${t('Kurinji: real losses that are true')} value=${pc(c.losses.ours.precision)} part=${c.losses.ours.precision}/><${Meter} name=${t('Raw detections: losses that are true')} value=${pc(c.losses.raw.precision)} part=${c.losses.raw.precision} pale/>
        <${Meter} name=${t('Kurinji: true losses found')} value=${pc(c.losses.ours.recall)} part=${c.losses.ours.recall}/><${Meter} name=${t('Raw detections: true losses found')} value=${pc(c.losses.raw.recall)} part=${c.losses.raw.recall} pale/></div><//>
    <${Panel} title=${t('When Kurinji says a chance, is it right?')}><div class="rows">${c.calibration.filter((b) => b.n).map((b) => html`<${Pair} name=${t('Said {a} to {b}', { a: pc(b.from), b: pc(b.to) })}>${t('Said {a} on average, really {b} ({n} answers)', { a: pc(b.said), b: pc(b.true), n: b.n })}<//>`)}</div><//>
    <${Panel} title=${t('Problems fixed in the data')}><div class="rows">${fx.map(([k, n]) => html`<${Pair} name=${t(k)}>${n}<//>`)}</div><//></div>
  <div><${Panel} title=${t('How it works')}><div class="facts">
      <${Fact} icon="wave" title=${t('1. How detectors miss')} text=${t('Learned from CAL sites: the chance to catch an animal that is there, or report one that is not, from working minutes, noise, rain, blockage, firmware and time.')}/>
      <${Fact} icon="map" title=${t('2. How the forest changes')} text=${t('Learned from CAL sites: how tree cover, damage and water make an animal stay, leave or arrive.')}/>
      <${Fact} icon="search" title=${t('3. All 16 histories')} text=${t('For each site and animal, every history over the 4 waves is scored. This gives the chance it is there, and of a real loss.')}/>
      <${Fact} icon="q" title=${t('4. A range for every answer')} text=${t('Everything was learned again {n} times on resampled CAL sites. The range covers 90% of the answers.', { n: d.rounds })}/>
      <${Fact} icon="shield" title=${t('5. BLIND sites stay blind')} text=${t('No answer of a BLIND site is ever read. It all runs on this computer, without internet.')}/></div><//>
    <${Panel} title=${t('Proof on Polygon')}><div class="rows"><${Pair} name=${t('Fingerprint of the results')}><span title=${d.fingerprint}>${d.fingerprint.slice(0, 16).replace(/(.{4})(?=.)/g, '$1 ')}</span><//>
      <${Pair} name=${t('Polygon record')}>${d.tx ? html`<a href=${`https://amoy.polygonscan.com/tx/${d.tx}`} target="_blank" rel="noopener">${d.tx.slice(0, 6)}…${d.tx.slice(-4)}</a>` : t('Not locked yet')}<//>${d.locked_at && html`<${Pair} name=${t('Locked on')}>${when(d.locked_at)}<//>`}<${Pair} name=${t('Worked out on')}>${d.made}<//></div>
      <div class="stack tight" style="margin-top:12px">${d.tx ? html`<${Btn} kind="line" icon="shield" onClick=${() => ask('check')} disabled=${!!busy}>${t(busy === 'check' ? 'Asking Polygon' : 'Check it on Polygon')}<//>` : staff && html`<${Btn} icon="shield" onClick=${() => ask('lock')} disabled=${!!busy}>${t(busy === 'lock' ? 'Asking Polygon' : 'Lock it on Polygon now')}<//>`}
        ${staff && html`<${Btn} kind="line" icon="clock" onClick=${() => ask('run')} disabled=${!!busy || d.busy}>${t('Work it out again')}<//>`}</div><//></div></div>`;
}

// ---------- files for the judges, made on this device
const rowsOf = (d, fn) => d.cells.map(fn).flat();
const DOWNLOADS = [
  ['blind_occupancy.csv', (d) => [['site_id', 'species_id', 'wave', 'p_occupied', 'p_low_90', 'p_high_90', 'occupied_pred', 'detected_raw'],
    ...rowsOf(d, (c) => d.sites[c[0]].set !== 'BLIND' ? [] : [0, 1, 2, 3].map((w) => [d.sites[c[0]].site, d.species_names[c[1]], `W${w}`, c[3][w] / 100, c[4][w] / 100, c[5][w] / 100, +(c[3][w] >= 50), c[9][w] < 0 ? '' : c[9][w]]))]],
  ['trends.csv', (d) => [['site_id', 'set', 'region', 'species_id', 'label', 'p_real_loss', 'loss_low_90', 'loss_high_90', 'p_real_gain', 'p_W0', 'p_W3', 'raw_W0', 'raw_W3'],
    ...d.cells.map((c) => { const s = d.sites[c[0]]; return [s.site, s.set, s.region, d.species_names[c[1]], d.labels[c[2]], c[6] / 100, c[7][0] / 100, c[7][1] / 100, c[8] / 100, c[3][0] / 100, c[3][3] / 100, c[9][0], c[9][3]]; })]],
  ['field_plan.csv', (d) => [['site_id', 'region', 'audit_cost', 'value', 'real_losses', 'unsure'], ...d.sites.filter((s) => s.visit).map((s) => [s.site, s.region, s.cost, s.value, s.losses, s.unsure]), [], ['total_cost', d.plan.used, 'budget', d.plan.budget]]],
  ['regions.csv', (d) => [['region', 'priority_rank', 'priority', 'real_losses', 'ghosts', 'false_gains', 'raw_W0', 'raw_W1', 'raw_W2', 'raw_W3', 'real_W0', 'real_W1', 'real_W2', 'real_W3'],
    ...[...d.regions].sort((a, b) => a.rank - b.rank).map((r) => [r.region, r.rank, r.priority, r.losses, r.ghosts, r.false_gains, ...r.raw, ...r.real])]],
];
function save(name, rows) {
  const text = rows.map((r) => r.map((v) => (/[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : v)).join(',')).join('\n');
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' })); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

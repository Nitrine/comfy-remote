'use strict';
const $ = (s) => document.querySelector(s);
const RATIOS = [['1:1', 1024, 1024], ['4:3', 896, 1152], ['3:2', 832, 1216], ['16:9', 768, 1344], ['21:9', 640, 1536]];
const ACTIVE = new Set(['queued', 'running']);

const store = {
  get(k, d) { try { const v = localStorage.getItem('cr.' + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('cr.' + k, JSON.stringify(v)); } catch { /* 저장 불가 환경 */ } },
};

const S = {
  workflows: [],
  wf: store.get('wf', null),
  presetByWf: store.get('presetByWf', {}),
  ratio: store.get('ratio', '3:2'),
  portrait: store.get('portrait', true),
  count: store.get('count', 1),
  seedLock: false,
  lockedSeed: null,
  state: {},
  jobs: new Map(),
  group: null,
  selected: null,
  tags: null,
  mode: store.get('mode', 'make'),
  editImage: store.get('editImage', null),
  editCount: 1,
  selecting: false,
  picked: new Set(),
  chars: [],
  character: store.get('character', null),
  charText: store.get('charText', ''),
  parts: Object.assign({ pose: '', scene: '', bg: '', caption: '' }, store.get('parts', null) || { scene: store.get('draft', '') }),
  ptab: store.get('ptab', 'pose'),
};

// 장면 칸: 자세 / 상황 / 배경 (+ Anima는 영어 문장)
const PTABS = [
  { key: 'pose', name: '자세', label: '포즈 · 표정 · 시선', ph: 'sitting, crossed legs, light smile, looking at viewer' },
  { key: 'scene', name: '상황', label: '행동 · 소품 · 옷 바꾸기', ph: 'holding cup, coffee, open book, cardigan' },
  { key: 'bg', name: '배경', label: '장소 · 시간 · 빛 · 구도', ph: 'cafe, window, rain, night, warm lighting, upper body' },
  { key: 'caption', name: '문장', label: '영어 문장: 배치 · 관계 · 분위기', ph: 'She sits by the rainy window, smiling over the rim of her cup.', anima: true },
];
const isAnima = (wf) => !!wf && (wf.assist === 'anima' || wf.key.includes('anima'));
const ptabsFor = (wf) => PTABS.filter((t) => !t.anima || isAnima(wf));

// 편집 지시문 틀: [ ] 부분만 바꿔 쓰기
const EDIT_TEMPLATES = [
  ['배경 교체', 'Change the background to [new background]. Match the lighting and shadows on the person. Keep the person, face, pose and outfit unchanged.'],
  ['애니풍 변환', 'Convert the entire image into an anime illustration with clean line art, cel shading and flat colors. Keep the composition, pose and hairstyle.'],
  ['의상 교체', 'Change the outfit to [new outfit with color and material]. Match the existing lighting and shadows. Keep the face, hair and background unchanged.'],
  ['물체 제거', 'Remove the [object]. Fill the area naturally so it matches the surrounding background. Keep everything else unchanged.'],
  ['밤으로', 'Change the scene to nighttime with a dark blue sky and warm streetlights, adding soft rim light on the person and long shadows. Keep the person unchanged.'],
  ['표정 변경', 'Change the facial expression to [expression]. Keep the identity, hair, outfit and background unchanged.'],
];

// ---------- 공통 ----------
async function api(path, opts = {}) {
  const o = { ...opts };
  if (o.json !== undefined) {
    o.method = o.method || 'POST';
    o.headers = { 'Content-Type': 'application/json' };
    o.body = JSON.stringify(o.json);
    delete o.json;
  }
  const r = await fetch(path, o);
  let data = null;
  try { data = await r.json(); } catch { /* 본문 없음 */ }
  if (!r.ok) throw new Error((data && data.detail) || r.statusText);
  return data;
}

let toastTimer;
function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3500);
}

function el(tag, props = {}, children = []) {
  const e = document.createElement(tag);
  Object.assign(e, props);
  for (const c of [].concat(children)) e.append(c);
  return e;
}

function setMode(m) {
  S.mode = m;
  document.body.dataset.mode = m;
  store.set('mode', m);
  for (const b of document.querySelectorAll('#mode-switch button')) b.classList.toggle('on', b.dataset.mode === m);
}

function showTab(tab) {
  if (tab === 'make' || tab === 'edit') setMode(tab);
  if (window.matchMedia('(min-width:1100px)').matches) return;
  document.body.dataset.tab = tab;
  window.scrollTo(0, 0);
}

const wfOf = (key) => S.workflows.find((w) => w.key === key);
const shownWfs = () => S.workflows.filter((w) => !w.hidden);
const editWf = () => shownWfs().find((w) => w.kind === 'edit');
const currentWf = () => { const w = wfOf(S.wf); return (w && !w.hidden ? w : null) || shownWfs().find((x) => x.kind === 'txt2img') || shownWfs()[0] || S.workflows[0]; };
const currentPreset = () => {
  const wf = currentWf();
  if (!wf) return null;
  const key = S.presetByWf[wf.key] ?? wf.default_preset;
  return wf.presets.find((p) => p.key === key) || null;
};

function dims() {
  const r = RATIOS.find((x) => x[0] === S.ratio) || RATIOS[2];
  return S.portrait ? [r[1], r[2]] : [r[2], r[1]];
}

// ---------- 렌더링: 생성 패널 ----------
function renderWorkflows() {
  const box = $('#wf-switch');
  box.replaceChildren();
  for (const w of shownWfs().filter((x) => x.kind === 'txt2img')) {
    const b = el('button', { type: 'button', textContent: w.name, className: w.key === currentWf()?.key ? 'on' : '' });
    if (w.problems.length) b.title = '매핑 문제: ' + w.problems.join(' / ');
    b.onclick = () => { S.wf = w.key; store.set('wf', w.key); closePresetEditor(); renderAll(); };
    box.append(b);
  }
  const add = el('button', { type: 'button', textContent: '+', className: 'wf-add', title: '워크플로 추가 (ComfyUI에서 내보내기(API)로 저장한 JSON)' });
  add.setAttribute('aria-label', '워크플로 추가');
  add.onclick = pickWorkflowFile;
  box.append(add);
}

function pickWorkflowFile() {
  const input = el('input', { type: 'file', accept: '.json,application/json' });
  input.onchange = async () => {
    const f = input.files[0];
    if (!f) return;
    const fd = new FormData();
    fd.append('file', f);
    try {
      const r = await api('/api/workflows/upload', { method: 'POST', body: fd });
      S.workflows = r.workflows;
      const w = r.workflow;
      if (w && w.kind === 'txt2img') { S.wf = w.key; store.set('wf', w.key); }
      renderAll();
      if (!w) toast('올렸지만 불러오지 못했어요. 파일을 확인해 주세요');
      else if (w.problems.length) toast(`'${w.name}' 추가했어요. 매핑 확인 필요: ${w.problems[0]}`);
      else toast(w.kind === 'edit' ? `'${w.name}' 추가했어요 (편집 탭에서 써요)` : `'${w.name}' 추가했어요`);
    } catch (e) { toast(e.message); }
  };
  input.click();
}

function renderPresets() {
  const wf = currentWf();
  const box = $('#presets');
  box.replaceChildren();
  if (!wf) return;
  const cur = currentPreset();
  for (const p of wf.presets) {
    const b = el('button', { type: 'button', textContent: p.label, className: (cur && cur.key === p.key ? 'on ' : '') + (p.nsfw ? 'nsfw ' : '') + (p.edited || p.custom ? 'edited' : '') });
    if (p.edited) b.title = '고정 프롬프트를 고친 프리셋';
    b.onclick = () => { S.presetByWf[wf.key] = p.key; store.set('presetByWf', S.presetByWf); closePresetEditor(); renderPresets(); emit('render'); };
    box.append(b);
  }
  const add = el('button', { type: 'button', textContent: '+ 새 프리셋', className: 'add' });
  add.onclick = () => openPresetEditor(null);
  box.append(add);
  $('#fixed-edit').hidden = !cur;
  $('#fixed-text').textContent = cur && cur.fixed ? cur.fixed : '(고정 태그 없음)';
  $('#fixed-neg').hidden = !(cur && cur.negative_extra);
  $('#fixed-neg').textContent = cur && cur.negative_extra ? '부정 + ' + cur.negative_extra : '';
  const neg = $('#negative');
  const saved = store.get('neg.' + wf.key, null);
  neg.value = saved ?? wf.defaults.negative ?? '';
}

function renderRatios() {
  const box = $('#ratios');
  box.replaceChildren();
  for (const [label, a, b] of RATIOS) {
    const [w, h] = S.portrait ? [a, b] : [b, a];
    const k = 20 / Math.max(w, h);
    const icon = el('i');
    icon.style.width = Math.round(w * k) + 'px';
    icon.style.height = Math.round(h * k) + 'px';
    const btn = el('button', { type: 'button', className: label === S.ratio ? 'on' : '' }, [icon, el('span', { textContent: label })]);
    btn.onclick = () => { S.ratio = label; store.set('ratio', label); renderRatios(); };
    box.append(btn);
  }
  $('#ori-portrait').classList.toggle('on', S.portrait);
  $('#ori-landscape').classList.toggle('on', !S.portrait);
  const [w, h] = dims();
  const up = currentWf()?.upscale || 1;
  $('#res-base').textContent = `${w} × ${h}`;
  $('#res-final').textContent = up > 1 ? `최종 ${Math.round(w * up)} × ${Math.round(h * up)} (×${up})` : '';
}

function renderSeedCount() {
  $('#seed-label').textContent = S.seedLock ? `고정 ${S.lockedSeed}` : '랜덤';
  $('#seed-btn').classList.toggle('on', S.seedLock);
  $('#count').textContent = S.count;
  $('#gen-btn').firstChild.textContent = S.count > 1 ? `${S.count}장 생성 ` : '생성 ';
}

function renderAll() {
  renderWorkflows();
  renderPresets();
  renderPromptTabs();
  renderRatios();
  renderSeedCount();
  emit('render');
}

// ---------- 장면 칸 탭 ----------
function composePrompt(wf = currentWf()) {
  const tags = ['pose', 'scene', 'bg'].map((k) => (S.parts[k] || '').trim().replace(/^[,\s]+|[,\s]+$/g, '')).filter(Boolean).join(', ');
  const cap = isAnima(wf) ? (S.parts.caption || '').trim() : '';
  return tags && cap ? `${tags}. ${cap}` : (tags || cap);
}

function saveParts() {
  store.set('parts', S.parts);
  store.set('ptab', S.ptab);
}

function setPtab(key) {
  S.ptab = key;
  saveParts();
  renderPromptTabs();
  $('#prompt').focus();
}

function renderPromptTabs() {
  const tabs = ptabsFor(currentWf());
  if (!tabs.some((t) => t.key === S.ptab)) S.ptab = 'pose';
  const box = $('#ptabs');
  box.style.gridTemplateColumns = `repeat(${tabs.length}, minmax(0, 1fr))`;
  box.replaceChildren();
  for (const t of tabs) {
    const b = el('button', { type: 'button', className: (S.parts[t.key] || '').trim() ? 'filled' : '' }, [t.name, el('i')]);
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-selected', String(t.key === S.ptab));
    b.onclick = () => setPtab(t.key);
    box.append(b);
  }
  const cur = tabs.find((t) => t.key === S.ptab);
  const ta = $('#prompt');
  if (ta.value !== (S.parts[S.ptab] || '')) ta.value = S.parts[S.ptab] || '';
  ta.placeholder = cur.ph;
  $('#ptab-label').textContent = cur.label;
  $('#prompt-hint').textContent = cur.key === 'caption' ? '영어 문장' : '단보루 태그';
  const sum = $('#psum');
  sum.replaceChildren();
  for (const t of tabs) {
    const v = (S.parts[t.key] || '').trim();
    if (t.key === S.ptab || !v) continue;
    const b = el('button', { type: 'button' }, [el('span', { textContent: t.name }), el('span', { textContent: v })]);
    b.onclick = () => setPtab(t.key);
    sum.append(b);
  }
}

function refreshTabDots() {
  for (const [i, t] of ptabsFor(currentWf()).entries()) {
    const b = $('#ptabs').children[i];
    if (b) b.classList.toggle('filled', !!(S.parts[t.key] || '').trim());
  }
}

// ---------- 캐릭터 저장 칸 ----------
let ceKey;  // undefined = 닫힘, null = 새로 만들기
let ceFromSheet = false;  // 전체 보기의 편집·새 캐릭터로 열었는지
const MANUAL = '@manual';  // 저장 안 하고 직접 입력
const curChar = () => S.chars.find((c) => c.key === S.character) || null;
const isManual = () => S.character === MANUAL;
const charPayload = () => isManual()
  ? { character: null, character_text: S.charText.trim() || null }
  : { character: S.character, character_text: null };

function setCharacter(key) {
  S.character = key;
  store.set('character', key);
  renderChars();
}

// 캐릭터가 많으면 최근에 쓴 것만 두 줄 안에 보여 주고, 나머지는 "전체 보기" 시트에서 골라요
const CHAR_FEW = 8;
const CHAR_ROWS = 2;
const manyChars = () => S.chars.length > CHAR_FEW;

function recentChars(cur) {
  const list = S.chars.map((c, i) => [c, i])
    .sort(([a, i], [b, j]) => (b.used || 0) - (a.used || 0) || j - i)
    .slice(0, CHAR_FEW).map(([c]) => c);
  return cur && !list.includes(cur) ? [cur, ...list] : list;
}

function renderChars() {
  const box = $('#chars');
  box.replaceChildren();
  if (S.character && !isManual() && !curChar() && S.chars.length) { S.character = null; store.set('character', null); }
  const cur = curChar();
  const none = el('button', { type: 'button', textContent: '없음', className: cur || isManual() ? '' : 'on' });
  none.onclick = () => { closeCharEditor(); setCharacter(null); };
  box.append(none);
  const many = manyChars();
  const chips = [];
  for (const c of many ? recentChars(cur) : S.chars) {
    const b = el('button', { type: 'button', textContent: c.name, className: 'name' + (cur && cur.key === c.key ? ' on' : '') });
    b.onclick = () => { closeCharEditor(); setCharacter(c.key); };
    box.append(b);
    chips.push(b);
  }
  const man = el('button', { type: 'button', textContent: '직접 입력', className: isManual() ? 'on' : '' });
  man.onclick = () => { closeCharEditor(); setCharacter(MANUAL); $('#char-manual-text').focus(); };
  box.append(man);
  if (many) {
    const all = el('button', { type: 'button', textContent: `전체 보기 (${S.chars.length})`, className: 'all' });
    all.setAttribute('aria-haspopup', 'dialog');
    all.onclick = () => openCharSheet();
    box.append(all);
    const rows = () => new Set([...box.children].map((b) => b.offsetTop)).size;
    while (rows() > CHAR_ROWS) {
      const i = chips.findLastIndex((b) => !b.classList.contains('on'));
      if (i < 0) break;
      chips.splice(i, 1)[0].remove();
    }
  } else {
    const add = el('button', { type: 'button', textContent: '+ 캐릭터', className: 'add' });
    add.onclick = () => openCharEditor(null);
    box.append(add);
  }
  if (ceKey === undefined) {
    $('#char-box').hidden = !cur;
    $('#char-manual').hidden = !isManual();
  }
  $('#char-text').textContent = cur ? cur.tags : '';
}

// 'kayoko (blue archive)' → 'blue archive'. 'kayoko (dress) (blue archive)' 처럼 여러 개면 마지막 괄호가 작품
function seriesOf(c) {
  for (const raw of c.tags.split(',')) {
    const t = raw.replace(/\\([()])/g, '$1').replace(/_/g, ' ').trim().replace(/^\((.*):[\d.]+\)$/, '$1');
    const m = t.match(/^[^()].*\(([^()]+)\)$/);
    if (m) return m[1].trim().toLowerCase();
  }
  return '';
}

function openCharSheet(keep = false) {
  const d = $('#char-sheet');
  if (!keep) $('#cs-q').value = '';
  const top = keep ? sheetTop : 0;
  if (!d.open) d.showModal();
  renderCharSheet();
  $('#cs-list').scrollTop = top;
}

let sheetTop = 0;  // 편집하고 돌아올 때 보던 자리
function closeCharSheet() {
  sheetTop = $('#cs-list').scrollTop;
  $('#char-sheet').close();
}

function renderCharSheet() {
  const norm = (t) => t.toLowerCase().replace(/_/g, ' ');
  const words = norm($('#cs-q').value).split(/[\s,]+/).filter(Boolean);
  const byName = (a, b) => a.name.localeCompare(b.name, 'ko');
  const hits = S.chars.filter((c) => { const t = norm(c.name + ' ' + c.tags); return words.every((w) => t.includes(w)); }).sort(byName);
  const groups = new Map();
  for (const c of hits) {
    const k = seriesOf(c);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(c);
  }
  const sorted = [...groups].sort(([a, x], [b, y]) => !a - !b || y.length - x.length || a.localeCompare(b, 'ko'));
  const favs = words.length ? [] : hits.filter((c) => c.fav);
  const sections = [...(favs.length ? [['★ 즐겨찾기', favs, 'fav']] : []), ...sorted.map(([k, list]) => [k || '기타', list, ''])];
  $('#cs-count').textContent = words.length ? `${hits.length} / ${S.chars.length}` : S.chars.length;
  $('#cs-list').replaceChildren(...sections.map(([title, list, cls]) => el('section', {}, [
    el('h3', { className: cls, textContent: `${title} (${list.length})` }), ...list.map(charRow),
  ])));
  if (!hits.length) $('#cs-list').append(el('p', { className: 'hint cs-empty', textContent: '맞는 캐릭터가 없어요' }));
}

function charRow(c) {
  const on = S.character === c.key;
  const star = el('button', { type: 'button', className: 'cs-star' + (c.fav ? ' on' : ''), textContent: c.fav ? '★' : '☆' });
  star.dataset.key = c.key;
  star.setAttribute('aria-label', `${c.name} 즐겨찾기`);
  star.setAttribute('aria-pressed', String(!!c.fav));
  star.onclick = () => toggleCharFav(c);
  const pick = el('button', { type: 'button', className: 'cs-pick', textContent: c.name });
  if (on) pick.setAttribute('aria-current', 'true');
  pick.onclick = () => { closeCharSheet(); closeCharEditor(); setCharacter(c.key); };
  const edit = el('button', { type: 'button', className: 'link-btn', textContent: '편집' });
  edit.setAttribute('aria-label', `${c.name} 편집`);
  edit.onclick = () => { closeCharSheet(); openCharEditor(c.key, '', true); };
  return el('div', { className: 'cs-row' + (on ? ' on' : '') }, [star, pick, edit]);
}

async function toggleCharFav(c) {
  try {
    const r = await api(`/api/characters/${encodeURIComponent(c.key)}/favorite`, { method: c.fav ? 'DELETE' : 'POST' });
    c.fav = r.fav;
  } catch (e) { return toast(e.message); }
  // 맨 위 즐겨찾기 묶음이 늘거나 줄어도 누른 줄이 제자리에 있게
  const list = $('#cs-list');
  const [top, before] = [list.scrollTop, list.scrollHeight];
  renderCharSheet();
  list.scrollTop = top + list.scrollHeight - before;
  [...list.querySelectorAll('.cs-star')].findLast((b) => b.dataset.key === c.key)?.focus({ preventScroll: true });
}

function openCharEditor(key, tags = '', fromSheet = false) {
  const c = key ? S.chars.find((x) => x.key === key) : null;
  ceKey = c ? c.key : null;
  ceFromSheet = fromSheet;
  $('#ce-title').textContent = c ? `'${c.name}' 편집` : '새 캐릭터';
  $('#ce-name').value = c ? c.name : '';
  $('#ce-tags').value = c ? c.tags : tags;
  $('#char-manual').hidden = true;
  $('#ce-delete').hidden = !c;
  $('#char-editor').hidden = false;
  $('#char-box').hidden = true;
  (c ? $('#ce-tags') : $('#ce-name')).focus({ preventScroll: true });
  $('#char-editor').scrollIntoView({ block: 'center' });  // 폰에서 저장·삭제 버튼이 아래 탭에 가리지 않게
}

function closeCharEditor() {
  ceKey = undefined;
  $('#char-editor').hidden = true;
  $('#char-box').hidden = !curChar();
  $('#char-manual').hidden = !isManual();
}

// 저장·취소·삭제로 편집을 끝낼 때. 전체 보기에서 왔으면 보던 자리로 돌아가요
function finishCharEditor() {
  closeCharEditor();
  if (ceFromSheet && manyChars()) openCharSheet(true);
}

async function loadChars() {
  try { S.chars = await api('/api/characters'); } catch { S.chars = []; }
  renderChars();
}

async function saveChar(e) {
  e.preventDefault();
  if (ceKey === undefined) return;
  const body = { name: $('#ce-name').value.trim(), tags: $('#ce-tags').value };
  if (!body.name) { $('#ce-name').focus(); return toast('이름을 적어주세요'); }
  try {
    const c = await api('/api/characters' + (ceKey ? '/' + encodeURIComponent(ceKey) : ''), { method: ceKey ? 'PUT' : 'POST', json: body });
    const i = S.chars.findIndex((x) => x.key === c.key);
    if (i >= 0) Object.assign(S.chars[i], c); else S.chars.push(c);
    if (i < 0) ceFromSheet = false;  // 새로 만든 건 바로 골라 주고 끝
    finishCharEditor();
    if (i < 0) setCharacter(c.key); else renderChars();
    toast('캐릭터를 저장했어요');
  } catch (err) { toast(err.message); }
}

async function deleteChar() {
  const c = S.chars.find((x) => x.key === ceKey);
  if (!c || !confirm(`'${c.name}' 캐릭터를 지울까요?`)) return;
  try {
    await api('/api/characters/' + encodeURIComponent(c.key), { method: 'DELETE' });
    S.chars = S.chars.filter((x) => x.key !== c.key);
    finishCharEditor();
    if (S.character === c.key) setCharacter(null); else renderChars();
  } catch (err) { toast(err.message); }
}

// ---------- 고정 프롬프트(프리셋) 편집 ----------
let peKey;  // undefined = 닫힘, null = 새로 만들기, 문자열 = 그 프리셋 편집

function openPresetEditor(key) {
  const wf = currentWf();
  if (!wf) return;
  const p = key ? wf.presets.find((x) => x.key === key) : null;
  if (key && !p) return;
  peKey = key;
  const base = currentPreset();
  $('#pe-title').textContent = p ? `'${p.label}' 편집` : '새 프리셋';
  $('#pe-note').textContent = p ? (p.custom ? '직접 만든 프리셋' : p.edited ? '기본값에서 고친 상태' : 'map.json 기본값') : '지금 프리셋의 고정 프롬프트에서 시작해요';
  $('#pe-label').value = p ? p.label : '';
  $('#pe-fixed').value = p ? p.fixed : (base ? base.fixed : '');
  $('#pe-nsfw').checked = p ? p.nsfw : false;
  $('#pe-neg').value = p ? (p.negative_extra || '') : (base ? base.negative_extra || '' : '');
  $('#pe-nsfw-row').hidden = !!(p && !p.custom);  // 기본 프리셋의 NSFW 여부는 map.json에서만
  $('#pe-reset').hidden = !(p && p.edited);
  $('#pe-delete').hidden = !(p && p.custom);
  $('#preset-editor').hidden = false;
  $('#fixed-box').hidden = true;
  (p ? $('#pe-fixed') : $('#pe-label')).focus();
}

function closePresetEditor() {
  peKey = undefined;
  $('#preset-editor').hidden = true;
  $('#fixed-box').hidden = false;
}

function applyWorkflow(w, selectKey) {
  const i = S.workflows.findIndex((x) => x.key === w.key);
  if (i >= 0) S.workflows[i] = w; else S.workflows.push(w);
  if (selectKey !== undefined) {
    if (selectKey && w.presets.some((p) => p.key === selectKey)) S.presetByWf[w.key] = selectKey;
    else delete S.presetByWf[w.key];
    store.set('presetByWf', S.presetByWf);
  }
  closePresetEditor();
  renderPresets();
  emit('render');
}

async function savePreset(e) {
  e.preventDefault();
  const wf = currentWf();
  if (!wf || peKey === undefined) return;
  const body = { label: $('#pe-label').value.trim(), fixed: $('#pe-fixed').value, negative_extra: $('#pe-neg').value, nsfw: $('#pe-nsfw').checked };
  if (!body.label) { $('#pe-label').focus(); return toast('이름을 적어주세요'); }
  try {
    const url = `/api/workflows/${encodeURIComponent(wf.key)}/presets` + (peKey ? '/' + encodeURIComponent(peKey) : '');
    const r = await api(url, { method: peKey ? 'PUT' : 'POST', json: body });
    applyWorkflow(r.workflow, r.key);
    toast('저장했어요');
  } catch (err) { toast(err.message); }
}

async function resetPreset(kind) {
  const wf = currentWf();
  if (!wf || !peKey) return;
  const p = wf.presets.find((x) => x.key === peKey);
  const msg = kind === 'delete' ? `'${p.label}' 프리셋을 지울까요?` : `'${p.label}'의 고정 프롬프트를 기본값으로 되돌릴까요?`;
  if (!confirm(msg)) return;
  try {
    const r = await api(`/api/workflows/${encodeURIComponent(wf.key)}/presets/${encodeURIComponent(peKey)}`, { method: 'DELETE' });
    applyWorkflow(r.workflow, kind === 'delete' ? null : peKey);
    toast(kind === 'delete' ? '지웠어요' : '기본값으로 되돌렸어요');
  } catch (err) { toast(err.message); }
}

// ---------- 상태 ----------
function onState(st) {
  if (S.state?.waking && !st.waking && !st.comfy_up) toast('AI서버를 깨우지 못했어요. PC와 ComfyUI 상태를 확인해 주세요');
  S.state = st;
  const dot = $('#status-dot');
  const txt = $('#status-text');
  dot.className = 'dot';
  const ext = st.game_mode ? null : statusFromHooks(st);
  if (st.game_mode) { dot.classList.add('warn'); txt.textContent = '게임 모드 · 생성 꺼짐'; }
  else if (ext) { if (ext.cls) dot.classList.add(ext.cls); txt.textContent = ext.text; }
  else if (st.comfy_up) {
    dot.classList.add('ok');
    txt.textContent = `ComfyUI 온라인${st.active ? ` · 진행 ${st.active}` : ''}${st.active_hidden ? ` · ${CR.labels.hidden} ${st.active_hidden}` : ''}`;
  }
  else if (st.waking) { dot.classList.add('warn'); txt.textContent = 'AI서버 깨우는 중…'; }
  else if (st.wol) { dot.classList.add('bad'); txt.textContent = 'AI서버 자는 중 · 생성하면 깨움'; }
  else { dot.classList.add('bad'); txt.textContent = st.launch_configured ? 'ComfyUI 꺼짐 · 생성하면 자동 실행' : 'ComfyUI 꺼짐'; }
  if (st.store_low) { dot.classList.add('warn'); txt.textContent += ' · 저장공간 부족'; }
  const up = $('#update-link');
  up.hidden = !st.update;
  if (st.update) up.textContent = `새 버전 ${st.update.version}`;
  $('#wake-btn').hidden = !(st.wol && !st.comfy_up && !st.waking && !st.game_mode);
  const g = $('#game-btn');
  g.classList.toggle('on', st.game_mode);
  g.textContent = st.game_mode ? '게임 모드 해제' : '게임 모드';
  $('#gen-btn').disabled = !!st.game_mode;
  renderEditButton();
  emit('state', st);
}

function statusFromHooks(st) {
  for (const fn of CR.statusHooks) {
    try { const r = fn(st); if (r) return r; } catch (e) { console.error(e); }
  }
  return null;
}

// ---------- 작업 ----------
function onJob(job) {
  const prev = S.jobs.get(job.id);
  S.jobs.set(job.id, job);
  emit('job', job);
  if (job.group === S.group) {
    renderProgress();
    if (job.status === 'done' && prev?.status !== 'done') selectJob(job.id);
    if (job.status === 'error') toast('생성 실패: ' + job.error);
  }
  if (!ACTIVE.has(job.status)) { renderRecent(); renderHistory(); }
  if (S.selected === job.id) renderViewer();
}

function groupJobs() {
  return [...S.jobs.values()].filter((j) => j.group === S.group).sort((a, b) => a.created - b.created);
}

function renderProgress() {
  const box = $('#progress');
  const list = groupJobs();
  const active = list.filter((j) => ACTIVE.has(j.status));
  if (!list.length || !active.length) { box.hidden = true; return; }
  box.hidden = false;
  const finished = list.length - active.length;
  const cur = active.find((j) => j.status === 'running') || active[0];
  $('#progress-title').textContent = `${Math.min(finished + 1, list.length)} / ${list.length}장 ${cur.status === 'running' ? '생성 중' : '대기 중'}`;
  $('#progress-stage').textContent = cur.status === 'running'
    ? `${cur.stage || '준비'}${cur.max ? ` · ${cur.value} / ${cur.max}` : ''}`
    : '큐에서 차례를 기다리는 중';
  $('#progress-bar').style.width = cur.max ? `${Math.round((cur.value / cur.max) * 100)}%` : '0%';
}

async function generate(override, btnSel = '#gen-btn') {
  const wf = currentWf();
  if (!wf) return toast('등록된 워크플로가 없어요');
  const [w, h] = dims();
  const preset = currentPreset();
  const body = override || {
    workflow: wf.key,
    preset: preset ? preset.key : null,
    prompt: composePrompt(wf),
    parts: { ...S.parts },
    negative: $('#negative').value,
    width: w,
    height: h,
    count: S.count,
    seed: S.seedLock ? S.lockedSeed : null,
    ...charPayload(),
  };
  const btn = $(btnSel);
  btn.disabled = true;
  try {
    const out = await api('/api/generate', { json: body });
    const used = S.chars.find((c) => c.key === body.character);
    if (used) { used.used = Date.now() / 1000; renderChars(); }
    if (out.length) S.group = out[0].group;
    out.forEach(onJob);
    renderProgress();
    showTab('result');
  } catch (e) {
    toast(e.message);
  } finally {
    btn.disabled = !!S.state.game_mode;
    renderEditButton();
  }
}

async function cancelGroup() {
  for (const j of groupJobs().filter((x) => ACTIVE.has(x.status))) {
    try { await api(`/api/jobs/${j.id}/cancel`, { method: 'POST' }); } catch (e) { toast(e.message); }
  }
}

// ---------- 결과 보기 ----------
function selectJob(id) {
  S.selected = id;
  renderViewer();
  renderRecent();
}

function renderViewer() {
  const job = S.jobs.get(S.selected);
  const img = $('#viewer-img');
  const has = job && job.status === 'done' && job.images.length;
  img.hidden = !has;
  $('#viewer-empty').hidden = !!has;
  $('#viewer-meta').hidden = !has;
  for (const id of ['#fav-btn', '#regen-btn', '#lock-btn', '#load-btn', '#to-edit-btn', '#del-btn']) $(id).disabled = !has;
  renderActions('result', has ? job : null);
  if (!has) return;
  // 화면에는 1600px 미리보기만, 원본 PNG는 탭했을 때 새 탭에서
  const src = `/api/preview/${job.id}/0`;
  if (img.getAttribute('src') !== src) img.src = src;
  $('#viewer-link').href = `/api/image/${job.id}/0`;
  const p = job.params;
  const wf = wfOf(job.workflow);
  const up = wf?.upscale || 1;
  const size = p.width && p.height ? `${Math.round(p.width * up)}×${Math.round(p.height * up)}` : '';
  $('#viewer-meta').textContent = [wf ? wf.name : job.workflow, size, `seed ${p.seed}`, '탭하면 원본'].filter(Boolean).join(' · ');
  const fav = $('#fav-btn');
  fav.classList.toggle('on', job.fav);
  fav.textContent = job.fav ? '저장됨' : '즐겨찾기';
}

function renderRecent() {
  const box = $('#recent');
  box.replaceChildren();
  const done = shownRecent();
  for (const j of done) {
    const b = el('button', { type: 'button', className: j.id === S.selected ? 'on' : '' },
      [el('img', { src: `/api/thumb/${j.id}/0`, loading: 'lazy', alt: '' })]);
    b.setAttribute('aria-label', '결과 보기');
    if (j.fav) b.append(el('span', { className: 'star', textContent: '★' }));
    if (j.shared?.length) b.append(el('span', { className: 'shared', textContent: '↗' }));
    if (S.selecting && S.picked.has(j.id)) b.classList.add('picked');
    b.onclick = () => {
      if (S.selecting) {
        if (S.picked.has(j.id)) S.picked.delete(j.id); else S.picked.add(j.id);
        renderRecent();
        return;
      }
      selectJob(j.id);
      showTab('result');
    };
    box.append(b);
  }
  box.classList.toggle('selecting', S.selecting);
  $('#sel-toggle').textContent = S.selecting ? '취소' : '선택';
  const del = $('#sel-delete');
  del.hidden = !S.selecting || S.picked.size === 0;
  del.textContent = `${S.picked.size}장 삭제`;
  renderActions('select', S.selecting ? [...S.picked] : []);
  const all = $('#sel-all');
  all.hidden = !S.selecting || !done.length;
  all.textContent = done.length && done.every((j) => S.picked.has(j.id)) ? '선택 해제' : '전체 선택';
  if (!done.length) box.append(el('p', { className: 'hint', textContent: '최근 결과가 없어요' }));
}

// ---------- 갤러리 (즐겨찾기 / 전체) ----------
const GAL = { items: [], byId: new Map(), total: 0, wf: '', q: '', mode: store.get('galMode', 'fav'),
  newest: store.get('galNewest', true), loading: false, idx: -1, workflows: [], page: 1, seq: 0 };
const galSize = () => (window.innerWidth >= 1100 ? 48 : window.innerWidth >= 700 ? 40 : 30);
const galPages = () => Math.max(1, Math.ceil(GAL.total / galSize()));
const jobById = (id) => S.jobs.get(id) || GAL.byId.get(id);
const dayOf = (t) => new Date(t * 1000).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'short' });

function openGallery() {
  closeAdmin();
  document.body.dataset.gallery = 'on';
  $('#gallery-btn').setAttribute('aria-pressed', 'true');
  window.scrollTo(0, 0);
  loadGallery(GAL.page);
}

function closeGallery() {
  if (document.body.dataset.gallery !== 'on') return;
  document.body.dataset.gallery = '';
  $('#gallery-btn').setAttribute('aria-pressed', 'false');
}

async function loadGallery(page = 1) {
  const seq = ++GAL.seq;  // 검색어를 빨리 바꿀 때 늦게 온 옛 응답 무시
  GAL.loading = true;
  try {
    const size = galSize();
    const q = new URLSearchParams({ mode: GAL.mode, workflow: GAL.wf, q: GAL.q, order: GAL.newest ? 'new' : 'old',
      offset: (page - 1) * size, limit: size });
    const r = await api('/api/gallery?' + q);
    if (seq !== GAL.seq) return false;
    GAL.total = r.total;
    GAL.workflows = r.workflows;
    if (!r.items.length && page > 1 && r.total) return loadGallery(galPages());  // 지운 뒤 빈 페이지가 되면 마지막 페이지로
    GAL.page = page;
    GAL.items = r.items;
    GAL.byId.clear();
    for (const j of r.items) GAL.byId.set(j.id, j);
    renderGallery();
    return true;
  } catch (e) {
    if (seq === GAL.seq) toast('갤러리를 불러오지 못했어요: ' + e.message);
    return false;
  } finally {
    if (seq === GAL.seq) GAL.loading = false;
  }
}

function goPage(n) {
  loadGallery(n);
  $('#gallery').scrollIntoView({ block: 'start' });
  window.scrollTo(0, 0);
}

function galThumb(j, i) {
  const b = el('button', { type: 'button', title: (j.params.prompt || '').slice(0, 120) });
  b.classList.toggle('hid', !!j.hidden);
  b.append(el('img', { src: `/api/thumb/${j.id}/0`, loading: 'lazy', alt: '' }));
  if (GAL.mode === 'all' && j.fav) b.append(el('span', { className: 'star', textContent: '★' }));
  if (j.shared?.length) b.append(el('span', { className: 'shared', textContent: '↗' }));
  b.onclick = () => openLightbox(i);
  return b;
}

function renderGallery() {
  for (const b of document.querySelectorAll('#gal-mode button')) b.classList.toggle('on', b.dataset.mode === GAL.mode);
  const all = GAL.workflows.reduce((n, w) => n + w.count, 0);
  $('#gal-count').textContent = (GAL.wf ? `${GAL.total}장 / ${all}장` : `${GAL.total}장`)
    + (galPages() > 1 ? ` · ${GAL.page}/${galPages()}쪽` : '');
  $('#gal-sort').textContent = GAL.newest ? '최신순' : '오래된순';
  const chips = $('#gal-wf');
  chips.replaceChildren();
  chips.hidden = GAL.workflows.length < 2 && !GAL.wf;
  const chip = (key, label) => {
    const b = el('button', { type: 'button', textContent: label, className: GAL.wf === key ? 'on' : '' });
    b.onclick = () => { GAL.wf = key; loadGallery(1); };
    chips.append(b);
  };
  chip('', `전체 ${all}`);
  for (const w of GAL.workflows) chip(w.key, `${w.name} ${w.count}`);

  const grid = $('#gal-grid');
  grid.replaceChildren();
  let lastDay = '';
  GAL.items.forEach((j, i) => {
    const day = dayOf(j.created);
    if (day !== lastDay) { grid.append(el('div', { className: 'gal-day', textContent: day })); lastDay = day; }
    grid.append(galThumb(j, i));
  });
  const empty = $('#gal-empty');
  empty.hidden = GAL.items.length > 0;
  empty.textContent = GAL.q ? `'${GAL.q}'가 들어간 그림이 없어요.`
    : GAL.mode === 'fav' ? '아직 즐겨찾기한 그림이 없어요. 결과 화면이나 전체 보기에서 ★를 눌러보세요.' : '아직 생성한 그림이 없어요.';
  renderPager();
}

function renderPager() {
  const nav = $('#gal-pager');
  nav.replaceChildren();
  const last = galPages();
  nav.hidden = last <= 1;
  if (last <= 1) return;
  const btn = (label, n, opts = {}) => {
    const b = el('button', { type: 'button', textContent: label, className: n === GAL.page && !opts.arrow ? 'on' : '' });
    b.disabled = n < 1 || n > last || (n === GAL.page && !opts.arrow);
    if (opts.title) b.title = opts.title;
    b.onclick = () => goPage(n);
    nav.append(b);
  };
  btn('‹', GAL.page - 1, { arrow: true, title: '이전 쪽' });
  const near = new Set([1, last]);
  for (let n = GAL.page - 2; n <= GAL.page + 2; n++) if (n >= 1 && n <= last) near.add(n);
  let prev = 0;
  for (const n of [...near].sort((a, b) => a - b)) {
    if (n - prev > 1) nav.append(el('span', { className: 'gap', textContent: '…' }));
    btn(String(n), n);
    prev = n;
  }
  btn('›', GAL.page + 1, { arrow: true, title: '다음 쪽' });
}

function openLightbox(i) {
  GAL.idx = i;
  renderLightbox();
  const d = $('#gal-dlg');
  if (!d.open) d.showModal();
}

function renderLightbox() {
  const j = GAL.items[GAL.idx];
  if (!j) return $('#gal-dlg').close();
  $('#lb-img').src = `/api/preview/${j.id}/0`;
  const wf = wfOf(j.workflow);
  const when = new Date(j.created * 1000).toLocaleString('ko-KR', { dateStyle: 'medium', timeStyle: 'short' });
  const size = j.params.width && j.params.height ? `${j.params.width}×${j.params.height}` : '';
  $('#lb-meta').textContent = [wf?.name || j.workflow, size, j.params.seed != null ? `seed ${j.params.seed}` : '', when,
    j.hidden ? '최근 목록에서 숨김' : ''].filter(Boolean).join(' · ');
  $('#lb-prompt').textContent = j.params.prompt || '(프롬프트 없음)';
  const extra = $('#lb-extra');  // 검색에 걸리는 나머지: 캐릭터 태그, 그때 쓴 고정 프롬프트
  extra.replaceChildren();
  const add = (label, text) => {
    if (!text) return;
    if (extra.childNodes.length) extra.append('\n');
    extra.append(el('b', { textContent: label + ' ' }), text);
  };
  const ch = j.params.character ? (S.chars.find((c) => c.key === j.params.character)?.name || j.params.character) : '';
  add(ch ? `캐릭터(${ch})` : '캐릭터', j.params.character_tags || '');
  add('고정', j.params.fixed_used || '');
  extra.hidden = !extra.childNodes.length;
  const at = (GAL.page - 1) * galSize() + GAL.idx;  // 전체에서 몇 번째인지
  $('#lb-prev').disabled = at <= 0;
  $('#lb-next').disabled = at >= GAL.total - 1;
  renderActions('lightbox', j);
  $('#lb-load').hidden = !wf;
  const f = $('#lb-fav');
  f.classList.toggle('on', !!j.fav);
  f.textContent = j.fav ? '★ 즐겨찾기 해제' : '☆ 즐겨찾기';
}

async function lbStep(d) {
  const next = GAL.idx + d;
  if (next >= 0 && next < GAL.items.length) { GAL.idx = next; return renderLightbox(); }
  const page = GAL.page + (next < 0 ? -1 : 1);  // 쪽 경계를 넘으면 그 쪽을 불러와서 이어서 보기
  if (page < 1 || page > galPages()) return;
  if (await loadGallery(page)) {
    GAL.idx = next < 0 ? GAL.items.length - 1 : 0;
    renderLightbox();
  }
}

async function lbFav() {
  const j = GAL.items[GAL.idx];
  if (!j) return;
  try {
    if (!j.fav) {
      await api(`/api/jobs/${j.id}/favorite`, { method: 'POST' });
      j.fav = true;
      toast('즐겨찾기에 저장했어요');
    } else {
      if (!confirm('즐겨찾기를 해제할까요? fav 폴더의 사본도 지워져요.')) return;
      await api(`/api/jobs/${j.id}/favorite`, { method: 'DELETE' });
      j.fav = false;
      toast('즐겨찾기를 해제했어요');
      if (GAL.mode === 'fav') {  // 즐겨찾기 보기에선 목록에서 빠지니 이 쪽을 다시 불러와서 같은 자리 그림 보기
        await loadGallery(GAL.page);
        if (!GAL.items.length) return $('#gal-dlg').close();
        GAL.idx = Math.min(GAL.idx, GAL.items.length - 1);
        return renderLightbox();
      }
    }
    renderLightbox();
    const btn = $('#gal-grid').querySelectorAll('button')[GAL.idx];
    if (btn) btn.replaceWith(galThumb(j, GAL.idx));
  } catch (e) { toast(e.message); }
}

function bindGallery() {
  $('#gallery-btn').onclick = () => (document.body.dataset.gallery === 'on' ? closeGallery() : openGallery());
  $('#gal-close').onclick = closeGallery;
  for (const b of document.querySelectorAll('#gal-mode button')) {
    b.onclick = () => { GAL.mode = b.dataset.mode; store.set('galMode', GAL.mode); GAL.wf = ''; loadGallery(1); };
  }
  let qt;
  $('#gal-q').addEventListener('input', (e) => {
    clearTimeout(qt);
    qt = setTimeout(() => { GAL.q = e.target.value.trim(); loadGallery(1); }, 300);
  });
  $('#gal-sort').onclick = () => { GAL.newest = !GAL.newest; store.set('galNewest', GAL.newest); loadGallery(1); };
  document.addEventListener('keydown', (e) => {  // 갤러리 화면에서 ←/→ 로 쪽 넘기기 (크게 보기·입력칸 제외)
    if (document.body.dataset.gallery !== 'on' || $('#gal-dlg').open || e.target.matches('input, textarea')) return;
    if (e.key === 'ArrowLeft' && GAL.page > 1) goPage(GAL.page - 1);
    if (e.key === 'ArrowRight' && GAL.page < galPages()) goPage(GAL.page + 1);
  });
  $('#lb-prev').onclick = () => lbStep(-1);
  $('#lb-next').onclick = () => lbStep(1);
  $('#lb-close').onclick = () => $('#gal-dlg').close();
  $('#lb-orig').onclick = () => { const j = GAL.items[GAL.idx]; if (j) window.open(`/api/image/${j.id}/0`, '_blank'); };
  $('#lb-fav').onclick = lbFav;
  $('#lb-load').onclick = () => {
    const j = GAL.items[GAL.idx];
    if (!j) return;
    $('#gal-dlg').close();
    closeGallery();
    loadFromJob(j);
    toast('설정을 불러왔어요');
  };
  const dlg = $('#gal-dlg');
  dlg.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowLeft') { e.preventDefault(); lbStep(-1); }
    if (e.key === 'ArrowRight') { e.preventDefault(); lbStep(1); }
  });
  dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
  let x0 = null;
  const img = $('.lb-img');
  img.addEventListener('touchstart', (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  img.addEventListener('touchend', (e) => {
    if (x0 == null) return;
    const dx = e.changedTouches[0].clientX - x0;
    x0 = null;
    if (Math.abs(dx) > 50) lbStep(dx < 0 ? 1 : -1);
  });
}

// ---------- 최근 결과 목록에서 빼기 (원본 파일·프롬프트 기록은 그대로) ----------
const visibleDone = () => [...S.jobs.values()].filter((j) => j.status === 'done' && j.images.length && !j.hidden)
  .sort((a, b) => b.created - a.created);

// 화면에 보이는 최근 결과 (최대 30장). 전체 선택도 이 범위만 고름
const shownRecent = () => visibleDone().slice(0, 30);

async function hideJobs(ids) {
  if (!ids.length) return;
  let fail = 0;
  for (const id of ids) {
    try {
      await api(`/api/jobs/${id}/hide`, { method: 'POST' });
      const j = S.jobs.get(id);
      if (j) j.hidden = true;
    } catch (e) {
      fail++;
      toast(e.message);
    }
  }
  if (ids.includes(S.selected)) {
    const next = visibleDone()[0];
    S.selected = next ? next.id : null;
    renderViewer();
  }
  S.selecting = false;
  S.picked.clear();
  renderRecent();
  if (!fail) toast(`최근 결과에서 ${ids.length}장 뺐어요 (원본 파일은 그대로예요)`);
}

function renderHistory() {
  const box = $('#history');
  box.replaceChildren();
  const seen = new Set();
  const list = [...S.jobs.values()].sort((a, b) => b.created - a.created);
  for (const j of list) {
    const text = (j.params.prompt || '').trim();
    const key = j.workflow + '|' + text;
    if (!text || seen.has(key)) continue;
    seen.add(key);
    const wf = wfOf(j.workflow);
    const when = new Date(j.created * 1000).toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' });
    const b = el('button', { type: 'button' }, [
      el('span', { className: 'p', textContent: text }),
      el('span', { className: 'm', textContent: `${wf ? wf.name : j.workflow} · ${when}` }),
    ]);
    b.onclick = () => loadFromJob(j);
    box.append(b);
    if (seen.size >= 15) break;
  }
}

function loadFromJob(job) {
  const jwf = wfOf(job.workflow);
  if (jwf && jwf.kind === 'edit') {
    $('#edit-prompt').value = job.params.prompt || '';
    store.set('editDraft', $('#edit-prompt').value);
    if (job.params.image) setEditImage(job.params.image);
    showTab('edit');
    return;
  }
  if (wfOf(job.workflow)) { S.wf = job.workflow; store.set('wf', S.wf); }
  if (job.params.preset) { S.presetByWf[job.workflow] = job.params.preset; store.set('presetByWf', S.presetByWf); }
  if (job.params.character && S.chars.some((c) => c.key === job.params.character)) setCharacter(job.params.character);
  else if (job.params.character_text) { S.charText = job.params.character_text; store.set('charText', S.charText); $('#char-manual-text').value = S.charText; setCharacter(MANUAL); }
  else if (job.params.character !== undefined) setCharacter(null);
  const pp = job.params.parts;
  S.parts = pp && typeof pp === 'object'
    ? Object.assign({ pose: '', scene: '', bg: '', caption: '' }, pp)
    : { pose: '', scene: job.params.prompt || '', bg: '', caption: '' };
  S.ptab = ['pose', 'scene', 'bg', 'caption'].find((k) => S.parts[k]) || 'pose';
  saveParts();
  renderAll();
  if (job.params.negative != null) $('#negative').value = job.params.negative;
  showTab('make');
}

// ---------- 편집 ----------
function setEditImage(name) {
  S.editImage = name ? { name } : null;
  store.set('editImage', S.editImage);
  renderEdit();
}

function renderEditButton() {
  const ok = editWf() && S.editImage && !S.state.game_mode;
  $('#edit-go').disabled = !ok;
}

function renderEdit() {
  const wf = editWf();
  $('#edit-wf').textContent = wf ? wf.name : '편집 워크플로가 없어요';
  const img = $('#src-img');
  if (S.editImage) {
    const src = `/api/input?name=${encodeURIComponent(S.editImage.name)}`;
    if (img.getAttribute('src') !== src) img.src = src;
    img.hidden = false;
    $('#src-empty').hidden = true;
  } else {
    img.hidden = true;
    $('#src-empty').hidden = false;
    $('#src-empty').textContent = '편집할 사진을 골라주세요';
  }
  $('#edit-count').textContent = S.editCount;
  $('#edit-go').firstChild.textContent = S.editCount > 1 ? `${S.editCount}장 편집하기 ` : '편집하기 ';
  renderEditButton();
}

function renderEditChips() {
  const box = $('#edit-chips');
  box.replaceChildren();
  for (const [label, text] of EDIT_TEMPLATES) {
    const b = el('button', { type: 'button', textContent: label });
    b.onclick = () => {
      const ta = $('#edit-prompt');
      ta.value = text;
      store.set('editDraft', text);
      const a = text.indexOf('[');
      const z = text.indexOf(']');
      ta.focus();
      if (a >= 0 && z > a) ta.setSelectionRange(a, z + 1);  // [ ] 부분을 바로 고쳐 쓸 수 있게 선택
    };
    box.append(b);
  }
}

async function uploadSource(file) {
  if (!file) return;
  $('#src-busy').hidden = false;
  try {
    const fd = new FormData();
    fd.append('file', file, file.name || 'photo.jpg');
    const r = await fetch('/api/upload', { method: 'POST', body: fd });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || r.statusText);
    setEditImage(d.name);
  } catch (e) {
    toast('업로드 실패: ' + e.message);
  } finally {
    $('#src-busy').hidden = true;
    $('#src-file').value = '';
  }
}

async function useResultAsSource() {
  const job = S.jobs.get(S.selected);
  if (!job || job.status !== 'done') return toast('먼저 결과에서 이미지를 골라주세요');
  $('#src-busy').hidden = false;
  showTab('edit');
  try {
    const d = await api(`/api/jobs/${job.id}/to-input`, { method: 'POST' });
    setEditImage(d.name);
  } catch (e) {
    toast(e.message);
  } finally {
    $('#src-busy').hidden = true;
  }
}

function generateEdit() {
  const wf = editWf();
  if (!wf) return toast('편집 워크플로가 없어요');
  if (!S.editImage) return toast('원본 사진을 먼저 골라주세요');
  const prompt = $('#edit-prompt').value.trim();
  if (!prompt) return toast('지시문을 적어주세요');
  if (/\[[^\]]*\]/.test(prompt)) return toast('[ ] 부분을 실제 내용으로 바꿔주세요');
  return generate({ workflow: wf.key, prompt, image: S.editImage.name, count: S.editCount, seed: null }, '#edit-go');
}

// ---------- 태그 자동완성 (static/tags.csv가 있을 때만) ----------
async function loadTags() {
  if (S.tags !== null) return;
  S.tags = [];
  try {
    const r = await fetch('tags.csv');
    if (!r.ok) return;
    const lines = (await r.text()).split('\n');
    for (const line of lines) {
      const [tag, , count] = line.split(',');
      if (tag) S.tags.push({ tag: tag.replace(/_/g, ' ').trim(), count: +count || 0 });
    }
  } catch { /* 자동완성 없이 진행 */ }
}

function currentToken() {
  const ta = $('#prompt');
  const before = ta.value.slice(0, ta.selectionStart);
  const m = before.match(/(?:^|,)\s*([^,]*)$/);
  return { q: m ? m[1] : '', end: ta.selectionStart };
}

function suggest() {
  const box = $('#suggest');
  const { q, end } = currentToken();
  const needle = q.trim().toLowerCase();
  if (needle.length < 2 || !S.tags || !S.tags.length) { box.hidden = true; return; }
  const res = [];
  for (const t of S.tags) { if (t.tag.startsWith(needle)) res.push(t); if (res.length >= 8) break; }
  if (res.length < 8) {
    for (const t of S.tags) {
      if (!t.tag.startsWith(needle) && t.tag.includes(needle)) res.push(t);
      if (res.length >= 8) break;
    }
  }
  box.replaceChildren();
  for (const t of res) {
    const label = t.count >= 1000 ? `${Math.round(t.count / 1000)}k` : String(t.count || '');
    const b = el('button', { type: 'button' }, [t.tag, el('small', { textContent: label })]);
    b.onmousedown = (e) => e.preventDefault();
    b.onclick = () => {
      const ta = $('#prompt');
      const start = end - q.length;
      const after = ta.value.slice(end).replace(/^[^,]*/, '');
      const head = ta.value.slice(0, start) + t.tag + ', ';
      ta.value = head + after.replace(/^,\s*/, '');
      ta.setSelectionRange(head.length, head.length);
      ta.focus();
      S.parts[S.ptab] = ta.value;
      saveParts();
      refreshTabDots();
      box.hidden = true;
    };
    box.append(b);
  }
  box.hidden = res.length === 0;
}

// ---------- 웹소켓 (백그라운드에서 돌아오면 재연결 + 따라잡기) ----------
let ws;
let wsTimer;
function connectWS() {
  if (ws && ws.readyState <= 1) return;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.type === 'job') onJob(m.job);
    else if (m.type === 'state') onState(m.state);
  };
  ws.onclose = () => { clearTimeout(wsTimer); wsTimer = setTimeout(connectWS, 3000); };
}

async function refresh() {
  try {
    const [st, list] = await Promise.all([api('/api/state'), api('/api/jobs?limit=80')]);
    onState(st);
    for (const j of list) S.jobs.set(j.id, j);
    if (!S.group) {
      const running = list.find((j) => ACTIVE.has(j.status) && j.source === 'web');
      if (running) S.group = running.group;
    }
    if (!S.selected) {
      const latest = list.find((j) => j.status === 'done' && j.images.length && !j.hidden);
      if (latest) S.selected = latest.id;
    }
    renderProgress();
    renderRecent();
    renderHistory();
    renderViewer();
  } catch (e) {
    toast('서버에 연결할 수 없어요');
  }
}

// ---------- 이벤트 연결 ----------
function bind() {
  $('#ori-portrait').onclick = () => { S.portrait = true; store.set('portrait', true); renderRatios(); };
  $('#ori-landscape').onclick = () => { S.portrait = false; store.set('portrait', false); renderRatios(); };
  $('#count-dec').onclick = () => { S.count = Math.max(1, S.count - 1); store.set('count', S.count); renderSeedCount(); };
  $('#count-inc').onclick = () => { S.count = Math.min(8, S.count + 1); store.set('count', S.count); renderSeedCount(); };
  $('#seed-btn').onclick = () => {
    if (!S.seedLock && S.lockedSeed == null) return toast('결과 화면에서 "이 시드 고정"을 누르면 그 시드로 고정돼요');
    S.seedLock = !S.seedLock;
    renderSeedCount();
  };
  $('#gen-btn').onclick = () => generate();
  $('#del-btn').onclick = () => { if (S.selected) hideJobs([S.selected]); };
  $('#sel-toggle').onclick = () => { S.selecting = !S.selecting; S.picked.clear(); renderRecent(); };
  $('#sel-delete').onclick = () => hideJobs([...S.picked]);
  $('#sel-all').onclick = () => {
    const shown = shownRecent();
    if (shown.every((j) => S.picked.has(j.id))) S.picked.clear();
    else for (const j of shown) S.picked.add(j.id);
    renderRecent();
  };
  $('#edit-go').onclick = generateEdit;
  $('#fixed-edit').onclick = () => { const p = currentPreset(); if (p) openPresetEditor(p.key); };
  $('#char-edit').onclick = () => { if (curChar()) openCharEditor(S.character); };
  const mt = $('#char-manual-text');
  mt.value = S.charText;
  mt.addEventListener('input', () => { S.charText = mt.value; store.set('charText', S.charText); });
  $('#char-manual-save').onclick = () => {
    if (!S.charText.trim()) { mt.focus(); return toast('태그를 먼저 적어주세요'); }
    openCharEditor(null, S.charText.trim());
  };
  $('#char-editor').addEventListener('submit', saveChar);
  $('#ce-cancel').onclick = finishCharEditor;
  $('#cs-q').addEventListener('input', () => { renderCharSheet(); $('#cs-list').scrollTop = 0; });
  $('#cs-close').onclick = closeCharSheet;
  $('#cs-add').onclick = () => { closeCharSheet(); openCharEditor(null, '', true); };
  const sheet = $('#char-sheet');
  sheet.addEventListener('click', (e) => { if (e.target === sheet) closeCharSheet(); });
  sheet.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) e.stopPropagation(); });  // 뒤에서 생성되지 않게
  let charsWidth = 0;
  new ResizeObserver(([e]) => {  // 폭이 바뀌면 두 줄에 맞게 다시
    if (e.contentRect.width === charsWidth) return;
    charsWidth = e.contentRect.width;
    if (charsWidth && manyChars()) renderChars();
  }).observe($('#chars'));
  $('#ce-delete').onclick = deleteChar;
  $('#preset-editor').addEventListener('submit', savePreset);
  $('#pe-cancel').onclick = closePresetEditor;
  $('#pe-reset').onclick = () => resetPreset('reset');
  $('#pe-delete').onclick = () => resetPreset('delete');
  $('#src-file').addEventListener('change', (e) => uploadSource(e.target.files[0]));
  $('#src-from-result').onclick = useResultAsSource;
  $('#to-edit-btn').onclick = useResultAsSource;
  $('#edit-count-dec').onclick = () => { S.editCount = Math.max(1, S.editCount - 1); renderEdit(); };
  $('#edit-count-inc').onclick = () => { S.editCount = Math.min(4, S.editCount + 1); renderEdit(); };
  const ep = $('#edit-prompt');
  ep.value = store.get('editDraft', '');
  ep.addEventListener('input', () => store.set('editDraft', ep.value));
  $('#src-img').addEventListener('error', () => {
    // 원본이 지워졌거나 ComfyUI가 꺼져 있으면 미리보기 실패
    $('#src-img').hidden = true;
    $('#src-empty').hidden = false;
    $('#src-empty').textContent = '원본 미리보기를 불러오지 못했어요';
  });
  for (const b of document.querySelectorAll('#mode-switch button')) b.onclick = () => setMode(b.dataset.mode);
  $('#cancel-btn').onclick = cancelGroup;

  const ta = $('#prompt');
  ta.addEventListener('input', () => { S.parts[S.ptab] = ta.value; saveParts(); refreshTabDots(); suggest(); });
  ta.addEventListener('focus', loadTags, { once: true });
  ta.addEventListener('blur', () => setTimeout(() => { $('#suggest').hidden = true; }, 150));
  document.addEventListener('keydown', (e) => {
    const inEditor = e.target.closest && e.target.closest('#preset-editor, #char-editor');
    if (inEditor && e.key === 'Escape') { if (inEditor.id === 'char-editor') finishCharEditor(); else closePresetEditor(); return; }
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      if (inEditor) inEditor.requestSubmit();
      else if (S.mode === 'edit') generateEdit(); else generate();
    }
  });
  $('#negative').addEventListener('input', () => { const wf = currentWf(); if (wf) store.set('neg.' + wf.key, $('#negative').value); });

  $('#fav-btn').onclick = async () => {
    const job = S.jobs.get(S.selected);
    if (!job) return;
    if (job.fav) {
      if (!confirm('즐겨찾기를 해제할까요? fav 폴더의 사본도 지워져요.')) return;
      try { await api(`/api/jobs/${job.id}/favorite`, { method: 'DELETE' }); toast('즐겨찾기를 해제했어요'); } catch (e) { toast(e.message); }
      return;
    }
    try { await api(`/api/jobs/${job.id}/favorite`, { method: 'POST' }); toast('즐겨찾기에 저장했어요'); } catch (e) { toast(e.message); }
  };
  $('#regen-btn').onclick = () => {
    const job = S.jobs.get(S.selected);
    if (job) generate({ ...job.params, workflow: job.workflow, seed: null, count: 1 });
  };
  $('#lock-btn').onclick = () => {
    const job = S.jobs.get(S.selected);
    if (!job) return;
    S.seedLock = true;
    S.lockedSeed = job.params.seed;
    renderSeedCount();
    toast(`시드 ${job.params.seed} 고정`);
  };
  $('#load-btn').onclick = () => { const job = S.jobs.get(S.selected); if (job) loadFromJob(job); };

  $('#wake-btn').onclick = async () => {
    try { await api('/api/wake', { json: {} }); toast('AI서버를 깨우는 중이에요'); }
    catch (e) { toast(e.message); }
  };
  bindAdmin();
  $('#game-btn').onclick = async () => {
    const on = !S.state.game_mode;
    const mine = S.state.active || 0, other = S.state.active_hidden || 0;
    if (on && (mine || other)) {
      const what = [mine && `내 작업 ${mine}개`, other && `${CR.labels.hidden} 작업 ${other}개`].filter(Boolean).join(', ');
      if (!confirm(`진행 중인 ${what}를 취소하고 게임 모드로 바꿀까요?`)) return;
    }
    try { onState(await api('/api/gamemode', { json: { on } })); } catch (e) { toast(e.message); }
  };

  for (const b of document.querySelectorAll('.tabbar button')) {
    b.onclick = () => {
      if (b.dataset.go === 'gallery') { closeAdmin(); return openGallery(); }
      if (b.dataset.go === 'admin') return openAdmin();
      closeGallery();
      closeAdmin();
      showTab(b.dataset.go);
    };
  }
  bindGallery();

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') { connectWS(); refresh(); }
  });
}

// ---------- 관리 탭 ----------
const ADM = { info: null };

function openAdmin() {
  closeGallery();
  document.body.dataset.admin = 'on';
  $('#admin-btn').setAttribute('aria-pressed', 'true');
  window.scrollTo(0, 0);
  loadAdmin();
}

function closeAdmin() {
  if (document.body.dataset.admin !== 'on') return;
  document.body.dataset.admin = '';
  $('#admin-btn').setAttribute('aria-pressed', 'false');
}

async function loadAdmin() {
  renderAdminWorkflows();
  try { ADM.info = await api('/api/admin'); } catch (e) { toast(e.message); return; }
  renderAdminUpdate();
  renderAdminStart();
  renderAdminConfig();
  renderConnect();
}

const kv = (k, v, mono = false) => el('div', { className: 'kv' }, [el('span', { className: 'muted', textContent: k }), el('span', { className: mono ? 'mono' : '', textContent: v })]);

function renderAdminWorkflows() {
  const box = $('#adm-wf');
  box.replaceChildren();
  if (!S.workflows.length) { box.append(el('p', { className: 'hint', textContent: '아직 워크플로가 없어요.' })); return; }
  const setList = (list) => { S.workflows = list; renderAll(); renderAdminWorkflows(); };
  for (const w of S.workflows) {
    const meta = [w.kind === 'edit' ? '편집' : '생성', w.hidden ? '숨김' : '', w.problems.length ? '매핑 확인 필요' : ''].filter(Boolean).join(' · ');
    const rename = el('button', { type: 'button', className: 'link-btn', textContent: '이름' });
    rename.onclick = async () => {
      const name = prompt('새 이름', w.name);
      if (name == null || !name.trim() || name.trim() === w.name) return;
      try { setList(await api('/api/workflows/' + encodeURIComponent(w.key), { method: 'PATCH', json: { name: name.trim() } })); } catch (e) { toast(e.message); }
    };
    const hide = el('button', { type: 'button', className: 'link-btn', textContent: w.hidden ? '보이기' : '숨기기' });
    hide.onclick = async () => {
      try { setList(await api('/api/workflows/' + encodeURIComponent(w.key), { method: 'PATCH', json: { hidden: !w.hidden } })); } catch (e) { toast(e.message); }
    };
    const del = el('button', { type: 'button', className: 'link-btn bad', textContent: '삭제' });
    del.onclick = async () => {
      if (!confirm(`'${w.name}' 워크플로를 목록에서 뺄까요?\n파일은 workflows\\.trash 폴더로 옮겨 둬요. 만든 그림은 그대로예요.`)) return;
      try { const r = await api('/api/workflows/' + encodeURIComponent(w.key), { method: 'DELETE' }); setList(r.workflows); toast('목록에서 뺐어요'); } catch (e) { toast(e.message); }
    };
    const row = el('div', { className: 'adm-row' + (w.hidden ? ' dim' : '') }, [
      el('div', { className: 'adm-name' }, [el('strong', { textContent: w.name }), el('span', { className: 'muted small', textContent: meta })]),
      el('div', { className: 'row adm-acts' }, [rename, hide, del]),
    ]);
    if (w.problems.length) row.title = w.problems.join(' / ');
    box.append(row);
  }
}

function renderAdminUpdate(result) {
  const i = ADM.info;
  const box = $('#adm-upd');
  const rows = [kv('지금 버전', i.version)];
  const upd = result ? result.update : i.update;
  if (result && !upd) rows.push(kv('최신 버전', `${result.latest || i.version} · 최신이에요`));
  if (upd) {
    const notes = el('a', { href: upd.url, target: '_blank', rel: 'noopener', className: 'btn sm', textContent: '바뀐 점 보기' });
    rows.push(kv('새 버전', upd.version));
    if (i.can_update) {
      const go = el('button', { type: 'button', className: 'btn sm accent', textContent: '지금 업데이트' });
      go.onclick = () => installUpdate(upd.version);
      rows.push(el('div', { className: 'row adm-btns' }, [go, notes]), el('div', { id: 'adm-upd-prog', className: 'hint' }),
        el('p', { className: 'hint', textContent: i.update_label || '받아서 바꿔 끼운 뒤 다시 켜져요. 설정, 기록, 워크플로는 그대로예요.' }));
    } else {
      rows.push(el('div', { className: 'row adm-btns' }, [notes]),
        el('p', { className: 'hint', textContent: i.update_label ? i.update_label + ' (Comfy Remote가 켜진 기기에서 열면 버튼이 나와요)'
          : !i.setup ? '이 서버는 앱 안 업데이트를 쓰지 않아요. 서버를 관리하는 쪽에서 직접 올려요.'
          : i.portable && !i.local ? '업데이트는 Comfy Remote가 켜진 PC의 관리 탭에서 해요.'
          : !i.portable ? '소스 폴더로 실행 중이에요. git pull 뒤 run.bat으로 다시 켜면 돼요.'
          : '새 zip을 풀고 예전 폴더의 config.toml, data, workflows를 옮기면 그대로 이어서 써요.' }));
    }
  }
  if (!i.check_updates && !result) rows.push(el('p', { className: 'hint', textContent: '켤 때 자동 확인은 꺼져 있어요.' }));
  box.replaceChildren(...rows);
}

async function installUpdate(version) {
  if (!confirm(`Comfy Remote ${version}로 업데이트할까요?\n받는 동안 잠깐 기다리면 저절로 다시 켜져요.`)) return;
  const prog = () => $('#adm-upd-prog');
  const say = (t) => { const p = prog(); if (p) p.textContent = t; };
  let from;
  try { from = (await api('/api/update/status')).boot; await api('/api/update/install', { method: 'POST' }); } catch (e) { toast(e.message); return; }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (;;) {
    await sleep(700);
    let s;
    try { s = await api('/api/update/status'); } catch { break; }  // 서버가 내려가면 바꿔 끼우는 중
    if (s.phase === 'download') say(s.total ? `받는 중 ${Math.floor((s.done / s.total) * 100)}%` : '받는 중…');
    else if (s.phase === 'verify') say('파일 확인 중…');
    else if (s.phase === 'extract') say('압축 푸는 중…');
    else if (s.phase === 'ready') say('바꿔 끼우고 다시 켜는 중…');
    else if (s.phase === 'wait') say('진행 중인 생성이 끝나길 기다리는 중…');
    else if (s.phase === 'install') say(s.detail || '설치 중…');
    else if (s.phase === 'error') { say(''); toast(s.error); return; }
  }
  say('바꿔 끼우고 다시 켜는 중… (최대 1분쯤)');
  for (let t = 0; t < 180; t++) {
    await sleep(1000);
    try {
      const s = await api('/api/update/status');
      if (s.boot !== from) { location.reload(); return; }
      if (t > 20) { say('새 버전을 켜지 못해서 예전 버전으로 돌아왔어요. 까만 창의 메시지를 확인해 주세요.'); return; }
    } catch { /* 아직 켜지는 중 */ }
  }
  say('다시 켜지지 않았어요. 까만 창을 확인해 주세요.');
}

function renderAdminStart() {
  const i = ADM.info;
  const game = i.start_mode === 'game';
  for (const b of document.querySelectorAll('#adm-start [data-start]')) {
    const on = b.dataset.start === i.start_mode;
    b.classList.toggle('on', on);
    b.setAttribute('aria-pressed', String(on));
  }
  const when = i.remote_pc ? '이 서버나 AI서버 PC가 켜질 때' : 'Comfy Remote가 켜질 때';
  $('#adm-start-hint').textContent = (game
    ? `${when} 게임 모드로 시작해요. 그림을 그리려면 게임 모드를 해제하세요.` + (i.remote_pc ? ' 깨우기 버튼으로 켤 때도 같아요. PC가 꺼져 있을 때 생성을 누르면 PC를 깨워서 바로 그려요.' : '')
    : `${when} 바로 생성할 수 있는 상태로 시작해요.`) + ' 업데이트로 다시 켜질 때는 하던 상태를 이어 가요.';
}

async function setStartMode(mode) {
  if (!ADM.info || mode === ADM.info.start_mode) return;
  try {
    ADM.info.start_mode = (await api('/api/start-mode', { method: 'PUT', json: { mode } })).start_mode;
    toast(`다음에 켜질 때부터 ${mode === 'game' ? '게임 모드' : '생성 준비 상태'}로 시작해요`);
    renderAdminStart();
  } catch (e) { toast(e.message); }
}

function renderAdminConfig() {
  const i = ADM.info;
  $('#adm-setup').hidden = !(i.setup && i.local);
  $('#adm-cfg').replaceChildren(
    kv('ComfyUI', i.comfy_url, true),
    kv('그림 폴더', i.output_dir || 'ComfyUI 기본 output', true),
    kv('워크플로 폴더', i.workflows_dir, true),
    ...(i.setup && !i.local ? [el('p', { className: 'hint', textContent: '설정은 Comfy Remote가 켜진 PC에서 바꿀 수 있어요.' })] : []),
  );
  if (i.launch_cmd) {
    const box = $('#adm-cfg');
    const hint = el('p', { className: 'hint', textContent: i.hide_console
      ? 'Comfy Remote가 ComfyUI를 창 없이 켜요. 꺼진 것처럼 보여도 실행 중일 수 있으니 ComfyUI를 따로 또 켜지 마세요.'
      : 'Comfy Remote가 ComfyUI를 켜면 ComfyUI 창이 따로 떠요. 그 창을 닫으면 ComfyUI도 꺼져요.' });
    if (i.setup && i.local) {
      const sw = el('input', { type: 'checkbox', checked: !!i.hide_console });
      sw.onchange = async () => {
        try {
          await api('/api/setup/console', { json: { hide: sw.checked } });
          i.hide_console = sw.checked;
          toast(sw.checked ? 'ComfyUI를 다음에 켤 때부터 창을 숨겨요' : 'ComfyUI를 다음에 켤 때부터 창이 보여요');
          renderAdminConfig();
        } catch (e) { sw.checked = !sw.checked; toast(e.message); }
      };
      box.append(el('label', { className: 'pe-check adm-switch' }, [sw, 'ComfyUI 콘솔창 숨기기']), hint);
    } else {
      box.append(kv('ComfyUI 창', i.hide_console ? '숨김' : '보임'), hint);
    }
  }
}

async function renderConnect() {
  const body = $('#phone-body');
  const copy = $('#phone-copy');
  let info;
  try { info = await api('/api/connect'); } catch (e) { body.replaceChildren(el('p', { textContent: e.message })); return; }
  const a = ADM.info || {};
  $('#adm-pw').hidden = !(a.setup && a.local && info.lan);
  const url = info.urls[0];
  copy.hidden = !url;
  if (!url) {
    const p = el('p', { className: 'hint', textContent: '폰 접속이 꺼져 있어요. ' });
    if (a.setup && a.local) p.append('설정의 접속 단계에서 "같은 와이파이의 폰에서도 접속"을 켜 주세요.');
    body.replaceChildren(p);
    return;
  }
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(url); toast('주소를 복사했어요'); } catch { toast(url); }
  };
  const img = el('img', { className: 'phone-qr', alt: 'QR 코드', src: '/api/qr?text=' + encodeURIComponent(url) });
  const list = el('div', { className: 'phone-urls' }, info.urls.map((u) => el('div', { className: 'mono', textContent: u })));
  const tip = el('p', { className: 'hint', textContent:
    '폰 카메라로 QR을 찍거나 주소를 직접 입력하세요.' + (info.lan ? ' 같은 와이파이에 있어야 해요.' : '') + (info.password ? ' 처음 열 때 비밀번호를 물어봐요.' : '') });
  body.replaceChildren(img, list, tip);
}

function bindAdmin() {
  $('#admin-btn').onclick = () => (document.body.dataset.admin === 'on' ? closeAdmin() : openAdmin());
  $('#update-link').onclick = openAdmin;
  for (const b of document.querySelectorAll('#adm-start [data-start]')) b.onclick = () => setStartMode(b.dataset.start);
  $('#adm-wf-add').onclick = pickWorkflowFile;
  $('#adm-upd-check').onclick = async (e) => {
    const b = e.currentTarget;
    b.disabled = true; b.textContent = '확인 중…';
    try {
      const r = await api('/api/update/check', { method: 'POST' });
      if (ADM.info) ADM.info.update = r.update;
      S.state.update = r.update; onState(S.state);
      renderAdminUpdate(r);
    } catch (err) { toast(err.message); }
    b.disabled = false; b.textContent = '업데이트 확인';
  };
  $('#adm-pw').onsubmit = async (e) => {
    e.preventDefault();
    const pw = $('#adm-pw-in').value;
    if (pw.length < 4) return toast('비밀번호는 4글자 이상으로 해 주세요');
    try { await api('/api/setup/password', { json: { password: pw } }); $('#adm-pw-in').value = ''; toast('비밀번호를 바꿨어요. 폰은 새 비밀번호로 다시 로그인해요'); }
    catch (err) { toast(err.message); }
  };
}

async function checkSetup() {
  // 처음 실행이면 설정 화면으로. 설정 버튼은 Comfy Remote가 켜진 PC에서만 보여요
  try {
    const r = await fetch('/api/setup/status', { cache: 'no-store' });
    if (!r.ok) return false;
    const s = await r.json();
    if (s.needs_setup && s.local) { location.replace('setup.html'); return true; }
  } catch { /* 설정 화면이 없는 구성 */ }
  return false;
}

async function init() {
  if (await checkSetup()) return;
  bind();
  try {
    S.workflows = await api('/api/workflows');
  } catch {
    toast('워크플로 목록을 불러오지 못했어요');
  }
  if (!S.workflows.length) toast('등록된 워크플로가 없어요. README의 워크플로 등록을 확인하세요');
  renderAll();
  setMode(S.mode);
  document.body.dataset.tab = S.mode;
  renderEditChips();
  renderEdit();
  await loadExtensions();
  renderAll();
  loadChars();
  connectWS();
  await refresh();
}

// ---------- 확장 기능 연결 (코어는 무엇이 붙는지 몰라요) ----------
// 확장 스크립트는 전역 CR 로 버튼·칸·상태 표시를 붙여요.
//   CR.on('state' | 'render' | 'job', fn)        상태가 바뀔 때 / 생성 패널을 다시 그릴 때 / 작업이 바뀔 때
//   CR.addAction('result' | 'select' | 'lightbox', { id, label, render(btn, ctx), onClick(ctx) })
//       result: ctx = 선택한 작업(없으면 null), select: ctx = 고른 작업 id 목록, lightbox: ctx = 크게 보는 작업
//   CR.statusHooks.push((state) => ({ cls: 'warn', text: '...' }) | null)   상단 상태 문구 바꾸기
//   CR.slot('make-extra' | 'edit-extra' | 'brand')   칸을 끼워 넣을 자리
function on(name, fn) { (CR.hooks[name] ||= []).push(fn); }
function emit(name, ...args) {
  for (const fn of CR.hooks[name] || []) { try { fn(...args); } catch (e) { console.error(e); } }
}

const ACTION_ANCHOR = { result: '#del-btn', select: '#sel-delete', lightbox: '#lb-orig' };
function addAction(where, spec) {
  (CR.actions[where] ||= []).push(spec);
  const b = el('button', { type: 'button', id: spec.id || '', textContent: spec.label || '' });
  if (where === 'select') b.className = 'link-btn';
  if (where === 'lightbox') b.className = 'btn';
  b.hidden = true;
  b.onclick = () => spec.onClick(spec._ctx);
  spec._btn = b;
  $(ACTION_ANCHOR[where]).before(b);
}
function renderActions(where, ctx) {
  for (const spec of CR.actions[where] || []) {
    spec._ctx = ctx;
    const b = spec._btn;
    b.hidden = where === 'select' ? !ctx.length : false;
    if (where === 'result') b.disabled = !ctx;
    try { spec.render?.(b, ctx); } catch (e) { console.error(e); }
  }
}

function endSelection() {
  S.selecting = false;
  S.picked.clear();
  renderRecent();
}

async function loadExtensions() {
  let ex;
  try { ex = await api('/api/extensions'); } catch { return; }
  for (const href of ex.styles || []) document.head.append(el('link', { rel: 'stylesheet', href }));
  await Promise.all((ex.scripts || []).map((src) => new Promise((res) => {
    const s = el('script', { src });
    s.onload = res;
    s.onerror = () => { toast('확장 기능을 불러오지 못했어요: ' + src); res(); };
    document.body.append(s);
  })));
}

const CR = window.CR = {
  S, store, api, toast, el, $,
  hooks: {}, actions: {}, statusHooks: [], labels: { hidden: '외부' },
  on, emit, addAction, endSelection,
  slot: (name) => document.querySelector(`[data-slot="${name}"]`),
  wfOf, editWf, currentWf, currentPreset, isAnima, charPayload, jobById,
  presetNsfw: (job) => !!wfOf(job.workflow)?.presets.find((p) => p.key === job.params.preset)?.nsfw,
  getParts: () => ({ ...S.parts }),
  setParts(parts) {
    S.parts = Object.assign({ pose: '', scene: '', bg: '', caption: '' }, parts);
    S.ptab = ['pose', 'scene', 'bg'].find((k) => S.parts[k]) || 'pose';
    saveParts();
    renderPromptTabs();
  },
  setEditPrompt(text) { $('#edit-prompt').value = text; store.set('editDraft', text); },
  refresh, renderRecent, renderViewer,
};

init();

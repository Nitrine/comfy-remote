'use strict';
// 처음 설정 마법사 (6단계). 서버 API: /api/setup/*

const L = {
  ko: {
    first: '처음 설정', again: '설정', steps: ['환영', '연결', '갤러리', '워크플로', '접속', '완료'],
    start: '시작하기', next: '다음', prev: '이전', open: 'Comfy Remote 열기', needComfy: '연결되면 다음으로',
    hello: '반가워요!',
    helloLead: 'Comfy Remote는 ComfyUI를 쉽게 쓰게 해주는 화면이에요. 프롬프트만 쓰면 그림이 나오고, 만든 그림은 갤러리에 모여요. 설정은 2~3분이면 끝나고, 나중에 설정 메뉴에서 언제든 바꿀 수 있어요.',
    againLead: '지금 설정을 불러왔어요. 바꾸고 싶은 단계로 가서 고친 뒤 마지막에 저장하면 돼요.',
    lang: '언어', langNote: '생성 화면은 아직 한국어만 있어요.',
    prereq: '준비물: ComfyUI(데스크톱 앱이나 포터블)가 이 PC에 설치되어 있으면 돼요. 아직 없다면 먼저 설치하고 한 번 켜 주세요.',
    connTitle: 'ComfyUI 연결', connLead: '이 PC에서 켜져 있는 ComfyUI를 찾고 있어요.', scanning: '찾는 중…',
    kind: { desktop: '데스크톱', portable: '포터블', other: 'ComfyUI' }, noResp: '응답 없음', connected: '연결됨',
    found: (k) => ({ desktop: 'ComfyUI 데스크톱을 찾았어요', portable: 'ComfyUI 포터블을 찾았어요' }[k] || 'ComfyUI를 찾았어요'), version: '버전', gpu: 'GPU', python: 'Python', resp: '응답',
    notFound: 'ComfyUI를 찾지 못했어요',
    notFoundLead: 'ComfyUI가 켜져 있는지 확인하고 다시 찾아보세요. 주소를 바꿔 쓰고 있다면 아래에 직접 입력해 주세요.',
    rescan: '다시 찾기', manual: '주소 직접 입력', addr: 'ComfyUI 주소', test: '연결 테스트',
    autoT: 'Comfy Remote를 켤 때 ComfyUI도 같이 켜기', autoD: '선택 사항이에요. ComfyUI를 따로 켜는 게 귀찮다면 켜 두세요.',
    exe: 'ComfyUI 실행 파일', exeHint: '데스크톱 앱의 .exe 나 포터블의 run_nvidia_gpu.bat 경로예요.',
    exeFound: (n) => `이 PC에서 ${n}개를 찾았어요. 칸을 누르면 고를 수 있어요.`, exeNone: '자동으로 찾지 못했어요. 경로를 직접 붙여 넣어 주세요.',
    launchNow: '지금 켜 보기', launching: 'ComfyUI를 켜는 중… (1~2분)', launchFail: '켜지 않았어요. 경로를 확인해 주세요.',
    galTitle: '갤러리', galLead: '그림은 ComfyUI의 output 폴더에 그대로 저장되고, 갤러리는 그걸 보여주기만 해요. 대부분 기본값 그대로 두면 돼요.',
    outDir: '그림이 저장되는 곳', auto: '자동', outMissing: '이 폴더가 없어요. ComfyUI가 다른 PC에 있다면 비워 둬도 돼요.',
    outEmpty: '비워 두면 ComfyUI가 켜져 있을 때만 지난 그림을 보여줘요.',
    cache: '미리보기 이미지(썸네일) 보관 위치', cacheHint: '그림 1,000장에 약 60 MB. 지워도 원본은 안전하고, 필요할 때 다시 만들어져요.',
    importT: '예전에 만든 그림도 갤러리에 불러오기',
    importD: (n) => n == null ? 'output 폴더를 확인하는 중…' : n ? `output 폴더에서 그림 ${n.toLocaleString()}장을 찾았어요. 저장할 때 한 번 불러와요 (파일은 그대로예요).` : 'output 폴더에 그림이 없어요.',
    wfTitle: '워크플로', wfLead: '그림을 만들 때 쓸 방식을 골라요. 잘 모르겠으면 추천을 그대로 두세요.',
    wfExisting: (n, names) => `이미 등록된 워크플로 ${n}개가 있어요 (${names}). 그대로 두고, 고른 것만 더해요.`,
    basicD: '프롬프트만 쓰면 돼요. SDXL·일러스트 체크포인트에 맞춰져 있어요.', rec: '추천',
    editN: '그림 편집', editD: '사진이나 그림을 올리고 "머리를 은발로"처럼 말로 고쳐요. 편집 모델이 따로 있어야 해요.',
    needModel: '모델 필요', ready: '준비됨', missing: '없는 모델: ',
    upN: '내 워크플로 올리기', upD: 'ComfyUI에서 직접 만든 워크플로를 그대로 써요. 그림 편집 워크플로(이미지 불러오기 노드가 있는 것)도 여기로 올리면 편집 모드에 들어가요.', adv: '고급',
    drop: '워크플로 JSON 파일을 여기로 끌어 놓거나', pick: '파일 선택', dropHint: 'ComfyUI에서 워크플로 → 내보내기(API)로 저장한 파일이어야 해요.',
    uploaded: (n, k) => `${n} 추가됨 (${k === 'edit' ? '편집' : '생성'})`,
    ckpt: (n) => `체크포인트 ${n}개를 찾았어요 · 기본 모델`, noCkpt: 'ComfyUI의 models/checkpoints 폴더에 체크포인트가 없어요. 하나 넣고 다시 찾아 주세요.',
    needWf: '워크플로를 하나 이상 골라 주세요',
    accTitle: '접속과 보안', accLead: '기본은 이 PC에서만 열려요. 폰에서도 쓰고 싶으면 켜 주세요.',
    lanT: '같은 와이파이의 폰에서도 접속', lanD: '켜면 Windows가 방화벽 허용을 물어볼 수 있어요. "허용"을 눌러 주세요.',
    pw: '관리자 비밀번호 (폰에서 처음 열 때 한 번 물어봐요)', pwKeep: '그대로 두려면 비워 두세요',
    pwShort: '4글자 이상으로 해 주세요', pwOk: '충분히 길어요', pwMeh: '쓸 수는 있지만 8글자 이상을 추천해요',
    qrT: '폰 카메라로 찍으면 바로 열려요', qrD: 'PC와 폰이 같은 와이파이에 있어야 해요. 홈 화면에 추가하면 앱처럼 쓸 수 있어요.',
    updT: '켤 때 새 버전 확인', updD: '새 버전이 있으면 알려만 줘요. 설치는 직접 눌러야 해요.',
    doneTitle: '준비 끝!', doneLead: '이렇게 설정했어요. 바꾸고 싶은 항목은 눌러서 돌아갈 수 있어요.', edit: '수정',
    sum: { comfy: 'ComfyUI', gal: '갤러리', wf: '워크플로', lan: '폰 접속', upd: '업데이트' },
    notConn: '연결 안 됨', autoRun: '자동 실행', outFolder: 'output 폴더', noOut: 'output 폴더 미지정',
    importN: (n) => `예전 그림 ${n.toLocaleString()}장 불러오기`, newOnly: '새 그림만',
    lanOn: (u) => `켬 · ${u} · 비밀번호 ${'설정됨'}`, lanOff: '끔 (이 PC에서만)', updOn: '켤 때 확인', updOff: '확인 안 함',
    doneNote: '다음부터는 Comfy Remote를 켜면 이 PC의 브라우저에 화면이 바로 열려요. 설정을 바꾸려면 생성 화면 위쪽의 "설정"을 누르세요.',
    saving: '저장하는 중…', importing: '예전 그림을 불러오는 중…', restarting: '저장했어요. 다시 켜는 중…',
    saveFail: '저장하지 못했어요: ', localOnly: '설정은 Comfy Remote가 켜진 PC에서만 바꿀 수 있어요.',
  },
  en: {
    first: 'First-time setup', again: 'Settings', steps: ['Welcome', 'Connect', 'Gallery', 'Workflows', 'Access', 'Done'],
    start: 'Get started', next: 'Next', prev: 'Back', open: 'Open Comfy Remote', needComfy: 'Connect to continue',
    hello: 'Welcome!',
    helloLead: 'Comfy Remote is a simple screen for ComfyUI. Write a prompt and get a picture; everything you make lands in the gallery. Setup takes 2–3 minutes and you can change it later from the settings menu.',
    againLead: 'Your current settings are loaded. Jump to any step, change it, and save at the end.',
    lang: 'Language', langNote: 'The main screen is Korean-only for now.',
    prereq: 'You need ComfyUI (Desktop app or portable) installed on this PC. If you don’t have it yet, install it and run it once first.',
    connTitle: 'Connect ComfyUI', connLead: 'Looking for ComfyUI running on this PC.', scanning: 'Searching…',
    kind: { desktop: 'Desktop', portable: 'Portable', other: 'ComfyUI' }, noResp: 'no response', connected: 'connected',
    found: (k) => ({ desktop: 'Found ComfyUI Desktop', portable: 'Found ComfyUI portable' }[k] || 'Found ComfyUI'), version: 'Version', gpu: 'GPU', python: 'Python', resp: 'Response',
    notFound: 'Couldn’t find ComfyUI',
    notFoundLead: 'Make sure ComfyUI is running and search again. If it uses a different address, enter it below.',
    rescan: 'Search again', manual: 'Enter address', addr: 'ComfyUI address', test: 'Test',
    autoT: 'Start ComfyUI together with Comfy Remote', autoD: 'Optional. Turn it on if you don’t want to start ComfyUI yourself.',
    exe: 'ComfyUI launcher', exeHint: 'The Desktop app .exe or the portable run_nvidia_gpu.bat.',
    exeFound: (n) => `Found ${n} on this PC. Click the field to pick one.`, exeNone: 'None found automatically. Paste the path.',
    launchNow: 'Start it now', launching: 'Starting ComfyUI… (1–2 min)', launchFail: 'It didn’t start. Check the path.',
    galTitle: 'Gallery', galLead: 'Pictures stay in ComfyUI’s output folder; the gallery only shows them. The defaults are fine for most people.',
    outDir: 'Where pictures are saved', auto: 'auto', outMissing: 'This folder doesn’t exist. Leave it empty if ComfyUI runs on another PC.',
    outEmpty: 'If empty, past pictures show only while ComfyUI is running.',
    cache: 'Thumbnail cache folder', cacheHint: 'About 60 MB per 1,000 pictures. Safe to delete; it’s rebuilt when needed.',
    importT: 'Add pictures I made before to the gallery',
    importD: (n) => n == null ? 'Checking the output folder…' : n ? `Found ${n.toLocaleString()} pictures in the output folder. They’re added once when you save (files are untouched).` : 'No pictures in the output folder.',
    wfTitle: 'Workflows', wfLead: 'Pick how pictures are made. If unsure, keep the recommended one.',
    wfExisting: (n, names) => `${n} workflow(s) already registered (${names}). They stay; your picks are added.`,
    basicD: 'Just write a prompt. Tuned for SDXL / illustration checkpoints.', rec: 'Recommended',
    editN: 'Picture editing', editD: 'Upload a picture and edit it with words like “make the hair silver”. Needs an editing model.',
    needModel: 'Model needed', ready: 'Ready', missing: 'Missing: ',
    upN: 'Upload my workflow', upD: 'Use a workflow you built in ComfyUI. Editing workflows (with a Load Image node) go to edit mode.', adv: 'Advanced',
    drop: 'Drop a workflow JSON here or', pick: 'Choose file', dropHint: 'Save it in ComfyUI with Workflow → Export (API).',
    uploaded: (n, k) => `${n} added (${k === 'edit' ? 'edit' : 'generate'})`,
    ckpt: (n) => `Found ${n} checkpoint(s) · default model`, noCkpt: 'No checkpoints in ComfyUI’s models/checkpoints. Add one and search again.',
    needWf: 'Pick at least one workflow',
    accTitle: 'Access & security', accLead: 'By default it opens on this PC only. Turn this on to use it from your phone too.',
    lanT: 'Allow phones on the same Wi‑Fi', lanD: 'Windows may ask about the firewall. Click “Allow”.',
    pw: 'Admin password (asked once when a phone first opens it)', pwKeep: 'Leave empty to keep the current one',
    pwShort: 'Use at least 4 characters', pwOk: 'Long enough', pwMeh: 'Works, but 8+ characters is better',
    qrT: 'Scan with your phone camera', qrD: 'PC and phone must be on the same Wi‑Fi. Add it to the home screen to use it like an app.',
    updT: 'Check for new versions on start', updD: 'Only tells you. Installing is up to you.',
    doneTitle: 'All set!', doneLead: 'Here’s your setup. Tap any item to go back and change it.', edit: 'Edit',
    sum: { comfy: 'ComfyUI', gal: 'Gallery', wf: 'Workflows', lan: 'Phone', upd: 'Updates' },
    notConn: 'not connected', autoRun: 'auto start', outFolder: 'output folder', noOut: 'no output folder',
    importN: (n) => `import ${n.toLocaleString()} old pictures`, newOnly: 'new pictures only',
    lanOn: (u) => `on · ${u} · password set`, lanOff: 'off (this PC only)', updOn: 'check on start', updOff: 'off',
    doneNote: 'From now on, starting Comfy Remote opens it in this PC’s browser. To change settings, click “설정” at the top of the main screen.',
    saving: 'Saving…', importing: 'Adding old pictures…', restarting: 'Saved. Restarting…',
    saveFail: 'Couldn’t save: ', localOnly: 'Settings can only be changed on the PC running Comfy Remote.',
  },
};

const W = {
  step: 0, lang: 'ko', info: null, scanning: false, results: [], launchers: [], comfy: null, manualUrl: '',
  manualOpen: false, auto: false, launchPath: '', launching: false, launchFail: false,
  outputDir: '', outputAuto: '', cacheDir: '', galCount: null, importOld: true,
  wfs: new Set(['basic']), checkpoint: '', models: null, uploads: [], uploadErr: '',
  lan: false, password: '', checkUpdates: true, saving: false, footMsg: '', footBad: false,
};
const t = (k, ...a) => { const v = L[W.lang][k]; return typeof v === 'function' ? v(...a) : v; };
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const CHECK = '<svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l5 5L20 7"/></svg>';

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || r.statusText);
  return d;
}
const post = (path, body) => api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

// ---------- 단계별 화면 ----------
function sw(act, on, label) {
  return `<button type="button" class="sw" data-act="${act}" aria-pressed="${on}" aria-label="${esc(label)}"><span></span></button>`;
}
function toggle(act, on, t1, t2) {
  return `<div class="toggle"><div class="txt"><span class="t1">${esc(t1)}</span><span class="t2">${esc(t2)}</span></div>${sw(act, on, t1)}</div>`;
}

function viewWelcome() {
  const again = W.info?.exists;
  return `<div class="icon-box"><svg aria-hidden="true" viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-8 9"/></svg></div>
  <div class="stack8"><h2>${esc(t('hello'))}</h2><p class="lead">${esc(again ? t('againLead') : t('helloLead'))}</p></div>
  <div class="stack8"><span class="label">${esc(t('lang'))}</span>
    <div class="seg" role="group" aria-label="${esc(t('lang'))}">
      <button type="button" data-act="lang" data-v="ko" aria-pressed="${W.lang === 'ko'}">한국어</button>
      <button type="button" data-act="lang" data-v="en" aria-pressed="${W.lang === 'en'}">English</button>
    </div>${W.lang === 'en' ? `<span class="hint">${esc(t('langNote'))}</span>` : ''}</div>
  <div class="note">${esc(t('prereq'))}</div>`;
}

function viewConnect() {
  const rows = W.results.map((r, i) => `<button type="button" class="row" data-act="pickComfy" data-i="${i}" aria-pressed="${W.comfy?.url === r.url}">
      <span class="sdot ${r.ok ? 'ok' : ''}"></span><span class="grow mono">${esc(r.url.replace(/^https?:\/\//, ''))}</span>
      <span class="status ${r.ok ? 'ok' : ''}">${r.ok ? `${esc(t('kind')[r.kind] || 'ComfyUI')} · ${esc(t('connected'))}` : esc(t('noResp'))}</span></button>`).join('');
  const c = W.comfy;
  let card = '';
  if (W.scanning) card = `<div class="note"><span class="spin"></span> ${esc(t('scanning'))}</div>`;
  else if (c) card = `<div class="card-ok"><div class="title">${CHECK}${esc(t('found', c.kind))}</div>
      <div class="facts"><div><span>${esc(t('version'))}</span><span class="mono">${esc(c.version || '-')}</span></div>
      <div><span>${esc(t('gpu'))}</span><span>${esc(c.gpu || '-')}${c.vram_gb ? ` · ${c.vram_gb} GB` : ''}</span></div>
      <div><span>${esc(t('python'))}</span><span class="mono">${esc(c.python || '-')}</span></div>
      <div><span>${esc(t('resp'))}</span><span class="mono">${c.ms ?? '-'} ms</span></div></div></div>`;
  else card = `<div class="card-bad"><div class="title">${esc(t('notFound'))}</div><p>${esc(t('notFoundLead'))}</p>
      <button type="button" class="btn bad" data-act="rescan">${esc(t('rescan'))}</button></div>`;
  const dl = W.launchers.map((l) => `<option value="${esc(l.path)}">${esc(l.label)}</option>`).join('');
  const autoBox = W.auto ? `<div class="stack"><label for="exe" class="label">${esc(t('exe'))}</label>
      <div class="inline"><input id="exe" class="field mono" list="exe-list" data-in="launchPath" value="${esc(W.launchPath)}" autocomplete="off" spellcheck="false">
      ${!c ? `<button type="button" class="btn tall" data-act="launch" ${W.launching || !W.launchPath ? 'disabled' : ''}>${esc(t('launchNow'))}</button>` : ''}</div>
      <datalist id="exe-list">${dl}</datalist>
      <span class="hint">${esc(W.launchers.length ? t('exeFound', W.launchers.length) : t('exeNone'))} ${esc(t('exeHint'))}</span>
      ${W.launching ? `<span class="hint warn"><span class="spin"></span> ${esc(t('launching'))}</span>` : W.launchFail ? `<span class="hint bad">${esc(t('launchFail'))}</span>` : ''}</div>` : '';
  return `<div class="stack"><h2>${esc(t('connTitle'))}</h2><p class="lead">${esc(t('connLead'))}</p></div>
    <div class="stack">${rows}</div>${card}
    <details ${W.manualOpen || (!c && !W.scanning) ? 'open' : ''}><summary>${esc(t('manual'))}</summary>
      <div class="inline" style="margin-top:8px"><label for="addr" class="vh">${esc(t('addr'))}</label>
      <input id="addr" class="field mono" data-in="manualUrl" value="${esc(W.manualUrl)}" placeholder="http://127.0.0.1:8188" spellcheck="false">
      <button type="button" class="btn tall" data-act="testUrl">${esc(t('test'))}</button></div></details>
    <div class="sep"></div>${toggle('auto', W.auto, t('autoT'), t('autoD'))}${autoBox}`;
}

function viewGallery() {
  let outHint = '';
  if (!W.outputDir) outHint = `<span class="hint">${esc(t('outEmpty'))}</span>`;
  else if (W.galCount === false) outHint = `<span class="hint warn">${esc(t('outMissing'))}</span>`;
  const isAuto = W.outputDir && W.outputDir === W.outputAuto;
  return `<div class="stack"><h2>${esc(t('galTitle'))}</h2><p class="lead">${esc(t('galLead'))}</p></div>
    <div class="stack8"><label for="out" class="label">${esc(t('outDir'))}${isAuto ? ` <span class="tag ok">${esc(t('auto'))}</span>` : ''}</label>
      <input id="out" class="field mono" data-in="outputDir" data-change="gallery" value="${esc(W.outputDir)}" spellcheck="false">${outHint}</div>
    <div class="stack8"><label for="cache" class="label">${esc(t('cache'))}</label>
      <input id="cache" class="field mono" data-in="cacheDir" value="${esc(W.cacheDir)}" spellcheck="false">
      <span class="hint">${esc(t('cacheHint'))}</span></div>
    ${W.outputDir && W.galCount !== false ? `<div class="sep"></div>${toggle('importOld', W.importOld, t('importT'), t('importD', W.galCount))}` : ''}`;
}

function wfCard(key, name, tag, tagOk, desc, extra = '', disabled = false) {
  const on = W.wfs.has(key);
  return `<button type="button" class="wf" data-act="wf" data-v="${key}" aria-pressed="${on}" ${disabled ? 'disabled' : ''}>
    <span class="box">${on ? CHECK : ''}</span><span class="body"><span class="name">${esc(name)}<span class="tag ${tagOk ? 'ok' : ''}">${esc(tag)}</span></span>
    <span class="desc">${esc(desc)}</span>${extra}</span></button>`;
}

function viewWorkflows() {
  const ex = W.info?.workflows || [];
  const ck = W.comfy?.checkpoints || [];
  const em = W.models?.edit?.missing;
  const editReady = em && !em.length;
  const editExtra = em && em.length ? `<span class="desc mono" style="font-size:11px">${esc(t('missing'))}${esc(em.join(', '))}</span>` : '';
  const uploads = W.uploads.map((u) => `<div class="row"><span class="sdot ${u.problems.length ? '' : 'ok'}"></span><span class="grow">${esc(t('uploaded', u.name, u.kind))}</span></div>
      ${u.problems.map((p) => `<span class="hint warn">${esc(p)}</span>`).join('')}`).join('');
  const drop = W.wfs.has('upload') ? `<div class="drop" id="drop">
      <svg aria-hidden="true" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="#8AB4F8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4M7 9l5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/></svg>
      <span>${esc(t('drop'))}</span><label class="btn accent" style="display:inline-flex;align-items:center;cursor:pointer">${esc(t('pick'))}<input type="file" accept=".json,application/json" id="wf-file" class="vh"></label>
      <span class="hint">${esc(t('dropHint'))}</span>${W.uploadErr ? `<span class="hint bad">${esc(W.uploadErr)}</span>` : ''}</div>${uploads}` : '';
  const ckLine = ck.length ? `<div class="row" style="flex-wrap:wrap"><span class="sdot ok"></span><label for="ckpt" style="flex:none">${esc(t('ckpt', ck.length))}</label>
      <select id="ckpt" class="field mono" data-in="checkpoint" style="height:36px;flex:1 1 200px">${ck.map((c) => `<option ${c === W.checkpoint ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></div>`
    : `<div class="row"><span class="sdot"></span><span class="grow">${esc(t('noCkpt'))}</span></div>`;
  return `<div class="stack"><h2>${esc(t('wfTitle'))}</h2><p class="lead">${esc(t('wfLead'))}</p></div>
    ${ex.length ? `<div class="note blue">${esc(t('wfExisting', ex.length, ex.join(', ')))}</div>` : ''}
    <div class="stack8">
      ${wfCard('basic', W.info?.templates?.basic || 'Basic', t('rec'), true, t('basicD'))}
      ${W.info?.templates?.edit ? wfCard('edit', t('editN'), editReady ? t('ready') : t('needModel'), editReady, t('editD'), editExtra, !editReady && !W.wfs.has('edit')) : ''}
      ${wfCard('upload', t('upN'), t('adv'), false, t('upD'))}
    </div>${drop}${W.wfs.has('basic') ? ckLine : ''}`;
}

function accessUrl() { return `http://${W.info?.ip || '127.0.0.1'}:${W.info?.port || 8190}`; }
function pwHint() {
  if (!W.password) return W.info?.has_password ? '' : `<span class="hint bad">${esc(t('pwShort'))}</span>`;
  if (W.password.length < 4) return `<span class="hint bad">${esc(t('pwShort'))}</span>`;
  return W.password.length < 8 ? `<span class="hint warn">${esc(t('pwMeh'))}</span>` : `<span class="hint ok">${esc(t('pwOk'))}</span>`;
}
function viewAccess() {
  const u = accessUrl();
  const box = W.lan ? `<div class="lanbox"><div class="stack"><label for="pw" class="label">${esc(t('pw'))}</label>
      <input id="pw" class="field" type="password" data-in="password" data-change="pw" value="${esc(W.password)}" autocomplete="new-password" placeholder="${W.info?.has_password ? esc(t('pwKeep')) : ''}">
      <span id="pw-hint">${pwHint()}</span></div>
      <div class="qr"><img src="/api/setup/qr?text=${encodeURIComponent(u)}" alt="${esc(u)} QR">
      <div class="txt"><span style="font-size:13px;font-weight:500">${esc(t('qrT'))}</span><span class="mono" style="font-size:13px;color:var(--accent)">${esc(u)}</span>
      <span class="hint">${esc(t('qrD'))}</span></div></div></div>` : '';
  return `<div class="stack"><h2>${esc(t('accTitle'))}</h2><p class="lead">${esc(t('accLead'))}</p></div>
    ${toggle('lan', W.lan, t('lanT'), t('lanD'))}${box}<div class="sep"></div>${toggle('upd', W.checkUpdates, t('updT'), t('updD'))}`;
}

function wfSummary() {
  const names = [...(W.info?.workflows || [])];
  if (W.wfs.has('basic') && !names.includes('basic')) names.push(W.info?.templates?.basic || 'basic');
  if (W.wfs.has('edit') && !names.includes('edit')) names.push(t('editN'));
  W.uploads.forEach((u) => names.push(u.name));
  return names.join(', ') || '-';
}
function viewDone() {
  const c = W.comfy;
  const rows = [
    ['comfy', c ? `${c.url.replace(/^https?:\/\//, '')}${c.gpu ? ` · ${c.gpu}` : ''}${W.auto && W.launchPath ? ` · ${t('autoRun')}` : ''}` : t('notConn'), 1],
    ['gal', W.outputDir ? `${t('outFolder')} · ${W.importOld && W.galCount ? t('importN', W.galCount) : t('newOnly')}` : t('noOut'), 2],
    ['wf', wfSummary(), 3],
    ['lan', W.lan ? t('lanOn', accessUrl().replace('http://', '')) : t('lanOff'), 4],
    ['upd', W.checkUpdates ? t('updOn') : t('updOff'), 4],
  ];
  return `<div class="stack"><h2>${esc(t('doneTitle'))}</h2><p class="lead">${esc(t('doneLead'))}</p></div>
    <div class="summary">${rows.map(([k, v, s]) => `<button type="button" data-act="go" data-v="${s}"><span class="k">${esc(t('sum')[k])}</span><span class="v">${esc(v)}</span><span class="e">${esc(t('edit'))}</span></button>`).join('')}</div>
    <div class="note blue">${esc(t('doneNote'))}</div>`;
}

const VIEWS = [viewWelcome, viewConnect, viewGallery, viewWorkflows, viewAccess, viewDone];

function blocker() {
  if (W.step === 1 && !W.comfy) return t('needComfy');
  if (W.step === 3 && !W.wfs.has('basic') && !W.wfs.has('edit') && !W.uploads.length && !(W.info?.workflows || []).length) return t('needWf');
  if (W.step === 4 && W.lan && (W.password ? W.password.length < 4 : !W.info?.has_password)) return t('pwShort');
  return '';
}

function render() {
  document.documentElement.lang = W.lang;
  $('#subtitle').textContent = W.info?.exists ? t('again') : t('first');
  $('#stepno').textContent = `${W.step + 1} / 6`;
  $('#bar').style.width = `${((W.step + 1) / 6) * 100}%`;
  $('#steps').innerHTML = t('steps').map((s, i) => `<button type="button" data-act="go" data-v="${i}" class="${i < W.step ? 'done' : i === W.step ? 'cur' : ''}"
      ${i === W.step ? 'aria-current="step"' : ''} ${i > W.step && !W.info?.exists ? 'disabled' : ''}><span class="dot">${i < W.step ? '✓' : i + 1}</span><span>${esc(s)}</span></button>`).join('');
  $('#main').innerHTML = VIEWS[W.step]();
  renderNav();
  bindDrop();
}
function renderNav() {
  const b = blocker();
  $('#prev').hidden = W.step === 0;
  $('#prev').textContent = t('prev');
  const n = $('#next');
  n.textContent = W.step === 0 ? (W.info?.exists ? t('next') : t('start')) : W.step === 5 ? t('open') : W.step === 1 && b ? b : t('next');
  n.disabled = !!b || W.saving;
  n.title = b;
  const f = $('#foot');
  f.textContent = W.footMsg || (W.step !== 1 ? b : '');
  f.className = `foot ${W.footBad || (!W.footMsg && b) ? 'bad' : ''}`;
}

// ---------- 동작 ----------
async function scan(url = '') {
  W.scanning = true; render();
  try {
    const r = await post('/api/setup/probe', { url });
    if (url) {
      const res = r.results[0];
      W.results = [...W.results.filter((x) => x.url !== res.url), res];
      if (res.ok) W.comfy = res;
    } else {
      W.results = r.results;
      W.comfy = r.results.find((x) => x.ok && x.url === W.info?.comfy_url) || r.results.find((x) => x.ok) || null;
    }
    W.launchers = r.launchers || [];
    if (!W.launchPath && W.launchers.length) W.launchPath = W.launchers[0].path;
    afterComfy();
  } catch (e) { W.footMsg = e.message; W.footBad = true; }
  W.scanning = false; render();
}
function afterComfy() {
  const c = W.comfy;
  if (!c) return;
  if (c.output_dir && (!W.outputDir || W.outputDir === W.outputAuto)) W.outputDir = c.output_dir;
  W.outputAuto = c.output_dir || '';
  if (!W.checkpoint || !(c.checkpoints || []).includes(W.checkpoint)) W.checkpoint = (c.checkpoints || [])[0] || '';
  W.models = null;
  api(`/api/setup/models?url=${encodeURIComponent(c.url)}`).then((m) => { W.models = m; if (W.step === 3) render(); }).catch(() => {});
}
async function launchNow() {
  W.launching = true; W.launchFail = false; render();
  try {
    const r = await post('/api/setup/launch', { path: W.launchPath });
    if (r.ok) { W.launching = false; await scan(); return; }
    W.launchFail = true;
  } catch (e) { W.launchFail = true; W.footMsg = e.message; W.footBad = true; }
  W.launching = false; render();
}
let galTimer = 0;
function loadGallery() {
  clearTimeout(galTimer);
  W.galCount = null;
  galTimer = setTimeout(async () => {
    if (!W.outputDir) { W.galCount = 0; if (W.step === 2) render(); return; }
    try {
      const r = await api(`/api/setup/gallery?output_dir=${encodeURIComponent(W.outputDir)}`);
      W.galCount = r.exists ? r.count : false;
    } catch { W.galCount = false; }
    if (W.step === 2) { const a = document.activeElement?.id; render(); if (a) { const el = document.getElementById(a); el?.focus(); if (el?.setSelectionRange) el.setSelectionRange(el.value.length, el.value.length); } }
  }, 400);
}
async function uploadFile(file) {
  W.uploadErr = '';
  const fd = new FormData();
  fd.append('file', file);
  try {
    const r = await api('/api/setup/upload-workflow', { method: 'POST', body: fd });
    W.uploads.push(r);
  } catch (e) { W.uploadErr = e.message; }
  render();
}
function bindDrop() {
  const d = $('#drop');
  if (!d) return;
  d.addEventListener('dragover', (e) => { e.preventDefault(); d.classList.add('over'); });
  d.addEventListener('dragleave', () => d.classList.remove('over'));
  d.addEventListener('drop', (e) => { e.preventDefault(); d.classList.remove('over'); const f = e.dataTransfer.files[0]; if (f) uploadFile(f); });
  $('#wf-file').addEventListener('change', (e) => { const f = e.target.files[0]; if (f) uploadFile(f); });
}

function go(i) {
  W.step = Math.max(0, Math.min(5, i));
  W.footMsg = ''; W.footBad = false;
  if (W.step === 1 && !W.results.length && !W.scanning) scan();
  if (W.step === 2 && W.galCount === null) loadGallery();
  render();
  window.scrollTo({ top: 0 });
}

async function finish() {
  W.saving = true; W.footBad = false;
  W.footMsg = W.importOld && W.galCount ? t('importing') : t('saving');
  renderNav();
  const wfs = ['basic', 'edit'].filter((k) => W.wfs.has(k));
  try {
    await post('/api/setup/finish', {
      lang: W.lang, comfy_url: W.comfy?.url || W.manualUrl, output_dir: W.outputDir, launch_on_start: W.auto,
      launch_path: W.auto ? W.launchPath : '', cache_dir: W.cacheDir, import_old: !!(W.importOld && W.galCount),
      workflows: wfs, checkpoint: W.checkpoint, lan: W.lan, password: W.lan ? W.password : '', check_updates: W.checkUpdates,
    });
  } catch (e) {
    W.saving = false; W.footMsg = t('saveFail') + e.message; W.footBad = true; renderNav(); return;
  }
  W.footMsg = t('restarting'); renderNav();
  await new Promise((r) => setTimeout(r, 2500));
  for (let i = 0; i < 60; i++) {
    try { const r = await fetch('/api/setup/status', { cache: 'no-store' }); if (r.ok) { location.href = '/'; return; } } catch { /* 다시 켜지는 중 */ }
    await new Promise((r) => setTimeout(r, 1000));
  }
  location.href = '/';
}

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  const v = el.dataset.v;
  switch (el.dataset.act) {
    case 'go': go(+v); break;
    case 'lang': W.lang = v; render(); break;
    case 'pickComfy': { const r = W.results[+el.dataset.i]; if (r.ok) { W.comfy = r; afterComfy(); render(); } break; }
    case 'rescan': scan(); break;
    case 'testUrl': if (W.manualUrl.trim()) { W.manualOpen = true; scan(W.manualUrl.trim()); } break;
    case 'auto': W.auto = !W.auto; render(); break;
    case 'launch': launchNow(); break;
    case 'importOld': W.importOld = !W.importOld; render(); break;
    case 'wf': W.wfs.has(v) ? W.wfs.delete(v) : W.wfs.add(v); render(); break;
    case 'lan': W.lan = !W.lan; render(); break;
    case 'upd': W.checkUpdates = !W.checkUpdates; render(); break;
  }
});
document.addEventListener('input', (e) => {
  const k = e.target.dataset?.in;
  if (!k) return;
  W[k] = e.target.value;
  if (e.target.dataset.change === 'gallery') loadGallery();
  if (e.target.dataset.change === 'pw') $('#pw-hint').innerHTML = pwHint();
  if (k === 'launchPath' && W.step === 1) {
    const b = document.querySelector('[data-act="launch"]');
    if (b) b.disabled = W.launching || !W.launchPath;
  }
  renderNav();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && e.target.id === 'addr') { e.preventDefault(); $('[data-act="testUrl"]').click(); }
});
$('#prev').addEventListener('click', () => go(W.step - 1));
$('#next').addEventListener('click', () => (W.step === 5 ? finish() : go(W.step + 1)));

(async function init() {
  try {
    W.info = await api('/api/setup/info');
  } catch (e) {
    $('#main').innerHTML = `<p class="lead">${esc(L.ko.localOnly)}<br>${esc(L.en.localOnly)}</p>`;
    $('#next').hidden = true;
    return;
  }
  const i = W.info;
  W.lang = i.exists ? (i.lang || 'ko') : ((navigator.language || 'ko').startsWith('ko') ? 'ko' : 'en');
  W.cacheDir = i.cache_dir || '';
  W.checkUpdates = i.check_updates !== false;
  if (i.exists) {
    W.outputDir = i.output_dir || '';
    W.auto = !!i.launch_on_start;
    W.launchPath = i.launch_path || '';
    W.lan = !!i.lan;
    W.manualUrl = i.comfy_url || '';
    W.importOld = false;
    W.wfs = new Set();
  }
  render();
  if (i.exists) scan();  // 요약에 ComfyUI 정보를 보여주려고 미리 찾아 둠
})();

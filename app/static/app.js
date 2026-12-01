const state = {
  name: null,
  data: null,
  job: null,
  lastLogLen: 0,
  saveTimer: null,
  pollTimer: null,
};

const $ = (sel) => document.querySelector(sel);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function toast(msg) {
  const t = $('#toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(t._t);
  t._t = setTimeout(() => t.classList.remove('show'), 2400);
}

// ---------------------------------------------------------------- 期数列表

async function loadEpisodes() {
  const list = await api('/api/episodes');
  const box = $('#episode-list');
  box.innerHTML = '';
  if (!list.length) {
    box.appendChild(el('div', 'empty', '还没有期数'));
    return;
  }
  for (const ep of list) {
    const item = el('div', 'ep-item' + (ep.name === state.name ? ' active' : ''));
    item.appendChild(el('div', 'name', ep.title || ep.name));
    item.appendChild(
      el('div', 'meta', `${ep.name} · ${ep.scenes} 个场景 · ${ep.seconds}s`)
    );
    item.onclick = () => selectEpisode(ep.name);
    box.appendChild(item);
  }
}

async function selectEpisode(name) {
  state.name = name;
  state.data = await api('/api/episode/' + encodeURIComponent(name));
  await loadEpisodes();
  renderEditor();
}

async function createEpisode() {
  const name = prompt('期数标识（英文/数字，会作为文件名）', 'sermon' + Date.now().toString().slice(-4));
  if (!name) return;
  const title = prompt('标题', '') || '';
  const ref = prompt('经文出处', '') || '';
  const data = {
    scenes: [
      {
        kind: 'title',
        title: title || '标题占位',
        subtitle: ref,
        durationInFrames: 90,
        background: { kind: 'video', query: 'clouds sky' },
      },
      {
        kind: 'verse',
        reference: ref || '马太福音 5:3',
        text: '第一行经文\n第二行经文',
        durationInFrames: 180,
        background: { kind: 'video', query: 'sunlight rays' },
      },
    ],
  };
  await api('/api/episode/' + encodeURIComponent(name), {
    method: 'PUT',
    body: JSON.stringify(data),
  });
  await selectEpisode(name);
  toast('已创建 ' + name);
}

// ---------------------------------------------------------------- 编辑器

function sceneSeconds(n) {
  return (n / 30).toFixed(1);
}

function totalSeconds() {
  const scenes = state.data?.scenes || [];
  const frames = scenes.reduce((a, s) => a + (Number(s.durationInFrames) || 0), 0);
  return Math.max(0, frames - Math.max(0, scenes.length - 1) * 14) / 30;
}

function renderEditor() {
  const box = $('#editor');
  box.innerHTML = '';
  if (!state.data) return;

  const bar = el('div', 'toolbar');
  const saveBtn = el('button', 'primary', '保存');
  saveBtn.onclick = () => saveNow();
  bar.appendChild(saveBtn);

  const actions = [
    ['预览静帧', () => runJob('preview')],
    ['拉素材', () => runJob('fetch')],
    ['Kaggle 出图', () => runJob('gen')],
    ['云端渲染', () => runJob('render', 'github')],
    ['本地渲染', () => runJob('render', 'local')],
    ['状态', () => runJob('status')],
  ];
  for (const [label, fn] of actions) {
    const b = el('button', '', label);
    b.onclick = fn;
    bar.appendChild(b);
  }

  const total = el('span', 'pill', `总时长 ${totalSeconds().toFixed(1)}s`);
  bar.appendChild(total);
  box.appendChild(bar);

  const titleRow = el('div', 'row');
  titleRow.appendChild(el('label', '', '期数'));
  const nameInput = el('input');
  nameInput.value = state.name;
  nameInput.disabled = true;
  titleRow.appendChild(nameInput);
  box.appendChild(titleRow);

  state.data.scenes.forEach((scene, i) => box.appendChild(renderScene(scene, i)));

  const addBar = el('div', 'toolbar');
  const addVerse = el('button', 'ghost', '+ 经文场景');
  addVerse.onclick = () => {
    state.data.scenes.push({
      kind: 'verse',
      reference: '马太福音 5:3',
      text: '第一行经文\n第二行经文',
      durationInFrames: 180,
      background: { kind: 'video', query: 'clouds sky' },
    });
    markDirty();
    renderEditor();
  };
  const addTitle = el('button', 'ghost', '+ 标题页');
  addTitle.onclick = () => {
    state.data.scenes.push({
      kind: 'title',
      title: '新标题',
      subtitle: '',
      durationInFrames: 90,
      background: { kind: 'ambient' },
    });
    markDirty();
    renderEditor();
  };
  addBar.appendChild(addVerse);
  addBar.appendChild(addTitle);
  box.appendChild(addBar);

  const pv = el('div', 'preview-wrap');
  const img = el('img');
  img.id = 'preview-img';
  img.src = `/files/preview_${encodeURIComponent(state.name)}.png?t=${Date.now()}`;
  img.onerror = () => pv.classList.add('hidden');
  pv.appendChild(img);
  box.appendChild(pv);
}

function renderScene(scene, i) {
  const card = el('div', 'scene');

  const head = el('div', 'scene-head');
  head.appendChild(el('span', 'idx', `场景 ${i + 1}`));
  const kindSel = el('select');
  kindSel.style.width = '120px';
  for (const k of ['title', 'verse']) {
    const o = el('option', '', k === 'title' ? '标题页' : '经文页');
    o.value = k;
    if (scene.kind === k) o.selected = true;
    kindSel.appendChild(o);
  }
  kindSel.onchange = () => {
    scene.kind = kindSel.value;
    if (scene.kind === 'title') {
      scene.title ??= '新标题';
      scene.subtitle ??= '';
    } else {
      scene.reference ??= '马太福音 5:3';
      scene.text ??= '第一行经文\n第二行经文';
    }
    markDirty();
    renderEditor();
  };
  head.appendChild(kindSel);
  head.appendChild(el('span', 'spacer'));

  const up = el('button', 'ghost', '↑');
  up.onclick = () => {
    if (i === 0) return;
    const s = state.data.scenes;
    [s[i - 1], s[i]] = [s[i], s[i - 1]];
    markDirty();
    renderEditor();
  };
  const down = el('button', 'ghost', '↓');
  down.onclick = () => {
    const s = state.data.scenes;
    if (i === s.length - 1) return;
    [s[i + 1], s[i]] = [s[i], s[i + 1]];
    markDirty();
    renderEditor();
  };
  const del = el('button', 'ghost', '删除');
  del.onclick = () => {
    if (!confirm(`删除场景 ${i + 1}？`)) return;
    state.data.scenes.splice(i, 1);
    markDirty();
    renderEditor();
  };
  head.appendChild(up);
  head.appendChild(down);
  head.appendChild(del);
  card.appendChild(head);

  const field = (label, node, hint) => {
    const row = el('div', 'row');
    row.appendChild(el('label', '', label));
    row.appendChild(node);
    card.appendChild(row);
    if (hint) card.appendChild(el('div', 'hint', hint));
    return node;
  };

  const textInput = (value, onChange) => {
    const inp = el('input');
    inp.value = value ?? '';
    inp.oninput = () => {
      onChange(inp.value);
      markDirty();
    };
    return inp;
  };

  if (scene.kind === 'title') {
    field('标题', textInput(scene.title, (v) => (scene.title = v)));
    field('副标题', textInput(scene.subtitle, (v) => (scene.subtitle = v)));
  } else {
    field('出处', textInput(scene.reference, (v) => (scene.reference = v)));
    const ta = el('textarea');
    ta.value = scene.text ?? '';
    ta.oninput = () => {
      scene.text = ta.value;
      markDirty();
    };
    field('经文', ta, '每行就是画面里的一行字');
  }

  const dur = el('input');
  dur.type = 'number';
  dur.min = '30';
  dur.step = '15';
  dur.value = scene.durationInFrames ?? 180;
  dur.oninput = () => {
    scene.durationInFrames = Number(dur.value) || 0;
    markDirty();
    updateTotalPill();
  };
  field('时长(帧)', dur, `30 帧 = 1 秒，当前约 ${sceneSeconds(Number(dur.value) || 0)} 秒`);

  const bgKind = el('select');
  for (const k of ['ambient', 'video', 'image']) {
    const label = { ambient: '程序化背景', video: '视频素材', image: 'AI 图片' }[k];
    const o = el('option', '', label);
    o.value = k;
    if ((scene.background?.kind || 'ambient') === k) o.selected = true;
    bgKind.appendChild(o);
  }
  bgKind.onchange = () => {
    scene.background = { kind: bgKind.value };
    if (scene.background.kind === 'video') scene.background.query = 'clouds sky';
    markDirty();
    renderEditor();
  };
  field('背景类型', bgKind);

  if (scene.background && scene.background.kind !== 'ambient') {
    field(
      '搜索词',
      textInput(scene.background.query, (v) => (scene.background.query = v)),
      '英文，渲染时会自动解析成下载到的素材文件'
    );
    field(
      '素材文件',
      textInput(scene.background.src, (v) => (scene.background.src = v)),
      '留空则由搜索词自动决定'
    );
  }

  return card;
}

function updateTotalPill() {
  const pill = document.querySelector('.toolbar .pill');
  if (pill) pill.textContent = `总时长 ${totalSeconds().toFixed(1)}s`;
}

function markDirty() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveNow, 700);
}

async function saveNow() {
  if (!state.name || !state.data) return;
  clearTimeout(state.saveTimer);
  try {
    await api('/api/episode/' + encodeURIComponent(state.name), {
      method: 'PUT',
      body: JSON.stringify(state.data),
    });
    await loadEpisodes();
    toast('已保存');
  } catch (e) {
    toast('保存失败：' + e.message);
  }
}

// ---------------------------------------------------------------- 任务

async function runJob(action, where) {
  if (!state.name && action !== 'status') {
    toast('先选一期');
    return;
  }
  if (state.job) {
    toast('有任务在跑，先等它完成');
    return;
  }
  await saveNow();
  const res = await api('/api/job', {
    method: 'POST',
    body: JSON.stringify({ action, name: state.name, where, frame: 150 }),
  });
  state.job = res.job;
  state.lastLogLen = 0;
  $('#log').textContent = '';
  setPill('running', '运行中：' + action);
  pollJob();
}

function setPill(cls, text) {
  const pill = $('#job-pill');
  pill.className = 'pill ' + cls;
  pill.textContent = text;
}

async function pollJob() {
  clearTimeout(state.pollTimer);
  if (!state.job) return;
  try {
    const job = await api('/api/job/' + state.job);
    const lines = job.lines || [];
    if (lines.length > state.lastLogLen) {
      const log = $('#log');
      log.textContent += lines.slice(state.lastLogLen).join('\n') + '\n';
      log.scrollTop = log.scrollHeight;
      state.lastLogLen = lines.length;
    }
    if (job.status === 'running') {
      state.pollTimer = setTimeout(pollJob, 1200);
      return;
    }
    state.job = null;
    if (job.status === 'done') {
      setPill('done', '完成');
      await onJobDone(job);
    } else {
      setPill('failed', '失败');
      toast('任务失败，看日志');
    }
  } catch (e) {
    state.pollTimer = setTimeout(pollJob, 2000);
  }
}

async function onJobDone(job) {
  if (job.action === 'preview') {
    const img = $('#preview-img');
    if (img) img.src = `/files/preview_${encodeURIComponent(state.name)}.png?t=${Date.now()}`;
    toast('预览已更新');
  }
  if (job.action === 'render' || job.action === 'all') {
    await loadVideos();
    toast('成片已就绪');
  }
  if (job.action === 'gen') {
    toast('图片已下载到 public/assets/ai');
  }
  if (job.action === 'fetch') {
    toast('素材已更新');
  }
}

// ---------------------------------------------------------------- 成片

async function loadVideos() {
  const list = await api('/api/videos');
  let box = $('#videos');
  if (!box) {
    box = el('div', 'videos');
    box.id = 'videos';
    box.appendChild(el('h3', '', '成片'));
    $('#editor').appendChild(box);
  }
  box.querySelectorAll('.video-item').forEach((n) => n.remove());
  if (!list.length) {
    box.appendChild(el('div', 'empty', '还没有成片'));
    return;
  }
  for (const v of list) {
    const item = el('div', 'video-item');
    const a = el('a', '', v.name);
    a.href = '/files/' + encodeURIComponent(v.name);
    a.target = '_blank';
    item.appendChild(a);
    item.appendChild(el('span', 'meta', `${v.size_mb} MB · ${v.mtime}`));
    box.appendChild(item);
  }
}

// ---------------------------------------------------------------- 启动

$('#btn-new').onclick = createEpisode;
$('#btn-clear-log').onclick = () => {
  $('#log').textContent = '';
  state.lastLogLen = 0;
};

(async function init() {
  await loadEpisodes();
  await loadVideos();
  const want = new URLSearchParams(location.search).get('episode');
  if (want) {
    try {
      await selectEpisode(want);
    } catch (e) {
      toast('打不开 ' + want);
    }
  }
})();

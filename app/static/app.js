const state = {
  provider: 'pixabay',
  sources: {},
  results: [],
  selected: new Map(),
  library: { videos: [], images: [] },
  episodes: [],
  episodeName: null,
  data: null,
  job: null,
  lastLogLen: 0,
  pollTimer: null,
  saveTimer: null,
  searchInfo: null,
  cloudFiles: [],
  cloudSync: null,
  cloudTotal: 0,
  cloudHasMore: false,
};

const $ = (s) => document.querySelector(s);
const PROVIDER_NAMES = {
  pixabay: 'Pixabay', coverr: 'Coverr', pexels: 'Pexels',
  ai: 'AI 生成', yike: '一刻相册回传', unknown: '来源未知',
};
const providerName = (p) => PROVIDER_NAMES[p] || p || '素材源';

// 素材库有几十个视频，一次性 preload=metadata 会把连接占满、页面一直在转圈。
// 只给滚到跟前的卡片挂 src，其余等用户滑过去再加载。
const thumbLoader = 'IntersectionObserver' in window
  ? new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const v = entry.target;
        thumbLoader.unobserve(v);
        if (typeof v._load === 'function') v._load();
        else if (!v.src && v.dataset.src) {
          v.src = v.dataset.src;
          v.load();
        }
      }
    }, { rootMargin: '200px' })
  : null;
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
  t._t = setTimeout(() => t.classList.remove('show'), 2600);
}

// ---------------------------------------------------------------- 素材源

async function loadSources(reset = false) {
  try {
    state.sources = await api('/api/sources');
  } catch (e) {
    console.warn('读取素材源状态失败', e);
    state.sources = {};
  }
  updateSourceUI(reset);
}

function updateSourceUI(reset = false) {
  const select = $('#source');
  select.value = state.provider;

  const hint = $('#source-hint');
  const info = state.sources?.[state.provider];
  const name = providerName(state.provider);
  const missing = info && info.configured === false;

  if (searchKind() === 'image' && state.provider === 'coverr') {
    hint.textContent = 'Coverr 只有视频 · 图片请选 Pixabay 或 Pexels';
    hint.classList.add('warn');
    return;
  }
  if (searchKind() === 'image' && state.provider === 'pexels') {
    hint.textContent = 'Pexels 免费图片 · 需开浏览器，约 20~40 秒';
    hint.classList.toggle('warn', Boolean(missing));
    return;
  }
  if (searchKind() === 'image') {
    hint.textContent = 'Pixabay 免费图片 · 横屏 ≥1280';
    hint.classList.toggle('warn', Boolean(missing));
    return;
  }
  hint.classList.toggle('warn', Boolean(missing));
  if (missing && state.provider === 'pexels') {
    hint.textContent = 'Pexels 需要浏览器依赖 · pip install cloakbrowser';
  } else if (missing) {
    hint.textContent = `${name} API key 未配置 · 填 ${info.keyFile} 或设 ${info.env}`;
  } else if (state.provider === 'pexels') {
    hint.textContent = 'Pexels 免费视频 · 无需 key · 搜索要开浏览器翻 4 页，约 30~60 秒';
  } else if (state.provider === 'coverr') {
    hint.textContent = info?.configured
      ? 'Coverr 免费视频 · 横屏 · API key 已配置'
      : 'Coverr 免费视频 · 横屏 · 需 API key';
  } else {
    hint.textContent = 'Pixabay 免费视频 · 只取 1920 以上横屏';
  }

  if (reset) {
    state.results = [];
    state.selected.clear();
    renderResults();
    updateSelBar();
    $('#search-count').textContent = '';
  }
}

// ---------------------------------------------------------------- 标签页

function switchTab(name) {
  document.querySelectorAll('.tab-btn').forEach((b) =>
    b.classList.toggle('active', b.dataset.tab === name)
  );
  document.querySelectorAll('.tab').forEach((s) =>
    s.classList.toggle('active', s.id === 'tab-' + name)
  );
  // 选择条只在「找素材」出现，别跟着跑到别的页
  const bar = document.getElementById('selbar');
  if (bar) bar.classList.toggle('hidden', name !== 'materials' || state.selected.size === 0);
  if (name === 'compose') loadEpisodes();
  if (name === 'materials') loadLibrary();
  if (name === 'generate') loadLibrary();
  if (name === 'jobs') loadActions();
  if (name === 'yike') {
    loadYikeAlbums();
    loadCloudAlbums().then(() => loadCloud());
  }
}

document.querySelectorAll('.tab-btn').forEach((b) => {
  b.onclick = () => switchTab(b.dataset.tab);
});

// ---------------------------------------------------------------- 找素材

function searchKind() {
  return $('#kind').value === 'image' ? 'image' : 'video';
}

function updateSearchCount() {
  const info = state.searchInfo;
  const got = info ? info.provider : state.provider;
  let text = `找到 ${state.results.length} 条（${providerName(got)}）`;
  if (info) {
    const total = info.totalResults ? `，共约 ${info.totalResults} 条` : '';
    text += `${total} · 已取到第 ${Math.min(info.nextPage - 1, info.totalPages)} / ${info.totalPages} 页`;
  }
  $('#search-count').textContent = text;
}

function updateMoreButton() {
  const btn = $('#btn-more');
  const info = state.searchInfo;
  const more = !!info && info.nextPage <= info.totalPages && state.results.length;
  btn.classList.toggle('hidden', !more);
  if (more) {
    btn.textContent = `加载更多（第 ${info.nextPage} / ${info.totalPages} 页）`;
  }
}

async function doSearch() {
  const q = $('#q').value.trim();
  if (!q) return toast('先输入英文关键词');
  const provider = state.provider;
  const kind = searchKind();
  if (kind === 'image' && provider === 'coverr') {
    return toast('Coverr 只有视频，图片请选 Pixabay 或 Pexels');
  }
  const btn = $('#btn-search');
  btn.disabled = true;
  btn.textContent = '搜索中…';
  state.searchInfo = null;
  updateMoreButton();
  try {
    const minDur = $('#min-dur').value || 5;
    const maxDur = $('#max-dur').value || 30;
    const data = await api(
      `/api/search?q=${encodeURIComponent(q)}&min_dur=${minDur}&max_dur=${maxDur}` +
        `&provider=${encodeURIComponent(provider)}&kind=${kind}&page_start=1`
    );
    state.results = data.items || [];
    state.searchInfo = {
      q, provider, kind,
      nextPage: (data.page_start || 1) + (data.pages || 1),
      totalPages: data.total_pages || 1,
      totalResults: data.total_results || state.results.length,
    };
    state.selected.clear();
    renderResults();
    updateSelBar();
    updateSearchCount();
    updateMoreButton();
  } catch (e) {
    toast('搜索失败：' + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = '搜索';
  }
}

async function loadMore() {
  const info = state.searchInfo;
  if (!info || info.nextPage > info.totalPages) return;
  const btn = $('#btn-more');
  btn.disabled = true;
  btn.textContent = '加载中…';
  try {
    const data = await api(
      `/api/search?q=${encodeURIComponent(info.q)}&kind=${info.kind}` +
        `&provider=${encodeURIComponent(info.provider)}&page_start=${info.nextPage}`
    );
    const have = new Set(state.results.map((r) => String(r.id)));
    for (const it of data.items || []) {
      if (!have.has(String(it.id))) {
        have.add(String(it.id));
        state.results.push(it);
      }
    }
    info.nextPage = (data.page_start || info.nextPage) + (data.pages || 1);
    info.totalPages = data.total_pages || info.totalPages;
    info.totalResults = data.total_results || info.totalResults;
    renderResults();
    updateSearchCount();
  } catch (e) {
    toast('加载更多失败：' + e.message);
  } finally {
    btn.disabled = false;
    updateMoreButton();
  }
}

function renderResults() {
  const box = $('#results');
  box.innerHTML = '';
  if (!state.results.length) {
    box.appendChild(el('div', 'empty', '搜一下试试，比如 clouds sky'));
    return;
  }
  for (const it of state.results) {
    const card = el('div', 'card');
    if (state.selected.has(it.id)) card.classList.add('selected');

    // 走本地代理缓存，浏览器有没有挂梯子都能看到缩略图
    const poster = it.thumb ? '/thumb?u=' + encodeURIComponent(it.thumb) : '';
    if (it.kind !== 'image' && it.url) {
      // 视频：悬停直接播放预览，和素材库卡片一致
      const v = document.createElement('video');
      v.className = 'thumb';
      v.muted = true;
      v.loop = true;
      v.playsInline = true;
      v.preload = 'none';
      if (poster) v.poster = poster;
      v.src = it.url;
      v.onmouseenter = () => { v.play().catch(() => {}); };
      v.onmouseleave = () => { v.pause(); v.currentTime = 0; };
      card.appendChild(v);
    } else {
      const img = el('img', 'thumb');
      img.loading = 'lazy';
      img.src = poster;
      img.onerror = () => { img.style.opacity = 0.15; };
      card.appendChild(img);
    }

    card.appendChild(el('div', 'check', '✓'));
    if (it.duration) {
      card.appendChild(el('div', 'badge', Math.round(Number(it.duration)) + 's'));
    }
    if (it.archived) {
      card.classList.add('archived');
      card.appendChild(el('div', 'badge archived-badge', '已存档'));
    }

    const dl = el('button', 'card-dl', it.archived ? '已存档' : '下载');
    dl.title = it.archived
      ? '素材档案里已有这一条（可能已传云盘），不再重复下载'
      : '只下载这一条到素材库';
    dl.disabled = !!it.archived;
    dl.onclick = (ev) => { ev.stopPropagation(); downloadOne(it); };
    card.appendChild(dl);

    const meta = el('div', 'meta');
    const tags = Array.isArray(it.tags)
      ? it.tags
      : String(it.tags || '').split(',').map((s) => s.trim()).filter(Boolean);
    meta.appendChild(el('div', 'title', it.title || tags.slice(0, 3).join(', ') || '未命名'));
    const bits = [];
    if (it.width && it.height) bits.push(`${it.width}×${it.height}`);
    if (it.size_mb != null) bits.push(`${it.size_mb}MB`);
    const sourceName = providerName(it.provider || state.provider);
    if (it.user && String(it.user).toLowerCase() !== sourceName.toLowerCase()) {
      bits.push(it.user);
    }
    bits.push(sourceName);
    meta.appendChild(el('div', '', bits.join(' · ')));
    card.appendChild(meta);

    card.onclick = () => {
      if (it.archived) {
        toast('这一条已在素材档案里（可能已传云盘），不再重复下载');
        return;
      }
      if (state.selected.has(it.id)) state.selected.delete(it.id);
      else state.selected.set(it.id, it);
      card.classList.toggle('selected');
      updateSelBar();
    };
    box.appendChild(card);
  }
}

function updateSelBar() {
  const bar = $('#selbar');
  const n = state.selected.size;
  bar.classList.toggle('hidden', n === 0);
  $('#sel-count').textContent = `已选 ${n} 条`;
}

async function downloadOne(it) {
  try {
    const res = await api('/api/download', {
      method: 'POST',
      body: JSON.stringify({
        items: [it],
        query: $('#q').value.trim() || 'clip',
        provider: it.provider || state.provider,
        kind: it.kind || searchKind(),
      }),
    });
    toast('开始下载：' + (it.title || it.id));
    switchTab('jobs');
    watchJob(res.job, '下载素材');
  } catch (e) {
    toast('提交失败：' + e.message);
  }
}

async function downloadSelected() {
  const picked = [...state.selected.values()];
  const items = picked.filter((it) => !it.archived);
  if (!items.length) {
    return toast(picked.length ? '选中的都已在素材档案里，无需重复下载' : '先在缩略图上勾选，或点卡片右上角「下载」');
  }
  const query = $('#q').value.trim() || 'clip';
  try {
    const res = await api('/api/download', {
      method: 'POST',
      body: JSON.stringify({
        items, query,
        provider: state.searchInfo?.provider || state.provider,
        kind: state.searchInfo?.kind || searchKind(),
      }),
    });
    switchTab('jobs');
    watchJob(res.job, '下载素材');
  } catch (e) {
    toast('提交失败：' + e.message);
  }
}

// ---------------------------------------------------------------- 素材库

async function loadLibrary() {
  try {
    const lib = await api('/api/library');
    state.library = lib;
    renderLibrary('#library', lib.videos, lib.images);
    renderLibrary('#ai-library', [], lib.images);
    $('#lib-count').textContent = `${lib.videos.length} 个视频 · ${lib.images.length} 张图`;
  } catch (e) {
    console.error(e);
  }
}

function renderLibrary(sel, videos, images) {
  const box = document.querySelector(sel);
  if (!box) return;
  box.innerHTML = '';
  const all = [...videos, ...images];
  if (!all.length) {
    box.appendChild(el('div', 'empty', '素材库还是空的'));
    return;
  }
  for (const it of all) {
    const card = el('div', 'card');
    let media;
    if (it.kind === 'video') {
      media = document.createElement('video');
      media.className = 'thumb';
      media.muted = true;
      media.playsInline = true;
      media.preload = 'metadata';
      let poster = null;
      let hovering = false;
      let detached = false;
      let frozen = false;

      const newPoster = () => {
        if (poster) return poster;
        poster = document.createElement('canvas');
        poster.className = 'thumb';
        poster.width = 640;
        poster.height = 360;
        card.insertBefore(poster, media);
        return poster;
      };
      const drawPlaceholder = () => {
        const canvas = newPoster();
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#111823';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = '#8b93a3';
        ctx.font = '28px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('▶ 视频', canvas.width / 2, canvas.height / 2 + 10);
      };
      const freeze = () => {
        if (!media.videoWidth) { if (!frozen) drawPlaceholder(); return; }
        const canvas = newPoster();
        canvas.height = Math.round(canvas.width * media.videoHeight / media.videoWidth);
        try {
          canvas.getContext('2d').drawImage(media, 0, 0, canvas.width, canvas.height);
          frozen = true;
        } catch (e) { /* 画不出就留着上一帧 */ }
      };
      const detach = () => {
        if (detached) return;
        detached = true;
        media.removeAttribute('src');
        media.load();
        media.style.display = 'none';
      };
      const start = () => {
        if (media.src) return;
        detached = false;
        media.style.display = 'block';
        media.src = it.url;
        media.load();
      };
      media.onloadeddata = () => {
        // 有首帧就够了。不掐掉的话 Chrome 会顺着 206 把整段 30MB 全下完，
        // 几十张卡一起下就会把 6 条连接占死，页面看起来永远在加载。
        clearTimeout(fallback);
        if (hovering) return;
        const draw = () => { freeze(); detach(); };
        // 不少素材第一帧就是全黑（淡入），往后跳 1 秒再截封面。
        const at = Math.min(1, (media.duration || 2) / 3);
        if (at > 0.05 && media.currentTime < at - 0.05) {
          media.onseeked = draw;
          media.currentTime = at;
          setTimeout(() => { if (!frozen) draw(); }, 2500);
          return;
        }
        draw();
      };
      media.onerror = () => {
        if (!media.getAttribute('src')) return;
        if (!hovering) { drawPlaceholder(); detach(); }
      };
      const fallback = setTimeout(() => {
        if (!frozen && !media.videoWidth && !hovering) { drawPlaceholder(); detach(); }
      }, 6000);

      card.addEventListener('mouseenter', () => {
        hovering = true;
        clearTimeout(fallback);
        start();
        media.play().catch(() => {});
      });
      card.addEventListener('mouseleave', () => {
        hovering = false;
        media.pause();
        freeze();
        try { media.currentTime = 0; } catch (e) {}
        detach();
      });
      media._load = start;
      if (thumbLoader) thumbLoader.observe(media);
      else start();
    } else {
      media = el('img', 'thumb');
      media.src = it.url;
      media.loading = 'lazy';
    }
    card.appendChild(media);
    if (it.cloud) card.appendChild(el('div', 'badge cloud-badge', '☁ 云盘'));

    const up = el('button', 'card-up', it.cloud ? '已上传' : '上传');
    up.disabled = !!it.cloud;
    up.title = it.cloud
      ? '这条已经在一刻相册里'
      : '上传这条到一刻相册（勾选「上传后删本地」才会删本地）';
    up.onclick = async (ev) => {
      ev.stopPropagation();
      await uploadOne(it);
    };
    card.appendChild(up);

    const meta = el('div', 'meta');
    meta.appendChild(el('div', 'title', it.name));
    meta.appendChild(el('div', '', `${it.size_mb}MB · ${it.mtime}`));

    // 来源：网站 · 作者 · 原始页面（方便以后声明授权）
    const credit = it.credit || {};
    const srcRow = el('div', 'credit');
    const provider = credit.provider || 'unknown';
    srcRow.appendChild(el('span', 'credit-src' + (provider === 'unknown' ? ' warn' : ''),
      providerName(provider)));
    if (credit.author && credit.author !== providerName(provider)) {
      srcRow.appendChild(el('span', '', '· ' + credit.author));
    }
    if (credit.page) {
      const a = el('a', '', '原页');
      a.href = credit.page;
      a.target = '_blank';
      a.rel = 'noreferrer';
      a.onclick = (ev) => ev.stopPropagation();
      srcRow.appendChild(a);
    }
    if (credit.license) srcRow.title = '授权：' + credit.license;
    meta.appendChild(srcRow);
    card.appendChild(meta);

    {
      const del = el('button', 'card-del', '删除');
      del.title = '删除这条素材（本地文件一起删，不能恢复；档案记录会保留）';
      del.onclick = async (ev) => {
        ev.stopPropagation();
        if (!confirm(`删除 ${it.name}？本地文件会删掉，不能恢复（档案记录会保留）。`)) return;
        try {
          await api('/api/delete', {
            method: 'POST',
            body: JSON.stringify({ rel: it.rel }),
          });
          toast('已删除 ' + it.name);
          await loadLibrary();
        } catch (e) {
          toast('删除失败：' + e.message);
        }
      };
      card.appendChild(del);
    }

    card.onclick = () => window.open(it.url, '_blank');
    box.appendChild(card);
  }
}

// 相册列表要过一趟百度，慢的时候十几秒；两个下拉共用一次结果。
let albumsCache = null;
function albumsOnce() {
  if (!albumsCache) {
    albumsCache = api('/api/yike/albums')
      .then((d) => d.albums || [])
      .catch((e) => { albumsCache = null; throw e; });
  }
  return albumsCache;
}

async function fillAlbumSelect(selector, storageKey, onChange) {
  const sel = $(selector);
  if (!sel) return;
  const saved = localStorage.getItem(storageKey) || '';
  try {
    const albums = await albumsOnce();
    sel.innerHTML = '<option value="">全部文件</option>';
    for (const album of albums) {
      const option = el('option', '', `${album.title}${album.count ? `（${album.count}）` : ''}`);
      option.value = album.id;
      option.dataset.tid = album.tid || '';
      sel.appendChild(option);
    }
    if (saved && [...sel.options].some((o) => o.value === saved)) sel.value = saved;
    sel.onchange = () => {
      localStorage.setItem(storageKey, sel.value);
      if (onChange) onChange(sel.value);
    };
  } catch (e) {
    console.warn('读取一刻相册分类失败', e);
  }
}

async function loadYikeAlbums() {
  await fillAlbumSelect('#up-album', 'yikeAlbum');
}

async function loadCloudAlbums() {
  await fillAlbumSelect('#cloud-album', 'yikeCloudAlbum', () => loadCloud(false, false, false));
}

async function uploadOne(it) {
  const removeAfter = !!$('#up-remove')?.checked;
  const albumOpt = $('#up-album')?.selectedOptions?.[0];
  const album = albumOpt?.value || '';
  const tid = albumOpt?.dataset?.tid || '';
  if (removeAfter && !confirm(`上传成功后删除本地文件？\n${it.name}\n云盘里仍保留一份。`)) return;
  try {
    const res = await api('/api/yike/upload', {
      method: 'POST',
      body: JSON.stringify({
        rels: [it.rel], album, tid, remove_after: removeAfter,
      }),
    });
    toast(`开始上传：${it.name} → ${albumOpt?.textContent?.trim() || '全部文件'}`);
    switchTab('jobs');
    watchJob(res.job, '上传云盘');
  } catch (e) {
    toast('上传失败：' + e.message);
  }
}

// ---------------------------------------------------------------- 云盘

async function loadCloud(sync = true, force = false, append = false) {
  const box = $('#cloud-files');
  const hint = $('#cloud-status');
  if (!box) return;
  const offset = append ? (state.cloudFiles || []).length : 0;
  if (hint) {
    hint.textContent = append ? '继续读取…'
      : (force ? '重新读取全部云盘，可能要几分钟…' : '读取云盘…');
  }
  const albumOpt = $('#cloud-album')?.selectedOptions?.[0];
  const album = albumOpt?.value || '';
  const tid = albumOpt?.dataset?.tid || '';
  try {
    const data = await api(
      '/api/yike/files?sync=' + (sync ? 1 : 0)
      + '&force=' + (force ? 1 : 0)
      + '&offset=' + offset + '&limit=60'
      + (album ? '&album=' + encodeURIComponent(album) + '&tid=' + encodeURIComponent(tid) : '')
    );
    const page = data.files || [];
    state.cloudFiles = append ? [...(state.cloudFiles || []), ...page] : page;
    state.cloudSync = data.sync || state.cloudSync;
    state.cloudTotal = data.total || state.cloudFiles.length;
    state.cloudHasMore = Boolean(data.has_more);
    renderCloud();
    updateCloudMore();
    if (hint) {
      const s = data.sync || state.cloudSync;
      const shown = `已显示 ${state.cloudFiles.length}/${state.cloudTotal}`;
      hint.textContent = s
        ? `${shown} · 档案命中 ${s.matched} · 云删 ${s.deleted} · 仅云盘 ${s.cloud_only} · 两处都没有 ${s.missing}`
        : shown;
    }
  } catch (e) {
    if (hint) hint.textContent = '云盘读取失败：' + e.message;
    if (!append) {
      box.innerHTML = '';
      box.appendChild(el('div', 'empty', '一刻相册没连上。先确认 8777 在跑、Cookie 没过期。'));
    }
  }
}

function updateCloudMore() {
  const btn = $('#btn-cloud-more');
  if (btn) btn.classList.toggle('hidden', !state.cloudHasMore);
}

async function syncCloud() {
  try {
    const s = await api('/api/yike/sync', { method: 'POST' });
    state.cloudSync = s;
    toast(`同步完成：命中 ${s.matched}，云删 ${s.deleted}`);
    await loadCloud(false);
  } catch (e) {
    toast('同步失败：' + e.message);
  }
}

function renderCloud() {
  const box = $('#cloud-files');
  if (!box) return;
  box.innerHTML = '';
  const files = state.cloudFiles || [];
  if (!files.length) {
    box.appendChild(el('div', 'empty', '云盘里还没有文件'));
    return;
  }
  const localByMd5 = new Set();
  const lib = state.library || { videos: [], images: [] };
  for (const it of [...(lib.videos || []), ...(lib.images || [])]) {
    if (it.md5) localByMd5.add(String(it.md5).toLowerCase());
  }
  for (const it of files) {
    const card = el('div', 'card');
    let thumb = it.thumb || '';
    if (thumb.startsWith('//')) thumb = 'https:' + thumb;
    const stream = 'http://127.0.0.1:8777/api/stream?fsid=' + encodeURIComponent(it.fsid || '');
    const addStreamCover = () => {
      card.querySelectorAll('img.thumb, video.thumb, .thumb-ph').forEach((n) => n.remove());
      if (it.kind === 'video') {
        // 云盘封面还没生成/加载失败时，用视频本身的第一帧当封面
        const vid = el('video', 'thumb');
        vid.muted = true;
        vid.playsInline = true;
        vid.preload = 'metadata';
        vid.src = stream;
        vid.onloadedmetadata = () => {
          try { vid.currentTime = Math.min(1, (vid.duration || 2) / 3); } catch (e) {}
        };
        card.insertBefore(vid, card.firstChild);
        const ph = el('div', 'thumb-ph', '▶ 封面加载中');
        card.insertBefore(ph, vid.nextSibling);
        vid.onloadeddata = () => ph.remove();
        vid.onerror = () => {
          vid.remove();
          ph.textContent = '封面暂不可用';
          if (!ph.isConnected) card.insertBefore(ph, card.firstChild);
        };
      } else {
        const img = el('img', 'thumb');
        img.loading = 'lazy';
        img.src = stream;
        img.onerror = () => { img.style.opacity = 0.15; };
        card.insertBefore(img, card.firstChild);
      }
    };
    if (thumb) {
      const img = el('img', 'thumb');
      img.loading = 'lazy';
      img.src = 'http://127.0.0.1:8777/api/thumb?u=' + encodeURIComponent(thumb);
      img.onerror = () => {
        const n = Number(img.dataset.retry || 0);
        if (n >= 1) { addStreamCover(); return; }
        img.dataset.retry = String(n + 1);
        setTimeout(() => {
          if (!img.isConnected) return;
          img.src = 'http://127.0.0.1:8777/api/thumb?u='
            + encodeURIComponent(thumb) + '&_r=' + Date.now();
        }, 1500 * (n + 1));
      };
      card.appendChild(img);
    } else {
      addStreamCover();
    }

    const local = it.md5 && localByMd5.has(String(it.md5).toLowerCase());
    if (local) card.appendChild(el('div', 'badge cloud-badge', '已在素材库'));

    const pull = el('button', 'card-pull', local ? '拉回（本机已有）' : '拉回');
    pull.title = local
      ? '本机已经有同内容文件；点一下会核对，已有就跳过'
      : '下载回素材库，并按 MD5 并回档案';
    pull.onclick = async (ev) => {
      ev.stopPropagation();
      await pullCloud(it);
    };
    card.appendChild(pull);

    const meta = el('div', 'meta');
    meta.appendChild(el('div', 'title', it.name || '未命名'));
    const bits = [];
    if (it.size) bits.push(`${(Number(it.size) / 1e6).toFixed(1)}MB`);
    if (it.mtime) bits.push(new Date(Number(it.mtime) * 1000).toLocaleString());
    bits.push(it.kind === 'video' ? '视频' : '图片');
    meta.appendChild(el('div', '', bits.join(' · ')));
    card.appendChild(meta);
    card.onclick = () => {
      if (it.kind === 'video') window.open(`http://127.0.0.1:8777/api/stream?fsid=${encodeURIComponent(it.fsid)}`, '_blank');
    };
    box.appendChild(card);
  }
}

async function pullCloud(it) {
  try {
    const res = await api('/api/yike/pull', {
      method: 'POST',
      body: JSON.stringify({ items: [{
        fsid: it.fsid, name: it.name, md5: it.md5,
        size: it.size, mtime: it.mtime, kind: it.kind,
      }] }),
    });
    toast('开始拉回：' + (it.name || it.fsid));
    switchTab('jobs');
    watchJob(res.job, '云盘拉回');
  } catch (e) {
    toast('拉回失败：' + e.message);
  }
}

// ---------------------------------------------------------------- 生成图片

async function submitGen() {
  const lines = $('#prompts').value
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);
  if (!lines.length) return toast('至少写一条画面描述');
  try {
    const res = await api('/api/gen', {
      method: 'POST',
      body: JSON.stringify({ prompts: lines }),
    });
    switchTab('jobs');
    watchJob(res.job, 'Kaggle 出图');
  } catch (e) {
    toast('提交失败：' + e.message);
  }
}

// ---------------------------------------------------------------- 任务

function setPill(cls, text) {
  const pill = $('#job-pill');
  pill.className = 'pill ' + cls;
  pill.textContent = text;
}

function appendLog(lines) {
  const log = $('#log');
  if (!log) return;
  log.textContent += lines.join('\n') + '\n';
  log.scrollTop = log.scrollHeight;
}

async function loadActions() {
  const box = $('#actions');
  if (!box) return;
  try {
    const data = await api('/api/actions');
    const lines = data.lines || [];
    box.textContent = lines.slice(-200).join('\n');
    box.scrollTop = box.scrollHeight;
  } catch (e) {
    box.textContent = '读取操作记录失败：' + e.message;
  }
}

function watchJob(jid, label) {
  state.job = jid;
  state.lastLogLen = 0;
  state.jobLabel = label || '';
  $('#log').textContent = '';
  setPill('running', '运行中：' + (label || ''));
  pollJob();
}

async function pollJob() {
  clearTimeout(state.pollTimer);
  if (!state.job) return;
  try {
    const job = await api('/api/job/' + state.job);
    const lines = job.lines || [];
    if (lines.length > state.lastLogLen) {
      appendLog(lines.slice(state.lastLogLen));
      state.lastLogLen = lines.length;
    }
    if (job.status === 'running') {
      state.pollTimer = setTimeout(pollJob, 1200);
      return;
    }
    state.job = null;
    if (job.status === 'done') {
      setPill('done', '完成');
      toast((state.jobLabel || '任务') + ' 完成');
      await afterJob(job.action);
    } else {
      setPill('failed', '失败');
      toast('任务失败，看「任务」标签的日志');
    }
  } catch (e) {
    state.pollTimer = setTimeout(pollJob, 2000);
  }
}

async function afterJob(action) {
  await loadLibrary();
  if (action === 'download') {
    state.selected.clear();
    updateSelBar();
  }
  if (action === 'upload' || action === 'pull') {
    loadCloud(false);
  }
  if (action === 'preview' && state.episodeName) {
    const box = $('#compose-preview');
    box.innerHTML = '';
    const img = el('img');
    img.src = `/files/preview_${encodeURIComponent(state.episodeName)}.png?t=${Date.now()}`;
    box.appendChild(img);
    switchTab('compose');
  }
}

// ---------------------------------------------------------------- 合成

async function loadEpisodes() {
  try {
    state.episodes = await api('/api/episodes');
  } catch {
    state.episodes = [];
  }
  const sel = $('#episode-select');
  const keep = state.episodeName;
  sel.innerHTML = '';
  if (!state.episodes.length) {
    const o = el('option', '', '还没有，点右边新建');
    o.value = '';
    sel.appendChild(o);
    return;
  }
  for (const ep of state.episodes) {
    const o = el('option', '', `${ep.title}（${ep.name} · ${ep.seconds}s）`);
    o.value = ep.name;
    if (ep.name === keep) o.selected = true;
    sel.appendChild(o);
  }
  if (!keep) {
    // 默认选第一个有镜头数据的，旧格式空壳往后排
    const first = state.episodes.find((e) => e.scenes > 0) || state.episodes[0];
    await loadEpisode(first.name);
  }
  sel.value = state.episodeName || sel.value;   // 下拉框跟当前编辑的期保持同步
}

async function loadEpisode(name) {
  state.episodeName = name;
  state.data = await api('/api/episode/' + encodeURIComponent(name));
  renderCompose();
}

function renderCompose() {
  const box = $('#compose-editor');
  box.innerHTML = '';
  if (!state.data) {
    box.appendChild(el('div', 'empty', '先建一期，或从上面选一期'));
    return;
  }
  if (!Array.isArray(state.data.scenes)) state.data.scenes = [];
  state.data.scenes.forEach((scene, i) => box.appendChild(renderScene(scene, i)));

  const bar = el('div', 'toolbar');
  const addVerse = el('button', '', '+ 经文页');
  addVerse.onclick = () => {
    state.data.scenes.push({
      kind: 'verse',
      reference: '马太福音 5:3',
      text: '第一行经文\n第二行经文',
      durationInFrames: 180,
      background: { kind: 'ambient' },
    });
    markDirty();
    renderCompose();
  };
  const addTitle = el('button', '', '+ 标题页');
  addTitle.onclick = () => {
    state.data.scenes.push({
      kind: 'title',
      title: '新标题',
      subtitle: '',
      durationInFrames: 90,
      background: { kind: 'ambient' },
    });
    markDirty();
    renderCompose();
  };
  bar.appendChild(addVerse);
  bar.appendChild(addTitle);
  bar.appendChild(el('span', 'hint', `总时长 ${totalSeconds().toFixed(1)} 秒`));
  box.appendChild(bar);
}

function totalSeconds() {
  const scenes = state.data?.scenes || [];
  const frames = scenes.reduce((a, s) => a + (Number(s.durationInFrames) || 0), 0);
  return Math.max(0, frames - Math.max(0, scenes.length - 1) * 14) / 30;
}

function renderScene(scene, i) {
  const card = el('div', 'scene');
  const head = el('div', 'scene-head');
  head.appendChild(el('span', 'idx', `镜头 ${i + 1}`));

  const kindSel = el('select');
  for (const [k, label] of [['title', '标题页'], ['verse', '经文页']]) {
    const o = el('option', '', label);
    o.value = k;
    if (scene.kind === k) o.selected = true;
    kindSel.appendChild(o);
  }
  kindSel.onchange = () => {
    scene.kind = kindSel.value;
    if (scene.kind === 'title') {
      scene.title ??= '新标题';
      scene.subtitle ??= '';
      delete scene.reference;
      delete scene.text;
    } else {
      scene.reference ??= '马太福音 5:3';
      scene.text ??= '第一行经文\n第二行经文';
      delete scene.title;
      delete scene.subtitle;
    }
    markDirty();
    renderCompose();
  };
  head.appendChild(kindSel);
  head.appendChild(el('span', 'spacer'));

  const up = el('button', '', '↑');
  up.onclick = () => {
    if (i === 0) return;
    const s = state.data.scenes;
    [s[i - 1], s[i]] = [s[i], s[i - 1]];
    markDirty();
    renderCompose();
  };
  const down = el('button', '', '↓');
  down.onclick = () => {
    const s = state.data.scenes;
    if (i === s.length - 1) return;
    [s[i + 1], s[i]] = [s[i], s[i + 1]];
    markDirty();
    renderCompose();
  };
  const del = el('button', '', '删除');
  del.onclick = () => {
    state.data.scenes.splice(i, 1);
    markDirty();
    renderCompose();
  };
  head.appendChild(up);
  head.appendChild(down);
  head.appendChild(del);
  card.appendChild(head);

  const field = (label, node) => {
    const row = el('div', 'row');
    row.appendChild(el('label', '', label));
    row.appendChild(node);
    card.appendChild(row);
    return node;
  };

  const textInput = (value, onChange) => {
    const inp = el('input');
    inp.value = value ?? '';
    inp.oninput = () => { onChange(inp.value); markDirty(); };
    return inp;
  };

  if (scene.kind === 'title') {
    field('标题', textInput(scene.title, (v) => (scene.title = v)));
    field('副标题', textInput(scene.subtitle, (v) => (scene.subtitle = v)));
  } else {
    field('出处', textInput(scene.reference, (v) => (scene.reference = v)));
    const ta = el('textarea');
    ta.rows = 3;
    ta.value = scene.text ?? '';
    ta.oninput = () => { scene.text = ta.value; markDirty(); };
    field('经文', ta);
  }

  const dur = el('input');
  dur.type = 'number';
  dur.min = '30';
  dur.step = '15';
  dur.value = scene.durationInFrames ?? 180;
  dur.oninput = () => {
    scene.durationInFrames = Number(dur.value) || 0;
    markDirty();
  };
  field('时长(帧)', dur);

  // 背景：程序化 / 素材库里的某个文件 / 关键词
  const bg = scene.background || { kind: 'ambient' };
  const picker = el('select');
  const optAmbient = el('option', '', '程序化光晕（不用素材）');
  optAmbient.value = '__ambient';
  picker.appendChild(optAmbient);

  const optKeyword = el('option', '', '按关键词自动找素材');
  optKeyword.value = '__query';
  picker.appendChild(optKeyword);

  const gVideos = el('optgroup');
  gVideos.label = '视频素材';
  for (const v of state.library.videos) {
    const o = el('option', '', v.name);
    o.value = 'v|' + v.rel;
    gVideos.appendChild(o);
  }
  if (gVideos.children.length) picker.appendChild(gVideos);

  const gImages = el('optgroup');
  gImages.label = 'AI 图片';
  for (const im of state.library.images) {
    const o = el('option', '', im.name);
    o.value = 'i|' + im.rel;
    gImages.appendChild(o);
  }
  if (gImages.children.length) picker.appendChild(gImages);

  if (bg.kind === 'ambient') picker.value = '__ambient';
  else if (bg.query) picker.value = '__query';
  else if (bg.src) picker.value = (bg.kind === 'image' ? 'i|' : 'v|') + bg.src;
  else picker.value = '__ambient';

  picker.onchange = () => {
    const v = picker.value;
    if (v === '__ambient') scene.background = { kind: 'ambient' };
    else if (v === '__query') {
      scene.background = {
        kind: 'video',
        query: 'clouds sky',
        provider: state.provider,
      };
    }
    else {
      const [kind, rel] = v.split('|');
      scene.background = { kind: kind === 'i' ? 'image' : 'video', src: rel };
    }
    markDirty();
    renderCompose();
  };
  field('背景', picker);

  // 背景缩略图，一眼看出这个镜头挂了什么素材
  const prev = el('div', 'bg-preview');
  const cur = scene.background || { kind: 'ambient' };
  if (cur.kind === 'image' && cur.src) {
    const im = el('img');
    im.src = '/media/' + cur.src;
    prev.appendChild(im);
  } else if (cur.kind === 'video' && cur.src) {
    const vd = document.createElement('video');
    vd.src = '/media/' + cur.src;
    vd.muted = true;
    vd.preload = 'metadata';
    vd.playsInline = true;
    vd.onmouseenter = () => vd.play().catch(() => {});
    vd.onmouseleave = () => { vd.pause(); vd.currentTime = 0; };
    prev.appendChild(vd);
  } else if (cur.query) {
    prev.appendChild(el('div', 'swatch query',
      `关键词（${providerName(cur.provider || 'pixabay')}）：${cur.query}`));
  } else {
    prev.appendChild(el('div', 'swatch ambient', '程序化光晕'));
  }
  const prevRow = el('div', 'row');
  prevRow.appendChild(el('label', '', '预览'));
  prevRow.appendChild(prev);
  card.appendChild(prevRow);

  if (scene.background?.kind !== 'ambient' && scene.background?.query !== undefined) {
    const prov = el('select');
    for (const p of ['pixabay', 'coverr', 'pexels']) {
      const o = el('option', '', providerName(p));
      o.value = p;
      if ((scene.background.provider || 'pixabay') === p) o.selected = true;
      prov.appendChild(o);
    }
    prov.onchange = () => {
      scene.background.provider = prov.value;
      markDirty();
      renderCompose();
    };
    field('素材源', prov);
    field(
      '关键词',
      textInput(scene.background.query, (v) => (scene.background.query = v))
    );
  }

  return card;
}

function markDirty() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveNow, 700);
}

async function saveNow() {
  if (!state.episodeName || !state.data) return;
  clearTimeout(state.saveTimer);
  try {
    await api('/api/episode/' + encodeURIComponent(state.episodeName), {
      method: 'PUT',
      body: JSON.stringify(state.data),
    });
  } catch (e) {
    toast('保存失败：' + e.message);
  }
}

async function newEpisode() {
  const name = prompt('这一期的标识（英文/数字）', 'sermon' + Date.now().toString().slice(-4));
  if (!name) return;
  const title = prompt('标题', '') || '';
  const ref = prompt('经文出处', '') || '';
  const data = {
    scenes: [
      {
        kind: 'title', title: title || '标题占位', subtitle: ref,
        durationInFrames: 90, background: { kind: 'ambient' },
      },
      {
        kind: 'verse', reference: ref || '马太福音 5:3',
        text: '第一行经文\n第二行经文',
        durationInFrames: 180, background: { kind: 'ambient' },
      },
    ],
  };
  await api('/api/episode/' + encodeURIComponent(name), {
    method: 'PUT',
    body: JSON.stringify(data),
  });
  state.episodeName = null;
  await loadEpisodes();
  await loadEpisode(name);
  $('#episode-select').value = name;
  toast('已新建 ' + name);
}

// ---------------------------------------------------------------- 任务按钮

async function runStudio(action, where) {
  if (!state.episodeName) return toast('先选一期');
  await saveNow();
  try {
    const res = await api('/api/job', {
      method: 'POST',
      body: JSON.stringify({
        action, name: state.episodeName, where, frame: 150,
      }),
    });
    switchTab('jobs');
    watchJob(res.job, action);
  } catch (e) {
    toast('提交失败：' + e.message);
  }
}

// ---------------------------------------------------------------- 绑定

$('#btn-search').onclick = doSearch;
$('#btn-more').onclick = loadMore;
$('#kind').onchange = () => {
  state.searchInfo = null;
  updateMoreButton();
  updateSourceUI();
  $('#search-count').textContent = '';
};
$('#q').addEventListener('keydown', (e) => { if (e.key === 'Enter') doSearch(); });
$('#source').onchange = async (e) => {
  state.provider = e.target.value;
  updateSourceUI(true);
  await loadSources(false);
};
$('#btn-download').onclick = downloadSelected;
$('#btn-gen').onclick = submitGen;
$('#btn-new-episode').onclick = newEpisode;
$('#episode-select').onchange = (e) => loadEpisode(e.target.value);
$('#btn-preview').onclick = () => runStudio('preview');
$('#btn-render-cloud').onclick = () => runStudio('render', 'github');
$('#btn-render-local').onclick = () => runStudio('render', 'local');
$('#btn-clear-log').onclick = () => { $('#log').textContent = ''; state.lastLogLen = 0; };
$('#btn-refresh-actions').onclick = loadActions;
$('#btn-cloud-refresh').onclick = () => loadCloud(true, true);
$('#btn-cloud-sync').onclick = syncCloud;
$('#btn-cloud-more').onclick = () => loadCloud(false, false, true);

async function loadYike() {
  const link = $('#yike-link');
  if (!link) return;
  try {
    const info = await api('/api/yikedrive');
    if (info?.url) link.href = info.url;
    if (info && info.started === false && !info.url) {
      link.title = '一刻相册网盘未启动：' + (info.reason || '未知原因');
    }
  } catch (e) {
    console.warn('读取一刻相册状态失败', e);
  }
}

(async function init() {
  await Promise.all([loadLibrary(), loadSources(false), loadYike(), loadActions(), loadYikeAlbums()]);
  const h = (location.hash || '').replace('#', '');
  if (['materials', 'generate', 'compose', 'yike', 'jobs'].includes(h)) switchTab(h);
  $('#q').focus();
})();

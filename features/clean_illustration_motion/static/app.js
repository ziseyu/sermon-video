const state = {
  stories: [],
  videosBySlug: {},
  story: null,
  slug: null,
  meta: null,
  job: null,
  jobAction: null,
  lastLogLength: 0,
  pollTimer: null,
  saveTimer: null,
};

const $ = (selector) => document.querySelector(selector);

const SAMPLE_STORY = `山脚下有一间小屋，夜里总亮着一盏灯。
屋里住着一位老人。每天傍晚，他都会把灯提到路口，放在那块最高的石头上。
有人问他为什么这样做。老人说，总有人会在黑暗里找不到回家的路，灯要有人替他点着。
很多年后，老人不在了，那盏灯却还亮着。路过的人会停下来，替它添一点油，再把它放回原处。
夜里的风从树林间穿过，灯光落成一条安静的小路。远远看见它的人，就知道自己快到家了。`;

const MOTIONS = [
  ["push-in", "缓缓推进"],
  ["pan-left", "向左横移"],
  ["pan-right", "向右横移"],
  ["tilt-up", "向上抬镜"],
  ["float", "轻微浮动"],
];

const FALLBACK_PALETTES = {
  dawn: { accent: "#C96F52", secondary: "#24334A" },
  sage: { accent: "#6E8C79", secondary: "#28352E" },
  sky: { accent: "#4E83A8", secondary: "#1F3447" },
  clay: { accent: "#B45C47", secondary: "#3B3029" },
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || response.statusText);
  }
  return data;
}

function toast(message) {
  const node = $("#toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(node._timer);
  node._timer = setTimeout(() => node.classList.remove("show"), 2800);
}

function setPill(kind, text) {
  const pill = $("#job-pill");
  pill.className = `pill ${kind || ""}`.trim();
  pill.textContent = text;
}

function logLine(message) {
  const log = $("#log");
  log.textContent += `${message}\n`;
  log.scrollTop = log.scrollHeight;
}

function labelFor(selector) {
  const select = $(selector);
  return select.options[select.selectedIndex]?.textContent || select.value;
}

function paletteColors(palette) {
  const fromMeta = (state.meta?.palettes || []).find((item) => item.id === palette);
  return fromMeta || FALLBACK_PALETTES[palette] || FALLBACK_PALETTES.dawn;
}

function markDirty() {
  if (!state.story || !state.slug) return;
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(() => saveCurrent(true), 850);
}

function updateSubtitle() {
  if (!state.story) return;
  state.story.subtitle = `${labelFor("#story-style")} · ${labelFor("#story-palette")} · ${(state.story.scenes || []).length} 幕`;
}

function renderPalettePreview() {
  const palette = $("#story-palette").value;
  const colors = paletteColors(palette);
  const preview = $("#palette-preview");
  preview.innerHTML = "";
  [colors.accent, colors.secondary, "#E9D9C8", "#F5F0E5", colors.accent].forEach(
    (color, index) => {
      const swatch = document.createElement("span");
      swatch.style.background = color;
      swatch.style.opacity = String(0.48 + index * 0.12);
      preview.appendChild(swatch);
    }
  );
}

function setFormFromStory(story) {
  $("#story-title").value = story.title || "";
  $("#story-text").value = story.sourceText || "";
  $("#story-style").value = story.style || "editorial";
  $("#story-palette").value = story.palette || "dawn";
  $("#scene-count").value = (story.scenes || []).length || 5;
  $("#story-slug").value = story.slug || "";
  renderPalettePreview();
}

function defaultPrompt() {
  const title = state.story?.title || "this story";
  const style = labelFor("#story-style");
  const palette = labelFor("#story-palette");
  return `Clean contemporary editorial illustration for "${title}". ${style} style, ${palette} color mood, wide 16:9 scene, clear focal point, generous negative space, no text, no letters, no watermark.`;
}

function newScene() {
  const index = state.story?.scenes?.length || 0;
  const colors = paletteColors(state.story?.palette || $("#story-palette").value);
  return {
    id: `scene_${String(index + 1).padStart(3, "0")}`,
    kicker: `SCENE ${String(index + 1).padStart(2, "0")}`,
    headline: "新的画面",
    body: "在这里写下这一幕的故事。",
    narration: "在这里写下这一幕的故事。",
    visualPrompt: defaultPrompt(),
    durationInFrames: 180,
    motion: MOTIONS[index % MOTIONS.length][0],
    accent: colors.accent,
    image: null,
    imageExists: false,
    imageUrl: null,
  };
}

function renumberScenes() {
  (state.story?.scenes || []).forEach((scene, index) => {
    scene.id = `scene_${String(index + 1).padStart(3, "0")}`;
    scene.kicker = `SCENE ${String(index + 1).padStart(2, "0")}`;
  });
}

function renderMeta() {
  const scenes = state.story?.scenes || [];
  const frames = scenes.reduce(
    (sum, scene) => sum + (Number(scene.durationInFrames) || 0),
    0
  );
  const seconds = scenes.length ? (75 + frames) / 30 : 0;
  const withImages = scenes.filter(
    (scene) => scene.imageUrl || scene.imageExists
  ).length;
  $("#scene-total").textContent = `${scenes.length} 幕`;
  $("#duration-total").textContent = `${seconds.toFixed(1)} 秒`;
  $("#image-total").textContent = `${withImages} / ${scenes.length} 张插画`;
  $("#board-title").textContent =
    state.story?.title || "先写一个故事，再生成统一风格插画";
  $("#board-kicker").textContent =
    state.story?.subtitle || "ILLUSTRATED STORY";
}

function renderLinks() {
  const previewLink = $("#preview-link");
  const videoLink = $("#video-link");
  if (state.story?.previewUrl) {
    previewLink.href = `${state.story.previewUrl}?t=${Date.now()}`;
    previewLink.classList.remove("hidden");
  } else {
    previewLink.classList.add("hidden");
  }
  if (state.story?.videoUrl) {
    videoLink.href = `${state.story.videoUrl}?t=${Date.now()}`;
    videoLink.classList.remove("hidden");
  } else {
    videoLink.classList.add("hidden");
  }
}

function renderStoryboard() {
  const board = $("#storyboard");
  board.innerHTML = "";
  const scenes = state.story?.scenes || [];
  if (!scenes.length) {
    const empty = document.createElement("div");
    empty.className = "empty-board";
    empty.innerHTML =
      '<div class="empty-mark"><span></span><span></span><span></span></div><p>写一个故事，点击「拆分为分镜」。</p><p>生成插画后，镜头、文字和节奏会在这里成片。</p>';
    board.appendChild(empty);
    renderMeta();
    renderLinks();
    return;
  }

  scenes.forEach((scene, index) => {
    const card = document.createElement("article");
    card.className = "scene-card";

    const thumb = document.createElement("div");
    thumb.className = "thumb";
    const number = document.createElement("span");
    number.className = "scene-no";
    number.textContent = String(index + 1).padStart(2, "0");
    thumb.appendChild(number);
    if (scene.imageUrl || scene.imageExists) {
      const image = document.createElement("img");
      image.src = `${scene.imageUrl}?t=${encodeURIComponent(
        scene.image || ""
      )}`;
      image.alt = `第 ${index + 1} 幕插画`;
      image.loading = "lazy";
      thumb.appendChild(image);
    } else {
      const missing = document.createElement("div");
      missing.className = "missing";
      missing.textContent = "还没有生成插画\n这一页会先用克制的动态占位画面";
      missing.style.whiteSpace = "pre-line";
      thumb.appendChild(missing);
    }
    card.appendChild(thumb);

    const editor = document.createElement("div");
    editor.className = "scene-editor";

    const top = document.createElement("div");
    top.className = "scene-top";
    const label = document.createElement("span");
    label.className = "label";
    label.textContent = `第 ${index + 1} 幕`;
    top.appendChild(label);
    const spacer = document.createElement("span");
    spacer.className = "spacer";
    top.appendChild(spacer);
    top.appendChild(
      sceneButton("↑", index === 0, () => moveScene(index, -1))
    );
    top.appendChild(
      sceneButton("↓", index === scenes.length - 1, () => moveScene(index, 1))
    );
    top.appendChild(
      sceneButton("删除", scenes.length <= 1, () => deleteScene(index))
    );
    editor.appendChild(top);

    const headline = document.createElement("textarea");
    headline.className = "scene-headline";
    headline.value = scene.headline || "";
    headline.placeholder = "这一幕的标题";
    headline.oninput = () => {
      scene.headline = headline.value;
      markDirty();
    };
    editor.appendChild(headline);

    const body = document.createElement("textarea");
    body.className = "scene-body";
    body.value = scene.body || "";
    body.placeholder = "这一幕的叙述文字";
    body.oninput = () => {
      scene.body = body.value;
      scene.narration = body.value;
      markDirty();
    };
    editor.appendChild(body);

    const promptDetails = document.createElement("details");
    promptDetails.className = "prompt-wrap";
    const summary = document.createElement("summary");
    summary.className = "prompt-toggle";
    summary.textContent = "插画提示词 · 英文更稳定";
    promptDetails.appendChild(summary);
    const prompt = document.createElement("textarea");
    prompt.className = "scene-prompt";
    prompt.value = scene.visualPrompt || "";
    prompt.placeholder = defaultPrompt();
    prompt.oninput = () => {
      scene.visualPrompt = prompt.value;
      markDirty();
    };
    promptDetails.appendChild(prompt);
    editor.appendChild(promptDetails);

    const foot = document.createElement("div");
    foot.className = "scene-foot";
    const durationLabel = document.createElement("span");
    durationLabel.textContent = "时长";
    foot.appendChild(durationLabel);
    const duration = document.createElement("input");
    duration.type = "number";
    duration.min = "45";
    duration.max = "900";
    duration.step = "15";
    duration.value = Number(scene.durationInFrames) || 180;
    duration.oninput = () => {
      scene.durationInFrames = Math.max(
        45,
        Math.min(900, Number(duration.value) || 180)
      );
      renderMeta();
      markDirty();
    };
    foot.appendChild(duration);
    foot.appendChild(document.createTextNode("帧"));

    const motionLabel = document.createElement("span");
    motionLabel.textContent = "镜头";
    foot.appendChild(motionLabel);
    const motion = document.createElement("select");
    MOTIONS.forEach(([value, text]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = text;
      option.selected = scene.motion === value;
      motion.appendChild(option);
    });
    motion.onchange = () => {
      scene.motion = motion.value;
      markDirty();
    };
    foot.appendChild(motion);
    editor.appendChild(foot);

    card.appendChild(editor);
    board.appendChild(card);
  });

  const add = document.createElement("button");
  add.type = "button";
  add.textContent = "+ 添加一幕";
  add.style.justifySelf = "start";
  add.onclick = () => {
    state.story.scenes.push(newScene());
    renumberScenes();
    updateSubtitle();
    renderStoryboard();
    markDirty();
  };
  board.appendChild(add);

  renderMeta();
  renderLinks();
}

function sceneButton(text, disabled, onclick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  button.disabled = disabled;
  button.onclick = onclick;
  return button;
}

function moveScene(index, direction) {
  const scenes = state.story?.scenes || [];
  const target = index + direction;
  if (target < 0 || target >= scenes.length) return;
  [scenes[index], scenes[target]] = [scenes[target], scenes[index]];
  renumberScenes();
  renderStoryboard();
  markDirty();
}

function deleteScene(index) {
  const scenes = state.story?.scenes || [];
  if (scenes.length <= 1) return;
  if (!confirm(`删除第 ${index + 1} 幕？`)) return;
  scenes.splice(index, 1);
  renumberScenes();
  updateSubtitle();
  renderStoryboard();
  markDirty();
}

function renderStoryList() {
  const list = $("#story-list");
  list.innerHTML = "";
  if (!state.stories.length) {
    const empty = document.createElement("div");
    empty.className = "hint";
    empty.textContent = "还没有保存的项目。";
    list.appendChild(empty);
    return;
  }
  for (const story of state.stories) {
    const item = document.createElement("div");
    item.className = `story-item${story.slug === state.slug ? " active" : ""}`;
    const name = document.createElement("span");
    name.className = "name";
    name.textContent = story.title || story.slug;
    const meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent = `${story.sceneCount} 幕 · ${story.withImages} 张图 · ${story.seconds}s`;
    item.appendChild(name);
    item.appendChild(meta);
    item.onclick = () => loadStory(story.slug);
    list.appendChild(item);
  }
}

async function loadMeta() {
  state.meta = await api("/api/illustrated/meta");
  renderPalettePreview();
}

async function loadIndex() {
  const data = await api("/api/illustrated/list");
  state.stories = data.stories || [];
  state.videosBySlug = Object.fromEntries(
    (data.videos || []).map((video) => [video.slug, video])
  );
  renderStoryList();
}

async function loadStory(slug) {
  const story = await api(`/api/illustrated/${encodeURIComponent(slug)}`);
  state.slug = story.slug;
  state.story = story;
  setFormFromStory(story);
  renderStoryboard();
  renderStoryList();
  if (!story.videoUrl && state.videosBySlug[slug]) {
    $("#video-link").href = state.videosBySlug[slug].url;
    $("#video-link").classList.remove("hidden");
  }
}

async function saveCurrent(silent = false) {
  if (!state.story || !state.slug) return true;
  clearTimeout(state.saveTimer);
  try {
    const data = await api(
      `/api/illustrated/${encodeURIComponent(state.slug)}`,
      {
        method: "PUT",
        body: JSON.stringify(state.story),
      }
    );
    if (data.story) {
      const fresh = data.story;
      state.story.previewUrl = fresh.previewUrl;
      state.story.videoUrl = fresh.videoUrl;
      state.story.updatedAt = fresh.updatedAt;
      (state.story.scenes || []).forEach((scene, index) => {
        const saved = (fresh.scenes || [])[index];
        if (!saved) return;
        scene.image = saved.image;
        scene.imageExists = saved.imageExists;
        scene.imageUrl = saved.imageUrl;
      });
    }
    renderMeta();
    renderLinks();
    if (!silent) toast("已保存");
    return true;
  } catch (error) {
    toast(`保存失败：${error.message}`);
    return false;
  }
}

async function planStory() {
  const text = $("#story-text").value.trim();
  if (text.length < 20) {
    toast("故事太短，请至少写 20 个字。");
    return;
  }
  const existingSlug = $("#story-slug").value.trim();
  if (
    existingSlug &&
    state.stories.some((story) => story.slug === existingSlug)
  ) {
    const overwrite = confirm(
      `标识 ${existingSlug} 已存在。为了避免覆盖旧项目，系统会另存一个新版本。继续吗？`
    );
    if (!overwrite) return;
  }

  const button = $("#btn-plan");
  button.disabled = true;
  button.textContent = "拆分中…";
  try {
    const data = await api("/api/illustrated/plan", {
      method: "POST",
      body: JSON.stringify({
        title: $("#story-title").value.trim(),
        text,
        slug: existingSlug,
        sceneCount: Number($("#scene-count").value) || 0,
        style: $("#story-style").value,
        palette: $("#story-palette").value,
      }),
    });
    state.story = data.story;
    state.slug = data.story.slug;
    setFormFromStory(data.story);
    renderStoryboard();
    await loadIndex();
    toast(`已拆成 ${data.story.scenes.length} 幕`);
  } catch (error) {
    toast(`拆分失败：${error.message}`);
  } finally {
    button.disabled = false;
    button.textContent = "拆分为分镜";
  }
}

function startJob(action, label, confirmText) {
  if (!state.slug) {
    toast("先拆分并保存一个故事。");
    return;
  }
  if (state.job) {
    toast("已有任务在运行，请先等它结束。");
    return;
  }
  if (confirmText && !confirm(confirmText)) return;
  saveCurrent(true).then((saved) => {
    if (!saved) return;
    api(`/api/illustrated/${encodeURIComponent(state.slug)}/${action}`, {
      method: "POST",
      body: JSON.stringify({}),
    })
      .then((data) => watchJob(data.job, label, data.action))
      .catch((error) => toast(`提交失败：${error.message}`));
  });
}

function setJobButtons(disabled) {
  ["#btn-generate", "#btn-sync", "#btn-preview", "#btn-render"].forEach(
    (selector) => {
      $(selector).disabled = disabled;
    }
  );
}

function watchJob(job, label, action) {
  state.job = job;
  state.jobAction = action;
  state.lastLogLength = 0;
  $("#log").textContent = "";
  setPill("running", `运行中：${label}`);
  setJobButtons(true);
  pollJob();
}

async function pollJob() {
  clearTimeout(state.pollTimer);
  if (!state.job) return;
  try {
    const job = await api(`/api/illustrated/job/${state.job}`);
    const lines = job.lines || [];
    if (lines.length > state.lastLogLength) {
      logLine(lines.slice(state.lastLogLength).join("\n"));
      state.lastLogLength = lines.length;
    }
    if (job.status === "running") {
      state.pollTimer = setTimeout(pollJob, 1500);
      return;
    }

    state.job = null;
    setJobButtons(false);
    if (job.status === "done") {
      setPill("done", "完成");
      toast("任务完成");
      if (state.slug) await loadStory(state.slug);
      await loadIndex();
    } else {
      setPill("failed", "失败");
      toast("任务失败，请看下方日志");
    }
  } catch (error) {
    state.pollTimer = setTimeout(pollJob, 2400);
  }
}

function fillSample() {
  $("#story-title").value = "灯下的小路";
  $("#story-text").value = SAMPLE_STORY;
  $("#story-style").value = "editorial";
  $("#story-palette").value = "dawn";
  $("#scene-count").value = "4";
  $("#story-slug").value = "";
  renderPalettePreview();
  $("#story-text").focus();
}

$("#btn-sample").onclick = fillSample;
$("#btn-plan").onclick = planStory;
$("#btn-save").onclick = () => saveCurrent(false);
$("#btn-refresh").onclick = () =>
  loadIndex().catch((error) => toast(error.message));
$("#story-title").oninput = () => {
  if (!state.story) return;
  state.story.title = $("#story-title").value;
  renderMeta();
  markDirty();
};
$("#story-text").oninput = () => {
  if (!state.story) return;
  state.story.sourceText = $("#story-text").value;
  markDirty();
};
$("#story-style").onchange = () => {
  if (!state.story) return;
  state.story.style = $("#story-style").value;
  updateSubtitle();
  renderMeta();
  markDirty();
};
$("#story-palette").onchange = () => {
  const palette = $("#story-palette").value;
  renderPalettePreview();
  if (!state.story) return;
  state.story.palette = palette;
  const colors = paletteColors(palette);
  (state.story.scenes || []).forEach((scene) => {
    scene.accent = colors.accent;
  });
  updateSubtitle();
  renderStoryboard();
  markDirty();
};
$("#btn-generate").onclick = () =>
  startJob(
    "generate",
    "Kaggle 插画出图",
    "这会占用 Kaggle GPU 配额。该功能使用独立 kernel，不会覆盖讲道页的 prompts.json。确认继续吗？"
  );
$("#btn-sync").onclick = () => startJob("sync", "重新连接图片");
$("#btn-preview").onclick = () => startJob("preview", "渲染静帧");
$("#btn-render").onclick = () =>
  startJob(
    "render",
    "Remotion 插画动效",
    "渲染会占用较多内存，首版固定单并发。没有插画的分镜会显示动态占位画面。继续吗？"
  );
$("#btn-clear-log").onclick = () => {
  $("#log").textContent = "";
  state.lastLogLength = 0;
};
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
    event.preventDefault();
    saveCurrent(false);
  }
});

(async function init() {
  fillSample();
  try {
    await loadMeta();
    await loadIndex();
    if (state.stories.length) {
      await loadStory(state.stories[0].slug);
    }
  } catch (error) {
    toast(`工作台加载失败：${error.message}`);
  }
})();

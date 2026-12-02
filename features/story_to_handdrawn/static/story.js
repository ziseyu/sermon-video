const state = {
  stories: [],
  videosBySlug: {},
  story: null,
  slug: null,
  job: null,
  lastLogLength: 0,
  pollTimer: null,
  saveTimer: null,
};

const $ = (selector) => document.querySelector(selector);

const SAMPLE_STORY = `天刚亮，牧人像往常一样清点羊群，却发现少了一只。
他留下九十九只羊，独自沿着溪谷往回寻找。
风穿过橄榄树，远处的山脊被晨光一点点照亮。他一边走，一边呼唤那只走失的小羊。
他越过碎石坡，拨开带刺的灌木。终于，在山谷最深的阴影里，听见了一声微弱的回应。
小羊的腿受了伤，蜷缩在岩石旁。牧人没有责备，只把外衣脱下来裹住它，轻轻抱在怀里。
回家的路很长，但他的脚步很稳。夕阳落在肩头，九十九只羊还在远处安静地等候。`;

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

function markDirty() {
  if (!state.story || !state.slug) return;
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(() => saveCurrent(true), 850);
}

function setFormFromStory(story) {
  $("#story-title").value = story.title || "";
  $("#story-text").value = story.text || "";
  $("#story-style").value = story.style || "inkwash";
  $("#paper-tone").value = story.paperTone || "cream";
  $("#scene-count").value = (story.scenes || []).length || 6;
  $("#story-slug").value = story.slug || "";
}

function newScene() {
  return {
    id: `scene_${String((state.story?.scenes?.length || 0) + 1).padStart(3, "0")}`,
    caption: "新的故事画面",
    narration: "新的故事画面",
    visualPrompt: "hand-drawn storybook illustration, cream paper, 16:9, no text",
    durationInFrames: 150,
    image: null,
    imageExists: false,
    imageUrl: null,
  };
}

function renumberScenes() {
  (state.story?.scenes || []).forEach((scene, index) => {
    scene.id = `scene_${String(index + 1).padStart(3, "0")}`;
  });
}

function renderMeta() {
  const scenes = state.story?.scenes || [];
  const frames = scenes.reduce((sum, scene) => sum + (Number(scene.durationInFrames) || 0), 0);
  const seconds = scenes.length ? (75 + frames) / 30 : 0;
  const withImages = scenes.filter((scene) => scene.image || scene.imageExists).length;
  $("#scene-total").textContent = `${scenes.length} 幕`;
  $("#duration-total").textContent = `${seconds.toFixed(1)} 秒`;
  $("#image-total").textContent = `${withImages} / ${scenes.length} 张手绘`;
  $("#board-title").textContent = state.story?.title || "先写一个故事，再把它拆成画面";
  $("#board-kicker").textContent = state.story?.subtitle || "故事板";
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
      '<div class="empty-scrawl">✎</div><p>左边写下故事，点击「拆分为分镜」。</p><p>生成图片后，每一幕会在这里长出自己的画面。</p>';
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
      image.src = `${scene.imageUrl}?t=${encodeURIComponent(scene.image || "")}`;
      image.alt = `第 ${index + 1} 幕手绘画面`;
      image.loading = "lazy";
      thumb.appendChild(image);
    } else {
      const missing = document.createElement("div");
      missing.className = "missing";
      missing.textContent = "还没有手绘图\n这一页会先用纸上占位画面";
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
    top.appendChild(sceneButton("↑", index === 0, () => moveScene(index, -1)));
    top.appendChild(sceneButton("↓", index === scenes.length - 1, () => moveScene(index, 1)));
    top.appendChild(sceneButton("删除", scenes.length <= 1, () => deleteScene(index)));
    editor.appendChild(top);

    const caption = document.createElement("textarea");
    caption.className = "scene-caption";
    caption.value = scene.caption || "";
    caption.placeholder = "这一幕的文字";
    caption.oninput = () => {
      scene.caption = caption.value;
      scene.narration = caption.value;
      markDirty();
    };
    editor.appendChild(caption);

    const promptDetails = document.createElement("details");
    promptDetails.className = "prompt-wrap";
    const summary = document.createElement("summary");
    summary.className = "prompt-toggle";
    summary.textContent = "画面提示词 · 改英文会更稳";
    promptDetails.appendChild(summary);
    const prompt = document.createElement("textarea");
    prompt.className = "scene-prompt";
    prompt.value = scene.visualPrompt || "";
    prompt.placeholder = scenePromptPlaceholder();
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
    duration.min = "30";
    duration.max = "900";
    duration.step = "15";
    duration.value = Number(scene.durationInFrames) || 150;
    duration.oninput = () => {
      scene.durationInFrames = Math.max(30, Math.min(900, Number(duration.value) || 150));
      renderMeta();
      markDirty();
    };
    foot.appendChild(duration);
    foot.appendChild(document.createTextNode("帧"));
    if (scene.image) {
      const imageName = document.createElement("span");
      imageName.textContent = `· ${scene.image.split("/").pop()}`;
      imageName.style.overflow = "hidden";
      imageName.style.textOverflow = "ellipsis";
      foot.appendChild(imageName);
    }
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
    renderMeta();
    renderStoryboard();
    markDirty();
  };
  board.appendChild(add);

  renderMeta();
  renderLinks();
}

function scenePromptPlaceholder() {
  const title = state.story?.title || "this story";
  return `hand-drawn ink wash storybook illustration for ${title}, cream paper, loose lines, 16:9, no text`;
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
  renderStoryboard();
  markDirty();
}

function renderStoryList() {
  const list = $("#story-list");
  list.innerHTML = "";
  if (!state.stories.length) {
    const empty = document.createElement("div");
    empty.className = "hint";
    empty.textContent = "还没有保存的故事。";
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
    meta.textContent = `${story.slug} · ${story.sceneCount} 幕 · ${story.withImages} 张图 · ${story.seconds}s`;
    item.appendChild(name);
    item.appendChild(meta);
    item.onclick = () => loadStory(story.slug);
    list.appendChild(item);
  }
}

async function loadIndex() {
  const data = await api("/api/story/list");
  state.stories = data.stories || [];
  state.videosBySlug = Object.fromEntries(
    (data.videos || []).map((video) => [video.slug, video])
  );
  renderStoryList();
}

async function loadStory(slug) {
  const story = await api(`/api/story/${encodeURIComponent(slug)}`);
  state.slug = story.slug;
  state.story = story;
  setFormFromStory(story);
  renderStoryboard();
  renderStoryList();
  if (!story.previewUrl) {
    $("#preview-link").classList.add("hidden");
  }
  if (!story.videoUrl && state.videosBySlug[slug]) {
    $("#video-link").href = state.videosBySlug[slug].url;
    $("#video-link").classList.remove("hidden");
  }
}

async function saveCurrent(silent = false) {
  if (!state.story || !state.slug) return true;
  clearTimeout(state.saveTimer);
  try {
    const data = await api(`/api/story/${encodeURIComponent(state.slug)}`, {
      method: "PUT",
      body: JSON.stringify(state.story),
    });
    if (data.story) {
      state.story = data.story;
      renderMeta();
      renderLinks();
    }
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
  if (existingSlug && state.stories.some((story) => story.slug === existingSlug)) {
    const overwrite = confirm(
      `标识 ${existingSlug} 已存在。为了避免覆盖旧故事，系统会另存一个新版本。继续吗？`
    );
    if (!overwrite) return;
  }

  const button = $("#btn-plan");
  button.disabled = true;
  button.textContent = "拆分中…";
  try {
    const data = await api("/api/story/plan", {
      method: "POST",
      body: JSON.stringify({
        title: $("#story-title").value.trim(),
        text,
        slug: existingSlug,
        sceneCount: Number($("#scene-count").value) || 0,
        style: $("#story-style").value,
        paperTone: $("#paper-tone").value,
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
    api(`/api/story/${encodeURIComponent(state.slug)}/${action}`, {
      method: "POST",
      body: JSON.stringify({}),
    })
      .then((data) => {
        watchJob(data.job, label, data.action);
      })
      .catch((error) => toast(`提交失败：${error.message}`));
  });
}

function setJobButtons(disabled) {
  ["#btn-generate", "#btn-sync", "#btn-preview", "#btn-render"].forEach((selector) => {
    $(selector).disabled = disabled;
  });
}

function watchJob(job, label, action) {
  state.job = job;
  state.lastLogLength = 0;
  state.jobAction = action;
  $("#log").textContent = "";
  setPill("running", `运行中：${label}`);
  setJobButtons(true);
  pollJob();
}

async function pollJob() {
  clearTimeout(state.pollTimer);
  if (!state.job) return;
  try {
    const job = await api(`/api/story/job/${state.job}`);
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
  $("#story-title").value = "归途";
  $("#story-text").value = SAMPLE_STORY;
  $("#story-style").value = "inkwash";
  $("#paper-tone").value = "cream";
  $("#scene-count").value = "6";
  $("#story-slug").value = "";
  $("#story-text").focus();
}

$("#btn-sample").onclick = fillSample;
$("#btn-plan").onclick = planStory;
$("#btn-save").onclick = () => saveCurrent(false);
$("#btn-refresh").onclick = () => loadIndex().catch((error) => toast(error.message));
$("#story-title").oninput = () => {
  if (!state.story) return;
  state.story.title = $("#story-title").value;
  renderMeta();
  markDirty();
};
$("#story-text").oninput = () => {
  if (!state.story) return;
  state.story.text = $("#story-text").value;
  markDirty();
};
$("#story-style").onchange = () => {
  if (!state.story) return;
  state.story.style = $("#story-style").value;
  markDirty();
};
$("#paper-tone").onchange = () => {
  if (!state.story) return;
  state.story.paperTone = $("#paper-tone").value;
  markDirty();
};
$("#btn-generate").onclick = () =>
  startJob(
    "generate",
    "Kaggle 手绘出图",
    "这会占用 Kaggle GPU 配额，并写入共享的 prompts.json。确认当前没有另一条出图任务在跑？"
  );
$("#btn-sync").onclick = () => startJob("sync", "重新连接图片");
$("#btn-preview").onclick = () => startJob("preview", "渲染静帧");
$("#btn-render").onclick = () =>
  startJob(
    "render",
    "Remotion 手绘视频",
    "渲染会占用较多内存，首版固定单并发。没有图片的分镜会显示纸上占位画面。继续吗？"
  );
$("#btn-clear-log").onclick = () => {
  $("#log").textContent = "";
  state.lastLogLength = 0;
};

(async function init() {
  fillSample();
  try {
    await loadIndex();
    if (state.stories.length) {
      await loadStory(state.stories[0].slug);
    }
  } catch (error) {
    toast(`工作台加载失败：${error.message}`);
  }
})();

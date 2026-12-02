# 交接文档（截至 2026-12-02）

> 这份文档记录项目「为什么这么设计」「怎么跑」「踩过哪些坑」。
> 会话重开后先读这里，再看 README.md。

## 合并：故事手绘 + 插画动效（2026-12-02 上午）

两个功能由另一个 AI 在独立快照里开发（基线 `ddf842b`），我用**流程 B** 合并进来：

- 宿主里 `app/server.py` / `index.html` / `style.css` 已经被工作台改造改过，
  `two-features-combined.patch` 和 `two-features-host-wiring.patch` 都 `git apply --check` 失败。
- 做法：两个功能 ZIP 整包解压 → `src/Root.tsx` 单独 `git apply --include` → 剩下三个宿主文件
  按 `AI-MERGE-BRIEF.md` 手工接线。旧代码一行没删。
- 回退点：`git tag pre-merge-backup`（=1fe5100）。

新增的两条产品线（都是 1920×1080 / 30fps / 无音轨）：

| 页面 | 功能目录 | Remotion composition | 数据目录 | Kaggle kernel |
|---|---|---|---|---|
| `/story` | `features/story_to_handdrawn/` + `src/story/` | `StoryVideo` | `stories/`、`public/assets/story/` | 复用 `selieyi/sermon-imagegen`（**会写共享的 `kaggle/imagegen/prompts.json`，别和旧出图页同时提交**） |
| `/illustrated` | `features/clean_illustration_motion/` + `src/illustrated/` | `IllustratedVideo` | `illustrated_stories/`、`public/assets/illustrated/` | 独立 `selieyi/sermon-clean-illustration` |

验证过的：`python -m compileall -q app features`、`npx tsc --noEmit` 都过；
`/`、`/story`、`/illustrated`、`/api/story/list`、`/api/illustrated/list` 全 200；
`npx remotion compositions` 里五个都在（VerseSlide / SermonVideo / TestBg / StoryVideo / IllustratedVideo）；
两个 still 渲染成功（`out/story/merge-check.png`、`out/illustrated/merge-check.png`）。

⚠ 本机磁盘吃紧：C 只剩 ~4.4G、**D 只剩 ~575MB**。Remotion 打包会往 TEMP 复制整个 `public/`
（407MB），所以跑 `npx remotion ...` 前要先 `export TEMP=D:/Temp` 并清掉旧 bundle。

## 最新进展（2026-12-02 凌晨）

### 界面推翻重做：从「期数编辑器」改成「素材工作台」

用户看完 v1 的原话：

> 这是什么？干吗用的？左边是标题，右边是素材视频？就这？我想开发的是一个工作台，
> 用来连接素材网站 API 来下载素材，和用 github 或者 kaggle 做它该做的事情。
> 我是做视频，寻找和生成素材。

所以主界面现在是**四个标签页**，默认落在「找素材」：

| 标签 | 干什么 | 后端接口 |
|---|---|---|
| ① 找素材 | 视频/图片 × Pixabay / Coverr / Pexels 搜索 → 悬停播放 / 缩略图墙 → 勾选 → 批量下载（视频转 1080p，图片原样），卡片右上角也可单独下载；支持分页「加载更多」，已存档的标角标且不可重复下载，素材卡片可删除 | `GET /api/search`（`kind`、`page_start`）、`GET /api/sources`、`POST /api/download`（`kind`）、`POST /api/delete`、`GET /api/archive`、`GET /api/archive.json` |
| ② 生成图片 | 一行一条画面描述 → 推 Kaggle SDXL 出图 → 自动落到 `public/assets/ai/` | `POST /api/gen` |
| ③ 合成视频 | 选/新建一期，卡片式编辑镜头，每个镜头有**背景缩略图**，可选素材库任一视频/AI 图 | `PUT /api/episode/<名>` |
| ④ 云盘 | 分页浏览一刻相册，卡片「拉回」进素材库；同步云端删除/上传状态到档案 | `GET /api/yike/status`、`GET /api/yike/files`、`POST /api/yike/sync`、`POST /api/yike/pull`、`POST /api/yike/upload`、`POST /api/yike/cloud_event` |
| 任务 | 轮询作业输出，实时日志；下方「操作记录」看搜索/下载/删除流水 | `GET /api/job/<id>`、`GET /api/actions`、`GET /api/actions.log` |

关键实现点：

- **缩略图必须走本地代理**：`GET /thumb?u=<Pixabay / Coverr / Pexels CDN 地址>`，服务端下载后缓存在
  `out/thumbs/`（sha1 命名）。直接让浏览器引 CDN，在本机梯子没开时整面墙全是黑的。
- **媒体路由 `/media/<public 下的相对路径>`**，例如 `/media/assets/ai/ai_000.png`。
  episode JSON 里的 `src` 仍然是相对 `public/` 的路径（Remotion `staticFile()` 要这个），
  两者别混。（旧的 `/assets/...` 路由保留兼容，会变成 `/assets/assets/...` 这种丑路径。）
- `library()` 会跳过 **< 1KB 的残文件**——Kaggle 下载中断会留下 0 字节 png，
  在墙上显示成破图。
- Kaggle 出图的 zip 里是 `images/ai_000.png`，`studio.py` 现在**摊平**提取到 `ai/` 一层，
  否则素材库 glob 不到。
- 合成页默认选**第一个有镜头的期**，不再默认到旧格式空壳（`{"scenes": []}`）。
- 开发工具 `tools/shot_ui.py`：Playwright 无头截图三个标签页 + 走一遍搜索流程，
  用来肉眼验收界面。Chrome 自带的 `--headless --screenshot` 在这台机器上会挂住，
  用 Playwright（`PLAYWRIGHT_BROWSERS_PATH=D:/Apps/ms-playwright`）才稳。
- **下载必须断点续传**：系统代理会在 ~2MB 处断流，`urllib` 有时静默留下半截文件，
  转码时报 `partial file`。三个源统一走 `tools/http_download.py`：按 Content-Length
  核对、用 `Range` 续传、没拿满就重试，绝不把坏文件当成功。工作台里单个下载失败
  只记日志并继续，不再整批中断。
- **搜索翻页**：Pixabay 3 页 ×50、Coverr 50×2、Pexels 4 页；第 2 页起请求失败时
  保留已拿到的结果，不让整个搜索报 500。Pexels 打不开时返回「换代理节点」提示。
- **Pexels 翻页必须用 canonical 地址**：站点会把关键词重排（clouds sky → sky clouds），
  拿原词拼 `?page=2` 会被 301 丢掉 page，永远只返回第 1 页（之前「结果少」的真相）。
  现在第 1 页解析 `<link rel="canonical">`，再用它拼 `&page=N`；外加 `orientation=landscape`。
- **CloakBrowser 许可证**：`tools/cloakbrowser_key.txt`（gitignore）或
  `CLOAKBROWSER_LICENSE_KEY`，`launch(license_key=...)` 传入。
- **素材来源/署名**：`tools/credits.py` 扫 `public/assets`，对照三源 manifest 生成
  `out/CREDITS.md` 和 `public/assets/credits.json`（MD5 → 来源）。`/api/library` 每条都带
  `credit` 字段，卡片底部显示「网站 · 作者 · 原页」。`GET /api/credits` 返回摘要 + markdown，
  `GET /api/credits.md` 直接下附件。
  一刻相册上传会丢元数据/改名，所以认领走 **MD5**：`python tools/credits.py --scan <目录>`。
- **素材档案（防重复下载 + 给 AI 检索）**：`tools/archive.py` 把每次下载成功的文件连同
  标题/标签/关键词/作者/原页/分辨率/时长/MD5/来源 id 写进 `public/assets/archive.json`
  （人看 `out/ARCHIVE.md`，`--find 词` 可检索）。档案与旧文件合并：本地删了、传了一刻相册，
  记录仍保留并标 `present: false`。搜索接口会给每条结果加 `archived` 标记，界面显示
  「已存档」并禁用下载；即便绕过界面，`download_items` 也会按 `(provider, id)` 跳过。
  注意 48 字节残包不算素材，重建时会剔除。
- **操作日志**：`_audit()` 追加到 `out/actions.log`（搜索 / 下载提交 / 完成 / 删除 / 导出署名 /
  Kaggle 出图）。`GET /api/actions` 返回末 400 行，`/api/actions.log` 下附件；任务页可直接看。
- **一刻相册联动**：工作台通过 `YIKE_BASE`（默认 `http://127.0.0.1:8777`）调网盘服务，
  用 `ProxyHandler({})` 直连、绕过系统代理。上传用网盘自己的 `/api/upload`（本地绝对路径），
  轮询 job 到 `done` 才写 `cloud_fsid` 并（可选）删本地——失败绝不删。`/api/yike/files`
  默认读网盘缓存并分页（账户 6000+ 文件），`force=1` 才重新全量列目录（可能几分钟）。
  网盘的 `handle_delete` 与上传完成会 POST `/api/yike/cloud_event`，工作台即时更新档案；
  官方 App 里的删除要等手动「同步档案」。拉回文件优先放回档案里的原 `rel`，认不出落
  `assets/yike/1080|images`，按 MD5 并回原来源。
- **上传目标相册**：素材库标题旁 `#up-album` 从 `/api/yike/albums` 拉一刻相册的分类，
  默认「全部文件」（album/tid 为空 = 根目录），选择记在 localStorage。以后接 123 云盘时，
  档案用 `clouds.<provider>` 分桶（目前 `clouds.yike`），旧扁平 `cloud_*` 字段会自动迁移。
- **接 123 云盘的位置**：档案层已经 provider 化；服务层只需再写一个 123 驱动（列目录/
  上传/下载/删除，字段对齐 `fsid,name,size,mtime,md5,kind`），把 `_yike_json` 换成
  `_cloud_json(provider, ...)`，`mark_cloud/sync_cloud/mark_cloud_deleted` 传 `provider="123"`；
  界面把「④ 云盘」拆成 provider 切换即可，不用再动 archive.json 结构。

### 已知没做的

- **AI 图在 GitHub Actions 上用不了**：`kaggle_out*/`、`public/assets/pixabay/**`、
  `public/assets/ai/**` 全都 gitignore 了（CI 自己现下 pixabay；AI 图只能本地产）。
  要云端也能用 AI 图，得让 workflow 先跑一次 Kaggle，或者单独把这批图提交进仓库。
  ⚠ 8 张 AI 图约 8.7MB，直接塞进 commit 会让 `git push` 在这台机器的梯子上
  反复 `Connection was reset`，推不上去——所以**不要**顺手 `git add` 它们。
- 竖屏 9:16 没做。
- 12.5s 处那条竖线伪影还没查。
- 配音按用户要求**搁置**，别自作主张接。

## 上一版进展（2026-12-01 晚）

- `studio.py` 已写完并**端到端验证通过**：`python studio.py render sermon_matthew5`
  自动触发 GitHub Actions → 轮询 → curl 断点续传拉回，产出 `out/sermon_matthew5.mp4`（9.3MB / 19.6s）。
- **用户明确要求改方向**：
  1. **不要命令行形式，要做成可视化软件**（Python 只做后端，用户不敲命令）
  2. **暂时不打包**（exe/安装包），因为后面还有大量「获取视频/生成视频」的工具和功能要加
- **本地网页界面已完成（v1）**：双击 `启动.bat` → 浏览器打开工作台。
  - 左侧期数列表，右侧场景编辑器（卡片式，增删/排序/改时长/改背景）
  - 按钮：保存 / 预览静帧 / 拉素材 / Kaggle 出图 / 云端渲染 / 本地渲染 / 状态
  - 底部实时日志（轮询 job 输出），下方成片列表可直接播放
  - 后端 `app/server.py` 只用标准库，所有操作壳调用 `studio.py`
  - 支持深链接 `?episode=xxx` 自动选中某期
- ⚠ 事故记录：早期版本的 `run()` 会把含 token 的 curl 命令打印到日志，已加 `_redact()` 修掉；
  此前泄漏的那个 GitHub token 建议轮换。

## 一句话

给圣经讲道视频做一套**从文案到成片**的自动化管线：
本地只管调样式，**素材下载和渲染全在 GitHub Actions**，**AI 出图在 Kaggle**。

## 现在能做到什么（都实测过）

| 能力 | 验证情况 |
|---|---|
| 单页经文视频（程序化背景） | ✅ 15 秒 1080p 跑通 |
| 多场景成片（标题页 + 经文页 + 淡入转场） | ✅ 19.6 秒 1080p，GitHub 渲染成功 |
| Pixabay 真素材当背景 | ✅ 3 个关键词 6 条素材 |
| Coverr API 接入 | ✅ 后端 / 界面 / CI / 双源解析；未用真实 key 跑联网下载 |
| `github.com/ziseyu/sermon-video` 自动渲染 | ✅ 5 分 25 秒出片，产物 9.3MB |
| Kaggle SDXL 出图 | ✅ 10 张 1216×704 |

## 目录

```
src/
  fonts.ts                 中文字体（@font-face + 3 秒超时兜底）
  theme.ts                 配色 / 字体栈（含 Noto Serif CJK SC 回退）
  types.ts                 Scene / Background / SermonProps
  components/
    AmbientBackground.tsx  纯 CSS 程序化背景（光晕漂移 + 窗光 + 暗角）
    SceneBackground.tsx    三选一背景 + 压暗遮罩；Video/OffthreadVideo 可切换
    VerseContent.tsx       经文排版与逐行入场（按时长自动压缩）
  compositions/
    VerseSlide.tsx         单页经文（快速预览）
    VerseScene.tsx         经文场景
    TitleScene.tsx         标题页
    SermonVideo.tsx        TransitionSeries 多场景，fade 转场 14 帧
    TestBackground.tsx     开发用假素材
episodes/                  每期内容 JSON（--props 传入）
public/
  fonts/                   宋体/微软雅黑（**不进仓库**）
  assets/pixabay/          Pixabay 素材（**不进仓库**，CI 每次现拉）
  assets/coverr/           Coverr 素材（**不进仓库**，CI 每次现拉）
  assets/pexels/           Pexels 素材（**不进仓库**，本机抓，CI 不抓）
  assets/backgrounds/      自己的背景（bg_test.mp4 在仓库里）
tools/
  fetch_pixabay.py         Pixabay 下载器（限速 / manifest / --episode）
  fetch_coverr.py          Coverr 下载器（x-api-key / manifest / --episode）
  fetch_pexels.py          Pexels 下载器（真实浏览器过 Cloudflare + CDN 直下）
  pexels-说明.md           Pexels 授权 / 合规 / 字段说明
  features/yikedrive/      一刻相册网盘（独立 8777 端口，session.json 不入库）
  normalize_clips.py       素材统一转 1920x1080 / 30fps / 无音轨 / faststart
  resolve_assets.py        query → 实际文件（同 query 轮换），可注入 videoRenderer
  keywords_zh_en.json      中文意象 → 英文搜索词
kaggle/imagegen/           SDXL 出图 kernel（main.py + kernel-metadata.json）
.github/workflows/render.yml
```

## 跑一期的流程

```bash
# 1. 本地预览调样式
npm run dev

# 2. 改 episodes/xxx.json（见下节格式）

# 3. 交给 GitHub 渲染（需要 token，见「凭据」）
gh workflow run render.yml -f episode=xxx
gh run watch            # 或 gh run list
gh run download <id> -n xxx -D out && unzip ...
```

CI 内部依次做：装思源宋体/Chromium 依赖 → `fetch_pixabay.py` → `fetch_coverr.py`
→ `normalize_clips.py` → `resolve_assets.py --renderer offthread` → `npm ci` → `remotion browser ensure`
→ `remotion render` → 上传 artifact。

## episode JSON 格式

```json
{
  "scenes": [
    { "kind": "title", "title": "虚心的人有福了", "subtitle": "马太福音 5:1-12",
      "durationInFrames": 90,
      "background": { "kind": "video", "src": "...", "query": "clouds sky" } },
    { "kind": "verse", "reference": "马太福音 5:3",
      "text": "虚心的人有福了！\n因为天国是他们的。",
      "durationInFrames": 180,
      "background": { "kind": "ambient" } }
  ],
  "videoRenderer": "video | offthread"
}
```

- 30 帧 = 1 秒；总时长 = Σ场景 − (场景数−1) × 14
- `query` 给下载器读，`src` 给渲染读；CI 上由 `resolve_assets.py` 自动改写 `src`
- `videoRenderer`：本地 `video`（省内存），CI `offthread`（稳定）

## 凭据与账号

| 东西 | 位置 | 说明 |
|---|---|---|
| GitHub | `gh_token.txt`（已 gitignore） | **经典 PAT**，需 `repo` + `workflow`。用 `GH_TOKEN` 环境变量传给 gh |
| Pixabay | `tools/pixabay_key.txt`（已 gitignore） | 同时已设为仓库 Secret `PIXABAY_KEY` |
| Coverr | `tools/coverr_key.txt`（已 gitignore） | 向 `team@coverr.co` 申请；设仓库 Secret `COVERR_KEY` |
| Pexels | 不需要 key | 需要本机 CloakBrowser（或 Playwright）；**CI 里不抓 Pexels** |
| Kaggle | `~/.kaggle/kaggle.json` | CLI 已可用；kernel slug 是 **`selieyi/sermon-imagegen`** |

> GitHub 仓库是**公开**的，为了 4 核 16G + 无限 Actions 分钟。

## 环境坑（每条都实际踩过）

1. **代理 `127.0.0.1:10808`（v2rayN）时好时坏**
   - `git push` 有稍微大一点的对象就断（`remote end hung up`）
   - `gh run download` 会 `unexpected EOF`
   - 对策：**大文件/图片绝不提交**；下载用 `curl -L -C - --retry 8`
2. **`gh auth login` 强制要 `read:org`** → 经典 PAT 也可能被拒，改用 `GH_TOKEN=... gh ...`
3. **fine-grained PAT 不能建仓库，也没有 Actions/Secrets 权限**
4. **Ubuntu 24.04 把 `libasound2` 改名 `libasound2t64`**
5. **`<Video>`（Html5Video）渲染时会偶发 `delayRender` 超时卡死** → 渲染用 `OffthreadVideo`
6. **SimSun 不能进公开仓库**（再分发有版权）→ CI 用 `fonts-noto-cjk`，字体栈回退
7. **Kaggle Python 3.13**：钉旧 `transformers` 会让 `tokenizers` 源码编译失败 → 先 import，缺了才装
8. 本机内存 15.8G，用户 Chrome 常驻占 5.8G → 本地渲染并发必须 ≤2，且不要后台长跑

## 已知问题

- 成片第 12.5 秒右侧有一条竖直细线，怀疑是素材本身的镜头光斑或转码边缘，待查
- Kaggle 出的图还没接进 episode（需要手动填 `src`）
- 竖屏 9:16 未做

## 下一步（用户指定顺序）

1. **先把现有能力封装成软件**（`studio.py` 统一入口），不加新功能
2. 之后用户还有更多「获取视频/生成视频」的方法要接进来
3. 配音：用户已有代码，明确要求**等他说了再接**

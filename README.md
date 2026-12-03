# sermon-video

圣经讲道视频生成（Remotion 模板工程）。横屏 1920×1080 / 30fps。

## 现状

- [x] `VerseSlide` 单页经文模板
- [x] `SermonVideo` 多场景成片（标题页 + 经文页，交叉淡入转场）
- [x] 三种背景：程序化 CSS / 视频素材 / 图片（Ken Burns）
- [x] Pixabay / Coverr / Pexels 三素材源下载器（Pexels 无需 key）
- [x] 素材署名清单 + MD5 来源登记（网盘来回改名也能认出来源）
- [x] 一刻相册网盘（个人云盘浏览/下载，随工作台在 8777 端拉起）
- [x] 123 云盘（OpenList 引擎，随工作台在 8788 端拉起）
- [ ] 配音（用户已有代码，待接入）
- [ ] Kaggle FLUX/SDXL 补图
- [ ] 竖屏 9:16

## 可视化界面（推荐）

双击 **`启动.bat`**，浏览器会自动打开 `http://127.0.0.1:8975/`。

界面是**素材工作台**，四个标签：

1. **找素材** —— 选类型（视频 / 图片）和素材源（Pixabay / Coverr / Pexels），输英文关键词搜索。
   视频结果**悬停即播放预览**，像素材库一样；卡片右上角可单独下这一条，勾选后一键批量下载（视频自动转 1080p/30fps，
   图片原样保存）。每搜一批会有「加载更多」按钮，按页往后翻（Pixabay 最多 10 页、
   Coverr 约 7 页、Pexels 可达几百页）。
   下面就是本地素材库（视频 + 图片），鼠标悬停播放；每张卡片底下都标着来源网站和作者，
   视频卡片右上角有「删除」（会连同原片、1080p 和 manifest 记录一起清掉，确认后才执行）。
   **Coverr 只有视频**，图片请选 Pixabay 或 Pexels。
2. **生成图片** —— 一行一条画面描述，提交到 Kaggle 免费 GPU 出图，跑完自动下载进素材库。
3. **合成视频** —— 选/新建一期，卡片式编辑镜头；每个镜头的背景可以直接从素材库里挑，
   旁边有缩略图预览。做完点「云端渲染」。
4. **任务** —— 所有作业的实时日志；下方还有「操作记录」，能看到搜索 / 下载 / 删除做过什么。

> 缩略图由本地服务代理下载（浏览器没挂梯子也能看见），第一次搜会慢一点点。

界面后端是 `app/server.py`（纯标准库），它只是调用 `studio.py` 的子命令。
不需要装任何新依赖。

### 素材署名 / 来源追踪

素材是从不同网站下的，拷来拷去、传进网盘之后很容易说不清来源。工作台做了两层记录：

- **素材库卡片**：每张卡片底部显示「网站 · 作者 · 原页」，点「原页」能回到原始下载页面。
  查不到 manifest 的会标红「来源未知」。
- **导出署名清单**：素材库标题右边的「导出署名清单」，或直接访问
  [`/api/credits.md`](http://127.0.0.1:8975/api/credits.md)，会下载一份按来源分组的
  `CREDITS.md`，里面写好了「声明建议」，发视频时照抄即可。

命令行也可以生成：

```bash
python tools/credits.py               # 写 out/CREDITS.md，并刷新登记簿
python tools/credits.py --print       # 只打印
```

**一刻相册来回之后怎么找回来源**：上传到一刻相册会丢掉网站/作者信息，文件还可能被改名。
但文件内容不变，所以 `tools/credits.py` 额外维护了一份按 **MD5 指纹** 的登记簿
（`public/assets/credits.json`）。从网盘下载回来后跑：

```bash
python tools/credits.py --scan D:/下载/一刻相册
```

它会按指纹（认不出再按文件名）告诉你每个文件原本来自哪个网站、作者是谁、原始页面和授权。

### 素材档案 / 避免重复下载 / 操作日志

- **每条下载成功都会存档**：文件、来源、标题、标签、关键词、作者、原页、分辨率、时长、MD5。
  存在 `public/assets/archive.json`，人看的表格在 `out/ARCHIVE.md`；素材库标题右边的
  「素材档案」可以直接下载 json。文件传进一刻相册、从本地删掉后，档案记录仍保留（标为「已归档」）。
- **不重复下载**：搜索时档案里已有的素材会打上「已存档」角标，卡片右上角下载按钮变灰；
  即使换了关键词再搜到同一条（按来源 + 素材 id 认），也会跳过并写进日志。
- **给 AI 找素材**：档案里的关键词 / 标签 / 标题就是检索字段，命令行也能查：

```bash
python tools/archive.py                 # 重建档案
python tools/archive.py --find candle   # 按关键词 / 标签 / 标题 / 作者找
```

- **操作日志**：搜索、下载、转码、删除、导出署名、Kaggle 出图都会追加到 `out/actions.log`，
  界面的「任务」标签里能直接看，最后的 400 行也可以从 `/api/actions` 取。

### 和一刻相册联动

- **素材库卡片左上角「上传」**：一键传到一刻相册。默认传到「全部文件」（根目录），
  素材库标题旁的「传到」下拉可以选具体相册，会记住上次的选择；选相册时上传完会用
  `album/v1/addfile` 真正放进去。勾选「上传后删本地」才会在**确认上传成功之后**
  删除本地；上传失败一律保留本地文件。
- **云盘状态按 provider 存**：档案里是 `clouds.yike = {fsid, present, ...}`，
  以后接 123 云盘只需加 `clouds.123`，不用改现有记录。
- **「④ 云盘」标签**：分页浏览一刻相册，卡片右上角「拉回」直接下载进素材库。
  拉回时按 MD5 并回档案，原标题/标签/来源不丢；认不出原路径的落到 `public/assets/yike/`。
- **云盘状态写进档案**：每条上传后记录 `clouds.yike.fsid / present`；同步时用云盘
  文件列表（根目录 + 所有相册）按 MD5/文件名匹配，云盘里删掉的会标成「两处都没有」。
  在一刻相册页面里删除会**立即**通知工作台；如果在官方 App 里删，点「刷新云盘 /
  只同步档案」后再更新。
- 云盘列表有几千个文件时，首次「刷新云盘」要重新读取目录，可能要几分钟；
  平时打开「④ 云盘」用的是本地缓存，很快。

### 123 云盘（OpenList）

123 个人盘没有公开 API，工作台用 [OpenList](https://github.com/OpenListTeam/OpenList) 当引擎：
`tools/openlist/openlist.exe` 随工作台自动启动在 **8788** 端口，右上角「☁ 123云盘」进入。

1. 首次打开用 `admin / Xgz1426357211` 登录（只监听本机，密码可用
   `openlist.exe admin set 新密码` 改）。
2. 「管理 → 存储 → 添加」：驱动选 **123Pan**，挂载路径填 `/123`，
   用户名填 123 账号的邮箱/手机号，密码填网页登录密码，保存。
3. 回首页即可浏览/上传/下载/删除；同一份内容也能从 OpenList 的 WebDAV（`/dav`）访问。

- 二进制、数据库、账号密码都在 `tools/openlist/`，已 gitignore；**`data/data.db` 里有 123 密码，
  别外传、别提交**。
- 这层走的是 123 网页端接口，不是官方开放平台，偶尔可能遇到风控或接口改版；重要素材保留独立备份。
- 单独启动：`tools/openlist/openlist.exe server --data tools/openlist/data --force-bin-dir`。

## 命令行入口 studio.py（界面背后就是它）

```bash
python studio.py new matthew5 --title "虚心的人有福了" --ref "马太福音 5:1-12"
python studio.py fetch matthew5        # 拉素材 + 转码
python studio.py gen                   # Kaggle 出图
python studio.py render matthew5       # 默认交给 GitHub Actions
python studio.py render matthew5 --where local
python studio.py status                # 看渲染任务 / Kaggle 状态
python studio.py all matthew5          # fetch + render
```

`render` 默认走 GitHub：会自动提交 `episodes/` 的改动、推送、触发工作流、
轮询状态、用 curl 断点续传拉回成片到 `out/<name>.mp4`。

> 依赖：`gh_token.txt`（经典 PAT，`repo` + `workflow`）和
> `tools/pixabay_key.txt` / `tools/coverr_key.txt`。都已 gitignore。
> 需要代理时默认走 `127.0.0.1:10808`，可用 `STUDIO_PROXY` 覆盖。

## 快速开始

```bash
npm run dev        # 可视化编辑器，实时调样式
```

```bash
# 渲染多场景成片（demo）
npx remotion render SermonVideo out/sermon_demo.mp4 --concurrency=2

# 用外部 JSON 渲染
npx remotion render SermonVideo out/mine.mp4 --props=episodes/demo_sermon.json --concurrency=2

# 单页经文
npx remotion render VerseSlide out/verse.mp4

# 只渲静帧看效果（快几十倍）
npx remotion still SermonVideo out/check.png --frame=360
```

## 内容 JSON

```json
{
  "scenes": [
    {
      "kind": "title",
      "title": "虚心的人有福了",
      "subtitle": "马太福音 5:1-12",
      "durationInFrames": 90,
      "background": { "kind": "ambient" }
    },
    {
      "kind": "verse",
      "reference": "马太福音 5:3",
      "text": "虚心的人有福了！\n因为天国是他们的。",
      "durationInFrames": 180,
      "background": {
        "kind": "video",
        "provider": "coverr",
        "src": "assets/coverr/1080/clouds_sky__S1YbPl1NfI.mp4",
        "query": "clouds sky"
      }
    }
  ]
}
```

- `durationInFrames`：30 帧 = 1 秒
- 总时长 = 所有场景之和 −(场景数−1)×14（转场重叠）
- `background.src` 相对于 `public/`，程序会自动 `staticFile()`
- `background.query` 只是给下载器读的关键词，渲染时忽略
- `background.provider` 可选 `pixabay` / `coverr`；省略时按 Pixabay 处理
- 同一个 `query` 命中多个场景时，`resolve_assets.py` 会轮换取素材，避免整期重复

## 素材下载

界面「找素材」页可以在 **Pixabay / Coverr** 之间切换；搜索、勾选、下载的流程相同。
两个源都会自动转成 1080p 并写入各自的 manifest。

### Pixabay

```bash
# 把 key 写进 tools/pixabay_key.txt（一行，纯 key）
python tools/fetch_pixabay.py "clouds sky" "sunlight rays" -n 3

# 或直接从 episode JSON 里读 background.query
python tools/fetch_pixabay.py --episode episodes/demo_sermon.json -n 3

# 走代理
python tools/fetch_pixabay.py "candle flame" --proxy http://127.0.0.1:10809
```

### Coverr

Coverr 的免费 API key 需要向 `team@coverr.co` 申请，说明用途即可；官方文档：
<https://api.coverr.co/docs/>。拿到 key 后写进 `tools/coverr_key.txt`
（一行，纯 key），或设置环境变量 `COVERR_KEY`。

```bash
# 直接给关键词，每个下 3 条
python tools/fetch_coverr.py "clouds sky" "sunlight rays" -n 3

# 只下载 episode 里 provider=coverr 的 query
python tools/fetch_coverr.py --episode episodes/demo_sermon.json -n 3

# 只看会下什么，不真下
python tools/fetch_coverr.py "candle flame" --dry-run

# 走代理
python tools/fetch_coverr.py "ocean waves" --proxy http://127.0.0.1:10809
```

Coverr 搜索固定请求 16:9 横屏、`urls=true`，并只接受
`https://storage.coverr.co/`、`https://cdn.coverr.co/` 下的媒体地址。列表结果没有文件大小时界面会显示“大小未知”。

中文意象 → 英文搜索词见 `tools/keywords_zh_en.json`。

下载完**必须规整**（素材常给 4K，直接渲染又慢又容易 OOM）：

### Pexels

Pexels 不需要 API key。它的搜索页在 Cloudflare 挑战之后，普通 HTTP 拿不到，
所以下载器用**真实浏览器**渲染搜索页，再从媒体 CDN 直下（CDN 不受保护）。
浏览器优先用本机已装的 CloakBrowser（免费档 1 个并发会话，串行），
没有就退回 Playwright + 本机 Chrome。

```bash
# 每个关键词下 3 条
python tools/fetch_pexels.py "clouds sky" "sunlight rays" -n 3

# 只看会下什么
python tools/fetch_pexels.py "candle flame" --dry-run

# 只取 provider=pexels 的场景
python tools/fetch_pexels.py --episode episodes/demo_sermon.json -n 2
```

- 只收横屏、宽度 ≥1280、默认挑 ≤1920 的最宽档，下载后统一转 1080p。
  工作台也支持 **Pexels 图片**（photo 搜索页），图片存 `public/assets/pexels/images/`。
- 素材授权 Pexels License，可免费商用、不强制署名；抓网页与官方 ToS 有冲突，
  建议自用、低频。详见 `tools/pexels-说明.md`。
- 工作台里每次 Pexels 搜索要开浏览器：**翻 4 页、约 30~60 秒**，属正常现象；
  每页横屏只剩 8~12 条，只翻 1 页会显得「没素材」。
- Pexels 的网页和 CDN 都要求代理能连上 `pexels.com`。某些代理节点会单独卡掉
  Pexels（Google / Pixabay 正常但 Pexels 超时），这时搜索会提示
  「Pexels 打不开」，换个节点重试即可。
- CloakBrowser 许可证放在 `tools/cloakbrowser_key.txt`（已 gitignore），或用环境变量
  `CLOAKBROWSER_LICENSE_KEY`。没有许可证也能跑，但免费档容易撞会话上限；
  有证后单会话稳定，且 `search()` 结束会正常 `browser.close()` 释放。
- Pexels 会把关键词**重排**（`clouds sky` → `sky clouds`）。直接拿原词拼 `?page=2`
  会被 301 丢参数、永远拿到第 1 页。下载器现在先读页面的 canonical 地址，
  再用它翻页，4 页约 40 秒、能出 60+ 条横屏素材。

中文意象 → 英文搜索词见 `tools/keywords_zh_en.json`。

下载完**必须规整**（素材常给 4K，直接渲染又慢又容易 OOM）：

```bash
python tools/normalize_clips.py                 # 所有源都处理
python tools/normalize_clips.py --provider pexels
```

统一转成 1920×1080 / 30fps / 无音轨 / faststart，分别输出到
`public/assets/<source>/1080/`，episode JSON 里引用对应子目录。

下载本身走 `tools/http_download.py` 的**断点续传**：这台机器的系统代理经常在
约 2MB 处掐断连接，旧写法会把半截 mp4 当成功，转码时才报 partial file。
现在按 `Content-Length` 核对，断了就发 `Range` 续传，没拿满就重试，绝不落坏文件。

搜索条数：Pixabay 翻 3 页（约 150 条原始候选）、Coverr 每页 50 条翻 2 页、
Pexels 翻 4 页，再按时长/横屏筛选。

GitHub Actions 需要两个仓库 Secret：`PIXABAY_KEY`、`COVERR_KEY`。
Pexels 不需要 Secret，但 CI 里没有 CloakBrowser，因此云端不会自动抓 Pexels。

## 目录

```
src/
  fonts.ts                 中文字体（@font-face + staticFile）
  theme.ts                 配色 / 字体栈
  types.ts                 Scene / Background 类型
  components/
    AmbientBackground.tsx  纯 CSS 程序化背景
    SceneBackground.tsx    视频 / 图片 / 程序化 三选一 + 压暗遮罩
    VerseContent.tsx       经文排版与入场动画
  compositions/
    VerseSlide.tsx         单页经文
    VerseScene.tsx         经文场景（供时间轴复用）
    TitleScene.tsx         标题页
    SermonVideo.tsx        TransitionSeries 多场景
    TestBackground.tsx     开发用假素材
episodes/                  每期内容 JSON
public/
  fonts/                   宋体 / 微软雅黑
  assets/pixabay/          下载的素材
  assets/coverr/           Coverr 下载的素材
  assets/backgrounds/      其他背景
tools/                     Pixabay / Coverr 下载器 + 关键词表
out/                       渲染产物
```

## 已知坑

| 坑 | 说明 / 对策 |
|---|---|
| **OffthreadVideo 崩溃** | 它走独立合成器抽帧，本机内存紧张时 `compositor exited with code 3`。背景播放改用 `Video`（原生解码）即可 |
| **并发别开高** | 本机 Chrome 常驻占 5~6G，Remotion 多开标签页会 `ERR_BLOB_OUT_OF_MEMORY`。用 `--concurrency=2`，不够再降到 1 |
| **中文字体** | 必须 `@font-face` 显式加载；`.ttc` 用 `format('truetype')`。`@remotion/fonts` 的 `loadFont` 不认 ttc |
| **别在 C 盘渲** | 中间帧撑爆磁盘 |

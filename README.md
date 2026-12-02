# sermon-video

圣经讲道视频生成（Remotion 模板工程）。横屏 1920×1080 / 30fps。

## 现状

- [x] `VerseSlide` 单页经文模板
- [x] `SermonVideo` 多场景成片（标题页 + 经文页，交叉淡入转场）
- [x] 三种背景：程序化 CSS / 视频素材 / 图片（Ken Burns）
- [x] Pixabay / Coverr 双素材源下载器（key 各自配置）
- [ ] 配音（用户已有代码，待接入）
- [ ] Kaggle FLUX/SDXL 补图
- [ ] 竖屏 9:16

## 可视化界面（推荐）

双击 **`启动.bat`**，浏览器会自动打开 `http://127.0.0.1:8975/`。

界面是**素材工作台**，四个标签：

1. **找素材** —— 输英文关键词搜 Pixabay，缩略图墙里勾选，一键批量下载并自动转成 1080p/30fps。
   下面就是本地素材库（视频 + AI 生成图），鼠标悬停播放。
2. **生成图片** —— 一行一条画面描述，提交到 Kaggle 免费 GPU 出图，跑完自动下载进素材库。
3. **合成视频** —— 选/新建一期，卡片式编辑镜头；每个镜头的背景可以直接从素材库里挑，
   旁边有缩略图预览。做完点「云端渲染」。
4. **任务** —— 所有作业的实时日志。

> 缩略图由本地服务代理下载（浏览器没挂梯子也能看见），第一次搜会慢一点点。

界面后端是 `app/server.py`（纯标准库），它只是调用 `studio.py` 的子命令。
不需要装任何新依赖。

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
`https://storage.coverr.co/` 下的媒体地址。列表结果没有文件大小时界面会显示“大小未知”。

中文意象 → 英文搜索词见 `tools/keywords_zh_en.json`。

下载完**必须规整**（素材常给 4K，直接渲染又慢又容易 OOM）：

```bash
python tools/normalize_clips.py                 # 两个源都处理
python tools/normalize_clips.py --provider coverr
```

统一转成 1920×1080 / 30fps / 无音轨 / faststart，分别输出到
`public/assets/pixabay/1080/` 和 `public/assets/coverr/1080/`，
episode JSON 里引用对应子目录。

GitHub Actions 需要两个仓库 Secret：`PIXABAY_KEY`、`COVERR_KEY`。
没有 Coverr 场景时可以不配 `COVERR_KEY`，下载步骤会自动跳过。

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

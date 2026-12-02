# 干净插画 + 动效（Remotion）独立功能

这是一个独立开发的 Remotion 功能，用来把故事拆成统一风格的插画分镜，再生成带克制镜头运动、文字入场节奏和进度线的横屏成片。

开发过程中没有改动 `D:\Gongxiang\claude-projects\sermon-video`。所有代码都来自该项目的 Git `HEAD` 快照，适合最后手工合并。

## 成品形态

- `1920×1080`，`30fps`
- 无音轨，方便后期配音
- 默认编辑插画风，另有纸雕、极简线面、现代水粉
- 四套色彩方案：晨光陶土、鼠尾草、晴空蓝、陶土红
- 5 种镜头：缓缓推进、向左横移、向右横移、向上抬镜、轻微浮动
- 没有插画时使用干净的几何动态占位，不会退回手绘日记风

## 独立文件

复制这些目录/文件即可：

```text
features/clean_illustration_motion/
src/illustrated/
illustrated_stories/example-lantern-path.json
```

运行时还会自动创建：

```text
public/assets/illustrated/<slug>/
out/illustrated/videos/
out/illustrated/previews/
out/illustrated/resolved/
```

## 宿主改动

需要给现有 Python 本地服务加一段转发，并在 Remotion 根组件注册新 composition。

### 1. `app/server.py`

增加路由器：

```python
def _illustrated_router():
    root = str(ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    from features.clean_illustration_motion import router

    return router
```

在 `do_GET` 最前面转发：

```python
if (
    path == "/illustrated"
    or path.startswith("/illustrated/")
    or path.startswith("/api/illustrated")
):
    if _illustrated_router().handle_get(self, path):
        return
```

在 `do_PUT` 和 `do_POST` 最前面分别转发 `handle_put` 与 `handle_post`。完整改动可直接看 `clean-illustration-motion.patch`。

### 2. `src/Root.tsx`

导入：

```tsx
import {IllustratedVideo} from './illustrated/IllustratedVideo';
import {ILLUSTRATED_INTRO_FRAMES} from './illustrated/types';
import type {IllustratedVideoProps} from './illustrated/types';
```

注册 `IllustratedVideo` composition，使用 `1920×1080`、`30fps`，时长按片头和所有分镜自动计算。完整示例在补丁里。

### 3. 工作台入口

`app/static/index.html` 增加：

```html
<a class="story-link" href="/illustrated">插画动效成片</a>
```

`.story-link` 样式在 `app/static/style.css`。

## 合并两个新功能时

如果 `story-to-handdrawn-video` 和本功能都要合并：

- 两个功能各有一个 `story-link` 入口，可以同时保留：

```html
<a class="story-link" href="/story">故事手绘成片</a>
<a class="story-link" href="/illustrated">插画动效成片</a>
```

- 两个补丁都可能在同一位置附近注册 Remotion composition，按补丁失败时的上下文手工保留两边代码即可。
- 两个功能的数据目录、Kaggle kernel、Remotion composition 都是独立的，不会互相覆盖。

## Kaggle 出图

本功能使用独立 kernel：

```text
selieyi/sermon-clean-illustration
```

不会写入讲道页原有的 `kaggle/imagegen/prompts.json`。

如果你的 Kaggle 用户名不是 `selieyi`，合并后修改
`features/clean_illustration_motion/kaggle/kernel-metadata.json` 里的 `id`，
或设置环境变量：

```text
ILLUSTRATED_KAGGLE_KERNEL=你的用户名/sermon-clean-illustration
```

## 接口

```text
GET  /illustrated
GET  /api/illustrated/list
GET  /api/illustrated/meta
GET  /api/illustrated/<slug>
PUT  /api/illustrated/<slug>
POST /api/illustrated/plan
POST /api/illustrated/<slug>/generate
POST /api/illustrated/<slug>/sync
POST /api/illustrated/<slug>/preview
POST /api/illustrated/<slug>/render
GET  /api/illustrated/job/<id>
```

## 本地检查

已在独立快照通过：

- Python `compileall`
- TypeScript `tsc --noEmit`
- JavaScript `node --check`
- HTTP API 冒烟测试
- Playwright 页面加载与自动保存测试
- Remotion 静帧渲染
- Remotion 960×540、30 秒测试成片编码

真实 Kaggle 出图未在本次验证中执行，避免消耗 GPU 配额。

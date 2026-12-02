# 故事手绘成片

这是一个与讲道编辑器隔离的新功能模块：

- 输入一篇故事；
- 本地拆成 3–12 个连续分镜；
- 为每一幕生成可编辑的手绘图提示词；
- 复用项目现有的 Kaggle SDXL kernel 出图；
- 用独立的 `StoryVideo` Remotion 合成器渲染成手绘故事片。

## 使用

1. 用原来的 `启动.bat` 启动工作台。
2. 点顶部「✎ 故事手绘成片」，或直接打开 `http://127.0.0.1:8975/story`。
3. 写故事，点「拆分为分镜」。
4. 检查每一幕的文字和画面提示词。提示词改成英文，Kaggle 出图通常更稳。
5. 点「生成手绘图」，等待 Kaggle 完成并把图片接回故事。
6. 点「预览静帧」检查画风，再点「渲染手绘视频」。

成片位置：

```text
out/story/videos/<slug>.mp4
```

手绘图位置：

```text
public/assets/story/<slug>/scene_001.png
public/assets/story/<slug>/scene_002.png
...
```

故事数据：

```text
stories/<slug>.json
```

## 设计边界

这个功能没有改写现有 `app/static/app.js`、`app/static/index.html` 的编辑逻辑，也没有接入
`episodes/`。主项目只需要把 `/story` 和 `/api/story/*` 转给
`features.story_to_handdrawn.router`，并在 Remotion Root 注册 `StoryVideo`。

因此它可以和「讲道视频」编辑器并行开发，合并时的冲突面很小。

## 当前实现

- 故事拆分：纯本地、确定性拆分，不依赖大模型 API。
- 画面提示词：自动附带所选画风，仍可在每一幕单独修改。
- 出图：继续使用 `selieyi/sermon-imagegen` kernel，可通过环境变量
  `STORY_KAGGLE_KERNEL` 覆盖。
- 渲染：`StoryVideo` 固定使用 1920×1080 / 30fps；首版单并发，优先避免和另一个 AI 抢内存。
- 没有图片时：使用程序化纸上素描占位画面，仍可预览和渲染。
- 当前不含配音和字幕文件；后续可以沿 `narration` 字段继续接 TTS。

## 注意

Kaggle kernel 的 `prompts.json` 是共享的。生成手绘图时不要同时在旧「生成图片」页提交
另一个 Kaggle 任务，否则两边会互相覆盖提示词。页面会在点击生成前提醒一次。

## 调试命令

正常使用不需要命令行。排查问题时可用：

```bash
python features/story_to_handdrawn/cli.py plan story.txt --title "标题" --scenes 6
python features/story_to_handdrawn/cli.py images <slug>
python features/story_to_handdrawn/cli.py preview <slug>
python features/story_to_handdrawn/cli.py render <slug>
```

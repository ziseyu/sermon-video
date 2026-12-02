# Pexels 素材源说明

## 为什么不用官方 API

Pexels 已暂停发放新 API key，官方接口走不通。它的搜索页在 Cloudflare 挑战之后，
普通 HTTP 客户端一律 403；但**媒体 CDN（`videos.pexels.com` / `images.pexels.com`）
不受保护**，可以直连下载。

所以 `fetch_pexels.py` 的流程是：

```
真实浏览器渲染搜索页  →  读 <script id="__NEXT_DATA__"> 里的 JSON  →  从 CDN 直下文件
```

浏览器优先用本机已装的 **CloakBrowser**（免费档 1 个并发会话，脚本内串行并加锁）；
没有就退回 **Playwright + 本机 Chrome**（必须带窗口，无头会被拦）。

## 授权与署名

- 素材适用 **Pexels License**：可免费商用、可修改、**不强制署名**。
- 但仍建议在视频简介里写一句来源，例如「素材来自 Pexels」。
- 官方说明：<https://www.pexels.com/license/>

## 合规提醒

- **抓取搜索网页本身与 Pexels 的服务条款有冲突**。本项目仅用于个人低频取景，
  不要做成对外服务，不要用登录账号去抓。
- 单关键词搜索结果上限 10,000 条；想覆盖更多只能换关键词。
- 每次搜索间隔 1.5 秒以上，别把对方打满。

## 目录与文件

```
public/assets/pexels/<slug>__<id>.mp4      原始下载
public/assets/pexels/1080/<同名>.mp4       转码后的 1920×1080/30fps/无音轨
public/assets/pexels/manifest.json         记录 id / 页面 / 作者 / license
```

manifest 主要字段：

```json
{
  "id": 34321791,
  "slug": "beautiful-cumulus-clouds-in-blue-sky",
  "title": "Beautiful Cumulus Clouds in Blue Sky",
  "kind": "video",
  "width": 1920, "height": 1080, "duration": 10, "fps": 24,
  "photographer": "Larkkid Dung",
  "page": "https://www.pexels.com/video/beautiful-cumulus-clouds-in-blue-sky-34321791/",
  "file": "clouds_sky__34321791.mp4",
  "license": "Pexels"
}
```

## 常用命令

```bash
python tools/fetch_pexels.py "clouds sky" -n 2            # 下载
python tools/fetch_pexels.py "cat" --dry-run              # 只看直链
python tools/fetch_pexels.py --episode episodes/x.json -n 2
python tools/normalize_clips.py --provider pexels         # 转 1080p
```

## episode 写法

```json
{
  "kind": "video",
  "provider": "pexels",
  "query": "clouds sky",
  "src": "assets/pexels/1080/clouds_sky__34321791.mp4"
}
```

`provider` 省略时按 Pixabay 处理；`resolve_assets.py` 会按 provider 只从对应 manifest 取。

## 限制

- **云端渲染不自动抓 Pexels**：GitHub Actions 里没有 CloakBrowser，也不该在 CI 跑浏览器抓站。
  需要 Pexels 背景的片子，在本机先把素材下好并转码，再提交渲染。
- 免费档只有 1 个浏览器会话，工作台里别同时点两次 Pexels 搜索。

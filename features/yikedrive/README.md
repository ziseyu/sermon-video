# 一刻相册网盘（yikedrive）

把百度「一刻相册」当成个人素材网盘：浏览相册、预览视频、下载到你自己的机器，
再放进 `public/assets/` 给讲道视频当背景。

从另一个 AI 的开发目录原样搬进来，只做了一处改动：`main()` 之外多了
`start_background(port)`，好让 `app/server.py` 在后台线程里一起拉起来。

## 启动

不用单独启动。双击项目的 `启动.bat`，工作台起来时会顺手在 **8777** 端口
拉起这个网盘，首页右上角有「☁ 一刻相册」入口。

独立跑也可以：

```bash
python features/yikedrive/app.py
# 换端口
YIKE_PORT=8778 python features/yikedrive/app.py
```

## 登录

`session.json` 存百度 Cookie（`cookie` / `bdstoken` / `uk` / `bduss`），
**已在 .gitignore 里，不要提交**。

首次使用或 Cookie 过期时，在页面点「切换账号」，从浏览器复制完整 Cookie 贴进去，
程序会自己抓取 `bdstoken` 并写回 `session.json`。

## 能力

| 功能 | 说明 |
|---|---|
| 浏览相册 / 目录 | 左侧列表，支持分页读取 |
| 搜索文件名 | 全盘或当前目录内搜索 |
| 预览视频 | `/api/stream` 边下边播 |
| 下载 | `/api/download` 直接落盘 |
| 上传 | 分片上传（4MB 一片）；选了相册会用 `album/v1/addfile` 真正放进去 |
| 删除 / 新建分类 | 均有接口；删除和上传完成会通知工作台更新 `archive.json` |
| 缩略图缓存 | `cache/` 下自建缓存，可一键清理；上传后自动回填封面，没生成时用视频首帧兜底 |

## 依赖

- `requests`（其余都是标准库）
- 网络能访问 `photo.baidu.com`；走代理时给 Python 设 `HTTPS_PROXY`

## 注意

- 这是**个人账号工具**，Cookie 等同于账号权限，别外传、别提交。
- 接口是非官方的网页端接口，百度改版可能失效；失效时先看 `/api/status` 是否还
  `logged_in`，再重新粘贴 Cookie。

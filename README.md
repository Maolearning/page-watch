### `README.md`

```markdown
# Page Watch (`pw`)

> Zero-browser webpage notice & update monitor with an interactive terminal menu (`pw`) and webhook push support.  
> 无需常开浏览器网页的网页通知变动监控工具，提供交互式终端菜单（`pw`）与 Webhook 推送。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)
[![Platform: Linux systemd](https://img.shields.io/badge/Platform-Linux%20%7C%20systemd-orange.svg)](https://systemd.io/)

---

## Why Page Watch? / 为什么使用？

Browser extensions that check pages require keeping a browser tab open, while polling directly from a phone can be delayed by background power limits. **Page Watch** runs continuously on a Linux VPS via `systemd`, tracks content changes without requiring an RSS feed, and sends structured JSON payloads to your webhook (such as your own backend or Android app notification bridge).

依赖浏览器插件需要保持网页常开，而手机端后台定时抓取容易受系统省电策略限制。**Page Watch** 通过 `systemd` 在 Linux VPS 上常驻检测无 RSS 通知页，发现变动后将结构化 JSON 推送到你的 Webhook（例如自建后端或安卓 App 通知服务）。

---

## Quick Install / 一键安装

> **Note:** This repository must be **Public** so `curl` can fetch the installer and scripts directly without authentication.  
> **注意：** 仓库需设为 **公开（Public）**，`curl` 才能免鉴权直接下载安装脚本与代码。

Run on your Linux VPS (replace `YOUR_USER/page-watch` with your repository path):

```bash
curl -fsSL [https://raw.githubusercontent.com/YOUR_USER/page-watch/main/install.sh](https://raw.githubusercontent.com/YOUR_USER/page-watch/main/install.sh) | bash

```

---

## Interactive Menu (`pw`) / 傻瓜式终端菜单

After installation, run `pw` anywhere in the terminal to open the interactive control panel—no manual config editing required:

安装完成后，在终端任意目录输入 `pw` 即可打开交互式菜单，按数字选择即可完成配置与启停，无需手动改文件：

```text
=============================================
        网页通知监控工具 (Page Watch)
=============================================
  监控网址 : 未设置
  推送地址 : 未设置
  检测间隔 : 600 秒
  提取规则 : 自动提取正文
  服务状态 : 已停止 (inactive)
---------------------------------------------
  1. 设定监控网址与检测间隔
  2. 设定推送回调地址 (Webhook)
  3. 设定提取规则 (CSS 选择器，可选)
  4. 启动 / 重启 后台监控服务
  5. 停止 后台监控服务
  6. 查看实时检测日志 (Ctrl+C 退出日志)
  7. 立即测试抓取一次
  0. 退出菜单
=============================================

```

### Recommended Workflow / 推荐操作步骤

1. Run `pw` and choose **`1`** to set the target notice URL and check interval (recommended: `300`–`1800` seconds).
输入 `pw`，选 **`1`** 填入目标通知网页地址与检测间隔（建议 `300`～`1800` 秒）。
2. Choose **`2`** to set your Webhook URL (optional; leave blank to log locally only).
选 **`2`** 填入 Webhook 推送地址（可选；留空则仅输出本地日志）。
3. Choose **`7`** to run a single fetch test and verify that target notices are extracted cleanly.
选 **`7`** 执行一次抓取测试，确认能正常提取目标通知内容。
4. Choose **`4`** to start and enable the background `systemd` service.
选 **`4`** 启动并启用 `systemd` 后台常驻服务。

---

## Webhook Payload / 推送数据结构

When new items are detected, `Page Watch` sends a `POST` request with JSON to `webhook_url`:

检测到新条目时，会向 `webhook_url` 发送如下结构的 JSON `POST` 请求：

```json
{
  "time": "2026-12-05 10:00:00",
  "count": 1,
  "items": [
    {
      "id": "9f86d081884c7d65",
      "title": "Example Notice Title",
      "url": "[https://example.com/notices/1](https://example.com/notices/1)"
    }
  ]
}

```

---

## Practical Notes / 使用说明

* **Anti-scraping & rate limits / 反爬与频率：** Start with moderate intervals (`600s`+) and random jitter to reduce risk of `403` / `429` or CAPTCHA challenges.
建议从较温和的间隔（如 `600` 秒以上）配合随机抖动起步，降低触发 `403`、`429` 或验证码拦截的概率。
* **Dynamic / SPA pages / 前端动态渲染页：** If static HTML lacks notice items, inspect the page's XHR/JSON API or adjust the CSS selector in menu option **`3`**.
若静态 HTML 中没有目标通知内容，可在浏览器开发者工具中查看后台接口，或在菜单 **`3`** 中指定更精准的 CSS 选择器。
* **Data files / 运行目录：** Configuration (`config.json`) and snapshot state (`state.json`) are stored under `/opt/page-watch`.
配置文件 `config.json` 与历史快照 `state.json` 保存在 `/opt/page-watch` 目录中。

---

## Repository Structure / 目录结构

```text
.
├── install.sh          # One-line installer & `pw` command setup / 一键安装脚本与 `pw` 命令注册
├── menu.py             # Interactive CLI menu + daemon watcher / 交互菜单与后台检测主程序
├── page-watch.service  # systemd unit definition / systemd 后台服务配置
└── README.md           # Bilingual documentation / 中英文说明文档

```

## License / 开源协议

MIT License

```

```

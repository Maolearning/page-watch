# Page Watch

一套自托管在 VPS 上的网页通知增量监控与 WebSocket 主动推送系统，无需在服务端常驻浏览器，配合 `pw` 交互菜单完成配置、服务守护、Nginx 反向代理与一键更新。

## 架构概览

系统采用双服务分离设计，避免网页抓取阻塞客户端推送连接：

- **`page-watch.service`（定时增量检测服务）**：按设定的间隔与随机抖动抓取目标网页，提取条目并生成唯一标识，与本地 `state.json` 比对后仅将新增/变动条目通过 Webhook 推给推送网关。
- **`page-watch-ws.service`（WebSocket 推送网关）**：监听本地 `127.0.0.1:8765`，接收带 Token 的 `POST /webhook` 事件，写入历史记录缓存（`push_history.json`），并通过 `/ws` 向已连接客户端实时广播；支持 `/health` 健康检查与 `/api/history` 历史查询。
- **`pw`（交互式管理菜单）**：在终端中管理监控网址、检测间隔、Webhook 地址、密钥轮换、CSS 选择器、双服务启停、实时日志、单次抓取测试、Nginx 反代生成及仓库更新。

## 仓库目录结构

```text
.
├── install.sh                       # 一键安装与增量更新脚本
├── menu.py                          # 交互菜单（pw）与增量抓取守护逻辑
├── ws_server.py                     # FastAPI + WebSocket 推送网关
├── page-watch.service               # 网页监控 systemd 服务单元
├── page-watch-ws.service            # WebSocket 网关 systemd 服务单元
├── nginx/
│   └── page-watch-ws.conf.template  # Nginx WebSocket 反向代理模板
└── README.md
```

## 快速部署与更新

在 VPS 终端执行以下命令拉取并运行 `install.sh`（更新时会自动保留 `/opt/page-watch/config.json` 与 `state.json`）：

```bash
bash -c '
for u in \
  "https://gh-proxy.com/https://raw.githubusercontent.com/Maolearning/page-watch/main/install.sh" \
  "https://github.akams.cn/https://raw.githubusercontent.com/Maolearning/page-watch/main/install.sh" \
  "https://ghproxy.homeboyc.cn/https://raw.githubusercontent.com/Maolearning/page-watch/main/install.sh" \
  "https://ghproxy.net/https://raw.githubusercontent.com/Maolearning/page-watch/main/install.sh" \
  "https://raw.githubusercontent.com/Maolearning/page-watch/main/install.sh"; do
  echo "尝试拉取安装脚本: $u"
  if curl -fsSL --connect-timeout 8 --max-time 25 "$u" -o /tmp/pw_install.sh; then
    bash /tmp/pw_install.sh
    exit 0
  fi
done
echo "所有地址均拉取失败，请检查网络或更换可用代理前缀" >&2
exit 1
'
```

安装完成后，直接在终端输入 `pw` 即可打开交互菜单。

## 域名反代与 WSS 配置

1. **DNS 解析**：在域名管理面板中添加一条指向 VPS 公网 IP 的 `A` 记录，申请证书阶段建议保持“仅 DNS”。
2. **防火墙放行**：确保 VPS 防火墙/安全组放行 `80` 和 `443` 端口；`ws_server.py` 默认绑定 `127.0.0.1:8765`，由 Nginx 统一对外提供 HTTPS/WSS 入口。
3. **应用 Nginx 配置**：在 `pw` 菜单中选择对应选项填入域名并生成 `/etc/nginx/conf.d/page-watch-ws.conf`，自动完成 `nginx -t` 校验与重载。
4. **签发 HTTPS 证书**：安装并使用 Certbot 为域名配置 TLS 证书，之后客户端即可通过 `wss://<你的域名>/ws?token=<WS鉴权码>` 连接。

## 客户端接入说明

- **健康检查**：`GET https://<你的域名>/health`
- **历史记录**：`GET https://<你的域名>/api/history?token=<WS鉴权码>`
- **实时推送连接**：`WS/WSS https://<你的域名>/ws?token=<WS鉴权码>`（发送 `ping` 可收到 `pong` 心跳响应）
- **推送事件格式**：当检测到新条目时，网关会向已连接的客户端广播 JSON 消息，结构包含 `type`、`received_at`、`time`、`count` 与 `items`（每项含 `id`、`title`、`url`）。

import hashlib
import json
import os
import random
import secrets
import subprocess
import sys
import time
from datetime import datetime
from typing import Dict, List

import requests
from bs4 import BeautifulSoup

BASE_DIR = "/opt/page-watch"
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
STATE_PATH = os.path.join(BASE_DIR, "state.json")
NGINX_TEMPLATE_PATH = os.path.join(BASE_DIR, "nginx", "page-watch-ws.conf.template")
NGINX_TARGET_PATH = "/etc/nginx/conf.d/page-watch-ws.conf"
WATCH_SERVICE = "page-watch.service"
WS_SERVICE = "page-watch-ws.service"
INSTALL_SCRIPT_PATH = "/opt/page-watch/install.sh"

DEFAULT_CONFIG = {
    "url": "",
    "interval_seconds": 600,
    "jitter_seconds": 30,
    "selector": "",
    "webhook_url": "http://127.0.0.1:8765/webhook",
    "webhook_token": "",
    "ws_token": "",
    "ws_host": "127.0.0.1",
    "ws_port": 8765,
    "domain": "",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def ensure_dirs() -> None:
    os.makedirs(BASE_DIR, exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        cfg = DEFAULT_CONFIG.copy()
        cfg["webhook_token"] = secrets.token_hex(16)
        cfg["ws_token"] = secrets.token_hex(16)
        save_config(cfg)


def load_config() -> dict:
    ensure_dirs()
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    merged = DEFAULT_CONFIG.copy()
    merged.update(data)
    changed = False
    if not merged.get("webhook_token"):
        merged["webhook_token"] = secrets.token_hex(16)
        changed = True
    if not merged.get("ws_token"):
        merged["ws_token"] = secrets.token_hex(16)
        changed = True
    if changed:
        save_config(merged)
    return merged


def save_config(cfg: dict) -> None:
    os.makedirs(BASE_DIR, exist_ok=True)
    tmp = f"{CONFIG_PATH}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def fetch_html(url: str) -> str:
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    return resp.text


def parse_items(html: str, url: str, selector: str) -> List[Dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    items: List[Dict[str, str]] = []

    if selector:
        for node in soup.select(selector):
            title = " ".join(node.get_text(" ", strip=True).split())
            link = node.find("a", href=True)
            href = link["href"].strip() if link else url
            if title:
                item_id = hashlib.sha256(f"{title}|{href}".encode("utf-8")).hexdigest()[:16]
                items.append({"id": item_id, "title": title, "url": href})
        return items

    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside"]):
        tag.decompose()

    for line in soup.get_text("\n").splitlines():
        clean = " ".join(line.split())
        if len(clean) >= 4:
            item_id = hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]
            items.append({"id": item_id, "title": clean, "url": url})

    return items


def load_seen_items() -> List[Dict[str, str]]:
    if not os.path.exists(STATE_PATH):
        return []
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f).get("seen_items", [])
    except Exception:
        return []


def save_seen_items(items: List[Dict[str, str]]) -> None:
    tmp = f"{STATE_PATH}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"seen_items": items[:200]}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_PATH)


def send_webhook(cfg: dict, new_items: List[Dict[str, str]]) -> None:
    webhook_url = str(cfg.get("webhook_url", "")).strip()
    if not webhook_url:
        return
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    headers = {"Content-Type": "application/json"}
    token = str(cfg.get("webhook_token", "")).strip()
    if token:
        headers["X-Watch-Token"] = token
    try:
        resp = requests.post(
            webhook_url,
            json={"time": now, "count": len(new_items), "items": new_items},
            headers=headers,
            timeout=10,
        )
        resp.raise_for_status()
    except Exception as e:
        print(f"[{now}] Webhook 推送失败: {e}", flush=True)


def check_once(cfg: dict, verbose_empty: bool = True) -> None:
    url = str(cfg.get("url", "")).strip()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not url:
        if verbose_empty:
            print(f"[{now}] 尚未设定监控网址，请先在菜单中选择 1 进行设置。", flush=True)
        return

    selector = str(cfg.get("selector", "")).strip()

    try:
        html = fetch_html(url)
        current = parse_items(html, url, selector)
        seen = load_seen_items()
        seen_ids = {x["id"] for x in seen}

        if not seen_ids:
            save_seen_items(current)
            print(f"[{now}] 已建立初始基准（共 {len(current)} 条）", flush=True)
        else:
            diff = [x for x in current if x["id"] not in seen_ids]
            if diff:
                print(f"[{now}] 发现 {len(diff)} 条新变动：", flush=True)
                for item in diff:
                    print(f"  - {item['title']} ({item['url']})", flush=True)
                send_webhook(cfg, diff)
                merged = {x["id"]: x for x in (diff + seen)}
                save_seen_items(list(merged.values()))
            else:
                print(f"[{now}] 无变动（当前提取 {len(current)} 条）", flush=True)
    except Exception as e:
        print(f"[{now}] 检测失败: {e}", flush=True)


def daemon_loop() -> None:
    while True:
        cfg = load_config()
        check_once(cfg, verbose_empty=True)
        interval = max(15, int(cfg.get("interval_seconds", 600)))
        jitter = max(0, int(cfg.get("jitter_seconds", 30)))
        time.sleep(interval + random.uniform(0, jitter))


def get_service_status(service_name: str) -> str:
    res = subprocess.run(
        ["systemctl", "is-active", service_name],
        capture_output=True,
        text=True,
    )
    status = res.stdout.strip()
    if status == "active":
        return "运行中 (active)"
    if status == "inactive":
        return "已停止 (inactive)"
    return status or "未知"


def apply_nginx_proxy(cfg: dict) -> None:
    domain = str(cfg.get("domain", "")).strip()
    if not domain:
        print("请先在菜单中设置反代域名（如 pw-ws.example.com）。")
        return
    if not os.path.exists(NGINX_TEMPLATE_PATH):
        print(f"未找到 Nginx 模板文件: {NGINX_TEMPLATE_PATH}")
        return

    port = int(cfg.get("ws_port", 8765))
    with open(NGINX_TEMPLATE_PATH, "r", encoding="utf-8") as f:
        tpl = f.read()

    rendered = tpl.replace("__DOMAIN__", domain).replace("__WS_PORT__", str(port))
    os.makedirs(os.path.dirname(NGINX_TARGET_PATH), exist_ok=True)
    tmp = f"{NGINX_TARGET_PATH}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(rendered)
    os.replace(tmp, NGINX_TARGET_PATH)

    test_res = subprocess.run(["nginx", "-t"], capture_output=True, text=True)
    if test_res.returncode != 0:
        print("Nginx 配置语法校验失败：\n" + (test_res.stderr or test_res.stdout))
        return

    reload_res = subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, text=True)
    if reload_res.returncode == 0:
        print(f"Nginx 反代配置已写入并重载成功！域名: {domain} -> 127.0.0.1:{port}")
        print("如需开启 HTTPS/WSS，请确保 80/443 端口已放行并执行 certbot 配置证书。")
    else:
        print("Nginx 重载失败：\n" + (reload_res.stderr or reload_res.stdout))


def pause() -> None:
    input("\n按回车键返回菜单...")


def interactive_menu() -> None:
    while True:
        cfg = load_config()
        os.system("clear")
        url_display = cfg["url"] if cfg["url"] else "未设置"
        hook_display = cfg["webhook_url"] if cfg["webhook_url"] else "未设置"
        sel_display = cfg["selector"] if cfg["selector"] else "自动提取正文"
        domain_display = cfg["domain"] if cfg["domain"] else "未设置"

        print("=" * 52)
        print("          网页通知监控与推送面板 (Page Watch)")
        print("=" * 52)
        print(f"  监控网址   : {url_display}")
        print(f"  推送地址   : {hook_display}")
        print(f"  检测间隔   : {cfg['interval_seconds']} 秒")
        print(f"  提取规则   : {sel_display}")
        print(f"  反代域名   : {domain_display}")
        print(f"  WS 监听    : {cfg['ws_host']}:{cfg['ws_port']} (/ws)")
        print(f"  WS 鉴权码  : {cfg['ws_token']}")
        print(f"  检测服务   : {get_service_status(WATCH_SERVICE)}")
        print(f"  推送服务   : {get_service_status(WS_SERVICE)}")
        print("-" * 52)
        print("  1. 设定监控网址与检测间隔")
        print("  2. 设定推送回调地址 (Webhook) 与重置密钥")
        print("  3. 设定提取规则 (CSS 选择器，可选)")
        print("  4. 启动 / 重启 监控与推送双服务")
        print("  5. 停止 监控与推送双服务")
        print("  6. 查看实时检测/推送日志 (Ctrl+C 返回)")
        print("  7. 立即测试抓取一次")
        print("  8. 设定反代域名并应用 Nginx 配置")
        print("  9. 从 GitHub 更新仓库脚本并重启服务")
        print("  0. 退出菜单")
        print("=" * 52)

        choice = input("请输入选项 [0-9]: ").strip()

        if choice == "1":
            new_url = input("请输入要监控的完整网址 (https://...): ").strip()
            if new_url:
                cfg["url"] = new_url
            sec_raw = input(f"请输入检测间隔秒数 [当前 {cfg['interval_seconds']}，建议 300~1800]: ").strip()
            if sec_raw.isdigit() and int(sec_raw) >= 15:
                cfg["interval_seconds"] = int(sec_raw)
            save_config(cfg)
            print("已保存！如需生效，请在菜单选 4 重启服务。")
            pause()

        elif choice == "2":
            print(f"当前 Webhook 地址: {cfg['webhook_url']}")
            hook = input("输入新的推送接口地址（直接回车保留当前）: ").strip()
            if hook:
                cfg["webhook_url"] = hook
            rotate = input("是否重新生成 Webhook/WS 安全密钥？[y/N]: ").strip().lower()
            if rotate == "y":
                cfg["webhook_token"] = secrets.token_hex(16)
                cfg["ws_token"] = secrets.token_hex(16)
                print("已生成新的安全密钥！")
            save_config(cfg)
            print("配置已保存！")
            pause()

        elif choice == "3":
            print("留空则自动清洗页面提取正文；如只想盯某块列表，可填 CSS 选择器（如 ul.notice-list li）。")
            sel = input("请输入 CSS 选择器: ").strip()
            cfg["selector"] = sel
            save_config(cfg)
            print("已保存提取规则！")
            pause()

        elif choice == "4":
            if not cfg["url"]:
                print("请先选 1 设定监控网址，再启动服务！")
            else:
                subprocess.run(["systemctl", "enable", WS_SERVICE], check=False)
                subprocess.run(["systemctl", "restart", WS_SERVICE], check=False)
                subprocess.run(["systemctl", "enable", WATCH_SERVICE], check=False)
                subprocess.run(["systemctl", "restart", WATCH_SERVICE], check=False)
                print("监控与推送双服务已启动/重启！")
            pause()

        elif choice == "5":
            subprocess.run(["systemctl", "stop", WATCH_SERVICE], check=False)
            subprocess.run(["systemctl", "stop", WS_SERVICE], check=False)
            print("监控与推送双服务已停止。")
            pause()

        elif choice == "6":
            print("正在输出实时日志，按 Ctrl+C 返回菜单...\n")
            try:
                subprocess.run(
                    ["journalctl", "-u", WATCH_SERVICE, "-u", WS_SERVICE, "-n", "30", "-f"],
                    check=False,
                )
            except KeyboardInterrupt:
                pass

        elif choice == "7":
            print("正在执行单次抓取测试...\n")
            check_once(cfg, verbose_empty=True)
            pause()

        elif choice == "8":
            new_domain = input(f"请输入反代子域名 [当前 {domain_display}]: ").strip()
            if new_domain:
                cfg["domain"] = new_domain
                save_config(cfg)
            apply_nginx_proxy(cfg)
            pause()

        elif choice == "9":
            if os.path.exists(INSTALL_SCRIPT_PATH):
                print("正在执行更新脚本...\n")
                subprocess.run(["bash", INSTALL_SCRIPT_PATH], check=False)
            else:
                print("未找到本地更新脚本，请重新运行安装命令拉取最新 install.sh。")
            pause()

        elif choice == "0":
            break


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--daemon":
        daemon_loop()
    else:
        interactive_menu()

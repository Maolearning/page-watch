#!/usr/bin/env bash
set -e

REPO_PATH="Maolearning/page-watch/main"
RAW_URL="https://raw.githubusercontent.com/${REPO_PATH}"
INSTALL_DIR="/opt/page-watch"
PIP_MIRROR="https://pypi.tuna.tsinghua.edu.cn/simple"

GH_PROXIES=(
  "https://gh-proxy.com/"
  "https://github.akams.cn/"
  "https://ghproxy.homeboyc.cn/"
  "https://ghproxy.net/"
  ""
)

download_file() {
  local remote_path="$1"
  local local_path="$2"
  local target_url="${RAW_URL}/${remote_path}"

  for prefix in "${GH_PROXIES[@]}"; do
    local url
    if [ -n "$prefix" ]; then
      url="${prefix}${target_url}"
    else
      url="${target_url}"
    fi
    echo "尝试拉取: $url"
    if curl -fsSL --connect-timeout 8 --max-time 25 "$url" -o "$local_path"; then
      echo "下载成功: ${remote_path}"
      return 0
    fi
  done

  echo "下载失败: ${remote_path}" >&2
  return 1
}

apt-get update -y >/dev/null
apt-get install -y python3 python3-venv python3-pip curl nginx >/dev/null

mkdir -p "$INSTALL_DIR" "$INSTALL_DIR/nginx"
download_file "install.sh" "$INSTALL_DIR/install.sh"
download_file "menu.py" "$INSTALL_DIR/menu.py"
download_file "ws_server.py" "$INSTALL_DIR/ws_server.py"
download_file "nginx/page-watch-ws.conf.template" "$INSTALL_DIR/nginx/page-watch-ws.conf.template"
download_file "page-watch.service" "/etc/systemd/system/page-watch.service"
download_file "page-watch-ws.service" "/etc/systemd/system/page-watch-ws.service"

chmod +x "$INSTALL_DIR/install.sh"

python3 -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/pip" install --upgrade pip -i "$PIP_MIRROR" >/dev/null
"$INSTALL_DIR/.venv/bin/pip" install -i "$PIP_MIRROR" requests beautifulsoup4 fastapi uvicorn websockets >/dev/null

cat <<'EOF' > /usr/local/bin/pw
#!/usr/bin/env bash
exec /opt/page-watch/.venv/bin/python /opt/page-watch/menu.py "$@"
EOF
chmod +x /usr/local/bin/pw

systemctl daemon-reload
systemctl enable page-watch.service >/dev/null 2>&1 || true
systemctl enable page-watch-ws.service >/dev/null 2>&1 || true
systemctl enable nginx >/dev/null 2>&1 || true

if systemctl is-active --quiet page-watch-ws.service; then
  systemctl restart page-watch-ws.service
fi
if systemctl is-active --quiet page-watch.service; then
  systemctl restart page-watch.service
fi

echo ""
echo "安装/更新完成！直接输入 pw 即可进入管理菜单："
echo "  pw"
echo ""

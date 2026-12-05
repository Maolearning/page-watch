#!/usr/bin/env bash
set -e

REPO_RAW="https://raw.githubusercontent.com/你的用户名/page-watch/main"
INSTALL_DIR="/opt/page-watch"

apt-get update -y >/dev/null
apt-get install -y python3 python3-venv python3-pip curl >/dev/null

mkdir -p "$INSTALL_DIR"
curl -fsSL "$REPO_RAW/menu.py" -o "$INSTALL_DIR/menu.py"
curl -fsSL "$REPO_RAW/page-watch.service" -o "/etc/systemd/system/page-watch.service"

python3 -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
"$INSTALL_DIR/.venv/bin/pip" install requests beautifulsoup4 >/dev/null

cat <<'EOF' > /usr/local/bin/pw
#!/usr/bin/env bash
exec /opt/page-watch/.venv/bin/python /opt/page-watch/menu.py "$@"
EOF
chmod +x /usr/local/bin/pw

systemctl daemon-reload
systemctl enable page-watch.service >/dev/null 2>&1 || true

echo ""
echo "安装完成！现在直接输入命令即可打开设置菜单："
echo "  pw"
echo ""

#!/usr/bin/env bash
set -e
ARCH=$(uname -m)
case "$ARCH" in
  x86_64|amd64) BIN="cloudflared-linux-amd64" ;;
  i386|i686) BIN="cloudflared-linux-386" ;;
  aarch64|arm64) BIN="cloudflared-linux-arm64" ;;
  armv7l|armhf) BIN="cloudflared-linux-arm" ;;
  *) echo "Неподдерживаемая архитектура: $ARCH"; exit 1 ;;
esac
rm -f /tmp/cloudflared
curl -fL "https://github.com/cloudflare/cloudflared/releases/latest/download/$BIN" -o /tmp/cloudflared
sudo install -m 0755 /tmp/cloudflared /usr/local/bin/cloudflared
rm -f /tmp/cloudflared
cloudflared --version

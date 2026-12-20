#!/bin/bash
# 构建原生 macOS App（Intel x86_64）：dist/Agent2Bark.app
set -euo pipefail

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
APP_NAME="Agent2Bark"
APP_DIR="$ROOT/dist/$APP_NAME.app"
SWIFT_SRC="$ROOT/app/Agent2BarkApp.swift"
PYTHON=${AGENT_BARK_PYTHON:-/usr/bin/python3}

if ! command -v swiftc >/dev/null 2>&1; then
  echo "未找到 swiftc。请先安装 Xcode Command Line Tools：xcode-select --install" >&2
  exit 1
fi
if [ ! -f "$ROOT/app/icon/AppIcon.icns" ]; then
  echo "缺少 app/icon/AppIcon.icns，请先运行 app/make_icon.py（需要 Pillow）" >&2
  exit 1
fi
if [ ! -f "$ROOT/app/icon/MenuBarIcon.pdf" ]; then
  echo "缺少 app/icon/MenuBarIcon.pdf，请先运行 swift -module-cache-path .build/swift-module-cache app/make_menubar_pdf.swift" >&2
  exit 1
fi

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources/bin" "$APP_DIR/Contents/Resources/scripts"

echo "编译 SwiftUI App…"
swiftc -O -parse-as-library -target x86_64-apple-macos13.0 \
  -framework SwiftUI -framework AppKit \
  "$SWIFT_SRC" -o "$APP_DIR/Contents/MacOS/$APP_NAME"

echo "打包 Python 监控程序与脚本…"
cp -R "$ROOT/agent_bark_alert" "$APP_DIR/Contents/Resources/agent_bark_alert"
cp "$ROOT/bin/agent-bark-alert" "$APP_DIR/Contents/Resources/bin/agent-bark-alert"
cp "$ROOT/scripts/install.sh" "$ROOT/scripts/uninstall.sh" "$APP_DIR/Contents/Resources/scripts/"
cp "$ROOT/config/config.example.json" "$APP_DIR/Contents/Resources/config.example.json"
cp "$ROOT/app/icon/AppIcon.icns" "$APP_DIR/Contents/Resources/AppIcon.icns"
cp "$ROOT/app/icon/MenuBarIcon.png" "$APP_DIR/Contents/Resources/MenuBarIcon.png"
cp "$ROOT/app/icon/MenuBarIcon.pdf" "$APP_DIR/Contents/Resources/MenuBarIcon.pdf"
cp "$ROOT/app/assets/AvatarCircle.png" "$APP_DIR/Contents/Resources/AvatarCircle.png"
cp "$ROOT/app/assets/XLogoBlue.png" "$APP_DIR/Contents/Resources/XLogoBlue.png"
cp "$ROOT/app/assets/GitHubLogoBlue.png" "$APP_DIR/Contents/Resources/GitHubLogoBlue.png"
chmod +x "$APP_DIR/Contents/Resources/bin/agent-bark-alert"
chmod +x "$APP_DIR/Contents/Resources/scripts/install.sh"
chmod +x "$APP_DIR/Contents/Resources/scripts/uninstall.sh"

cat > "$APP_DIR/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>$APP_NAME</string>
  <key>CFBundleDisplayName</key>
  <string>Agent2Bark</string>
  <key>CFBundleExecutable</key>
  <string>$APP_NAME</string>
  <key>CFBundleIdentifier</key>
  <string>com.agentbark.alert.app</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>LSApplicationCategoryType</key>
  <string>public.app-category.utilities</string>
  <key>LSUIElement</key>
  <true/>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSPrincipalClass</key>
  <string>NSApplication</string>
</dict>
</plist>
EOF

# 本地构建使用 ad-hoc 签名，避免“已损坏”提示。
codesign --force --deep --sign - "$APP_DIR" >/dev/null 2>&1 || true

echo "构建完成：$APP_DIR"
echo "运行：open \"$APP_DIR\""

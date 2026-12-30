#!/usr/bin/env bash
# ============================================================================
# Scientific-Figure-Skills · 多 Agent 安装器 (install.sh)
# 用法: bash install.sh <agent> [--symlink]
# ============================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$REPO_DIR/skills"

usage() {
  cat <<'EOF'
Scientific-Figure-Skills 多 Agent 安装器

用法:
  bash install.sh <agent> [--symlink]

支持目标:
  trae         Trae / Trae CN        -> ~/.trae-cn/skills (或 ~/.trae/skills)
  claude       Claude Code           -> ~/.claude/skills
  codex        OpenAI Codex CLI      -> ~/.codex/skills ($CODEX_HOME)
  antigravity  Google Antigravity    -> ~/.gemini/antigravity/skills
  cursor       Cursor                -> ~/.agents/skills
  windsurf     Windsurf              -> ~/.agents/skills
  opencode     OpenCode              -> ~/.config/opencode/skills
  openclaw     OpenClaw / 桌面 Agent -> ~/.agents/skills
  generic      通用 agents-skills    -> ~/.agents/skills
  list         显示本帮助
EOF
}

if [ $# -lt 1 ] || [ "${1:-}" = "list" ] || [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  usage
  exit 0
fi

AGENT="$1"
USE_SYMLINK=0
[ "${2:-}" = "--symlink" ] && USE_SYMLINK=1

case "$AGENT" in
  trae)
    if [ -d "$HOME/.trae-cn" ]; then DEST="$HOME/.trae-cn/skills"; TOOL="Trae CN"
    elif [ -d "$HOME/.trae" ]; then DEST="$HOME/.trae/skills"; TOOL="Trae"
    else DEST="$HOME/.trae-cn/skills"; TOOL="Trae CN"; fi ;;
  claude)      DEST="$HOME/.claude/skills"; TOOL="Claude Code" ;;
  codex)       DEST="${CODEX_HOME:-$HOME/.codex}/skills"; TOOL="Codex CLI" ;;
  antigravity) DEST="$HOME/.gemini/antigravity/skills"; TOOL="Google Antigravity" ;;
  cursor)      DEST="$HOME/.agents/skills"; TOOL="Cursor" ;;
  windsurf)    DEST="$HOME/.agents/skills"; TOOL="Windsurf" ;;
  opencode)    DEST="$HOME/.config/opencode/skills"; TOOL="OpenCode" ;;
  openclaw|generic) DEST="$HOME/.agents/skills"; TOOL="OpenClaw/generic" ;;
  *) echo "[error] 不支持的目标: $AGENT" >&2; usage; exit 2 ;;
esac

mkdir -p "$DEST"
n=0
for d in "$SRC"/*/; do
  [ -f "$d/SKILL.md" ] || continue
  name="$(basename "$d")"
  rm -rf "$DEST/$name"
  if [ "$USE_SYMLINK" -eq 1 ]; then
    ln -s "${d%/}" "$DEST/$name"
  else
    cp -r "${d%/}" "$DEST/$name"
  fi
  n=$((n + 1))
done

echo "[$TOOL] 已安装 $n 个科研视觉/绘图/PPT技能 -> $DEST"
echo "[$TOOL] 重启或开启新会话后生效。"

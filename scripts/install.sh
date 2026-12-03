#!/usr/bin/env bash
# 把本仓库安装成 WorkBuddy / CodeBuddy Skill
#
#   bash scripts/install.sh              # 复制到 ~/.workbuddy/skills/cam-shot-video
#   bash scripts/install.sh --link       # 建软链（改代码即时生效，适合开发）
#   bash scripts/install.sh --target DIR # 装到别处（如 ~/.claude/skills）
#   bash scripts/install.sh --force      # 覆盖已存在的同名 skill
#
# 装完新开一个对话，技能列表里才会出现（当前会话不会热加载）。

set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="cam-shot-video"
TARGET_ROOT="${HOME}/.workbuddy/skills"
MODE="copy"
FORCE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --link)   MODE="link"; shift ;;
    --force)  FORCE=1; shift ;;
    --target) TARGET_ROOT="$2"; shift 2 ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "未知参数：$1（--help 看用法）" >&2; exit 2 ;;
  esac
done

DEST="${TARGET_ROOT}/${NAME}"

if [[ -e "$DEST" || -L "$DEST" ]]; then
  if [[ $FORCE -ne 1 ]]; then
    echo "目标已存在：$DEST"
    echo "加 --force 覆盖，或先手动删掉它。"
    exit 1
  fi
  rm -rf "$DEST"
fi

mkdir -p "$TARGET_ROOT"

if [[ "$MODE" == "link" ]]; then
  ln -s "$SRC" "$DEST"
  echo "已建立软链：$DEST -> $SRC"
else
  # 只带运行需要的文件，跳过 .git / 中间产物
  mkdir -p "$DEST"
  for item in SKILL.md assets scripts references requirements.txt LICENSE README.md; do
    [[ -e "$SRC/$item" ]] && cp -R "$SRC/$item" "$DEST/"
  done
  echo "已复制到：$DEST"
fi

echo
echo "下一步："
echo "  1. python \"$DEST/scripts/check_env.py\"      # 确认依赖齐活"
echo "  2. 新开一个对话，技能列表里会出现「手绘相机取景短片」"

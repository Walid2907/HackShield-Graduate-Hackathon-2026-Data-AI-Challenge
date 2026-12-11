#!/bin/bash
# After Claude edits a Python file: run ruff on it and send errors back (exit 2).
file=$(python3 -c 'import sys, json; print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))' 2>/dev/null)

case "$file" in
  *.py) ;;
  *) exit 0 ;;
esac

command -v ruff >/dev/null 2>&1 || exit 0

out=$(ruff check --quiet "$file" 2>&1)
if [ -n "$out" ]; then
  echo "ruff found problems in $file — fix them:" >&2
  echo "$out" >&2
  exit 2
fi
exit 0

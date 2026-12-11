#!/bin/bash
# Before Claude writes a file: block secrets files and edits to the subject's reference data.
file=$(python3 -c 'import sys, json; print(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))' 2>/dev/null)

case "$file" in
  */.env|*/.env.local|*/.env.*.local)
    echo "Blocked: do not write secrets files. Edit .env.example and tell the user what to put in .env." >&2
    exit 2 ;;
  */data/synthetic-dataset/*|*/data/sample-claim/*|*/contracts/*)
    echo "Blocked: $file is reference data from the subject. Generate variants in eval/ instead." >&2
    exit 2 ;;
esac
exit 0

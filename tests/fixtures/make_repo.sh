#!/usr/bin/env bash
# tests/fixtures/make_repo.sh DIR: repo 2 commit, commit sau sửa src/api → kỳ vọng build ["api"], e2e true
set -euo pipefail
d=$1; mkdir -p "$d/src/web" "$d/src/api" "$d/e2e"; cd "$d"
git init -q -b main; git config user.email t@t; git config user.name t
cat > .ciselect.yml <<'EOF'
version: 1
mode: b1
services: {web: src/web/, api: src/api/}
tests: {root: e2e/, glob: "*.js", touches: {a.js: [web], b.js: [web, api]}}
EOF
echo 1 > src/web/x.py; echo 1 > src/api/y.py; : > e2e/a.js; : > e2e/b.js
git add -A; git commit -qm base
echo 2 > src/api/y.py; git commit -qam head

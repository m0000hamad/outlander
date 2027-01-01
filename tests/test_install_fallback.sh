#!/usr/bin/env bash
# No network, root or Docker daemon required.
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export LOG="$tmp/log"
export PATH="$tmp:$PATH"
cat > "$tmp/docker" <<'EOF'
#!/bin/bash
echo "$*" >> "$LOG"
case "$1" in
  image) [[ $MODE == cached ]] ;;
  pull) [[ $MODE == hub && $2 == python:* ]] || [[ $MODE == buildfail ]] ;;
  compose) [[ $MODE != buildfail ]] ;;
  build)
    grep -q '^ADD base.tar /' "${!#}/Dockerfile" || exit 2
    grep -q '^CMD .*console' "${!#}/Dockerfile" || exit 3
    [[ $MODE != broken ]] ;;
esac
EOF
cat > "$tmp/debootstrap" <<'EOF'
#!/bin/bash
echo "bootstrap $*" >> "$LOG"
[[ $MODE != bootstrapfail ]] || exit 7
mkdir -p "${@: -2:1}/etc/apt"
EOF
chmod +x "$tmp/docker" "$tmp/debootstrap"
sed 's/^  suite=.*/  suite=noble/' scripts/build-console.sh > "$tmp/build"
for MODE in cached hub offline buildfail broken bootstrapfail; do
  export MODE
  : > "$LOG"
  rc=0
  bash "$tmp/build" || rc=$?
  case "$MODE" in
    cached) ! grep -q '^pull' "$LOG" || exit 1; grep -q 'PYTHON_IMAGE=public.ecr' "$LOG" ;;
    hub) grep -q 'PYTHON_IMAGE=python:' "$LOG" ;;
    offline|buildfail) grep -q '^build --network=host' "$LOG" ;;
    broken|bootstrapfail) test "$rc" != 0; continue ;;
  esac
  test "$rc" = 0
done
echo "Installer fallback checks passed"

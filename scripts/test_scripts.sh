#!/usr/bin/env bash
# Static checks for DevOps files. Run from anywhere: bash scripts/test_scripts.sh
# Checks: bash syntax, PowerShell syntax, Dockerfile lint (docker build --check / hadolint),
# docker-compose config, required files and .gitignore rules.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "$ROOT_DIR"

PASS=0; FAIL=0; SKIP=0
pass() { echo "PASS  $1"; PASS=$((PASS+1)); }
fail() { echo "FAIL  $1"; FAIL=$((FAIL+1)); }
skip() { echo "SKIP  $1"; SKIP=$((SKIP+1)); }

# 1. Required files exist
for f in Dockerfile .dockerignore docker-compose.yml .env.example db/.gitkeep \
         scripts/start_mac.sh scripts/stop_mac.sh scripts/start_windows.ps1 scripts/stop_windows.ps1; do
  [ -f "$f" ] && pass "exists: $f" || fail "missing: $f"
done

# 2. Bash syntax
for f in scripts/*.sh; do
  bash -n "$f" && pass "bash -n $f" || fail "bash -n $f"
done

# 3. PowerShell syntax (parser only, nothing is executed)
PS=""
command -v pwsh >/dev/null 2>&1 && PS="pwsh"
[ -z "$PS" ] && command -v powershell >/dev/null 2>&1 && PS="powershell"
if [ -n "$PS" ]; then
  for f in scripts/*.ps1; do
    out=$("$PS" -NoProfile -NonInteractive -Command \
      "\$e=\$null; [void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path '$f').Path,[ref]\$null,[ref]\$e); if (\$e.Count) { \$e | ForEach-Object { \$_.ToString() }; exit 1 }" 2>&1)
    [ $? -eq 0 ] && pass "ps parse $f" || { fail "ps parse $f"; echo "$out"; }
  done
else
  skip "PowerShell not found; .ps1 syntax not checked"
fi

# 4. Dockerfile lint
if command -v hadolint >/dev/null 2>&1; then
  hadolint Dockerfile && pass "hadolint Dockerfile" || fail "hadolint Dockerfile"
else
  skip "hadolint not installed"
fi
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  out=$(docker build --check . 2>&1)
  if [ $? -eq 0 ]; then pass "docker build --check"; else fail "docker build --check"; echo "$out"; fi
  docker compose config -q 2>/dev/null && pass "docker compose config" || {
    # compose config fails when .env (env_file) is missing; that is expected on a fresh clone
    if [ ! -f .env ]; then skip "docker compose config (no .env)"; else fail "docker compose config"; fi; }
else
  skip "docker not available; Dockerfile build check skipped"
fi

# 5. Content checks
grep -q 'DB_PATH=/app/db/finally.db' Dockerfile && pass "Dockerfile sets DB_PATH" || fail "Dockerfile DB_PATH"
grep -q 'STATIC_DIR=/app/backend/static' Dockerfile && pass "Dockerfile sets STATIC_DIR" || fail "Dockerfile STATIC_DIR"
grep -q 'HEALTHCHECK' Dockerfile && pass "Dockerfile has HEALTHCHECK" || fail "Dockerfile HEALTHCHECK"
grep -q 'app.main:app' Dockerfile && pass "Dockerfile runs app.main:app" || fail "Dockerfile CMD"
grep -qx '\.env' .dockerignore && pass ".dockerignore excludes .env" || fail ".dockerignore .env"
for k in ANTHROPIC_API_KEY MASSIVE_API_KEY LLM_MOCK; do
  grep -q "^$k=" .env.example && pass ".env.example has $k" || fail ".env.example $k"
done
grep -q 'VOLUME="finally-data"' scripts/start_mac.sh && grep -q '${VOLUME}:/app/db' scripts/start_mac.sh \
  && grep -q "\$Volume = 'finally-data'" scripts/start_windows.ps1 && grep -q '${Volume}:/app/db' scripts/start_windows.ps1 \
  && pass "start scripts mount finally-data" || fail "start scripts volume"
grep -q 'volume' scripts/stop_mac.sh && ! grep -q 'volume rm' scripts/stop_mac.sh scripts/stop_windows.ps1 \
  && pass "stop scripts keep the volume" || fail "stop scripts must not remove the volume"

# 6. .gitignore rules
if command -v git >/dev/null 2>&1 && git rev-parse --git-dir >/dev/null 2>&1; then
  for p in db/finally.db frontend/node_modules/x frontend/out/x frontend/.next/x .env test-results/x; do
    git check-ignore -q "$p" && pass "ignored: $p" || fail "not ignored: $p"
  done
  for p in db/.gitkeep .env.example; do
    git check-ignore -q "$p" && fail "wrongly ignored: $p" || pass "tracked: $p"
  done
fi

echo
echo "Result: $PASS passed, $FAIL failed, $SKIP skipped"
[ "$FAIL" -eq 0 ]

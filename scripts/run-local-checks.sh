#!/usr/bin/env bash
# 离线确定性自测：只读 docs/checks/plan-fixture.json，不访问网络、不需要 AK、不需要 terraform。
set -u
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
export PYTHONIOENCODING=utf-8
FIXTURE="docs/checks/plan-fixture.json"
fail=0

echo "== 1) offline-check.py 42 项断言（fixture）"
"$PY" scripts/offline-check.py "$FIXTURE" policies/oss-app-policy.json
rc=$?; echo "OFFLINE_EXIT=$rc"; [ "$rc" -eq 0 ] || fail=1

echo "== 2) offline-check.py 失败路径：fixture 不存在"
"$PY" scripts/offline-check.py "docs/checks/no-such-plan.json" policies/oss-app-policy.json
rc=$?; echo "OFFLINE_MISSING_EXIT=$rc"; [ "$rc" -eq 1 ] || fail=1

if [ "$fail" -eq 0 ]; then echo "SELFTEST_OK"; else echo "SELFTEST_FAIL"; fi
exit "$fail"

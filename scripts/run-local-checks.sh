#!/usr/bin/env bash
# 离线确定性自测：只读 docs/checks/plan-fixture.json，不访问网络、不需要 AK、不需要 terraform。
# 用法：bash scripts/run-local-checks.sh   （在 app 根目录或任意目录执行均可）
set -u
cd "$(dirname "$0")/.."
PY="${PYTHON:-python}"
export PYTHONIOENCODING=utf-8
FIXTURE="docs/checks/plan-fixture.json"
fail=0

echo "== 1) verify-plan.py 37 项断言（fixture）"
"$PY" scripts/verify-plan.py "$FIXTURE"
rc=$?; echo "VERIFY_EXIT=$rc"; [ "$rc" -eq 0 ] || fail=1

echo "== 2) extract-ac2.py 对同一 fixture"
"$PY" scripts/extract-ac2.py "$FIXTURE"
rc=$?; echo "EXTRACT_EXIT=$rc"; [ "$rc" -eq 0 ] || fail=1

echo "== 3) extract-ac2.py 失败路径：fixture 不存在"
"$PY" scripts/extract-ac2.py "docs/checks/no-such-plan.json"
rc=$?; echo "EXTRACT_MISSING_EXIT=$rc"; [ "$rc" -eq 1 ] || fail=1

echo "== 4) restore-version.py 失败路径：无凭据"
env -u OSS_ACCESS_KEY_ID -u OSS_ACCESS_KEY_SECRET -u ALICLOUD_ACCESS_KEY -u ALICLOUD_SECRET_KEY \
  "$PY" scripts/restore-version.py --bucket fixture-bucket --key app/media/sample.bin --drop-delete-marker
rc=$?; echo "RESTORE_NO_CREDS_EXIT=$rc"; [ "$rc" -eq 1 ] || fail=1

if [ "$fail" -eq 0 ]; then echo "SELFTEST_OK"; else echo "SELFTEST_FAIL"; fi
exit "$fail"

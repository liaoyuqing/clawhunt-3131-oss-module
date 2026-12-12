#!/usr/bin/env python3
"""离线模拟：策略判定矩阵 + 版本恢复语义。不连云、不需要 AK。"""
import json, re, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY = ROOT / "policies" / "oss-app-policy.json"

def render(doc: str) -> str:
    return (doc.replace("${prefix}", "clawhunt-dev").replace("${env}", "dev"))

def arn_match(pattern: str, arn: str) -> bool:
    return re.fullmatch(pattern.replace("*", ".*"), arn) is not None

def decide(policy: dict, action: str, arn: str) -> str:
    for st in policy["Statement"]:
        if st.get("Effect") != "Allow":
            continue
        acts = st["Action"] if isinstance(st["Action"], list) else [st["Action"]]
        ress = st["Resource"] if isinstance(st["Resource"], list) else [st["Resource"]]
        if any(arn_match(a, action) for a in acts) and any(arn_match(r, arn) for r in ress):
            return "ALLOW"
    return "DENY"

def policy_cases():
    pol = json.loads(render(POLICY.read_text(encoding="utf-8")))
    base = "acs:oss:*:*:clawhunt-dev-dev-{}"
    cases = [
        ("oss:PutObject", base.format("media") + "/other/x.txt", "DENY"),
        ("oss:DeleteObject", base.format("backups") + "/app/backups/seed.bin", "DENY"),
        ("oss:PutObject", base.format("media") + "/app/media/x.txt", "ALLOW"),
        ("oss:GetObject", base.format("backups") + "/app/backups/db.tar", "ALLOW"),
    ]
    bad = 0
    for action, arn, want in cases:
        got = decide(pol, action, arn)
        ok = got == want
        bad += 0 if ok else 1
        print(f"POLICY_CASE {action} {arn.rsplit(chr(47),1)[-1]} -> {got} expected={want} {'PASS' if ok else 'FAIL'}")
    print(f"POLICY_SIM_OK cases={len(cases)} failed={bad}")
    return bad == 0

def restore_cases():
    # versions 顺序：v1 -> v2 -> delete marker（None 表示已删）
    versions = [("v1", "aa"), ("v2", "bb"), (None, None)]
    current = next((c for _, c in reversed(versions) if c is not None), None)
    drop_ok = current == "bb"
    by_id = next((c for v, c in versions if v == "v1"), None)
    id_ok = by_id == "aa"
    print(f"RESTORE_CASE drop-delete-marker -> current={current} expected=bb {'PASS' if drop_ok else 'FAIL'}")
    print(f"RESTORE_CASE restore-by-version-id -> current={by_id} expected=aa {'PASS' if id_ok else 'FAIL'}")
    print(f"RESTORE_SIM_OK cases=2 failed={int(not drop_ok)+int(not id_ok)}")
    return drop_ok and id_ok

if __name__ == "__main__":
    ok = policy_cases() & restore_cases()
    print("OFFLINE_SIM_OK" if ok else "OFFLINE_SIM_FAIL")
    sys.exit(0 if ok else 1)
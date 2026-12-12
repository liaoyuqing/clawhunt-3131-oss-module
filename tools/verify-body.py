#!/usr/bin/env python3
"""Extract appendices from the body and compare with repository files."""
import argparse, json, pathlib, re, sys

A = ["modules/oss/versions.tf","modules/oss/variables.tf","modules/oss/main.tf","modules/oss/ram.tf","modules/oss/outputs.tf","envs/dev/main.tf","envs/dev/terraform.tfvars"]
B = "policies/oss-app-policy.json"
BSUM = "policies/oss-app-policy.json：media/exports Put/Get/Del，backups Put/Get"
C = "scripts/offline-check.py"

def norm(rel, app):
    text = (pathlib.Path(app) / rel).read_text(encoding="utf-8-sig")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip() and not ln.lstrip().startswith("#")]
    if rel.endswith(".tf") or rel.endswith(".tfvars"):
        lines = [ln.lstrip() for ln in lines]
    return "\n".join(lines) + "\n"

def between(text, start, end):
    i = text.index(start) + len(start)
    j = text.index(end, i)
    return text[i:j].strip("\n") + "\n"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--body", required=True)
    ap.add_argument("--app", default=".")
    a = ap.parse_args()
    body = pathlib.Path(a.body).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    ab = between(body, "```hcl\n", "\n```\n## 附录 B")
    bb = between(body, "## 附录 B\n", "\n## 附录 C").rstrip("\n")
    cb = between(body, "```python\n", "\n```")
    parts = re.split(r"^# ==== 文件: (.+?) ====\n", ab, flags=re.M)
    got = {}
    for i in range(1, len(parts), 2):
        got[parts[i]] = parts[i + 1].rstrip("\n") + "\n"
    bad = []
    for rel in A:
        if rel not in got or got[rel] != norm(rel, a.app):
            bad.append(rel)
    if bb != BSUM or cb != norm(C, a.app):
        bad += [B, C]
    total = len(A) + 2
    print("APPENDIX_MATCH=%d/%d" % (total - len(bad), total))
    if bad:
        print("MISMATCH " + ",".join(bad))
        return 1
    p = json.loads((pathlib.Path(a.app) / B).read_text(encoding="utf-8-sig"))
    st = [x for x in p["Statement"] if x["Sid"] == "BackupsWriteOnly"][0]
    pol = set(st["Action"])
    m = re.search(r'Sid\s*=\s*"BackupsWriteOnly"[\s\S]*?Action\s*=\s*\[([^\]]+)\]', ab)
    ram = set(re.findall(r'"([^"]+)"', m.group(1))) if m else set()
    perm = next((l for l in body.splitlines() if l.startswith("权限：")), "")
    ac3 = body
    facts = "backups Put/Get" in perm
    ac3ok = "backups Put/Get 无 Delete" in ac3
    same = pol == ram == {"oss:PutObject", "oss:GetObject"} and facts and ac3ok
    print("BACKUPS_ACTIONS=" + ",".join(sorted(pol)))
    print("BACKUPS_FOUR_PLACES_OK=" + ("PASS" if same else "FAIL"))
    return 0 if same else 1

if __name__ == "__main__":
    sys.exit(main())

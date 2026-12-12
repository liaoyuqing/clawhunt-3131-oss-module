#!/usr/bin/env python3
"""Extract appendices from the body and compare with repository files."""
import argparse, json, pathlib, re, sys

A_MODULE = ["modules/oss/versions.tf","modules/oss/variables.tf","modules/oss/main.tf","modules/oss/ram.tf","modules/oss/outputs.tf"]
A_ENV = ["envs/dev/main.tf","envs/dev/terraform.tfvars"]
A = A_MODULE + A_ENV
B = "policies/oss-app-policy.json"
C = "scripts/offline-check.py"

def norm(rel, app):
    text = (pathlib.Path(app) / rel).read_text(encoding="utf-8-sig")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip() and not ln.lstrip().startswith("#")]
    if rel.endswith(".tf") or rel.endswith(".tfvars"):
        lines = [sq(ln.lstrip()) for ln in lines]
    return "\n".join(lines) + "\n"

def sq(line):
    """Collapse runs of 2+ spaces outside quoted strings."""
    out, parts = [], line.split('"')
    for i, seg in enumerate(parts):
        out.append(seg if i % 2 else re.sub(r"  +", " ", seg))
    return '"'.join(out)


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
    i0 = body.index("```hcl\n") + len("```hcl\n")
    i1 = body.index("\n```\n```hcl\n", i0)
    i2 = i1 + len("\n```\n```hcl\n")
    i3 = body.index("\n```\n## 附录 B", i2)
    am = body[i0:i1].strip("\n") + "\n"
    ae = body[i2:i3].strip("\n") + "\n"
    bb = between(body, "## 附录 B\n", "\n## 附录 C").rstrip("\n")
    cb = between(body, "```python\n", "\n```")
    bad = []
    lost = 0
    if am != "".join(norm(x, a.app) for x in A_MODULE).rstrip("\n") + "\n":
        bad.append("modules/oss")
        lost += len(A_MODULE)
    if ae != "".join(norm(x, a.app) for x in A_ENV).rstrip("\n") + "\n":
        bad.append("envs/dev")
        lost += len(A_ENV)
    if bb != norm(B, a.app).rstrip("\n"):
        bad.append(B)
        lost += 1
    if cb != norm(C, a.app):
        bad.append(C)
        lost += 1
    total = len(A) + 2
    print("APPENDIX_MATCH=%d/%d" % (total - lost, total))
    if bad:
        print("MISMATCH " + ",".join(bad))
        return 1
    p = json.loads((pathlib.Path(a.app) / B).read_text(encoding="utf-8-sig"))
    st = [x for x in p["Statement"] if x["Sid"] == "BackupsWriteOnly"][0]
    pol = set(st["Action"])
    m = re.search(r'Sid\s*=\s*"BackupsWriteOnly"[\s\S]*?Action\s*=\s*\[([^\]]+)\]', am)
    ram = set(re.findall(r'"([^"]+)"', m.group(1))) if m else set()
    facts = "backups Put/Get" in body
    ac3ok = "AC3 403" in body
    same = pol == ram == {"oss:PutObject", "oss:GetObject"} and facts and ac3ok
    print("BACKUPS_ACTIONS=" + ",".join(sorted(pol)))
    print("BACKUPS_FOUR_PLACES_OK=" + ("PASS" if same else "FAIL"))
    return 0 if same else 1

if __name__ == "__main__":
    sys.exit(main())

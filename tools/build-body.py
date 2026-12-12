#!/usr/bin/env python3
"""Build the delivery body appendices from repository files.

Markers: # ==== 文件: <relpath> ====
Normalization (applied to both build and verify): strip CRLF, full-line
comments, blank lines; HCL/tfvars also drop leading indentation. Python
keeps indentation. JSON is kept as one line.
"""
import argparse, json, pathlib, re, sys

A = [
    "modules/oss/versions.tf",
    "modules/oss/variables.tf",
    "modules/oss/main.tf",
    "modules/oss/ram.tf",
    "modules/oss/outputs.tf",
    "envs/dev/main.tf",
    "envs/dev/terraform.tfvars",
]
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

def block(rel, app):
    return "# ==== 文件: " + rel + " ====\n" + norm(rel, app)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=".")
    ap.add_argument("--template", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    tpl = pathlib.Path(a.template).read_text(encoding="utf-8")
    body = tpl.replace("{{APPENDIX_A}}", "\n".join(block(x, a.app) for x in A))
    body = body.replace("{{APPENDIX_B}}", BSUM.rstrip("\n"))
    body = body.replace("{{APPENDIX_C}}", norm(C, a.app).rstrip("\n"))
    pathlib.Path(a.out).write_text(body, encoding="utf-8", newline="\n")
    a_len = sum(len(norm(x, a.app)) for x in A)
    b_len = len(BSUM)
    c_len = len(norm(C, a.app))
    print("BUILD_OK chars=%d A=%d B=%d C=%d" % (len(body), a_len, b_len, c_len))

if __name__ == "__main__":
    main()

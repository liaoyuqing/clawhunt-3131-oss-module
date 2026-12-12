import py_compile,re,subprocess,sys,tempfile
from pathlib import Path


def main():
    if len(sys.argv) != 4:
        print("usage: check-appendix.py BODY.md PLAN.json POLICY.json")
        return 2
    body = Path(sys.argv[1]).read_text(encoding="utf-8")
    m = re.search(r"## 附录 C[^\n]*\n\s*```python\n(.*?)```", body, re.S)
    if not m:
        print("APPENDIX_C_NOT_FOUND")
        return 1
    code = m.group(1)
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "appendix_c.py"
        f.write_text(code, encoding="utf-8")
        try:
            py_compile.compile(str(f), doraise=True)
        except Exception as e:
            print("PY_COMPILE_FAIL", e)
            return 1
        r = subprocess.run([sys.executable, str(f), "--plan", sys.argv[2], "--policy", sys.argv[3]],
                           capture_output=True, text=True)
        lines = (r.stdout + r.stderr).strip().splitlines()
        print("\n".join(lines[-3:]))
        if r.returncode != 0 or not lines or not lines[-1].startswith("OFFLINE_CHECK_OK"):
            print("APPENDIX_CHECK_FAIL")
            return 1
    print("APPENDIX_CHECK_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())

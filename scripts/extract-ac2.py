import json
import sys


def main():
    if "--help" in sys.argv:
        print("usage: extract-ac2.py PLAN_JSON")
        return 0
    try:
        p = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "plan-ac2.json", encoding="utf-8-sig"))
        root = p["planned_values"]["root_module"]
        ok = False
        for m in [root] + list(root.get("child_modules") or []):
            for x in m.get("resources") or []:
                v = x.get("values") or {}
                if x.get("type") != "alicloud_oss_bucket":
                    continue
                for q in v.get("lifecycle_rule") or []:
                    d = ((q.get("expiration") or [{}])[0]).get("days")
                    if str(v.get("bucket", "")).endswith("-exports") and d == 7:
                        ok = True
        print("AC2_ASSERT_EXPORTS_7D=" + ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    except Exception as e:
        print("AC2_ASSERT_EXPORTS_7D=FAIL")
        print("ERR %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
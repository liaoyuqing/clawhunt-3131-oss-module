import hashlib
import os
import sys

import oss2


def main():
    drop = "--drop-delete-marker" in sys.argv
    v = [x for x in sys.argv[1:] if x != "--drop-delete-marker"]
    a = {v[i][2:]: v[i + 1] for i in range(0, len(v), 2)}
    ak = os.environ.get("OSS_ACCESS_KEY_ID") or os.environ.get("ALICLOUD_ACCESS_KEY")
    sk = os.environ.get("OSS_ACCESS_KEY_SECRET") or os.environ.get("ALICLOUD_SECRET_KEY")
    if not ak or not sk:
        sys.exit("missing OSS credentials")
    r = a.get("region") or "cn-chengdu"
    b = oss2.Bucket(oss2.AuthV4(ak, sk), a.get("endpoint") or "oss-%s.aliyuncs.com" % r, a["bucket"], region=r)
    if drop:
        m = [x for x in b.list_object_versions(prefix=a["key"]).delete_marker if x.key == a["key"] and x.is_latest]
        if not m:
            sys.exit("no latest delete marker: %s" % a["key"])
        print("delete_object(versionId=%s): HTTP %s" % (m[0].versionid, b.delete_object(a["key"], params={"versionId": m[0].versionid}).status))
        print("DROP_MARKER_OK")
        return 0
    d = b.get_object(a["key"], params={"versionId": a["version-id"]}).read()
    w = b.put_object(a["key"], d)
    ok = b.get_object(a["key"]).read() == d
    print("versionid=%s sha256=%s put=HTTP %s" % (a["version-id"], hashlib.sha256(d).hexdigest(), w.status))
    print("RESTORE_OK" if ok else "RESTORE_MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
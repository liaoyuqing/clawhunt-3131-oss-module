#!/usr/bin/env python3
"""按 versionId 恢复 OSS 对象的历史版本（只读旧版本 + 写回当前版本）。

依赖：oss2（阿里云 OSS Python SDK）。凭据只从环境变量读取：
    export OSS_ACCESS_KEY_ID=...        OSS_ACCESS_KEY_SECRET=...
    # 或复用 terraform 的变量名：
    export ALICLOUD_ACCESS_KEY=...      ALICLOUD_SECRET_KEY=...

用法：
    # 1) 指定版本恢复
    python restore-version.py --bucket <bucket> --key app/media/report.pdf \
        --version-id <versionId> [--region cn-chengdu] [--endpoint <endpoint>]

    # 2) 不指定版本：自动取“上一版”（当前版本之前的最近一版）
    python restore-version.py --bucket <bucket> --key app/media/report.pdf

步骤：列出对象版本 → 选出目标 versionId → get_object(versionId=...) 取回 →
put_object 写回为新的当前版本（不删除任何历史版本）。
	"""
import argparse
import hashlib
import os
import sys

import oss2


def credentials():
    ak = os.environ.get("OSS_ACCESS_KEY_ID") or os.environ.get("ALICLOUD_ACCESS_KEY")
    sk = os.environ.get("OSS_ACCESS_KEY_SECRET") or os.environ.get("ALICLOUD_SECRET_KEY")
    if not ak or not sk:
        sys.exit("缺少凭据：请设置 OSS_ACCESS_KEY_ID/OSS_ACCESS_KEY_SECRET 或 ALICLOUD_ACCESS_KEY/ALICLOUD_SECRET_KEY")
    return ak, sk


def pick_previous(bucket, key):
    versions = []
    for page in oss2.ObjectVersionsIterator(bucket, prefix=key):
        if page.key == key and page.versionid:
            versions.append(page)
    versions.sort(key=lambda v: (str(v.last_modified), str(v.is_latest)))
    if not versions:
        sys.exit("对象没有任何历史版本：%s" % key)
    candidates = [v for v in versions if not v.is_latest]
    return candidates[-1] if candidates else versions[-1]


def main():
    parser = argparse.ArgumentParser(description="按 versionId 恢复 OSS 对象历史版本")
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--version-id", default=None, help="目标版本；省略则自动取上一版")
    parser.add_argument("--region", default=os.environ.get("OSS_REGION", "cn-chengdu"))
    parser.add_argument("--endpoint", default=os.environ.get("OSS_ENDPOINT"))
    args = parser.parse_args()

    ak, sk = credentials()
    endpoint = args.endpoint or ("oss-%s.aliyuncs.com" % args.region)
    bucket = oss2.Bucket(oss2.AuthV4(ak, sk), endpoint, args.bucket, region=args.region)

    if args.version_id:
        target = args.version_id
        print("target versionid=%s（命令行指定）" % target)
    else:
        version = pick_previous(bucket, args.key)
        target = version.versionid
        print("target versionid=%s（自动取上一版，size=%s etag=%s）" % (target, version.size, version.etag))

    restored = bucket.get_object(args.key, params={"versionId": target})
    data = restored.read()
    print("get_object versionid=%s: HTTP %s size=%d" % (target, restored.status, len(data)))
    print("restored sha256=%s" % hashlib.sha256(data).hexdigest())

    written = bucket.put_object(args.key, data)
    current = bucket.get_object(args.key).read()
    print("put_object: HTTP %s etag=%s" % (written.status, written.etag))
    print("current sha256=%s" % hashlib.sha256(current).hexdigest())
    print("RESTORE_OK" if current == data else "RESTORE_MISMATCH")
    return 0 if current == data else 1


if __name__ == "__main__":
    sys.exit(main())

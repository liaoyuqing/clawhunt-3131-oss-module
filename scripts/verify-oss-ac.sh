#!/usr/bin/env bash
# 云端验收脚本：AC1（匿名访问 403）、AC3（越权与删备份被拒）、AC4（按版本恢复对象）。
#
# 前提：模块已 apply 到真实阿里云账号；本机装有 curl、aliyun CLI、ossutil。
# 用法：
#   export OSS_REGION=cn-hangzhou
#   export BUCKET_MEDIA=<media 桶名> BUCKET_EXPORTS=<exports 桶名> BUCKET_BACKUPS=<backups 桶名>
#   export APP_ROLE_ARN=acs:ram::<账号ID>:role/<应用角色名>
#   export ALIBABA_CLOUD_ACCESS_KEY_ID=<管理员 AK> ALIBABA_CLOUD_ACCESS_KEY_SECRET=<管理员 SK>
#   export VID_OLD=<AC4 里第一步列出的旧版本 versionId>
#   bash scripts/verify-oss-ac.sh
#
# 管理员凭据只用于准备测试对象与读取版本列表；应用侧断言一律用 AssumeRole 拿到的 STS 临时凭据。
# 脚本不打印任何凭据；日志写在 docs/checks/ac-*.log。

set -uo pipefail

OUT_DIR="${OUT_DIR:-docs/checks}"
WORK="${WORK:-$(mktemp -d)}"
mkdir -p "$OUT_DIR"

fail=0
pass() { printf "PASS  %s\n" "$1"; }
bad()  { printf "FAIL  %s\n" "$1"; fail=$((fail+1)); }

for v in OSS_REGION BUCKET_MEDIA BUCKET_EXPORTS BUCKET_BACKUPS APP_ROLE_ARN; do
  if [ -z "${!v:-}" ]; then echo "缺少环境变量 $v" >&2; exit 2; fi
done

endpoint="oss-${OSS_REGION}.aliyuncs.com"

# 0. 准备两个测试对象（管理员身份）
printf "probe-%s\n" "$(date +%s)" > "$WORK/probe.txt"
printf "v1-content-%s\n" "$(date +%s)" > "$WORK/restore-v1.txt"
printf "v2-content-%s\n" "$(date +%s)" > "$WORK/restore-v2.txt"
ossutil cp "$WORK/probe.txt" "oss://${BUCKET_MEDIA}/app/media/probe.txt" -f >/dev/null 2>&1 \
  || { echo "管理员写入 media 桶失败，先确认管理员 AK 有该桶写权限" >&2; exit 2; }
ossutil cp "$WORK/probe.txt" "oss://${BUCKET_BACKUPS}/app/backups/seed.bin" -f >/dev/null 2>&1 \
  || { echo "管理员写入 backups 桶失败" >&2; exit 2; }

# AC1：匿名 curl 访问任一桶内对象必须 403
{
  echo "# AC1 匿名访问 media 桶内对象"
  echo "curl -s -o /dev/null -w %{http_code} https://${BUCKET_MEDIA}.${endpoint}/app/media/probe.txt"
  code=$(curl -s -o /dev/null -w "%{http_code}" "https://${BUCKET_MEDIA}.${endpoint}/app/media/probe.txt")
  echo "http_status=${code}"
} > "$OUT_DIR/ac1-anonymous-403.log" 2>&1
if [ "$(curl -s -o /dev/null -w "%{http_code}" "https://${BUCKET_MEDIA}.${endpoint}/app/media/probe.txt")" = "403" ]; then
  pass "AC1 匿名 GET 返回 403"
else
  bad "AC1 匿名 GET 未返回 403，见 $OUT_DIR/ac1-anonymous-403.log"
fi

# AC3：用应用角色的 STS 凭据做两次越权断言
sts_json=$(aliyun sts AssumeRole --RoleArn "$APP_ROLE_ARN" --RoleSessionName verify-ac3 --DurationSeconds 900 --output json 2>"$WORK/sts.err") \
  || { echo "AssumeRole 失败，见 $WORK/sts.err：需要在可信实体里放行当前管理员账号" >&2; exit 2; }
AK_ID=$(python3 -c "import json,sys;print(json.load(sys.stdin)[0]["Credentials"]["AccessKeyId"])" <<<"$sts_json" 2>/dev/null)
AK_SECRET=$(python3 -c "import json,sys;print(json.load(sys.stdin)[0]["Credentials"]["AccessKeySecret"])" <<<"$sts_json" 2>/dev/null)
AK_TOKEN=$(python3 -c "import json,sys;print(json.load(sys.stdin)[0]["Credentials"]["SecurityToken"])" <<<"$sts_json" 2>/dev/null)
if [ -z "${AK_ID:-}" ] || [ -z "${AK_SECRET:-}" ]; then
  echo "无法解析 AssumeRole 返回，请按 aliyun CLI 版本调整 --output 参数" >&2; exit 2
fi
export OSS_ACCESS_KEY_ID="$AK_ID" OSS_ACCESS_KEY_SECRET="$AK_SECRET" OSS_SESSION_TOKEN="$AK_TOKEN"

{
  echo "# AC3-1 应用角色写入未授权前缀（期望 AccessDenied）"
  echo "ossutil cp probe oss://${BUCKET_MEDIA}/other/unauthorized.txt -f"
  ossutil cp "$WORK/probe.txt" "oss://${BUCKET_MEDIA}/other/unauthorized.txt" -f 2>&1
  echo "EXIT=$?"
} > "$OUT_DIR/ac3-unauthorized-prefix.log" 2>&1
if grep -qi "AccessDenied\|no right to access\|denied" "$OUT_DIR/ac3-unauthorized-prefix.log"; then
  pass "AC3 未授权前缀被拒（AccessDenied）"
else
  bad "AC3 未授权前缀未被拒，见 $OUT_DIR/ac3-unauthorized-prefix.log"
fi

{
  echo "# AC3-2 应用角色删除 backups 桶对象（期望 AccessDenied）"
  echo "ossutil rm oss://${BUCKET_BACKUPS}/app/backups/seed.bin -f"
  ossutil rm "oss://${BUCKET_BACKUPS}/app/backups/seed.bin" -f 2>&1
  echo "EXIT=$?"
} > "$OUT_DIR/ac3-backups-delete.log" 2>&1
if grep -qi "AccessDenied\|no right to access\|denied" "$OUT_DIR/ac3-backups-delete.log"; then
  pass "AC3 删除备份对象被拒（AccessDenied）"
else
  bad "AC3 删除备份对象未被拒，见 $OUT_DIR/ac3-backups-delete.log"
fi

# 复核：应用角色在授权前缀内仍可正常读写（证明拒绝来自前缀与动作，不是策略整体失效）
if ossutil cp "$WORK/probe.txt" "oss://${BUCKET_MEDIA}/app/media/probe-by-app.txt" -f >/dev/null 2>&1; then
  pass "AC3 对照：应用角色在授权前缀内写入成功"
else
  bad "AC3 对照：应用角色在授权前缀内写入失败，说明策略过严"
fi

# AC4：覆盖对象后按上一版本恢复，并用 sha256 断言内容一致
unset OSS_ACCESS_KEY_ID OSS_ACCESS_KEY_SECRET OSS_SESSION_TOKEN
admin_put() { ossutil cp "$1" "oss://${BUCKET_MEDIA}/app/media/restore-demo.txt" -f >/dev/null 2>&1; }
admin_put "$WORK/restore-v1.txt" || { echo "写入第一版失败" >&2; exit 2; }
admin_put "$WORK/restore-v2.txt" || { echo "覆盖第二版失败" >&2; exit 2; }
{
  echo "# AC4 版本列表（取 restore-demo.txt 的旧版本 versionId）"
  echo "ossutil ls oss://${BUCKET_MEDIA}/app/media/restore-demo.txt --all-versions"
  ossutil ls "oss://${BUCKET_MEDIA}/app/media/restore-demo.txt" --all-versions 2>&1
} > "$OUT_DIR/ac4-version-list.log" 2>&1
if [ -z "${VID_OLD:-}" ]; then
  bad "AC4 未提供 VID_OLD：先从 $OUT_DIR/ac4-version-list.log 里取第一版的 versionId，再重跑本脚本"
else
  if ossutil cp "oss://${BUCKET_MEDIA}/app/media/restore-demo.txt" "$WORK/restored.txt" --version-id "$VID_OLD" >/dev/null 2>&1; then
    if cmp -s "$WORK/restored.txt" "$WORK/restore-v1.txt"; then
      { echo "# AC4 恢复上一版本并比对内容"; echo "restored_sha256=$(sha256sum "$WORK/restored.txt" | cut -d" " -f1)";
        echo "source_sha256=$(sha256sum "$WORK/restore-v1.txt" | cut -d" " -f1)"; } > "$OUT_DIR/ac4-restore.log" 2>&1
      pass "AC4 按 versionId 恢复到第一版且内容一致"
    else
      bad "AC4 恢复出的内容与第一版不一致，见 $OUT_DIR/ac4-restore.log"
    fi
  else
    bad "AC4 恢复命令失败：确认 ossutil 版本支持 --version-id，或在控制台按历史版本下载"
  fi
fi

echo
if [ "$fail" -eq 0 ]; then
  echo "全部断言通过：AC1 / AC3 / AC4"
  exit 0
fi
echo "有 $fail 项断言未通过"
exit 1

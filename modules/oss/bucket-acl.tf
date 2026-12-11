# 桶 ACL 统一 private：provider 2.x 起 acl 从桶资源拆到独立资源。
# 匿名读取因此被拒绝（AC1 的 403 由 ACL + 阻止公共访问共同保证）。
resource "alicloud_oss_bucket_acl" "this" {
  for_each = {
    media   = alicloud_oss_bucket.media.bucket
    exports = alicloud_oss_bucket.exports.bucket
    backups = alicloud_oss_bucket.backups.bucket
  }

  bucket = each.value
  acl    = "private"
}

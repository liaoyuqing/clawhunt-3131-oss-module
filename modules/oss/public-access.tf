# 阻止公共访问：三个桶都开启，公共 ACL 与公共策略一律拦截。
# provider 2.x 把该能力放在独立资源上，桶资源本身不再有该块。
resource "alicloud_oss_bucket_public_access_block" "this" {
  for_each = {
    media   = alicloud_oss_bucket.media.bucket
    exports = alicloud_oss_bucket.exports.bucket
    backups = alicloud_oss_bucket.backups.bucket
  }

  bucket              = each.value
  block_public_access = true
}

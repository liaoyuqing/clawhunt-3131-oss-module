output "bucket_names" {
  value = {
    media   = alicloud_oss_bucket.media.bucket
    exports = alicloud_oss_bucket.exports.bucket
    backups = alicloud_oss_bucket.backups.bucket
  }
}

output "object_prefixes" {
  value = {
    media   = "${local.app_prefix}/media/"
    exports = "${local.app_prefix}/exports/"
    backups = "${local.app_prefix}/backups/"
  }
}

output "oss_policy_name" {
  value = alicloud_ram_policy.oss_app.policy_name
}

output "oss_policy_document" {
  value = alicloud_ram_policy.oss_app.policy_document
}

output "app_role_name" {
  value = var.app_role_name
}

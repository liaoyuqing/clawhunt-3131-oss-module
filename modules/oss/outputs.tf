output "bucket_names" {
  description = "三个桶的名字，按用途索引。"
  value = {
    media   = alicloud_oss_bucket.media.bucket
    exports = alicloud_oss_bucket.exports.bucket
    backups = alicloud_oss_bucket.backups.bucket
  }
}

output "object_prefixes" {
  description = "应用角色被授权的对象前缀。"
  value = {
    media   = "${local.app_prefix}/media/"
    exports = "${local.app_prefix}/exports/"
    backups = "${local.app_prefix}/backups/"
  }
}

output "oss_policy_name" {
  description = "附加到应用角色的自定义 RAM 策略名。"
  value       = alicloud_ram_policy.oss_app.policy_name
}

output "oss_policy_document" {
  description = "策略正文（JSON），供审计与工单核对；不含任何凭据。"
  value       = alicloud_ram_policy.oss_app.policy_document
}

output "app_role_name" {
  description = "接收该策略的应用 RAM 角色名。"
  value       = var.app_role_name
}

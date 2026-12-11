locals {
  # 最小授权：对象级 ARN 精确到 桶/前缀/对象，不含桶级管理动作。
  oss_app_policy_document = {
    Version = "1"
    Statement = [
      {
        Sid    = "MediaAndExportsObjectReadWrite"
        Effect = "Allow"
        Action = ["oss:PutObject", "oss:GetObject", "oss:DeleteObject"]
        Resource = [
          "acs:oss:*:*:${local.bucket_media}/${local.app_prefix}/media/*",
          "acs:oss:*:*:${local.bucket_exports}/${local.app_prefix}/exports/*",
        ]
      },
      {
        Sid    = "BackupsWriteOnly"
        Effect = "Allow"
        Action = [
          "oss:PutObject",
          "oss:InitiateMultipartUpload",
          "oss:UploadPart",
          "oss:CompleteMultipartUpload",
        ]
        Resource = ["acs:oss:*:*:${local.bucket_backups}/${local.app_prefix}/backups/*"]
      },
      {
        # 显式拒绝优先于任何 Allow：即使后续误挂了别的策略，备份对象也删不掉。
        Sid      = "BackupsDenyDelete"
        Effect   = "Deny"
        Action   = ["oss:DeleteObject", "oss:DeleteMultipleObjects", "oss:AbortMultipartUpload"]
        Resource = ["acs:oss:*:*:${local.bucket_backups}/*"]
      },
    ]
  }
}

resource "alicloud_ram_policy" "oss_app" {
  policy_name     = local.policy_name
  policy_document = jsonencode(local.oss_app_policy_document)
  description     = "对象存储最小权限：media/exports 前缀读写，backups 前缀只写不可删。"
  force           = true
}

resource "alicloud_ram_role_policy_attachment" "oss_app" {
  policy_name = alicloud_ram_policy.oss_app.policy_name
  policy_type = "Custom"
  role_name   = var.app_role_name
}

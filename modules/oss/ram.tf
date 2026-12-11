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
        Sid    = "BackupsReadAppendNoDelete"
        Effect = "Allow"
        Action = [
          "oss:PutObject",
          "oss:GetObject",
          "oss:InitiateMultipartUpload",
          "oss:UploadPart",
          "oss:CompleteMultipartUpload",
          "oss:ListMultipartUploadParts",
        ]
        Resource = ["acs:oss:*:*:${local.bucket_backups}/${local.app_prefix}/backups/*"]
      },
    ]
  }
}

# 由 ECS/ACK 运行环境扮演；如需 RAM 用户扮演再追加 STS 授权。
resource "alicloud_ram_role" "oss_app" {
  role_name = var.app_role_name
  document = jsonencode({
    Version = "1"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = ["ecs.aliyuncs.com"] }
    }]
  })
  description = "对象存储应用角色"
  force       = true
}


resource "alicloud_ram_policy" "oss_app" {
  policy_name     = local.policy_name
  policy_document = jsonencode(local.oss_app_policy_document)
  description     = "对象存储最小权限：media/exports 前缀读写，backups 前缀可读可追加写、不可删。"
  force           = true
}

resource "alicloud_ram_role_policy_attachment" "oss_app" {
  policy_name = alicloud_ram_policy.oss_app.policy_name
  policy_type = "Custom"
  role_name   = alicloud_ram_role.oss_app.role_name
}
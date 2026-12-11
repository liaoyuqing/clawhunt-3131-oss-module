terraform {
  required_version = ">= 1.6.0"

  required_providers {
    alicloud = {
      source  = "aliyun/alicloud"
      version = "~> 2.3"
    }
  }
}

# 凭据不写进代码：本地执行前 export ALICLOUD_ACCESS_KEY / ALICLOUD_SECRET_KEY，
# CI 里用 OIDC 或托管凭据注入。
provider "alicloud" {
  region = var.region
}

# 示例：应用角色由本环境创建，模块只把最小权限策略附加到该角色。
resource "alicloud_ram_role" "app" {
  name        = var.app_role_name
  description = "应用角色（示例，信任策略按实际账号替换）"
  document = jsonencode({
    Version = "1"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { RAM = ["acs:ram::1234567890123456:root"] }
    }]
  })
  force = true
}

module "oss" {
  source = "../../modules/oss"

  prefix        = var.prefix
  env           = var.env
  kms_key_id    = var.kms_key_id
  cors_origins  = var.cors_origins
  app_role_name = var.app_role_name
}

output "bucket_names" {
  description = "三桶名字，供应用侧配置 OSS_ENDPOINT 使用。"
  value       = module.oss.bucket_names
}

output "object_prefixes" {
  description = "应用角色可写的对象前缀。"
  value       = module.oss.object_prefixes
}

output "oss_policy_name" {
  description = "附加到应用角色的 RAM 策略名。"
  value       = module.oss.oss_policy_name
}

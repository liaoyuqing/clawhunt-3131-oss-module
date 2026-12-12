locals {
  name_prefix = "${var.prefix}-${var.env}"

  bucket_media   = "${local.name_prefix}-media"
  bucket_exports = "${local.name_prefix}-exports"
  bucket_backups = "${local.name_prefix}-backups"
  buckets        = [local.bucket_media, local.bucket_exports, local.bucket_backups]

  # 应用只在这三个对象前缀下读写，前缀之外一律不授权。
  app_prefix = "app"
  # Referer 白名单直接复用 cors_origins 的原始取值（已由变量校验保证是 https 源、可带 /*），
  # 不再二次拼 "https://" 前缀，避免输入里已带 scheme 时被重复处理。
  referer_origins = var.cors_origins
  policy_name     = "${local.name_prefix}-oss-app-access"

  allowed_methods = ["GET", "PUT", "HEAD"]
  allowed_headers = ["Content-Type", "Content-MD5", "Content-Length", "Authorization", "x-oss-security-token"]
  expose_headers  = ["ETag", "x-oss-request-id"]
  max_age_seconds = 600
}

# media：桶级规则覆盖全部对象；开版本控制，历史版本 30 天后清理。
resource "alicloud_oss_bucket" "media" {
  bucket        = local.bucket_media
  acl           = "private"
  force_destroy = false

  versioning {
    status = "Enabled"
  }

  server_side_encryption_rule {
    sse_algorithm     = "KMS"
    kms_master_key_id = var.kms_key_id
  }

  lifecycle_rule {
    id      = "media-noncurrent-version-expire-30d"
    enabled = true

    noncurrent_version_expiration {
      days = 30
    }

    abort_multipart_upload {
      days = 7
    }
  }

  cors_rule {
    allowed_origins = var.cors_origins
    allowed_methods = local.allowed_methods
    allowed_headers = local.allowed_headers
    expose_headers  = local.expose_headers
    max_age_seconds = local.max_age_seconds
  }

  referer_config {
    allow_empty = false
    referers    = local.referer_origins
  }

}

# exports：仅 app/exports/ 前缀；7 天后自动删除，abort 3 天；不保留历史版本。
resource "alicloud_oss_bucket" "exports" {
  bucket        = local.bucket_exports
  acl           = "private"
  force_destroy = false

  server_side_encryption_rule {
    sse_algorithm     = "KMS"
    kms_master_key_id = var.kms_key_id
  }

  lifecycle_rule {
    id      = "exports-expire-7d"
    enabled = true

    prefix = "${local.app_prefix}/exports/"

    expiration {
      days = 7
    }

    abort_multipart_upload {
      days = 3
    }
  }

  cors_rule {
    allowed_origins = var.cors_origins
    allowed_methods = local.allowed_methods
    allowed_headers = local.allowed_headers
    expose_headers  = local.expose_headers
    max_age_seconds = local.max_age_seconds
  }

  referer_config {
    allow_empty = false
    referers    = local.referer_origins
  }

}

# backups：仅 app/backups/ 前缀；我们的写入约定与规则前缀一致。
# transition 作用于 current 版本（30 天 IA / 180 天 Archive）；
# noncurrent_version_expiration 作用于旧版本（30 天清理）——两者作用对象不同，不是冲突。
# 转 Archive 后读取需先 Restore。
resource "alicloud_oss_bucket" "backups" {
  bucket        = local.bucket_backups
  acl           = "private"
  force_destroy = false

  versioning {
    status = "Enabled"
  }

  server_side_encryption_rule {
    sse_algorithm     = "KMS"
    kms_master_key_id = var.kms_key_id
  }

  lifecycle_rule {
    id      = "backups-tier-and-expire"
    enabled = true

    prefix = "${local.app_prefix}/backups/"

    transitions {
      days          = 30
      storage_class = "IA"
    }

    transitions {
      days          = 180
      storage_class = "Archive"
    }

    abort_multipart_upload {
      days = 7
    }

    noncurrent_version_expiration {
      days = 30
    }
  }

  cors_rule {
    allowed_origins = var.cors_origins
    allowed_methods = local.allowed_methods
    allowed_headers = local.allowed_headers
    expose_headers  = local.expose_headers
    max_age_seconds = local.max_age_seconds
  }

  referer_config {
    allow_empty = false
    referers    = local.referer_origins
  }

}

# 阻止公共访问：三个桶都开启，公共 ACL 与公共策略一律拦截。
# provider 2.x 把该能力放在独立资源上，桶资源本身没有 block_public_access 块。
resource "alicloud_oss_bucket_public_access_block" "this" {
  count               = 3
  bucket              = local.buckets[count.index]
  block_public_access = true
}

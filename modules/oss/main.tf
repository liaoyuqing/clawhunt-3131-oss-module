locals {
  name_prefix = "${var.prefix}-${var.env}"

  bucket_media   = "${local.name_prefix}-media"
  bucket_exports = "${local.name_prefix}-exports"
  bucket_backups = "${local.name_prefix}-backups"

  # 应用只在这三个对象前缀下读写，前缀之外一律不授权。
  app_prefix  = "app"
  policy_name = "${local.name_prefix}-oss-app-access"

  allowed_methods = ["GET", "PUT", "HEAD"]
  expose_headers  = ["ETag", "x-oss-request-id", "Content-Length"]
  max_age_seconds = 600
}

# media：会员上传的图片与附件，开版本控制，历史版本 30 天后清理。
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
    prefix  = ""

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
    allowed_headers = ["*"]
    expose_headers  = local.expose_headers
    max_age_seconds = local.max_age_seconds
  }

}

# exports：导出文件，7 天后自动删除；不保留历史版本。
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
    prefix  = ""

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
    allowed_headers = ["*"]
    expose_headers  = local.expose_headers
    max_age_seconds = local.max_age_seconds
  }

}

# backups：逻辑备份与日志归档，开版本控制；30 天转低频，180 天转归档。
# 旧版本随对象一起转档；不做 noncurrent 过期，清理交给运维策略。
# 转 Archive 后读取需先 Restore；恢复脚本与 docs/lifecycle-rules.md 已说明。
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
    prefix  = "app/backups/"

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
  }

  cors_rule {
    allowed_origins = var.cors_origins
    allowed_methods = local.allowed_methods
    allowed_headers = ["*"]
    expose_headers  = local.expose_headers
    max_age_seconds = local.max_age_seconds
  }

}

# 阻止公共访问：三个桶都开启，公共 ACL 与公共策略一律拦截。
# provider 2.x 把该能力放在独立资源上，桶资源本身没有 block_public_access 块。
resource "alicloud_oss_bucket_public_access_block" "this" {
  for_each = {
    media   = alicloud_oss_bucket.media.bucket
    exports = alicloud_oss_bucket.exports.bucket
    backups = alicloud_oss_bucket.backups.bucket
  }

  bucket              = each.value
  block_public_access = true
}

# Referer 白名单：只允许 var.cors_origins 中的站点；空 Referer 放行，供控制台与 API 直连。
resource "alicloud_oss_bucket_referer" "this" {
  for_each = {
    media   = alicloud_oss_bucket.media.bucket
    exports = alicloud_oss_bucket.exports.bucket
    backups = alicloud_oss_bucket.backups.bucket
  }

  bucket              = each.value
  allow_empty_referer = true
  referer_list        = var.cors_origins
}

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

  referer_config {
    allow_empty = false
    referers    = var.cors_origins
  }
}

# exports：导出文件，7 天后自动删除；不保留历史版本。
resource "alicloud_oss_bucket" "exports" {
  bucket        = local.bucket_exports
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

  referer_config {
    allow_empty = false
    referers    = var.cors_origins
  }
}

# backups：逻辑备份与日志归档，开版本控制；30 天转低频，180 天转归档。
resource "alicloud_oss_bucket" "backups" {
  bucket        = local.bucket_backups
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
    prefix  = ""

    transitions {
      days          = 30
      storage_class = "IA"
    }

    transitions {
      days          = 180
      storage_class = "Archive"
    }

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

  referer_config {
    allow_empty = false
    referers    = var.cors_origins
  }
}
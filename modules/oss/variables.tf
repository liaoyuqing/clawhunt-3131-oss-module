variable "prefix" {
  description = "资源名前缀，必须由 TF_VAR_prefix 或 tfvars 提供，模块内无默认值。"
  type        = string
}

variable "env" {
  description = "环境标识，必须由 TF_VAR_env 或 tfvars 提供。"
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.env)
    error_message = "env 只允许 dev/staging/prod。"
  }
}

variable "kms_key_id" {
  description = "KMS 主密钥 ID，必须由 TF_VAR_kms_key_id 或 tfvars 提供。"
  type        = string
}

variable "cors_origins" {
  description = "允许的 https 来源，可带 /* 通配；同时用于 CORS 与 Referer，必须由 TF_VAR_cors_origins 或 tfvars 提供。"
  type        = list(string)

  validation {
    condition     = length(var.cors_origins) > 0 && alltrue([for o in var.cors_origins : can(regex("^https://[a-z0-9][a-z0-9.-]{2,80}(/[*])?$", o))])
    error_message = "cors_origins 必须是非空 https 源列表，可带 /* 通配。"
  }
}

variable "app_role_name" {
  description = "应用 RAM 角色名，必须由 TF_VAR_app_role_name 或 tfvars 提供。"
  type        = string
}

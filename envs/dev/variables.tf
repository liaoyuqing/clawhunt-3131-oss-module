variable "region" {
  description = "OSS 与 RAM 所在地域。"
  type        = string
  default     = "cn-hangzhou"
}

variable "prefix" {
  description = "资源名前缀，必须由 TF_VAR_prefix 或 tfvars 提供。"
  type        = string
}

variable "env" {
  description = "环境标识，必须由 TF_VAR_env 或 tfvars 提供。"
  type        = string
}

variable "kms_key_id" {
  description = "KMS 主密钥 ID（key- 开头的密钥标识），必须由 TF_VAR_kms_key_id 或 tfvars 提供。"
  type        = string
}

variable "cors_origins" {
  description = "工作台与官网域名（https 源），必须由 TF_VAR_cors_origins 或 tfvars 提供。"
  type        = list(string)
}

variable "app_role_name" {
  description = "应用 RAM 角色名，必须由 TF_VAR_app_role_name 或 tfvars 提供。"
  type        = string
}

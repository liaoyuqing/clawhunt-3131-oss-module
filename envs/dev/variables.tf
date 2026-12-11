variable "region" {
  description = "OSS 与 RAM 所在地域。"
  type        = string
  default     = "cn-hangzhou"
}

variable "prefix" {
  description = "资源名前缀。"
  type        = string
  default     = "clawhunt"
}

variable "env" {
  description = "环境标识。"
  type        = string
  default     = "dev"
}

variable "kms_key_id" {
  description = "KMS 主密钥 ID（key- 开头的密钥标识），由密钥管理工单输出。"
  type        = string
}

variable "cors_origins" {
  description = "工作台与官网域名（https 源）。"
  type        = list(string)
  default = [
    "https://workbench.example.com",
    "https://www.example.com",
  ]
}

variable "app_role_name" {
  description = "应用 RAM 角色名。"
  type        = string
  default     = "clawhunt-app-dev"
}

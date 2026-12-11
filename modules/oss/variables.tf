variable "prefix" {
  description = "资源名前缀，用于桶名、RAM 策略名，全部小写并参与 DNS 桶名：前缀-环境-用途。"
  type        = string
  default     = "clawhunt"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,20}$", var.prefix))
    error_message = "prefix 只允许小写字母、数字和短横线，2 到 21 位，且以字母开头。"
  }
}

variable "env" {
  description = "环境标识，参与桶名与资源命名。"
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.env)
    error_message = "env 只允许 dev、staging、prod 三者之一。"
  }
}

variable "kms_key_id" {
  description = "OSS 默认加密使用的 KMS 主密钥 ID，三个桶统一走 SSE-KMS。"
  type        = string

  validation {
    condition     = length(trimspace(var.kms_key_id)) > 0
    error_message = "kms_key_id 不能为空：私有桶必须使用 KMS 托管密钥加密。"
  }
}

variable "cors_origins" {
  description = "允许跨域与写入 Referer 白名单的站点来源，必须带协议且不含路径，例如 https://workbench.example.com。"
  type        = list(string)

  validation {
    condition = length(var.cors_origins) > 0 && alltrue([
      for origin in var.cors_origins : can(regex("^https://[a-z0-9][a-z0-9.-]{2,80}$", origin))
    ])
    error_message = "cors_origins 至少一项，每项必须是 https 源，禁止通配符、端口抽象与路径，例如 https://workbench.example.com。"
  }
}

variable "app_role_name" {
  description = "应用侧 RAM 角色名，最小权限策略会附加到该角色上。"
  type        = string

  validation {
    condition     = length(trimspace(var.app_role_name)) > 0
    error_message = "app_role_name 不能为空：策略必须挂到具体的应用角色上。"
  }
}

variable "prefix" {
  type    = string
  default = "clawhunt"
}

variable "env" {
  type = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.env)
    error_message = "env 只允许 dev/staging/prod。"
  }
}

variable "kms_key_id" {
  type = string
}

variable "cors_origins" {
  type = list(string)

  validation {
    condition     = length(var.cors_origins) > 0 && alltrue([for o in var.cors_origins : can(regex("^https://[a-z0-9][a-z0-9.-]{2,80}$", o))])
    error_message = "cors_origins 必须是非空 https 源列表。"
  }
}

variable "app_role_name" {
  type = string
}

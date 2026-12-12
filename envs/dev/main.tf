terraform {
  required_version = ">= 1.6.0"
  required_providers {
    alicloud = {
      source  = "aliyun/alicloud"
      version = "~> 2.3"
    }
  }
}
provider "alicloud" {
  region = "cn-chengdu"
}
variable "prefix" {}
variable "env" {}
variable "kms_key_id" {}
variable "cors_origins" {
  type = list(string)
}
variable "app_role_name" {}
module "oss" {
  source        = "../../modules/oss"
  prefix        = var.prefix
  env           = var.env
  kms_key_id    = var.kms_key_id
  cors_origins  = var.cors_origins
  app_role_name = var.app_role_name
}

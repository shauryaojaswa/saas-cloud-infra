variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Name prefix for AWS resources"
  type        = string
  default     = "saas-infra"
  validation {
    condition     = can(regex("^[a-z0-9-]{3,20}$", var.project_name))
    error_message = "project_name must be lowercase alphanumeric/hyphens, 3-20 chars."
  }
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.20.0.0/16"
}

variable "container_image" {
  description = "Container image URI for ECS Fargate tasks"
  type        = string
  default     = "ghcr.io/shauryaojaswa/saas-cloud-infra:latest"
}

variable "desired_count" {
  description = "Number of ECS tasks"
  type        = number
  default     = 2
  validation {
    condition     = var.desired_count >= 1
    error_message = "desired_count must be at least 1."
  }
}

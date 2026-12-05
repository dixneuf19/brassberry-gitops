output "terraform_token" {
  description = "Token used by terraform/cloudflare (read through remote state)"
  value       = cloudflare_account_token.terraform.value
  sensitive   = true
}

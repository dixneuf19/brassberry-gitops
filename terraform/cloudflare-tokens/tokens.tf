locals {
  account_id = "8d7aaf8186a768aa8c2dcfc2a368d7aa"
  zone_id    = "b5951af72b9fe8129ac777dca9a45f23" # mangococo.fr

  # Permission group names as listed by `scripts/cf-token.py permissions` in terraform/cloudflare
  terraform_account_permissions = [
    "Workers Scripts Write",
    "Email Routing Addresses Write",
    "Email Sending Write",
  ]
  terraform_zone_permissions = [
    "Zone Read",
    "DNS Write",
    "Email Routing Rules Write",
  ]

  account_scope = "com.cloudflare.api.account"
  zone_scope    = "com.cloudflare.api.account.zone"

  permission_groups = data.cloudflare_account_api_token_permission_groups_list.all.result
  account_group_ids = { for g in local.permission_groups : g.name => g.id... if contains(g.scopes, local.account_scope) }
  zone_group_ids    = { for g in local.permission_groups : g.name => g.id... if contains(g.scopes, local.zone_scope) }
}

data "cloudflare_account_api_token_permission_groups_list" "all" {
  account_id = local.account_id
}

resource "cloudflare_account_token" "terraform" {
  account_id = local.account_id
  name       = "terraform-cloudflare (terraform/cloudflare-tokens)"

  policies = [
    {
      effect            = "allow"
      permission_groups = [for name in local.terraform_account_permissions : { id = local.account_group_ids[name][0] }]
      resources         = jsonencode({ "${local.account_scope}.${local.account_id}" = "*" })
    },
    {
      effect            = "allow"
      permission_groups = [for name in local.terraform_zone_permissions : { id = local.zone_group_ids[name][0] }]
      resources         = jsonencode({ "${local.zone_scope}.${local.zone_id}" = "*" })
    },
  ]
}

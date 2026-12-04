# Post-swap adoption: stable tailnet name for the new device, stale sibling
# records deleted. Runs where terraform runs and needs bash, curl, jq: present
# on the laptop, and in the burrito runner via images/burrito-runner.
resource "terraform_data" "tailnet_adopt" {
  triggers_replace = oci_core_instance.oracle-arm.id

  provisioner "local-exec" {
    working_dir = path.module
    command     = "./scripts/tailnet-adopt.sh oracle-arm-${random_id.hostname_suffix.hex} oracle-arm"
  }
}

resource "tailscale_tailnet_key" "reverse_proxy" {
  description         = "oracle-arm reverse proxy - managed by terraform"
  reusable            = true
  preauthorized       = true
  recreate_if_invalid = "always"
  tags                = ["tag:brassberry"]
}

resource "tailscale_acl" "this" {
  acl = file("${path.module}/tailscale-policy.hujson")
}

import {
  to = tailscale_acl.this
  id = "acl"
}

# Single use: spent when devbox first joins, read by terraform/proxmox via remote state
resource "tailscale_tailnet_key" "devbox" {
  description         = "devbox first boot - managed by terraform"
  reusable            = false
  preauthorized       = true
  recreate_if_invalid = "always"
  tags                = ["tag:devbox"]

  depends_on = [tailscale_acl.this]
}

output "devbox_tailscale_auth_key" {
  value     = tailscale_tailnet_key.devbox.key
  sensitive = true
}

# Homelab hosts joined by hand as a user: tagged and with key expiry off, like the Pis
locals {
  homelab_device_tags = {
    jonbonas       = ["tag:proxmox"]
    "k8s-worker-1" = ["tag:brassberry"]
  }
}

data "tailscale_device" "homelab" {
  for_each = local.homelab_device_tags
  hostname = each.key
}

resource "tailscale_device_tags" "homelab" {
  for_each  = local.homelab_device_tags
  device_id = data.tailscale_device.homelab[each.key].node_id
  tags      = each.value

  depends_on = [tailscale_acl.this]
}

resource "tailscale_device_key" "homelab" {
  for_each            = local.homelab_device_tags
  device_id           = data.tailscale_device.homelab[each.key].node_id
  key_expiry_disabled = true
}

data "terraform_remote_state" "cloudflare_tokens" {
  backend = "s3"

  config = {
    bucket = "dixneuf19-tfstates"
    key    = "cloudflare-tokens/terraform.tfstate"
    region = "fr-par"

    endpoints = {
      s3 = "https://s3.fr-par.scw.cloud"
    }

    # Required for S3-compatible backends (non-AWS)
    skip_credentials_validation = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_s3_checksum            = true
  }
}

provider "cloudflare" {
  api_token = data.terraform_remote_state.cloudflare_tokens.outputs.terraform_token
}

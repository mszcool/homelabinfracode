# Terraform Quick Start

This operator walkthrough plans against `envlocaldev`, not production. See
[Environments](../02-architecture.md#environments) before choosing a target.

## Prerequisites

- Terraform 1.5 or later and an Incus client configured with the intended
  environment's remotes and client certificates. See [Environment Setup](../03-environment-setup.md)
  for tool installation and [Incus client certificates](../incus-host/incus-client-certificates.md)
  for client credentials.
- Access to the local development tfvars and, when the config refers to
  1Password items, the test vault.
- The required Incus networks, pools, projects, and profiles are already
  provisioned. OCI workloads also need an OCI image remote configured in Incus.

## Plan a local development ring

Run these examples **from the repository root**. If the tfvars use 1Password,
start a test read session using [Environment Setup](../03-environment-setup.md#step-7-configure-1password-cli).

If Terraform should pass that token to a post-provisioning Ansible playbook, see
[Secrets and state](TERRAFORM-README.md#secrets-and-state).

```bash
terraform -chdir=terraform init
terraform -chdir=terraform workspace select dev-ring0
terraform -chdir=terraform workspace show
```

Confirm the workspace output is `dev-ring0`, the tfvars contains `ring = "ring0"`,
and your Incus client points at the intended remotes. If the workspace is
missing, do not create an empty replacement for existing state. Use
`terraform -chdir=terraform workspace new dev-ring0` only when initializing
intentionally new local development state.

```bash
terraform -chdir=terraform plan -var-file=../configs.private/envlocaldev/ring0.tfvars
```

`plan` previews changes without applying them. Review the resource addresses,
target remotes, Incus project (`default` for these development tfvars), and all
creates, replacements, and destroys. Stop if the target or changes are unexpected.
The workspace check warns in the `default` Terraform workspace; it does not
block execution or verify that the selected workspace matches the tfvars.

For the next ring, use `dev-ring1` with `envlocaldev/ring1.tfvars`. See
[Workspaces and variable files](TERRAFORM-README.md#workspaces-and-variable-files)
for the naming and state model and the [VM example](TERRAFORM-README.md#vm-example)
for the current input shape.

## Apply only when intended

After reviewing the plan, recheck the workspace and tfvars. If you intend to
change the local development environment, use interactive `apply` and review its
fresh plan before confirming:

```bash
terraform -chdir=terraform apply -var-file=../configs.private/envlocaldev/ring0.tfvars
```

After an apply, `terraform -chdir=terraform output` shows outputs for the selected
workspace. Use `terraform -chdir=terraform state list` to inspect its tracked
addresses.

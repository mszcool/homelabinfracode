# Environment Setup

This document explains how to prepare an Ansible control host (the machine from which you run playbooks and Terraform deployments) with all required dependencies.

## Prerequisites

The control host must be a Linux machine (Ubuntu/Debian recommended) with:

- **Python 3.12+** with pip
- **Git** (to clone the repository and the private config submodule)
- **A Python virtual environment** at `~/pythonvenv/default/` (used by `ansible.cfg`)
- **1Password CLI** (`op`) installed for secrets resolution
- **Terraform 1.5+** installed for VM provisioning
- **Incus client** installed for remote Incus management

## Step 1: Create the Python Virtual Environment

Ansible is configured (in `ansible.cfg`) to use a Python interpreter at `~/pythonvenv/default/bin/python3`:

```bash
python3 -m venv ~/pythonvenv/default
source ~/pythonvenv/default/bin/activate
```

All subsequent steps should be run with this virtual environment active.

## Step 2: Clone the Repository

```bash
git clone https://github.com/mszcool/homelabinfracode.git
cd homelabinfracode

# Initialize the private config submodule (if you have access)
git submodule update --init --recursive
```

## Step 3: Install Ansible and Dependencies

Run the bootstrap script which installs Ansible, required pip packages, and all Galaxy collections:

```bash
./initAnsibleHost.sh
```

This script performs:

1. **pip install**: `ansible`, `ansible-pylibssh`, `netaddr`
2. **Galaxy collections**: Installs from `ansible-requirements.yaml` to `~/.ansible/collections`
3. **Collection fixes**: Applies patches for known issues (e.g., `arensb.truenas` v1.14.x)
4. **Verification**: Checks that all required collections are present

### Required Ansible Collections

| Collection | Version | Purpose |
|------------|---------|---------|
| `community.general` | >= 10.5.0 | 1Password lookup, general utilities |
| `community.routeros` | >= 3.16.0 | *(Legacy)* MikroTik RouterOS API and CLI |
| `community.crypto` | >= 2.20.0 | X.509 key/CSR/cert generation for PKI primitives |
| `ansible.netcommon` | >= 8.0.0 | *(Legacy)* Network device connectivity (SSH to the MikroTik router) |
| `arensb.truenas` | >= 0.1.0 | TrueNAS Scale API modules |
| `pfsensible.core` | >= 0.6.1 | pfSense management (optional/future) |

> The UniFi network fabric needs **no extra collection** — it talks to the local UniFi API with the built-in `ansible.builtin.uri` module (integration API + internal `rest/*`), authenticating with the console API key.

## Step 4: Install Localhost Packages

Install OS-level packages required by playbooks that run tasks on the control host (ISO generation, SSH connectivity):

```bash
ansible-playbook -i localhost, playbooks/prepare-localhost.yaml
```

This installs:

| Package | Used By | Purpose |
|---------|---------|---------|
| `whois` | ISO generation playbooks | `mkpasswd` utility for yescrypt password hashing |
| `xorriso` | ISO generation playbooks | ISO 9660 filesystem manipulation |
| `isolinux` | ISO generation playbooks | ISO boot loader |
| `p7zip-full` | ISO generation playbooks | 7z archive extraction (Ubuntu ISO) |
| `genisoimage` | ISO generation playbooks | ISO image creation |
| `python3-paramiko` | *(Legacy)* RouterOS playbooks | SSH library for router communication |

### Sudo authentication timeout

On systems using `sudo-rs`, Ansible may not recognize its password prompt and
report `Timed out waiting for become success or become password prompt`. If
classic sudo is available as `/usr/bin/sudo.ws`, retry with:

```bash
ansible-playbook -i localhost, playbooks/prepare-localhost.yaml \
  -e incus_repo_channel=stable \
  -e ansible_become_exe=/usr/bin/sudo.ws \
  --ask-become-pass
```

This selects classic sudo only for this playbook invocation.

## Step 5: Install Terraform

```bash
# Download and install Terraform (or use your package manager)
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install terraform

# Initialize the Terraform workspace
cd terraform
terraform init
```

Use the existing workspace for your [environment and ring](02-architecture.md#environments). Do not create a new workspace simply because selection failed: an empty state may plan to recreate managed infrastructure. See the [Terraform Quick Start](terraform/QUICKSTART.md) for the local-dev workflow.

## Step 6: Install and Configure the Incus Client

The Incus client is needed for remote management of Incus nodes and for Terraform's Incus provider:

The [localhost setup playbook](../playbooks/prepare-localhost.yaml) defaults to
the `lts-7.0` channel, which supports OCI image remotes. To use the `stable`
channel instead, run these commands from the repository root:

```bash
# Install or upgrade the Incus client with OCI support
ansible-playbook -i localhost, playbooks/prepare-localhost.yaml \
  -e incus_repo_channel=stable

# Verify the client is version 6.3 or later
incus --version

# Generate client certificates (first time only)
./scripts/manage-incus-client-certs.sh generate my-workstation

# Add remote Incus servers
./scripts/manage-incus-client-certs.sh add-remote <remote-name> <ip-address> [port]
```

Add `--ask-become-pass` to the playbook command if sudo requires a password.
For sudo-rs prompt timeouts, see [Sudo authentication timeout](#sudo-authentication-timeout).
Upgrading the client does not require regenerating existing client certificates.

After generating certificates:
1. **Back up the private key** to your password manager: `./scripts/manage-incus-client-certs.sh backup`
2. **Save the public cert** for Git: `./scripts/manage-incus-client-certs.sh extract > configs.private/.../trusted-client-certs/my-workstation.crt`
3. **Deploy the cert to Incus nodes** using the Ring 0a playbook (see [Ring 0a documentation](05-ring0a-automated.md))

See [Incus Client Certificates](incus-host/incus-client-certificates.md) for the complete certificate management guide.

### Add Docker Hub as an image remote

The Terraform configuration uses the `docker:` remote for OCI images. Add it
to the Incus client configuration used for Terraform (requires Incus 6.3 or
later):

```bash
incus remote add docker https://docker.io --protocol=oci
incus remote list
```

## Step 7: Configure 1Password CLI

Install the [1Password CLI](https://developer.1password.com/docs/cli/get-started) and sign in as the operator. The [session helper](../scripts/op-session.sh) accepts an environment (`test` or `prod`) and access mode (`read` or `write`). Always specify both: omitting the environment defaults to `prod`. A leading duration is legacy syntax that overrides the service-account lifetime, not the shell session duration.

```bash
# Operator: from the repository root, establish a read session for local dev.
session=$(./scripts/op-session.sh test read) && eval "$session"
unset session
```

Start the session before running live commands. Use `write` only when a task explicitly writes to the selected vault (for example, attaching a newly generated root CA key). Do not continue if the helper fails. This helper's `test` selector means the `HomeLab-Test` vault; it does not select an Ansible inventory or Terraform workspace.

For the ring runbook examples, set `ENV_DIR` to the repo-relative overlay directory and `RING_WORKSPACE` to the matching existing workspace where Terraform is used. For example, the local-dev Ring 1 pair is `ENV_DIR=configs.private/envlocaldev` and `RING_WORKSPACE=dev-ring1`. For local dev, add `-i configs.private/envprod/inventory/` immediately before each `-i "${ENV_DIR}/inventory/"` in runbook Ansible commands. This makes the stack match the one described in [Environments](02-architecture.md#environments). Terraform commands keep using only the local-dev `ring<N>.tfvars`. Make sure `TF_WORKSPACE` is not overriding workspace selection. Verify the pair against [Environments](02-architecture.md#environments) and check actual targets before proceeding. Only the operator, or the dev test runner agent for `envlocaldev`, runs these procedures. Foundation and maintenance procedures may target shared physical hosts even with the local-dev overlay.

The session script creates a short-lived service account token with `read_items` access to the appropriate vault (`HomeLab-Prod` or `HomeLab-Test`).

## Step 8: Create PKI 1Password Items (one-time, per environment)

The step-ca bootstrap playbooks (Ring 0) and the JWK reconciler (Ring 0a) read passphrases from three 1Password items that must exist **before** the first bootstrap run. Item names follow `Step CA <Role> <env_id>` where `<env_id>` is the value of `step_ca_env_id` for the environment (e.g., `Test`).

| 1Password item | Required field | Purpose |
|----------------|----------------|---------|
| `Step CA Root <env_id>` | password | Encrypts the Root CA private key (stored as `rootcakeyenc` attachment on the same item after first bootstrap) |
| `Step CA Intermediate <env_id>` | password | Encrypts the Intermediate CA private key inside `$STEPPATH/secrets/intermediate_ca_key` |
| `Step CA JWK Controller <env_id>` | password | Protects the JWK provisioner; clients (issue-cert primitives) pass this to `step ca sign` |

Map these to the inventory vault block (example `vault_step_ca` for envtest):

```yaml
# configs/envtest/inventory/group_vars/all/vault.yaml (example)
vault_step_ca:
  root_ca_password:           "{{ lookup('community.general.onepassword', 'Step CA Root Test',           field='password', vault='HomeLab-Test') }}"
  intermediate_password:      "{{ lookup('community.general.onepassword', 'Step CA Intermediate Test',   field='password', vault='HomeLab-Test') }}"
  jwk_controller_password:    "{{ lookup('community.general.onepassword', 'Step CA JWK Controller Test', field='password', vault='HomeLab-Test') }}"
```

No `step` CLI is required on the control host — all `step` commands run inside the step-ca container via `incus exec`.

## Ansible Configuration Reference

The `ansible.cfg` file configures:

```ini
[defaults]
interpreter_python = ~/pythonvenv/default/bin/python3
inventory = ./configs/envbase/,./configs/envtest/inventory/
collections_path = ~/.ansible/collections:~/pythonvenv/default/lib/python3.12/site-packages
```

- **Default inventory**: Points to the test environment. Override with `-i` for production.
- **Python interpreter**: Uses the virtual environment Python.
- **Collections path**: Searches both Galaxy install directory and pip site-packages.

## Validation

After setup, validate that everything works:

```bash
# Validate inventory structure
./scripts/validate-inventory.sh test
./scripts/validate-inventory.sh production  # if configs.private is available

# Validate playbook syntax
./scripts/validate-playbooks.sh test
./scripts/validate-playbooks.sh production

# Verify Terraform can initialize
cd terraform && terraform init && terraform validate
```

## Summary Checklist

- [ ] Python 3.12+ virtual environment at `~/pythonvenv/default/`
- [ ] Repository cloned with submodules (`git submodule update --init`)
- [ ] `./initAnsibleHost.sh` completed successfully
- [ ] `ansible-playbook -i localhost, playbooks/prepare-localhost.yaml` completed
- [ ] Terraform installed and `terraform init` successful
- [ ] Incus client installed and configured with remotes
- [ ] 1Password CLI installed and session creation works
- [ ] PKI 1Password items (`Step CA Root/Intermediate/JWK Controller <env_id>`) created with password fields
- [ ] Inventory validation passes
- [ ] Playbook syntax validation passes

## Further Reading

- [Principles & Ring Model](01-principles.md) — Why the project is structured this way
- [Architecture Overview](02-architecture.md) — Detailed automation and infrastructure architecture
- [Ring 0 Setup](04-ring0-setup.md) — Next steps after environment setup

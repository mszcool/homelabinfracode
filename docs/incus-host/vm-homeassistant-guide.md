# Home Assistant OS VM on Incus — Deployment Guide

> **Context**: This guide covers deploying Home Assistant Operating System (HAOS) as a KVM virtual machine on an Incus-based virtualization host. HAOS is an appliance image — it manages its own OS, updates, add-ons, and container runtime internally.
>
> **Note on paths**: Run deployment examples from the repository root. Replace `<env>`, `<ring1-workspace>`, `<remote>` and `<ring1-project>` with values for the same target environment. The public `configs/envtest/inventory/` is a sample overlay.

## Overview

Home Assistant OS runs as a full virtual machine booted from a pre-built QCOW2 appliance image. Unlike standard VMs provisioned from cloud images, HAOS:

- Has **no cloud-init** support — initial setup happens via the web UI
- Includes the **QEMU guest agent** but **not the Incus agent** — Terraform/Incus cannot wait for agent readiness
- Requires **UEFI boot** with **Secure Boot disabled**
- Manages its own Docker/container runtime internally for add-ons and integrations

## Prerequisites

1. **Incus Host Setup**: A configured Incus cluster with at least one available remote
2. **Storage Pool**: An Incus storage pool (e.g., `incus-instances`) with sufficient space
3. **Network**: The intended environment's Incus network and DHCP (for example, `phys-br` for LAN access or `iso-nat` for an isolated environment)
4. **QCOW2 Image Downloaded**: The HAOS QCOW2 image must exist locally; the import playbook can decompress `.xz` files

## Deployment Workflow

### Step 1: Download the HAOS QCOW2 Image

Use `source_url` and `source_local` from the HAOS entry under `qcow2_images`
in [the shared Incus inventory](../../configs/envbase/group_vars/incus_scope/host-incus-cluster.yaml),
or the environment override of that list. Download the configured image to
`source_local`. The playbook expects the file to exist; it does not download it.

### Step 2: Import the QCOW2 Image into Incus

Use the Ring 0a playbook to import the QCOW2 file as an Incus VM image:

```bash
# Import the configured images to the selected Incus remote
ansible-playbook playbooks/ring0a/host-incus-import-qcow2.yaml \
  -i configs/envbase/ -i "configs.private/<env>/inventory/" \
  --limit "<incus-inventory-host>"
```

The playbook will:
1. Validate the local QCOW2 file exists
2. Check if the configured image alias already exists in the target project (skips if present)
3. Generate the required `metadata.yaml` / `metadata.tar.gz` (Incus requires a metadata tarball alongside the disk image)
4. Import the image via `incus image import metadata.tar.gz <qcow2-file>` with the configured alias

To verify the import succeeded:

```bash
incus image list "<remote>:" --project="<ring1-project>" | grep haos
```

### Step 3: Deploy the VM with Terraform

The Home Assistant VM is defined in `configs.private/<env>/ring1.tfvars`.
Its `image` value is the bootstrap alias, and must match the effective
`qcow2_images` entry's `name`. The imported alias has to be visible on the
VM's target remote in the environment's resolved Ring 1 project.

```bash
terraform -chdir=terraform workspace select "<ring1-workspace>"
terraform -chdir=terraform plan -var-file="../configs.private/<env>/ring1.tfvars"
```

Review the plan before applying it. Key Terraform settings (illustrative values):

```hcl
"home-assistant" = {
  target_remote           = "<remote>"
  incus_profile           = "default"
  storage_pool            = "incus-instances"
  type                    = "virtual-machine"
  image                   = "<imported-haos-alias>"
  cpu_cores               = 2
  memory_gb               = 4
  system_disk_gb          = 256
  network_bridge          = "phys-br"
  mac_address             = "<home-assistant-mac>"
  enable_boot_autostart   = true
  wait_for_network        = false                 # HAOS has no Incus agent
  # No cloud-init, SSH key, or root password — HAOS is an appliance
  root_username           = "admin"
  root_password           = ""
  ssh_public_key          = ""
  data_disks              = []
}
```

Terraform will:
1. Create a KVM virtual machine referencing the selected HAOS image alias
2. Allocate 4 GB RAM, 2 vCPU, and a 256 GB root disk
3. Attach the VM to the configured network with the specified MAC address
4. Boot with UEFI firmware and Secure Boot disabled
5. Skip waiting for the Incus agent (since HAOS doesn't include one)

### Step 4: Access the Home Assistant Web UI

After the VM boots (allow 2–5 minutes for first boot):

1. **Find the VM's IP address**:
   ```bash
   # Via Incus (may show if QEMU guest agent responds)
   incus list "<remote>:" --project="<ring1-project>" | grep home-assistant

   # Or check your DHCP server / router for the assigned IP
   # The configured MAC address can help identify the lease
   ```

2. **Open the web UI** at:
   ```
   http://<vm-ip>:8123/
   ```
   Or try:
   ```
   http://homeassistant.local:8123/
   ```

3. **Complete the onboarding wizard**: Create your user account, set location, and configure initial integrations.

## Resource Requirements

| Resource | Minimum | Recommended | This Config |
|----------|---------|-------------|-------------|
| CPU      | 2 vCPU  | 2+ vCPU     | 2 vCPU      |
| Memory   | 2 GB    | 4+ GB       | 4 GB        |
| Disk     | 32 GB   | 64+ GB      | 256 GB      |

> **Note**: The generous 256 GB disk allocation accommodates add-on storage (media, databases, recorder history), backups, and long-term growth. HAOS manages disk space internally.

## Updating HAOS

Home Assistant OS updates are managed **from within the Home Assistant UI** — not via Incus or Terraform:

1. Go to **Settings** → **System** → **Updates**
2. Apply available updates (OS, Core, Supervisor, add-ons)

The QCOW2 alias is a **new VM bootstrap setting**, not the installed HAOS
version. An in-guest update does not change the alias. Editing Terraform's
`image` on an existing VM can propose replacing the appliance; do not use
an alias change for routine updates.

## Troubleshooting

### VM Won't Start

```bash
# Check VM logs
incus info "<remote>:home-assistant" --show-log --project="<ring1-project>"

# Verify the image was imported
incus image list "<remote>:" --project="<ring1-project>" | grep haos

# Check VM configuration
incus config show "<remote>:home-assistant" --project="<ring1-project>"
```

### Cannot Reach Web UI

1. **Check VM is running**:
   ```bash
   incus list "<remote>:" --project="<ring1-project>" | grep home-assistant
   ```

2. **Check network connectivity**: Ensure the VM's bridge network has DHCP and the VM obtained an IP.

3. **Allow time for first boot**: HAOS performs initial setup on first boot which can take several minutes.

4. **Console access** (for debugging boot issues):
   ```bash
   incus console "<remote>:home-assistant" --project="<ring1-project>"
   ```
   Press `Ctrl+a` then `q` to exit the console.

### Image Import Fails

Check that the file at `source_local` matches the expected download and that
the inventory host is registered as a local Incus remote. Check the import
output for the target project and alias; importing an alias into a different
project does not make it available to the intended VM.

## Security Considerations

- HAOS exposes port **8123** (HTTP) on its LAN IP — consider placing it behind a reverse proxy with TLS for production use
- The onboarding wizard is only available once — complete it promptly after first boot
- Enable **multi-factor authentication** in the Home Assistant user profile
- Keep HAOS and all add-ons updated via the built-in update mechanism
- If using Authentik (also deployed in ring1), consider configuring Home Assistant's [OpenID Connect integration](https://www.home-assistant.io/integrations/openid_connect/) for SSO

## Integration with Existing Infrastructure

This deployment integrates with the homelab infrastructure:

- **MQTT**: The `mosquitto-broker` container (also in ring1) provides MQTT messaging for IoT devices. Configure the [MQTT integration](https://www.home-assistant.io/integrations/mqtt/) in Home Assistant to connect to the broker's IP.
- **Authentik**: The Authentik identity provider (also in ring1) can provide SSO for the Home Assistant web UI.
- **Network**: HAOS uses its environment's Ring 1 network. Check routes and firewall policy from the client to the appliance, especially when using an isolated network.

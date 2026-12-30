# Architecture Overview

This document covers both the infrastructure architecture (what physical and logical components make up the homelab) and the automation architecture (how Ansible playbooks, Terraform modules, inventory, and secrets management are structured).

## Infrastructure Architecture

### Physical Topology

```
                    ┌──────────────┐
                    │   Internet   │
                    └──────┬───────┘
                           │ WAN
                    ┌──────┴──────┐
                    │ UniFi Cloud │
                    │   Gateway   │
                    │ (Ring 0)    │
                    └──────┬──────┘
                           │ LAN / VLANs
            ┌──────────────┼──────────────┐
            │              │              │
     ┌──────┴──────┐┌──────┴──────┐┌──────┴──────┐
     │ Incus Node 1││ Incus Node 2││ Edge Devices│
     │ (compute)   ││ (compute)   ││ (Raspberry  │
     │             ││             ││  Pi bridge) │
     └──────┬──────┘└──────┬──────┘└─────────────┘
            │              │
     ┌──────┴──────────────┴──────┐
     │     Virtual Machines       │
     │  ┌─────────┐ ┌──────────┐  │
     │  │TrueNAS  │ │ Samba4   │  │
     │  │Scale VM │ │ AD DC VM │  │
     │  │(storage)│ │(identity)│  │
     │  └─────────┘ └──────────┘  │
     │  ┌─────────┐ ┌──────────┐  │
     │  │ k3s     │ │ App VMs  │  │
     │  │ cluster │ │ (Ring 1) │  │
     │  └─────────┘ └──────────┘  │
     └────────────────────────────┘
```

### Component Inventory

#### Ring 0 — Foundational Components

| Component | Role | Type | Notes |
|-----------|------|------|-------|
| **UniFi Cloud Gateway** | Network gateway, zone-based firewall, DHCP, VLANs, WLANs, WAN forwards | Physical appliance | Managed via the local UniFi API (integration + `rest/*`); MikroTik router is the legacy/rollback alternative |
| **Incus Compute Nodes** | Virtualization hosts (VMs + containers) | Bare-metal Ubuntu servers | LVM storage pools, macvlan + NAT networking |
| **TrueNAS Scale** | Network-attached storage (SMB, NFS), snapshots | VM on Incus (PCIe passthrough) | SATA controller passed through for direct disk access |
| **Samba4 AD DC** | Active Directory, DNS, Kerberos, LDAP | VM on Incus | Centralized identity for all services |
| **step-ca** | Internal X.509 Certificate Authority (root + intermediate) | OCI container on Incus | Root key in 1Password, intermediate key in container $STEPPATH volume |
| **Edge Devices** | WiFi bridging (optional) | Raspberry Pi | Bridge remote network segments |

#### Ring 1 — Operations Components

| Component | Role | Type | Notes |
|-----------|------|------|-------|
| **k3s Cluster** | Kubernetes orchestration | VMs on Incus | Lightweight k8s for containerized workloads |
| **Authentik** | OAuth/OIDC SSO provider | Container (planned) | Security token service |
| **MQTT Broker** | Event messaging | Container | IoT and home automation messaging (Mosquitto) |
| **Home Assistant** | Home automation | VM on Incus | TLS via step-ca (Ring 0), MQTT broker, MariaDB recorder |

#### Ring 2 — Application Components

| Component | Role | Type | Notes |
|-----------|------|------|-------|
| **Syncthing** | File synchronization | TrueNAS Docker app | Deployed via TrueNAS apps system |
| **Paperless NGX** | Document management | Container (planned) | OCR and document archival |

### Networking Architecture

The **UniFi Cloud Gateway** manages all network segments (the legacy MikroTik router remains available for rollback):

- **WAN**: DHCP client to the upstream ISP, with inbound port-forwards
- **Networks / VLANs**: per-zone L3 networks (mgmt, trusted, kids, guest, media, servers, iot) with DHCP pools and reservations
- **Zone-Based Firewall**: networks grouped into firewall zones (Mgmt, Trusted, Filtered, Guest, Servers, IoT) with zone-to-zone allow/deny policies
- **WLANs**: WPA2/WPA3 SSIDs bound to their zone's network
- **DHCP**: static (fixed-IP) reservations for known devices + local DNS names

The vendor-neutral intent schema (`group_vars/network_fabric/`) is compiled to UniFi API calls by a translator, so the same IP plan (`common-seeds.yaml`) drives both the UniFi and legacy MikroTik configs.

Incus nodes provide two network modes for VMs:

- **macvlan (phys-br)**: Bridged directly to the physical network — VMs get LAN IPs
- **NAT (iso-nat)**: Internal network with NAT — used for isolated workloads

### Storage Architecture

TrueNAS Scale runs as a VM on Incus with PCIe/SATA controller passthrough, giving it direct access to physical disks. It provides:

- **ZFS storage pools**: Mirrored or RAID-Z configurations
- **Dataset hierarchies**: Organized by purpose with inheritance (compression, ACL type, record size)
- **SMB shares**: Windows-compatible file sharing, integrated with Active Directory
- **NFS shares**: Linux-compatible exports for VM and container mounts
- **NFSv4 ACLs**: Fine-grained access control based on AD groups and users
- **Docker/Apps**: Built-in container runtime for Ring 2 applications

### Identity Architecture

Samba4 AD DC provides centralized identity:

- **Active Directory domain**: Users, groups, organizational units synced across all services
- **DNS**: Authoritative DNS for the local domain
- **Kerberos**: Single sign-on authentication
- **LDAP**: Directory services for service integration
- **TrueNAS integration**: AD domain join for unified file access permissions

### PKI Architecture

`step-ca` (Smallstep) runs as an OCI container on Incus and acts as the internal Certificate Authority for the homelab. It is a Ring 0 *peer* of identity/storage/networking — never consumed by Incus or Samba4 themselves (see the layering invariant in [01-principles.md](01-principles.md)).

- **Two-tier hierarchy**: a long-lived **Root CA** (NIST P-384, 10 years) signs a shorter-lived **Intermediate CA**, which signs leaf certificates for services.
- **Root key custody**: the encrypted Root CA private key lives only as a 1Password document attachment (`rootcakeyenc` on item `Step CA Root <env_id>`). It is never written to a container or VM. The public Root CA cert is published to `configs/envbase/pki/homelab-<env_id_lower>-root-ca.crt` so it can be imported on client devices.
- **Intermediate key custody**: lives inside the step-ca container's persistent `$STEPPATH` volume (a dedicated Incus storage volume), encrypted with the passphrase from `vault_step_ca.intermediate_password` in 1Password.
- **Provisioner**: a single **JWK provisioner** (named via `step_ca_jwk_provisioner_name`) authenticates issuance requests with a password from 1Password. The JWK key pair itself is also backed up to 1Password as document attachments so that destroying the container does not require rotating the provisioner.
- **Trust distribution**: clients (browsers, OS keychains, mobile devices) only need to import the **Root CA** public cert once. Leaves are served with the intermediate appended, so the chain validates without per-leaf trust.
- **SAN policy**: enforced by step-ca on every issuance request. step-ca requires the wildcard `*` to be the leading label and only allows one wildcard per rule, so deeper service names are covered by enumerating per-service entries like `*.homeassistant.<localdomain>`.
- **Issuance integration**: Ring 1 / Ring 2 service playbooks call the shared primitive `playbooks/tasks/pki/issue-cert-stepca.yaml` (or the local-only fallback `issue-cert-selfsigned.yaml`) to request a cert; the primitive handles CSR generation on the controller, signing inside the step-ca container, and idempotent reuse of unexpired certs.

## Automation Architecture

### Repository Layout

```
homelabinfracode/                    # Main public repository
├── ansible.cfg                      # Global Ansible configuration
├── ansible-requirements.yaml        # Galaxy collection dependencies
├── initAnsibleHost.sh               # Bootstrap script for control host
├── configs/
│   ├── envbase/                     # Base inventory (shared across envs)
│   │   ├── hosts.yaml               # Group hierarchy definition
│   │   ├── home_assistant_files/    # Shared Home Assistant configuration
│   │   ├── pki/                     # Shared public PKI material
│   │   └── group_vars/              # Per-group variable files
│   │       ├── all/                  # Global variables + secrets vault example
│   │       ├── incus_scope/          # Incus cluster shared config
│   │       ├── network_fabric/       # UniFi fabric intent (zones, VLANs, firewall, WLANs)
│   │       ├── mainrouter/           # (Legacy) MikroTik router config
│   │       ├── truenas/              # TrueNAS setup + ongoing config
│   │       ├── identityprovider/     # Samba4 AD config + identity definitions
│   │       └── edge_devices/         # Raspberry Pi edge configs
│   ├── envtest/                     # Public sample overlay
│   │   ├── inventory/hosts.yaml     # Test host assignments
│   │   ├── ring0.tfvars             # Test Terraform variables (Ring 0)
│   │   ├── ring1.tfvars             # Test Terraform variables (Ring 1)
│   │   └── ring2.tfvars             # Test Terraform variables (Ring 2)
│   ├── incus/                       # Incus preseed and profile files
│   └── archive/                     # Historical configuration
├── configs.private/                 # Private repo (Git submodule)
│   ├── envlocaldev/                 # Local integration-test overlay
│   └── envprod/                     # Production environment overlay
│       ├── inventory/hosts.yaml     # Production host assignments
│       ├── ring0.tfvars             # Production Terraform variables
│       └── ...                      # Actual secrets references, IPs, MACs
├── playbooks/                       # All Ansible playbooks
│   ├── prepare-localhost.yaml       # Control host package setup
│   ├── all-base/                    # Cross-ring host bootstrap/upgrade
│   ├── tasks/                       # Cross-ring reusable task primitives
│   │   └── pki/                     # Cert issuance primitives (stepca, selfsigned)
│   ├── ring0/                       # Initial infrastructure setup
│   │   ├── archive/                 # Historical playbooks
│   │   ├── templates/               # Jinja2 templates (RouterOS, autoinstall, Incus, ca.json)
│   │   ├── tasks/                   # Reusable task includes
│   │   └── projects/                # Incus project definitions (YAML per project)
│   ├── ring0a/                      # Continuous configuration
│   │   ├── tasks/                   # Reusable task includes
│   │   └── filter_plugins/          # Custom Ansible filter plugins
│   ├── ring1/                       # Operations service deployment
│   │   └── files/, templates/, tasks/
│   └── ring2/                       # Application deployment
│       └── tasks/                   # Reusable task includes
├── scripts/                         # Operational helper scripts
│   ├── op-session.sh                # 1Password session creation
│   ├── validate-inventory.sh        # Inventory structure validation
│   ├── validate-playbooks.sh        # Playbook syntax validation
│   ├── validate-docs-*.sh           # Documentation checks
│   ├── ha-*                         # Home Assistant helpers
│   ├── tests/                       # Python helper tests
│   └── manage-incus-client-certs.sh # Incus TLS certificate management
└── terraform/                       # Infrastructure provisioning
    ├── main.tf                      # Root module (VM + container loops, workspace check)
    ├── variables.tf                 # Input variable definitions (incus_project, vms, docker_containers)
    ├── providers.tf                 # Incus + 1Password provider config
    ├── versions.tf                  # Version constraints
    ├── locals.tf                    # Computed identifiers
    ├── outputs.tf                   # VM + container output information
    └── modules/
        ├── vm/                      # Reusable VM module
        │   ├── main.tf              # VM resource definition
        │   └── variables.tf         # VM input parameters
        └── docker_container/        # Docker/OCI container module
            ├── main.tf              # Container + volume resources
            └── variables.tf         # Container input parameters
```

### Environments

| Environment | Purpose | Overlay | Terraform workspace | Vault |
|---|---|---|---|---|
| `envtest` | Public reference fixture; do not assume sample hosts are live | `configs/envtest` | No local workspace implied by the fixture | Sample values only |
| `envlocaldev` (`devprod`) | Local integration testing | `configs.private/envlocaldev` | Existing `dev-ring0` and `dev-ring1`; `dev-ring2` is the naming convention if separately provisioned | `HomeLab-Test` |
| `envprod` | Production; operator only | `configs.private/envprod` | `ring0`, `ring1`, `ring2` | `HomeLab-Prod` |

Local dev shares the physical Incus cluster with production. Dev guests use the `default` Incus project and the `iso-nat` bridge; the overlay also contains shared physical targets. Selecting `envlocaldev` alone does **not** make a play safe. Before live work, the operator or the dev test runner agent checks the resolved hosts, delegated tasks, controller-side API endpoints, and Terraform project and workspace.

Local dev layers its overlay on top of production rather than standing alone. Ansible uses `configs/envbase/`, then `configs.private/envprod/inventory/`, then `configs.private/envlocaldev/inventory/`, so local-dev values override production values. Local-dev Terraform provisioners use the same stack in `inventory_dirs`. Terraform itself uses only `configs.private/envlocaldev/ring<N>.tfvars`. Production uses `envbase` and `envprod` only.

### Ansible Inventory Model

The inventory uses a **directory-based, layered approach**. A base inventory defines the group hierarchy and shared variables. Environment-specific overlays assign actual hosts and override values.

```
ansible-playbook -i configs/envbase/ -i "$ENV_DIR/inventory/" <playbook>
                      │                        │
                      │                        └── Selected overlay (local dev: envprod, then envlocaldev)
                      └── Group hierarchy + group_vars (shared config)
```

**Base inventory** (`configs/envbase/`):

- `hosts.yaml` — Defines all Ansible groups: `incus_scope`, `incus`, `identityprovider`, `truenas`, `network_fabric` (UniFi), `mainrouter` (legacy MikroTik), `edge_devices`
- `group_vars/` — Variable files per group containing configuration constants, firewall rules, network definitions, dataset structures, identity definitions

**Environment overlays** (see [Environments](#environments)):

- `hosts.yaml` — Maps actual hostnames, IP addresses, and host-specific variables to groups

Inventory variables can be overridden by later layers, but host and group membership is additive. In the local-dev stack, hosts defined only in production remain in the inventory with production connection values unless local dev overrides them. Check every resolved target before a local-dev run. Playbook availability and effective targets differ by environment.

### Ansible Group Structure

```
all
├── incus_scope                     # Incus management scope
│   ├── localhost                   # Control node (for local operations)
│   └── incus                       # Bare-metal Incus compute nodes
├── identityprovider                # Samba4 AD DC hosts
├── securitytokenservice            # OAuth/OIDC providers (future)
├── truenas                         # TrueNAS Scale instances
├── network_fabric                  # UniFi network fabric
│   └── unifi                       # UniFi console (local API)
├── remote_maintenance              # Remote maintenance hosts
├── home_assistant                  # Home Assistant hosts
├── mainrouter                      # (Legacy) MikroTik network router
└── edge_devices                    # Raspberry Pi edge bridges
```

### Terraform Module Architecture

Terraform manages VM and container provisioning on Incus. The architecture separates concerns into ring-specific variable files, with state isolated per ring using Terraform workspaces:

```
┌─────────────────────────────────────────────────┐
│  terraform/                                     │
│                                                 │
│  versions.tf ─→ providers.tf ─→ variables.tf    │
│                                       │         │
│                                  locals.tf      │
│                                       │         │
│  main.tf ─────────────────────────────┘         │
│     │                                           │
│     │  check "workspace_not_default"            │
│     │                                           │
│     │  for_each var.vms                         │
│     ▼                                           │
│  modules/vm/                                    │
│     ├── Storage volumes (data disks)            │
│     ├── Instance (CPU, memory, disk, network)   │
│     ├── Cloud-init (SSH key + password)         │
│     ├── ISO device (optional)                   │
│     └── PCIe passthrough (optional)             │
│                                                 │
│     for_each var.docker_containers              │
│     ▼                                           │
│  modules/docker_container/                      │
│     ├── Storage volumes (persistent data)       │
│     └── Container (OCI image, network, env)     │
│                                                 │
│  outputs.tf ─→ VM + Container info              │
└─────────────────────────────────────────────────┘
```

Match the selected environment workspace with its `ringN.tfvars`. `var.ring` is always `ring0`, `ring1`, or `ring2`, independent of the workspace name. The root defaults map those values to `prodlayer0`, `prodlayer1`, and `prodlayer2`; local dev overrides all three to `default`. An explicit root `incus_project` overrides that map for the whole state.

Named local workspaces store state under `terraform.tfstate.d/<workspace>/terraform.tfstate`. This separates state, not credentials or access. The `workspace_not_default` check warns about `default`; it does not enforce a workspace/var-file pairing. Never commit state or saved plans, which may contain secrets.

### Secrets Management

All secrets are managed through **1Password** with two integration patterns:

#### Ansible — `community.general.onepassword` Lookup

Ansible resolves secrets at runtime using the 1Password lookup plugin. A vault file (`group_vars/all/secrets-vault.yaml`) maps `vault_*` variables to 1Password items:

```yaml
# Example structure (not actual values)
vault_incus_root_password: "{{ lookup('community.general.onepassword', 'example-incus-root', vault='HomeLab-Test') }}"
```

#### Terraform — `1Password/onepassword` Provider

Terraform resolves VM root passwords from 1Password using data sources. Each VM definition in `.tfvars` references a vault, item, and field:

```hcl
# Example structure (not actual values)
vms = {
  "my-vm" = {
    root_pwd_vault      = "HomeLab-Test"
    root_pwd_vault_item = "my-vm-root"
    root_pwd_vault_field = "password"
    # ...
  }
}
```

VM entries can fall back to the root `op_vault_name`. Container entries can resolve environment variables from 1Password with `op_env_secrets`; see the [variable schema](../terraform/variables.tf). These are secret references, not plaintext values.

#### Authentication

Both tools use `OP_SERVICE_ACCOUNT_TOKEN`. The operator selects the matching service account as described in [Environment Setup](03-environment-setup.md#step-7-configure-1password-cli).

### Change Levels and Playbook Conventions

New or changed mutating plays must include [the change-level guard](../playbooks/tasks/validate_change_level.yaml) as their first `pre_task`, passing the deepest level the play can mutate:

| `required_change_level` | Target |
|---|---|
| `-1` | Physical compute or networking foundations |
| `0` | Virtualized Ring 0 services |
| `1` | Ring 1 services |
| `2` | Ring 2 applications |

The guard ends the play with a logged skip unless `env_allow_change_level <= required_change_level`. Base inventory uses `99` (no permitted changes), local dev uses `0`, and the public fixture model uses `-1` for its modeled virtual foundations. This check is not a routing control and does not protect plays that omit it; check cross-ring maintenance playbooks explicitly. A skipped play is not proof of successful testing.

Use `no_log: true` where a task could expose secrets. Prefer idempotent modules; when `command` or `shell` is necessary, use `creates`, `changed_when`, or an explicit state check as appropriate. Add focused pytest coverage for changed Python helper behavior in [scripts/tests](../scripts/tests/).

### Playbook-to-Ring Mapping

| Playbook | Ring | Purpose |
|----------|------|---------|
| `prepare-localhost.yaml` | — | Install control host packages |
| `all-base/bootstrap-machines.yaml` | — | Bootstrap OS packages on all hosts |
| `all-base/upgrade-machines.yaml` | — | Safe OS upgrades (serial: 1) |
| `ring0/networking-unifi.yaml` | 0 | UniFi pre-flight checks + baseline fabric config |
| `ring0/networking-mikrotik.yaml` | 0 | *(Legacy)* Generate router bootstrap scripts |
| `ring0/host-incus-image-unified.yaml` | 0 | Generate unified autoinstall ISO |
| `ring0/host-incus-image-multiiso.yaml` | 0 | Generate separate installation ISOs |
| `ring0/networking-pi-edge-bridgewifi.yaml` | 0 | Configure the Raspberry Pi edge bridge |
| `ring0/identity-samba4-addc-setup.yaml` | 0 | Provision Samba4 AD DC |
| `ring0/storage-truenas-scale-fundamental-config.yaml` | 0 | Initial TrueNAS configuration |
| `ring0/storage-vm-incus-truenas-find-disk-pci.yaml` | 0 | Discover PCI-to-disk mappings |
| `ring0/pki-stepca-bootstrap-root.yaml` | 0 | Generate Root CA (controller-side), store encrypted key in 1Password |
| `ring0/pki-stepca-bootstrap.yaml` | 0 | Initialise `$STEPPATH` and Intermediate CA inside the step-ca container |
| `ring0a/networking-unifi-continuous-configure-all.yaml` | 0a | Continuous UniFi fabric config (zones, VLANs, policies, WLANs, reservations, port profiles, WAN forwards) |
| `ring0a/networking-mikrotik-continuous-configure-all.yaml` | 0a | *(Legacy)* Continuous router configuration |
| `ring0a/networking-mikrotik-continuous-cleanup.yaml` | 0a | *(Legacy)* Remove orphaned router entries |
| `ring0a/host-incus-update.yaml` | 0a | Incus node maintenance |
| `ring0a/host-incus-import-iso.yaml` | 0a | Import ISO images to Incus |
| `ring0a/host-incus-import-qcow2.yaml` | 0a | Import QCOW2 images to Incus |
| `ring0a/identity-lifecycle.yaml` | 0a | Identity user/group lifecycle |
| `ring0a/storage-truenas-configure.yaml` | 0a | Ongoing TrueNAS dataset/share config |
| `ring0a/pki-stepca-configure.yaml` | 0a | Reconcile JWK provisioner, SAN policy, and leaf-duration claims on step-ca |
| `ring1/create-k8s-cluster.yaml` | 1 | Deploy k3s Kubernetes cluster |
| `ring1/apps-homeassistant-configure.yaml` | 1 | Configure Home Assistant (TLS via step-ca, MQTT, recorder) |
| `ring1/apps-evcc-configure.yaml` | 1 | Configure evcc |
| `ring1/apps-mosquitto-configure.yaml` | 1 | Configure the MQTT broker |
| `ring1/apps-mqtttranslator-configure.yaml` | 1 | Configure the MQTT translator |
| `ring1/remote-maintenance-shell.yaml` | 1 | Configure the remote maintenance shell |
| `tasks/pki/issue-cert-stepca.yaml` | — | Shared primitive: request a leaf cert from step-ca |
| `tasks/pki/issue-cert-selfsigned.yaml` | — | Shared primitive: generate a self-signed leaf cert on the controller |
| `ring2/apps-truenas-syncthing.yaml` | 2 | Deploy Syncthing on TrueNAS |

## Further Reading

- [Principles & Ring Model](01-principles.md) — Design principles and dependency rules
- [Environment Setup](03-environment-setup.md) — How to prepare the Ansible control host
- [Terraform Architecture](terraform/INDEX.md) — Detailed Terraform module documentation

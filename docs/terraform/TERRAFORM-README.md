# Terraform Reference

The [Terraform root module](../../terraform/) manages Incus instances and their
devices and workload volumes. Ansible and Incus host provisioning supply the
networks, pools, projects, profiles, and imported ISO volumes that Terraform
uses. Ansible can also configure selected instances after provisioning.

## Workspaces and variable files

See [Environments](../02-architecture.md#environments) for the environment
definitions and when to use each one. Live deployment tfvars follow
`configs.private/<env>/ring<N>.tfvars`; the [public `envtest` tree](../../configs/envtest/)
contains sample inventory, not tracked `ring*.tfvars`. Start from the example
below if you need a Terraform configuration for your own test environment. If
the private submodule is missing and you have access, see
[Environment Setup](../03-environment-setup.md#step-2-clone-the-repository).

- **Workspace:** selects Terraform state. For `envlocaldev`, the
  `<env-prefix>-ring<N>` convention uses the `dev` prefix (e.g., `dev-ring0`
  and `dev-ring1`, the only local development workspaces used so far).
  The unprefixed `ring<N>` names are the existing production naming convention.
- **`var.ring`:** a required tfvars value, exactly `ring0`, `ring1`, or `ring2`.
  Put `ring = "ring0"` in tfvars for `dev-ring0`, **not** `ring = "dev-ring0"`.
- **Incus project:** one per state, for all its VMs and OCI containers. A
  non-empty top-level `incus_project` overrides
  `ring_standard_incus_projects[ring]`. The code defaults map `ring0`,
  `ring1`, and `ring2` to `prodlayer0`, `prodlayer1`, and `prodlayer2`,
  respectively; `envlocaldev` overrides the map to `default` for every ring.
  There is no per-instance project override in the root inputs.

Named workspaces share the local state directory
`terraform/terraform.tfstate.d/`, with separate
`<workspace>/terraform.tfstate` files for development and production. Workspace
names do not choose tfvars, switch Incus credentials, or restrict which projects
the provider can reach. The `workspace_not_default` check **warns**, rather than
blocking execution, in Terraform's `default` workspace. It does not check any
workspace-to-ring or environment match. Confirm the workspace, tfvars, and
Incus client configuration together before planning or applying. The Terraform
workspace `default` and the Incus project `default` are unrelated.

## VM example

This is an illustrative `ring0.tfvars` for a new development configuration.
Replace `dev-incus` with a configured Incus remote, verify the project, profile,
pool and bridge exist there, and configure guest access before deploying. Do
not replace the tfvars of a workspace already managing other resources with
this standalone example.

```hcl
ring = "ring0"
ring_standard_incus_projects = {
  ring0 = "default"
  ring1 = "default"
  ring2 = "default"
}

vms = {
  demo_vm = {
    target_remote  = "dev-incus"
    incus_profile  = "default"
    storage_pool   = "incus-instances"
    image          = "images:ubuntu/24.04"
    network_bridge = "iso-nat"
  }
}
```

[`variables.tf`](../../terraform/variables.tf) defines the root input schema.
Each `vms` entry requires `target_remote`; the VM module also requires exactly
one of `image` or `iso_volume_name`. For an ISO install, use a pre-imported
`iso_volume_name` and set `iso_mounted = true` to attach it. Cloud-init SSH key
and password inputs are supported only with an image. Set
`wait_for_network = false` for an appliance VM that cannot report readiness
through the Incus agent. For hardware discovery and PCIe passthrough on Ring 0,
see [Ring 0 setup](../04-ring0-setup.md#3-truenas-scale-setup).

## Modules and addresses

| Root input | Implementation | Example instance address |
| --- | --- | --- |
| `vms` | [`modules/vm`](../../terraform/modules/vm/) provisions instances, disks, optional ISO and PCIe devices, and optional Ansible post-provisioning. | `module.vm["demo_vm"].incus_instance.vm` |
| `docker_containers` (without `container_ip_env_refs`) | [`modules/docker_container`](../../terraform/modules/docker_container/) stages OCI images and manages instances, volumes, and optional file seeding and Ansible configuration. | `module.docker_container["broker"].incus_instance.container` |
| `docker_containers` (with `container_ip_env_refs`) | The same module, in a second group that can consume IPs from the first group. | `module.docker_container_with_deps["subscriber"].incus_instance.container` |

OCI entries require `target_remote` and `image`. An OCI application configured
before first start can set `running = false` and supply `ansible_playbook`. The
separate `containers` input has no active provisioning module.

The map keys are part of each `for_each` address. When inspecting state or
preparing an import, use the matching keyed address and single-quote it in
the shell, for example:

```bash
terraform -chdir=terraform state show 'module.vm["demo_vm"].incus_instance.vm'
```

Before importing, verify the intended workspace and tfvars, match the configuration
to the existing instance, and check the provider's import ID syntax for that
resource. Changing a map key or moving a container between the two groups changes
its Terraform address; review the resulting plan rather than assuming an in-place
rename.

## Provider configuration

[`providers.tf`](../../terraform/providers.tf) uses the remotes and client
certificates in your Incus client configuration. Use `INCUS_CONF` if an
environment needs a separate client configuration directory. Confirm the
remotes with `incus remote list` and check that `target_remote` names match.
The root `incus_remotes` input does not configure the current provider.
See [`versions.tf`](../../terraform/versions.tf) for provider constraints.

If Terraform cannot open a `-var-file`, check the path relative to the Terraform
working directory (`terraform/` for the Quick Start commands). If Incus
reports a missing project, check the resolved project and target remote before
changing the configuration: a mismatched project can indicate the wrong target.

## Secrets and state

- Use the appropriate 1Password service account scope; see the [Quick Start](QUICKSTART.md)
  for a test read-only session. The provider reads `OP_SERVICE_ACCOUNT_TOKEN`.
  When an Ansible post-provisioning playbook needs the same token, pass it via
  `TF_VAR_op_service_account_token` from `OP_SERVICE_ACCOUNT_TOKEN`, not in tfvars.
- For VM passwords, `root_pwd_vault_item` refers to the item holding the
  yescrypt hash. `root_pwd_vault` overrides the root `op_vault_name` default;
  `root_pwd_vault_field` defaults to `password`. A direct `root_password` takes
  precedence, with `root_passwords` as a legacy fallback when no item is set.
  For OCI environment variables, `op_env_secrets` maps variable names to
  `vault`, `item`, and optional `field` references.
- Prefer an explicit `-var-file` for environment-specific inputs. Terraform
  auto-loads `*.auto.tfvars` from its root configuration directory across
  workspaces; a file in that directory called `secrets.auto.tfvars` would not
  be scoped to a single environment.
- Keep actual tfvars with private values in the private configuration
  repository. Keep credentials, state, state backups, and saved plans out of
  version control and restrict access: resolving values from 1Password does
  not keep them out of state or plans.

See the [MAC address convention](MAC_ADDRESS_CONVENTION.md) for what the MAC
checks report and what still needs manual review.

## Upstream references

- [Incus Terraform provider](https://registry.terraform.io/providers/lxc/incus/latest/docs)
- [Incus documentation](https://linuxcontainers.org/incus/docs/)
- [Terraform language documentation](https://developer.hashicorp.com/terraform/language)

# MAC Address Convention

For explicitly assigned Incus MAC addresses, use `00:16:3e:RR:XX:YY`. The
fourth octet (`RR`) identifies the ring by convention. The final two octets
identify the instance within that range; `00:00` is reserved. The fourth-octet
range `14`–`90` is reserved for future allocations.

| `var.ring` | Production project default | Production prefix | Local development prefix |
| --- | --- | --- | --- |
| `ring0` | `prodlayer0` | `00:16:3e:11:` | `00:16:3e:91:` |
| `ring1` | `prodlayer1` | `00:16:3e:12:` | `00:16:3e:92:` |
| `ring2` | `prodlayer2` | `00:16:3e:13:` | `00:16:3e:93:` (reserved for Ring 2 development) |

Local development rings share the `default` Incus project. Their distinct
prefixes separate the development and production allocations by convention.
The `dev-ring<N>` workspace name is not the ring value or the project name.
See [Workspaces and variable files](TERRAFORM-README.md#workspaces-and-variable-files).

## Terraform checks

[`main.tf`](../../terraform/main.tf) defines three Terraform `check` blocks.
All three emit warnings on failed assertions; none blocks a plan or apply.

| Check | What triggers a warning |
| --- | --- |
| `mac_address_format` | A non-empty MAC does not match `00:16:3e:XX:YY:ZZ` (case-insensitive). |
| `mac_address_ring_prefix` | A non-empty MAC does not match the prefix for the **resolved Incus project** in `mac_prefix_by_project` (case-insensitive). If the map has no entry for that project, or the prefix is empty, there is no prefix check. |
| `mac_address_uniqueness` | One or more identical non-empty MAC strings are specified across the `vms` and `docker_containers` in the current configuration. The comparison does not normalize case or inspect other states or live instances. |

[`mac_prefix_by_project`](../../terraform/variables.tf) defaults to entries
only for `prodlayer0`, `prodlayer1`, and `prodlayer2`. The development prefixes
`91`/`92`/`93` are **convention only**: the default map has no entry for the
Incus `default` project, and a project-keyed map cannot distinguish the
development rings that share it. An empty map disables only the prefix check.

## Assigning a MAC address

Find an unused host ID in the appropriate range by checking the relevant
environment configurations and existing allocations on the target network.
Specify the MAC in the matching environment's `ring<N>.tfvars` and review the
plan and its warnings. Use consistent lowercase addresses and check assignments
outside the current Terraform configuration manually.

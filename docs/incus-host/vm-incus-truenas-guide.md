# TrueNAS SCALE VM on Incus — Deployment Guide

TrueNAS is an ISO-installed Ring 0 VM. Ansible discovers disk mappings and imports the ISO, Terraform provisions the VM, and the operator installs TrueNAS in the console. Ansible then configures the installed system.

Run examples from the repository root. Replace `<env>` with the intended environment, `<ring0-workspace>` with its Terraform workspace, and host or VM placeholders with inventory names. Use `configs/envbase/` as the base inventory and `configs.private/<env>/inventory/` as the overlay; the public `configs/envtest/inventory/` is a sample overlay.

## 1. Map disks to their controllers (Ring 0)

```bash
ansible-playbook -i configs/envbase/ -i "configs.private/<env>/inventory/" \
  playbooks/ring0/storage-vm-incus-truenas-find-disk-pci.yaml \
  --limit "<incus-inventory-host>"
```

Use the disk, PCI, ATA and `ID_PATH` columns to identify the controller on the **target** Incus host. Pass through a dedicated SATA controller or HBA, not the controller used by the Incus boot disk or host storage pool. Passing through the controller hands all its attached drives to the guest. Confirm IOMMU is enabled and the Incus project permits PCI devices.

## 2. Import the installer (Ring 0a)

The installer version is pinned in the TrueNAS entry in `iso_images` in [the shared Incus inventory](../../configs/envbase/group_vars/incus_scope/host-incus-cluster.yaml), unless overridden by the environment overlay. The entry's `iso_source_local` is the expected installer file on the operator machine. The import task derives the Incus storage volume name from the basename of `iso_path` without its `.iso` extension, not from `name`. Check `project` and `storage_pool` as well.

Place the matching installer at `iso_source_local`, then import it to the target Incus remote:

```bash
ansible-playbook -i configs/envbase/ -i "configs.private/<env>/inventory/" \
  playbooks/ring0a/host-incus-import-iso.yaml \
  --limit "<incus-inventory-host>"
```

The import playbook processes the environment's entire configured `iso_images` list for that host, not just TrueNAS. Each source must exist locally and the inventory host must be registered as an Incus remote. The import task deletes an existing volume of the same name before importing; do not rerun it while an affected volume is in use.

## 3. Provision the VM (Ring 0)

Configure the TrueNAS entry in `vms` in `configs.private/<env>/ring0.tfvars`. Use the intended remote and the storage pool from step 2. The environment's Ring 0 Incus project is resolved for the entire Terraform state, not set per VM. Set `iso_volume_name` to the volume derived from `iso_path`, set `iso_mounted = true` for installation, and leave `image` empty. For a VM with direct disk access, enable `enable_pcie_passthrough` and set `pcie_controller` to the address from step 1. The VM system disk is separate from the data disks passed through to TrueNAS.

```bash
terraform -chdir=terraform workspace select "<ring0-workspace>"
terraform -chdir=terraform plan -var-file="../configs.private/<env>/ring0.tfvars"
```

Review the whole plan before applying it, including the target remote, project, network, and PCI address. For module inputs and behavior see the [VM module reference](../../terraform/modules/vm/README.md).

## 4. Install TrueNAS (manual, Ring 0)

Connect to the VM console on the selected remote and project. Install onto the **VM system disk**, not onto any passed-through disk. Complete the installer prompts and retain the initial administrator credentials securely.

After installation, set `iso_mounted = false` and review and apply the Terraform change to detach the installer before booting the installed system. Verify the console shows the expected management address and that the guest sees the intended data disks. Do not create or import a storage pool until those disks are positively identified.

## 5. Configure the installed system (Ring 0 and Ring 0a)

- **Ring 0:** Use [`storage-truenas-scale-fundamental-config.yaml`](../../playbooks/ring0/storage-truenas-scale-fundamental-config.yaml) with the layered inventory and the TrueNAS inventory host, not the Incus host. Follow the [Ring 0 setup sequence](../04-ring0-setup.md#3-truenas-scale-setup) for bootstrap and its prerequisites. Review the `truenas` group's `storage-truenas-setup.yaml` values, especially the storage pool topology and disk list, before running it.
- **Ring 0a:** Use [`storage-truenas-configure.yaml`](../../playbooks/ring0a/storage-truenas-configure.yaml) for ongoing configuration such as datasets, shares and ACLs. See [continuous TrueNAS configuration](../05-ring0a-automated.md#3-continuous-truenas-configuration).

## Troubleshooting

- **Installer missing or VM won't boot:** Verify the ISO volume exists on the intended remote, in the VM's project and storage pool. Confirm it is attached for installation and detached afterwards.
- **Data disks missing:** Check IOMMU and project permissions, then compare the controller address and attached disks with the mapping from step 1.
- **Management address missing:** Check the VM NIC, network, and environment's DHCP reservation. Verify console connectivity before running guest configuration.
- **Multiple VMs:** Each Terraform VM entry needs its own network identity and dedicated passthrough hardware. Distributing VMs across hosts is not storage replication or automatic failover.

## Historical note

An older implementation created the VM directly with Ansible and a standalone inventory. The PCI discovery and console installation guidance still applies, but the VM is now owned by Terraform; do not reuse the legacy VM-creation examples.

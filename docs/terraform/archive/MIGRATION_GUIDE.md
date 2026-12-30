# Historical: Ansible-to-Terraform Incus Migration

This is a record of the original refactor, not a current deployment or import
runbook. For current procedures and resource addresses, see the
[Quick Start](../QUICKSTART.md) and [Terraform reference](../TERRAFORM-README.md).

The refactor moved Incus VM creation out of Ansible playbooks and into Terraform
so that instance and volume changes could be previewed and tracked in state.
Host bootstrap, network and storage setup, hardware discovery, and guest
configuration remained outside Terraform. Discovered PCI addresses could then
be supplied to Terraform for workloads requiring passthrough.

The original migration proposal was phased: try Terraform on separate test
instances, adopt selected existing VMs into state, then retire the old Ansible
VM-creation path. To avoid managing an instance from two places, adoption
required matching the configuration to the existing instance and stopping the
old provisioning path for that instance. This was a proposed sequence, not
evidence that a particular migration or cutover was completed.

The original guide predates today's project mapping and workspace conventions.
Its unkeyed import addresses and example configuration files are not current.

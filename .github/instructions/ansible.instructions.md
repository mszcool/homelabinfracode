---
applyTo: "playbooks/**,configs/**,configs.private/envlocaldev/**,scripts/**"
---
# Ansible agent guidance

Use the [automation architecture](../../docs/02-architecture.md#automation-architecture), [change levels and playbook conventions](../../docs/02-architecture.md#change-levels-and-playbook-conventions), and the relevant ring runbook. Follow the [production safety instructions](prod-safety.instructions.md).

Hand syntax checks and live checks to the dev test runner. Report missing test hosts, denied plays and skipped tasks as coverage gaps, not passes. Do not ask for an unredacted diff or task output.

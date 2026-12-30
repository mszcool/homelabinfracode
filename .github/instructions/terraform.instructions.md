---
applyTo: "terraform/**,**/*.tfvars"
---
# Terraform agent guidance

Use the [module architecture](../../docs/02-architecture.md#terraform-module-architecture) and [Terraform reference](../../docs/terraform/INDEX.md). Follow the [production safety instructions](prod-safety.instructions.md).

Scope tfvars work to public fixtures or the private local-dev overlay. In local-dev var-files, set provisioner `inventory_dirs` to the local-dev stack described in [Environments](../../docs/02-architecture.md#environments). Where a plan is needed, identify the matching dev workspace and var-file, and hand it to the dev test runner. Treat unexpected destroys or replacements as blockers. Only the dev test runner runs plan, apply or destroy.

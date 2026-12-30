---
applyTo: "**"
---
# Production safety

- Never access production systems, live endpoints or secret values. Read production configuration only to identify `envlocaldev` overrides or statically validate secret reference coverage.
  - You may read and search inventory files and tfvars under `configs.private/envprod`.
  - File names containing `secret` or `vault` are not a blanket exclusion. Read or search explicit files known to contain only secret declarations, placeholders or references, and check required keys for missing, empty or malformed references without resolving them. This does not verify that the underlying values exist or are correct; that check belongs to the operator.
  - Exclude files that contain or may contain actual secret values, key or certificate material, or encrypted secret payloads from reads and searches. If you cannot establish that a file is reference-only, stop and report the gap. If a value is encountered unexpectedly, stop without reproducing it. Never decrypt production secrets, resolve production 1Password references or query production secret stores.
  - Exclude Terraform state and plan files from reads, searches and diffs. Inspect dev state only through Terraform commands run by the dev test runner.
- Use production values only to understand them. Do not copy them into local-dev files, public files, reports or PR text. Write only variable names, structure and dev-specific values. Never edit `configs.private/envprod`; production configuration changes are operator follow-up.
- Pass `configs.private/envprod/inventory/` to a live command only as the middle layer of the local-dev Ansible inventory stack, never on its own. Only the dev test runner and local-dev Terraform var-files do this.
- Search explicit source paths. Do not recursively search the workspace root or private submodule root. If a tool cannot constrain the target, do not use it.
- `devprod` means `configs.private/envlocaldev` in this repository. It is the actual test configuration. Public `configs/envtest` is a reference fixture, not the local test target.
- Live tools include Terraform plan, apply and destroy, Ansible runs including check mode, remote smoke tests, and credential helpers. Only the [dev test runner](../agents/devtest-runner.agent.md) runs them, and only against `envlocaldev` under its preflight rules. Other roles must not run them or invoke another tool to do so.
- Never change workstation configuration: WSL, shell profiles, credential stores, SSH and Incus remotes or certificates, network settings, VS Code settings or terminal auto-approval. Creating, changing and destroying dev workloads through a dev test run is permitted.
- If the destination or authorization is unclear, stop. Do not bypass a denial, set destructive opt-in flags without user confirmation for a dev test run, or include secrets or private infrastructure details in reports. Reference production rollout only as operator-owned follow-up.

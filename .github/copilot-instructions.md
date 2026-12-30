# Homelab IaC

Read [principles](../docs/01-principles.md), [architecture](../docs/02-architecture.md), and the affected ring runbook before designing, editing, or reviewing infrastructure. Cite the relevant sections and flag conflicts between code and docs. Update the authoritative docs when behavior changes; do not copy their design rules into agent prompts.

Follow [production safety](instructions/prod-safety.instructions.md) in every role. Only the operator runs commands against production. The [dev test runner](agents/devtest-runner.agent.md) is the only agent that runs live commands, and only against `envlocaldev`; other roles hand live checks to it.

## Branching and PRs

- Use the user's topic branch if provided. Otherwise ask the user to prepare a `<topic><yyyymm>` branch from `master`. Use `hotfixes` only on request.
- Keep one coherent change per branch. Never commit or push directly to `master` or the private submodule's `main`; do not force-push, merge, or delete branches.
- When private dev configuration needs an accompanying change, coordinate a matching topic branch in the private repository. The operator publishes that branch before publishing a parent commit that references it. Never stage production configuration or copy private details into the public repository or PR.
- Hand off a draft PR summary with affected rings, change levels, validation evidence, and operator follow-up. Only the user publishes or merges.

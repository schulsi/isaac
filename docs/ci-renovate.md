# CI and self-hosted Renovate

## GitHub Actions

[CI](../.github/workflows/ci.yml) runs for pull requests, pushes to `main`,
tag pushes and manual dispatches. All three checks use a read-only token.

Only a Git tag push starts publication after all checks pass. The publish
job uses `GITHUB_TOKEN` with `packages: write` to push both images to GHCR.
For example, pushing `v1.96.3` in this repository produces
`ghcr.io/schulsi/isaac-backend:v1.96.3` and
`ghcr.io/schulsi/isaac-frontend:v1.96.3` (linux/amd64).
Use a Docker-compatible tag. Invalid names fail without publishing.
The workflow creates no additional tags or deployments.

| Check | What must pass |
| --- | --- |
| Backend | Python 3.15, Ruff, dependency installation, `pip check`, unit tests and application startup |
| Frontend | Node.js 26, `npm ci`, ESLint, `npm test` and the production build |
| Docker Compose | Compose validation, both image builds, startup, the React entry point and the API health response through HTTPS and Nginx |

The Compose job uses an ephemeral key and a loopback port on a fresh runner.
It deletes its own volumes afterwards. Keep this job isolated from production.
Ruff runs in the **Lint Python** step of **Backend**. ESLint runs in the
**Lint JavaScript and JSX** step of **Frontend**. A lint failure fails its job.
After the first successful run, the three job names can be selected as
required status checks in a GitHub ruleset for `main`.

## Run lint checks locally

Run these commands from the repository root with a Python 3.15 virtual
environment active and Node.js 26 installed.

```sh
(cd backend && python -m pip install -r requirements-lint.txt && ruff check .)
(cd frontend && npm ci && npm run lint)
```

Ruff checks for Python errors and common bugs. ESLint checks JavaScript,
JSX and React hook usage. Unused variable checks are disabled in JSX files.

## Connect the existing Renovate server

1. Enable GitHub Actions and Issues for `schulsi/isaac`. Put
   [renovate.json](../renovate.json) on the default branch. The configuration
   explicitly enables [fork processing](https://docs.renovatebot.com/configuration-options/#forkprocessing)
   for Isaac.
2. Check the server's [GitHub token permissions](https://docs.renovatebot.com/modules/platform/github/).
   A classic PAT needs `repo` and `workflow` for updates to workflow files.
   A [fine-grained PAT](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens)
   has a single resource owner. If it belongs to another organization,
   keep that job intact and use a separate invocation of the same installation
   with a PAT scoped to `schulsi/isaac` and a filter of `schulsi/isaac`.
   Keep the token in the server's secret store.
3. If the existing PAT covers Isaac, append the exact repository name to the
   current [autodiscover filter](https://docs.renovatebot.com/self-hosted-configuration/#autodiscoverfilter).
   Keep all existing patterns. For example, if the existing pattern is
   `existing-org/*`, the environment settings become

   ```dotenv
   RENOVATE_AUTODISCOVER=true
   RENOVATE_AUTODISCOVER_FILTER=existing-org/*,schulsi/isaac
   ```

   For a server using `config.js`, make the equivalent change in that file
   instead of setting a second filter in the environment.

   ```js
   autodiscover: true,
   autodiscoverFilter: ['existing-org/*', 'schulsi/isaac'],
   ```

4. Reload the server configuration. If Compose injects the environment,
   recreate the Renovate service so it receives the new values. To verify
   discovery without writing to GitHub, run `renovate --dry-run=full` in the
   bot's environment with the updated filter. Look for `schulsi/isaac` in the
   logs. Check for the Dependency Dashboard issue after the next normal run.

## Update policy

Renovate discovers backend requirements files, the frontend npm project and
lockfile, both Dockerfiles and GitHub Actions. It groups minor and patch
updates separately for Python, npm and Actions. Major updates need approval
in the Dependency Dashboard before Renovate opens a PR. Up to five Renovate
PRs can be open at a time. Major updates to Vite and `@vitejs/plugin-react`
share a group so Renovate can resolve their peer dependencies together. Automerge is disabled.

To check the repository configuration with an installed Renovate CLI,
run `renovate-config-validator --strict` from the repository root.

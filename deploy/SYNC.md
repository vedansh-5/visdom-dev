# Keeping the fork current and redeploying

The workflow `.github/workflows/sync-and-deploy.yml` checks `fossasia/visdom-dev` every day at 06:23 UTC. It brings commits that reached upstream `main` into the fork's `main` and preserves changes already merged on the fork. Open pull requests wait for review and merge in their own repository.

For an immediate sync, open **Actions → Sync with fossasia and deploy → Run workflow** on the fork. Choose `main` and leave **Redeploy the test deployment** unchecked. No server credentials are needed for a sync.

## What it does

1. Fetches upstream `main` and records its commit ID. When the fork already contains that commit, the summary confirms it and the merge and CI steps are skipped.
2. Creates a merge commit on a temporary `sync/fossasia-<run>-<attempt>` branch. Its two parents preserve both histories.
3. Runs the full CI suite against that exact commit. A conflict or failed check leaves `main` unchanged.
4. Checks that the candidate still matches the tested commit and contains the upstream commit. Advances fork `main` with a normal fast-forward push. If either branch changed during CI, check the logs and run the sync again.
5. Reads back the remote `main` commit before deleting the temporary branch or deploying. The run summary lists both commit IDs.

All pushes go to the fork. To verify independently, fetch the fork and run `git merge-base --is-ancestor <upstream-commit> origin/main` with the upstream commit from the summary. Exit status zero means that commit is in the fork.

## When the merge conflicts

The run summary lists the conflicting files. Resolve them on a separate branch in a clean checkout with `origin` pointing to the fork.

```bash
git fetch origin main
git switch -c sync/resolve-upstream origin/main
git fetch --no-tags https://github.com/fossasia/visdom-dev.git main
git merge --no-ff --no-commit FETCH_HEAD
git diff --name-only --diff-filter=U
```

Review each conflict, stage the resolved files and run the tests. Finish with `git commit -s` and `git push -u origin HEAD`. Open a PR against the fork's `main` and use **Create a merge commit** to keep the upstream history. A squash or rebase loses the link to the original commits and can cause the same conflicts on the next run. Run the sync again to verify.

## Redeploying

To redeploy manually, check **Redeploy the test deployment**. This also works when the fork is already current. A scheduled run redeploys only after a verified update and only when the repository variable `DEPLOY_ENABLED` is `true`.

The deploy job connects to the VM over SSH and runs `git fetch origin && git merge --ff-only origin/main && docker compose build && docker compose up -d` in `DEPLOY_PATH`.

Set these in Settings, Secrets and variables, Actions:

| Name | Kind | What |
|---|---|---|
| `DEPLOY_HOST` | secret | the VM's address |
| `DEPLOY_USER` | secret | the SSH user |
| `DEPLOY_SSH_KEY` | secret | the private half of a key made only for this |
| `DEPLOY_KNOWN_HOSTS` | secret | the output of `ssh-keyscan -t ed25519 <host>` |
| `DEPLOY_PATH` | variable | absolute path to the checkout on the VM, for example `/srv/visdom-dev` |
| `DEPLOY_ENABLED` | variable | `true` to redeploy after scheduled updates |

Make the key on your own machine, add its public half to `~/.ssh/authorized_keys` on the VM, and paste the private half into the secret:

```bash
ssh-keygen -t ed25519 -f visdom-deploy -N "" -C "fork deploy"
ssh-copy-id -i visdom-deploy.pub <user>@<host>
ssh-keyscan -t ed25519 <host>
```

The job runs in an environment called `test-deployment`. Add required reviewers to it if you want a click before anything is deployed.

The checkout on the VM has to track the fork (`origin` is the fork) and be on `main`.

## When fossasia changes a workflow file

The built in token cannot push changes to files under `.github/workflows`. If a sync brings one in, the push fails. Add a personal access token with the `repo` and `workflow` scopes as the secret `SYNC_TOKEN` and the workflow uses it instead.

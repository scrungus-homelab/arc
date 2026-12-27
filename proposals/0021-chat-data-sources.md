# 0021 — Connect campaign data through chat

**Status** In progress · **Date** 2026-12-27 · **Baseline** [e1c5bf9](https://github.com/scrungus-homelab/arc/tree/e1c5bf94d9ecc1b2c2dbdcc416ea98a5f3e131d2)

## Decision

The owner can send one connection document to their personal Telegram bot or ask in campaign chat using an existing Workspace secret. ARC imports a read-only snapshot and supplies it to the campaign’s primary evaluator. The project owns scoring. A connection never creates an evaluator, changes the score, starts research or places trades.

## Example journey

1. Pause the campaign and wait for work to drain.
2. In the owner’s private Telegram conversation, send one UTF-8 connection document captioned `/arc connect demo`. The bridge handles this document before starting a model turn. Telegram receives the file. To keep credentials off Telegram, save a secret in Workspace and use its name in campaign chat.
3. For PostgreSQL the document contains PGHOST, PGDATABASE, PGUSER and PGPASSWORD, one per line in KEY=value format. PGPORT, PGSCHEMA and PGTABLE are optional. Give a specific table when several are readable. For HTTPS provide HTTPS_URL and BEARER_TOKEN. See the [connection guide](https://github.com/scrungus-homelab/arc/blob/371d367/website/conversation.mdx).
4. ARC checks the campaign, reads the selected source, saves the snapshot and reports the outcome. Recheck a pending request with its original ID. A failed read leaves the previous snapshot in place. Unused imported secrets can be removed from Workspace.
5. Review the new campaign revision before resuming. The existing evaluator must know how to read `/input/tree/protected/dataset`. Portable file checks ignore this input. Repeating the connection request captures a fresh snapshot.

## Network and authority

**Decision on 2026-12-27.** Use the Linux homelab host’s existing Tailscale identity for all campaigns. Keep its node keys on the host. Traffic from different workspaces shares the device’s network permissions. A service that trusts that device alone may be reachable without another credential. Ordinary SSH keys, database passwords and workspace secrets remain separate. Enforce application authentication at the destination where users need different privileges.


- Match the selected peer against the live Tailscale network map. Bind the reader to the Tailscale interface. Reject unknown peers, service addresses and subnet routes. Public agent HTTPS rules remain separate.
- Authorize only a settled campaign message referencing a named secret or an authenticated Unix assistant file request. Bind the workspace, campaign, source, request and secret version. Recheck before publication and verify the credential binding before a new evaluation.
- Keep secrets out of model input, audit text, job arguments, evidence, Git and grader input. Only the reader receives the credential. The primary grade manifest covers the snapshot. Workers and portable diagnostics do not receive it.

## Implementation record

[Release 371d367](https://github.com/scrungus-homelab/arc/pull/50) deployed across the active fleet on 2026-12-27. The reader supports PostgreSQL table exports and individual HTTPS files with known length. Each snapshot is limited to 2 MiB. Other protocols, scheduled refresh, arbitrary network access from agent shells and project-specific evaluation code are outside this release.

The Linux rehearsal used a simulated owner attachment, the Unix assistant adapter, a real Tailscale connection to a disposable PostgreSQL fixture and a sealed grade manifest. The exported rows matched exactly and the password was absent. A simulated HTTPS endpoint covered bearer authentication, redirect refusal and incomplete reads. This does not verify a specific owner's private source. Keep owner credentials and real data out of acceptance fixtures.

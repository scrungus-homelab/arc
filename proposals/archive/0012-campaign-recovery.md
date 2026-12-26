# 0012 — Automatic campaign recovery and escalation

**Status** Done · **Recorded** 2026-12-25 · **Proposed** 2026-12-25 · **Baseline** [ARC 9c43fb0](https://github.com/scrungus-homelab/arc/tree/9c43fb0a33abcc7017a1bf9b6731d3f5db17ddaa)

## Completion record

[ARC 09a6f38](https://github.com/scrungus-homelab/arc/commit/09a6f38832efd0263b5458111c2dc9422b94196a) · [Rollout d3a18c1](https://github.com/scrungus-homelab/config/commit/d3a18c1edb482d09461f6821ac444619b7210655)

Personal campaigns now retain run intent, show recovery status and recheck access before dispatch. ARC reconciles outstanding jobs and publication attempts without repeating uncertain writes. Pause and Stop prevent automatic resumption.

The rollout passed 373 backend tests, 21 frontend tests and eight browser tests. The live campaign stayed paused with zero tokens spent. Inference was simulated. Administrator alerts are enabled through the homelab Telegram bridge. Owner alerts remain disabled by request.

## Original proposal

**Decision requested** Let the existing controller restore progress under the user's original run request, and send unresolved problems to the person who can fix them.

## Executive summary

A user starts research and leaves ARC unattended. A provider outage should delay that work. Today some failures leave the campaign paused even after service returns. The user has to notice and investigate.

Keep the user's intent separate from the reason work cannot proceed. ARC should check for recovery automatically, show the next check and alert the owner or administrator when action is needed. The main risk is repeating paid work or publishing twice after losing a response. Only safe checks may retry indefinitely. Uncertain effects require evidence before another attempt.

This belongs in the existing controller, database and dashboard. Reuse the existing Telegram integration for alerts. Add no service, campaign setup fields or approval steps.

## Current behaviour and problem

At the baseline, [the scheduler](https://github.com/scrungus-homelab/arc/blob/9c43fb0a33abcc7017a1bf9b6731d3f5db17ddaa/arc_lab/controller/control.py) already serialises writers and queues personal campaigns. A queued start stores paused intent with a queued activity. [Live execution](https://github.com/scrungus-homelab/arc/blob/9c43fb0a33abcc7017a1bf9b6731d3f5db17ddaa/arc_lab/controller/live.py) retries some transport errors, metered failures and offline evaluator jobs. Its general failure handler appends a text blocker and changes the desired state to paused. That loses the distinction between a user pause and a system interruption.

[Device pairing](https://github.com/scrungus-homelab/arc/blob/9c43fb0a33abcc7017a1bf9b6731d3f5db17ddaa/arc_lab/controller/pairing.py) can prevent the scheduler from ticking while disconnected. [Session recovery](https://github.com/scrungus-homelab/arc/blob/9c43fb0a33abcc7017a1bf9b6731d3f5db17ddaa/arc_lab/controller/recovery.py) handles a narrower problem. Neither provides a durable record of who must act and when ARC will check again.

## User experience

Keep five campaign states. Apply the table from top to bottom. Show all outstanding causes in the campaign details even when the top-level state hides them.

| State | Meaning | What the dashboard shows |
| --- | --- | --- |
| Stopped | Permanently stopped | Final accounting and any unresolved effects |
| Paused | Never started, explicitly paused, or budget cannot fund another trial | Why it paused, any draining work and the next available control |
| Needs attention | Progress requires a decision or an unresolved safety check | Who owns it, what they can do and whether ARC will resume automatically |
| Waiting | ARC can proceed when a dependency recovers | Cause, waiting time, last check and next check or event |
| Running | Research is progressing | Current activity and remaining allowance |

For example, a provider outage shows **Waiting · Provider unavailable · Checking again in 2 minutes**. When the provider recovers, ARC continues. If the owner clicked Pause during the outage, ARC stays paused. If a receipt cannot be verified, show **Needs attention · Administrator investigating token usage**. Give the administrator an operation reference and recovery instructions privately.

Start and Resume express permission to run within the saved scope. Pause cancels queued starts and automatic resumption. Stop is terminal. Finishing a budget pauses the campaign. Raising the budget alone never starts it. A campaign owner can pause or stop while waiting or escalated. Chat messages, Telegram acknowledgements and alert delivery never change run intent.

## Recovery decisions

| Condition | ARC action | Intervention |
| --- | --- | --- |
| Occupied repository, worker slot or evaluator capacity | Queue fairly, wake on release and periodically recheck. Preserve the single writer. | Administrator only if the lease appears orphaned or capacity is unhealthy |
| Provider outage, rate limit or temporary GitHub failure | Honour retry hints and probe without spending tokens. Check any in-flight operation first. | Administrator for persistent service failures |
| Codex login or GitHub App access lost | Check the existing session or installation. Resume after verifying the same identity, repository and authorised scope. | Owner reconnects. A different account or repository requires explicit review. |
| Missing objective or evaluator | Show the missing requirement and link to setup. Keep new campaigns paused. | Owner supplies it. Evaluator design and chat belong to proposal 0009. |
| Insufficient allowance | Reconcile usage, show the shortfall and stop dispatch. | Owner changes budget and resumes |
| Worker or evaluator failure | Preserve verified charges and existing retry limits. Retry a terminal infrastructure failure in a fresh workspace. A failed grading verdict is a research result. | Administrator for recurring runtime failures, owner for a faulty grading rule |
| Upstream changes | Integrate safe changes through the existing scope and grading checks. Preserve unresolved conflicts. | Owner decides conflicts or changes in research scope |
| Uncertain publication | Compare the recorded intent with the live repository and branch tips. Record an exact match once. Retry only the same authorised candidate under the original lease if the original tips still hold and no prior write is in flight. | Administrator investigates ambiguous history. Never overwrite a divergent tip. |
| Missing usage or corrupt evidence | Check the original job, journal, workspace and receipt bindings. Settle verified usage once and quarantine contradictory evidence. | Administrator reconciles unresolved effects. Never assume zero cost or accept an unverified result. |

A changed policy, evaluator, entitlement or campaign revision invalidates stale recovery work. Recompute eligibility from current trusted state. Never silently widen permissions, waive usage, raise a budget, replace a protected evaluator or promote to a production branch. Preserve existing approval requirements on operator-managed campaigns.

## Controller and storage

1. Persist run intent and a monotonically increasing intent revision independently of scheduling activity. Retain the existing exclusive writer constraint. A queued request holds no writer lease. Record its queue position durably and recheck ownership when promoted.
2. Store one open blocker per campaign, cause and affected operation or dependency. Record a stable ID, scope, responsible party, safe explanation, evidence references, first and last observation, attempt count, next check, escalation and resolution timestamps. Keep a history of transitions. Never parse display text to decide recovery.
3. Run a bounded recovery pass under the existing leader fence, including when authentication prevents dispatch. Claim due checks fairly. Perform external checks outside long database transactions. Reacquire the lock, verify leadership, intent revision, operation identity and current policy before committing a result. Discard stale outcomes. Only the normal scheduler can dispatch.
4. Clear only the verified cause. Require all applicable blockers to clear and recheck remaining allowance, access, approvals, capacity and exclusive ownership. A shared incident blocks only affected work. Keep independent campaigns moving subject to existing shared accounting constraints.
5. Persist retry times across restarts. Suggested defaults are 5 seconds, doubling up to 15 minutes with jitter. Respect longer provider retry hints. Wake early on a relevant change. Limit concurrent checks per dependency. Preserve separate finite retry counters for paid turns and evaluator work across restarts.
6. Detect missed progress using the expected event or job deadline, including the absence of any scheduled check. Long healthy jobs and deliberate waits for new evidence are legitimate. Explain those waits and identify what will wake them. Escalate overdue checks and stalled jobs without blindly resubmitting them.

Expose a tenant-scoped summary in the dashboard API. Include state, cause, responsible party, next check and whether recovery can resume work. Keep raw diagnostics and administrative actions out of regular workspaces. Continue read-only reconciliation of outstanding effects after Pause or Stop.

## Notifications and ownership

Record notification intents transactionally with blocker transitions. Use existing authenticated Telegram account mappings and an administrator destination configured by the operator. Notify owners immediately about required decisions. Notify administrators immediately about integrity or accounting uncertainty. For transient outages, start with a 30-minute escalation threshold while safe probes continue. Ordinary queueing needs no alert.

Deduplicate by incident, recipient and transition. Group shared outages, send one recovery update after an escalated incident clears and suppress repeated reminders unless responsibility changes. Retry delivery independently with backoff. Show unavailable delivery in the dashboard and operator monitoring. Never send credentials, device codes, repository contents, prompts or private logs. Use a link that requires normal ARC login. Never fall back to another user's chat.

ARC owns incident state and routing decisions. Infrastructure owns Telegram delivery, identity mappings and external monitoring for controller downtime. Product repositories retain their evaluation logic. No Telegram provisioning or evaluator authoring is part of this proposal.

## Migration and rollback

Ship additive storage and read-only reporting first. Preserve existing audit history, balances, writer constraints and in-flight operations. Treat ambiguous historical pauses as paused until the owner resumes. Preserve verified queued requests without starting them during migration. Map unrecognised legacy blockers to review, with automatic clearance disabled.

Enable recovery by cause behind a controller rollout switch. On rollback disable automatic recovery and notification delivery, drain outstanding checks and retain unresolved holds. Older schedulers must see blocked campaigns as ineligible. Rehearse both directions with disposable state before enabling dispatch.

## Acceptance tests

- Simulate an outage, controller restart and recovery. The original campaign continues exactly once without user input. Pause or Stop during a pending check prevents resumption, including after leader replacement.
- Disconnect Codex while waiting. Recovery checks and notifications continue. A verified reconnect unblocks only the correct workspace. Revocation, identity change and policy drift prevent stale dispatch.
- Queue two campaigns on one repository. Cancel one queued start and release the writer. Verify FIFO ordering for remaining requests and no simultaneous writers.
- Combine two blockers, resolve one and confirm the other remains effective. Exhaust the budget during recovery and verify that no further turn starts.
- Lose a job response, usage receipt and Git push response separately. Prove no duplicate spending, usage entries or commits. Missing or contradictory evidence remains held and escalates.
- Simulate a failed grade, a crashed evaluator and a persistent provider outage. Verify distinct outcomes, bounded execution retries and continued safe probes.
- Test notification deduplication, unreachable Telegram, missing account mappings, cross-tenant isolation, controller downtime and rollback with active holds.

## First independently testable slice

Start with a read-only projection of repository contention and Codex disconnection in the controller and dashboard. Use a fake clock, two synthetic campaigns and a disposable database. Show the correct waiting reason, responsible party and next check across a restart. Verify that pausing the queued campaign removes its pending start. Leave dispatch rules, credentials, publication and outbound messages unchanged. Then enable automatic clearance for one proven transient cause before expanding to uncertain operations.

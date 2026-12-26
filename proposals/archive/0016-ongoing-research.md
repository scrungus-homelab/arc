# 0016 — Persistent missions and evolving research goals

**Status** Done · **Recorded** 2026-12-26 · **Proposed** 2026-12-26 · **Baseline** [ARC 1955452](https://github.com/scrungus-homelab/arc/tree/1955452c9c222053dda3941feb5f3abab381732d)

## Completion record

[ARC b0bab38](https://github.com/scrungus-homelab/arc/commit/b0bab38df09dc4838ddbe4fe73715da45d529d6c) introduced missions, versioned goals, inline chat decisions and a durable wait for direction. [ARC 35a4dec](https://github.com/scrungus-homelab/arc/commit/35a4decc6237cbec43a9dfe6eb0677c0f5a966f2) added evaluator selection, comparison of structured experiments and a suggested mission for imported campaigns. The [fleet rollout](https://github.com/scrungus-homelab/config/actions/runs/51989783798) verified the active controllers and the desired images for suspended deployments.

The director judges whether a measurement answers the question. ARC checks the selected method and evidence against the approved policy. Primary grading still controls publication. Experiment matching compares normalised questions, protocols, inputs, baseline and method within a goal. It can miss paraphrases with different terminology. Intentional replication requires a reference and rationale. Broader mission wording is an editable draft.

## Original proposal

**Decision requested** Adopt one continuous research lifecycle for managed campaigns. Let the director finish goals and select the next useful question within the user's mission. Reserve permanent stopping for the user.

## Executive summary

A campaign can finish a single bug fix and declare an entire research programme complete. Today the same objective describes both. Give the user a short, durable **mission**, maintain a visible list of **goals** that chat and the director can refine, and continue using **investigations** for executable work.

The main risk is spending the allowance on endless variations of a solved problem. Every follow-up must identify a new uncertainty, a way to resolve it and a decision the result could change. When useful work really runs out, explain why and ask for direction. An upgrade must never turn an old one-off request into permission to launch a broader programme.

## What happens today

At the baseline, follow these files under [arc_lab/controller](https://github.com/scrungus-homelab/arc/tree/1955452c9c222053dda3941feb5f3abab381732d/arc_lab/controller).

- `control.py` validates one objective. `execution.generate` puts it in the approved execution policy. `storage.approval_digest` binds it along with evaluator and scope. Rewriting it after each discovery would invalidate that boundary.
- `chat.py` supports discussion and reviewed drafts. Operator guidance can wake planning through `graph.py` and `scheduling.signals`. Ordinary messages have no execution authority.
- `campaign.conclude` stages a conclusion. On successful settlement `graph.py` records it, `live.assign` marks the cursor concluded and `scheduling.choose` returns early, even with queued work. `live.finish` can pause the campaign after draining. Budget exhaustion also uses the completed activity. Separately, an idle director can sleep forever without a fresh signal.
- Existing adaptive measurements in `evolution.py` are narrowly scoped. A passing check for one change cannot establish improvement on an unrelated goal.

## The user experience

Creation keeps the existing fields. Rename **Objective** to **Mission**. Ask “What should this project keep improving?” Show a one-sentence example and keep the existing 2,000-character limit. A short topic is enough to begin exploration. No mandatory goal form, planning wizard or recurring sign-off.

| Layer | Synthetic example | Who can change it |
| --- | --- | --- |
| Mission | Improve a document search engine for real users. | User, through Configure |
| Current goal | Reduce slow queries on the held-out corpus without losing relevant results. | Director or user, within mission |
| Investigation | Compare two index layouts on the same pinned dataset. | Existing planner, workers and evaluator |

On the first funded planning turn, inspect the repository, existing evidence and available checks. Propose a small ranked agenda and begin the best useful investigation. For a vague topic, first establish a baseline or test whether the data is suitable. Ask a question only if ambiguity materially changes the work or its permissions. For example, a prediction-market research mission can lead to an offline calibration study. It grants no permission to trade or use funds.

Show **Mission**, **Working toward** and **Up next** in Overview, with a short reason, evidence links and the next decision. Expand history to see what was achieved, disproved or superseded. The same agenda is available to chat. Show the goal behind each investigation and link it to results in the exploration graph.

For example, after the new index meets the latency target, the director records the measured gain and notices uncertainty about relevance on short queries. It selects a short-query study, explains the trade-off and commissions a comparison against the old ranker. If the relevance check was mandatory and failed, the latency goal stays open and the candidate cannot be accepted. If the mission was just “fix blank input”, the director cannot infer permission to redesign search.

### Steering through chat

Remove **Use as…** from campaign and setup chat. The user types a message and presses **Send**. No action picker, message selection or separate planning turn is required. Sending a message never changes research. Answer exploratory questions normally. Ask a short clarifying question when the intended action is ambiguous.

When the conversation warrants a change, include at most one optional structured card alongside the reply in the same metered turn. Name the action and show the proposed content, rationale and consequences before **Accept**, **Edit** or **Dismiss**. If several independent changes come up, suggest the next useful one and describe the others in prose. Never bundle unrelated actions into one acceptance.

| Card | Example request | What Accept does |
| --- | --- | --- |
| Goal change | “Prioritise relevance and defer latency.” | Apply the displayed agenda edits together within the existing mission. |
| Guidance | “Keep slow connections in mind.” | Give the director advice for planning. Leave the goals unchanged. |
| Hypothesis | “Save the idea that short queries suffer from stemming.” | Record a testable idea for later without queueing work. |
| Investigation | “Compare stemming on and off for short queries.” | Queue the reviewed task against the displayed goal, subject to normal scheduling, approval and budget checks. |
| Mission change | “Expand this project to cover recommendations too.” | Fill the mission draft for review in setup or Configure. Saving a changed mission still requires the usual scope checks. |
| Evaluator change | “Add a check for ranking quality.” | Fill the evaluator draft for review. Keep validation and approval separate from accepting the draft. |

In setup, offer only actions the draft supports. Label draft acceptance **Accept into draft** and show where the draft will appear. Never overwrite unsaved edits without showing the difference. No card creates, approves or starts a campaign. Keep the campaign’s **More** actions available when chat is unavailable or out of budget.

For example, “Would better ranking help?” invites discussion. “Focus on relevance now. Leave latency for later.” warrants a card below the reply.

> **Suggested goal change**
>
> **Focus** — Improve relevance on short queries.
>
> **Defer** — Latency optimisation. The current benchmark will finish. Two queued runs will wait.
>
> **Keep** — Existing correctness checks and token limit.
>
> **Why** — You asked to prioritise relevance. The latest evaluation left short queries untested.
>
> **Accept** · **Edit** · **Dismiss**

Use the current mission, versioned agenda, accepted instructions and latest exchange as the starting context. Within the existing chat budget, retrieve earlier messages and findings from this campaign only when they clarify a reference, constraint or trade-off. Cite the supporting messages and evidence under **Why**. Prefer an explicit correction over an older preference. Never infer consent from assistant text or repository content. If context is missing or contradictory, ask before suggesting a change.

- **Accept** performs only the action shown above. Preview any effect on queued work and whether an existing wait will clear. For goal changes, give the director the agreed goals, rationale and references without requiring the transcript.
- **Edit** opens the proposed changes inline. Recompute the impact and show the revised card for explicit acceptance. Editing alone changes nothing.
- **Dismiss** closes the card without applying the suggestion or waking research. Remember the dismissal across reloads. Suppress the same suggestion until the user revisits it or materially different evidence warrants it. Explain what changed if it returns.

The director remains free to choose follow-ups independently within the existing mission and accepted constraints. Pending cards never block that work.

- Support focus, add, defer, reopen and withdraw. A user-set focus outranks the director's backlog until satisfied or changed. A withdrawn direction stays closed until the user restores it. Show conflicts with existing instructions instead of silently dropping one.
- Apply at the next scheduling boundary. Hold displaced queued work immediately. Submitted work drains under its original instructions. Keep its evidence and charge it once. Reassess before using it for the new goal.
- If a request would expand the mission, offer a separate reviewed mission edit. Pause, drain and use existing Configure and start checks. Show goals and evaluator assumptions that need reconsideration. A mission edit never resumes a campaign by itself.

## Director and scheduler contract

Use the existing director, graph, frontier, scheduler and transaction boundaries. No second planner, background model loop, new service or deployment switch. All interfaces below are proposed.

1. Give the director the mission, agenda revision, user constraints, open goals, outstanding work, relevant positive and negative evidence, evaluator coverage and remaining allowance. Include the selected goal and success criteria in worker and grading inputs. Compact old discussion into cited decisions. Never depend on rereading an entire chat.
2. Replace the director's `campaign.conclude` tool with `goals.review`. Stage one atomic set of goal changes, evidence references and next disposition through `mcp/registry.py`, `mcp/operations.py` and graph settlement. Use existing investigation tools for queue changes. Validate the combined result before applying any of it. Workers can submit findings and follow-ups but cannot close goals or change user instructions.
3. An achieved goal needs evidence against its stated criterion. A negative result can close a question as disproved. Exhausted or deferred work records the reason and what would justify revisiting it. Distinguish measured improvements from exploratory findings. Closing a goal never sets the campaign cursor to concluded.
4. Prefer selecting a successor in the same turn. Check outstanding grades, queued investigations, unresolved findings, regressions, replication needs, upstream changes and unexplored questions within scope. A candidate records a hypothesis or uncertainty, expected decision, evidence needed and approximate cost. Prioritise explicit user focus, then expected value relative to cost. Repeating a settled test needs a changed input, an explicit replication rationale or new evidence.
5. Preserve one director per campaign and existing worker concurrency, overlap, budget reservations and wake policies. A normal worker completion can advance an investigation without a paid strategy review. A new goal, applied direction or last settled investigation must reliably wake planning.

### What happens at a decision boundary

Evaluate under the campaign lock after settling receipts. Recheck before dispatch, including immediate handoffs from `live.assign`.

| Condition | Behaviour |
| --- | --- |
| User paused or stopped | Honour intent. Drain or cancel through existing controls. Only the user can issue permanent stop. |
| Unfunded next operation, uncertain usage or missing authority | Use the specific existing budget, reconciliation or access remedy. No automatic increase or new approval. |
| Temporary failure or pending result | Use existing recovery, due times and result signals. Display the dependency. No paid polling. |
| A goal finishes and eligible work exists | Record the outcome and continue within the same approval. Never discard another goal's queue. |
| No eligible work, pending result or known blocker | Persist a review request, unless the current turn already performed the review below. |

**Needs direction** is an exceptional, reversible wait. Require a recorded review of the remaining options, why they fail, and a concrete question with suggested next directions. Check the frontier, unsettled operations and newer signals again before accepting it. A recommendation to stop, an empty queue or a dependency cycle alone is insufficient.

Allow at most one extra funded review per unchanged evidence and direction revision. Persist that claim before dispatch. A no-op, invalid tool response or repeated identical plan cannot renew it. Surface a failed review through the existing recovery path with a bounded retry limit and a diagnostic. Do not count the director's own summaries, timer ticks or dashboard refreshes as progress. Detect repeated equivalent proposals using the goal, question, inputs, baseline and evaluation method, alongside a cited novelty explanation.

While waiting, retain running intent and suppress dispatch. Display **Needs direction** with the question and a link to chat. Emit one incident per transition. Applied direction or material new evidence clears the wait and triggers one reassessment if still authorised and funded. A pause, stop, expired grant or exhausted budget always wins. Make clear in the preview when applying direction will restart work. With no new information the campaign spends zero research tokens.

## Persistence and consistency

- Keep `config.objective` as the single stored mission and policy field. Use the existing approval binding for mission and execution authority. Keep the changing agenda outside that digest. Store a separate monotonic agenda revision and durable review or waiting state scoped to the campaign, independent of approval cursor resets.
- Add campaign-scoped goal records with stable ID, title, question, success criterion, priority, user constraints, status, revision, applicable evaluation method and evidence references. Use immutable graph events for changes and outcomes. Link investigations to goals and outcomes to evidence. Enforce same-campaign references. Preserve prior versions and provenance including actor, chat request or operation, and timestamp. Reuse existing frontier status for investigations.
- In `chat_context.py` and `chat.py`, validate the optional suggestion separately from the answer. Persist it once per completed assistant message with its ID, action kind, source references, typed payload, expected revisions and disposition. Allow only the six card kinds above. Validate the action against the current campaign or draft and the user’s permissions. Never render actionable controls from streamed text. Discard malformed suggestions without losing a valid answer. In `frontend/src/chat.js`, render the saved card and reconcile its state across tabs.
- Derive work impact from controller state. On acceptance, check that the card is pending and its version, revisions and material impact still match the preview. If stale, show the changes and require fresh acceptance. Route goal changes to `goals.apply`. Reuse the existing handlers for guidance, hypotheses and investigations. Commit each accepted card and its corresponding record atomically. For mission and evaluator drafts, return the reviewed content to the form idempotently and keep it recoverable after reload. Never invoke a configuration save or evaluator activation from a card. Dismissal updates only the card. Concurrent accept and dismiss requests have one winner.
- Add a bounded agenda read to the dashboard and chat context. Apply explicit user changes through the existing authenticated research action handler with request ID, expected campaign and agenda revisions and a structured patch. Validate ownership, CSRF, limits and cited IDs server-side. Reuse the same request on retry. Return the original result for identical retries and reject changed payloads or stale edits with a refreshed preview.
- Lock campaign first, then affected agenda, frontier and work rows in stable order. Commit events, projection, audit and wake marker together. Bind each new operation to a goal revision and agenda snapshot. Reject superseded plans at reservation, dispatch, saved-plan reuse and settlement. Preserve metering and factual results of late turns. Never apply stale priorities, conclusions or automatic candidate acceptance. Keep independent unaffected work eligible.
- Extend `scheduling.choose`, `live.py`, `saved_plan.py`, `control.py` and `incidents.py` together. A persisted wake survives a crash and is consumed once. Ignore historical conclusion latches for new planning only after migration. A watchdog can repair a missing wake from durable state without issuing duplicate paid calls. Follow the [locking rules](https://github.com/scrungus-homelab/arc/blob/1955452c9c222053dda3941feb5f3abab381732d/docs/database-locks.md).

### Proposed state and actions

| Record | Contract |
| --- | --- |
| `arc_agenda` | One per campaign. Track revision, focus goal, review generation, last material signal and optional wait event. A submitted review is claimed by one existing operation. |
| `arc_goal` | Key by campaign and goal ID. Use `queued`, `active`, `deferred`, `achieved`, `disproved`, `exhausted` or `withdrawn`. Store the most recent graph event ID and revision. Reopening adds a version without erasing the old outcome. |
| Investigation binding | Link the existing investigation node to one owning goal. Allow evidence to support several goals. Store the goal ID and version in each work snapshot. |
| `POST /research` action `goals.apply` | User patch with request ID, campaign, expected revisions, suggestion ID and version for chat, and explicit edits. Return committed revision and affected work IDs. Use the same action from the dashboard and chat. |
| `goals.review` | Director-only staged patch with expected revision, goal outcomes, evidence IDs and one disposition from `continue`, `await_result` or `needs_direction`. Require runnable work or a concrete next plan for continue and a real outstanding dependency for await_result. |

A focus change increments the agenda revision and invalidates an old director decision. Worker validity depends on the bound goal version, permissions and original input snapshot. A change to an unrelated backlog entry must not cancel an otherwise valid result.

## Evaluators evolve with goals

Keep protected invariants separate from a goal's measurements. The search engine's existing input validation remains a regression check when the focus moves to ranking. Passing it says nothing about relevance.

For each goal record what would count as evidence and which approved checks can produce it. Reuse applicable methods automatically. Permit new measurements only through the authority already granted to adaptive evaluation. Otherwise let chat draft a check and show the gap for review. Continue other useful authorised investigations. If the missing evaluator is the only path forward, show the specific evaluator action rather than asking for general direction.

Pin method version, dataset, baseline, criteria and evaluator identity on each comparison. A changed method needs a fresh comparable baseline. Preserve previous receipts and label incompatible measurements. No autonomous weakening of protected checks, expansion of editable paths, credentials, network, resources or budget, or publication to the default branch. ARC owns the lifecycle. Product repositories own domain-specific checks and datasets.

## Upgrade and recovery

Ship one path across all managed workspaces. Leave the standalone CPU examples alone. Migrate twice in tests, including a suspended workspace before first dispatch.

1. Preserve mission text verbatim, approval binding, remaining allowance, branches, existing guidance, receipts and user intent. For a configured campaign seed one initial goal from the old objective, with provenance. Link surviving investigations without guessing new research relationships. An unconfigured draft stays a draft.
2. A narrow imported objective remains narrow. Show **Review mission** with a suggested broader wording and the previous task as a goal. Require the user to accept any change of scope. For a completed single-fix campaign, retain its conclusion as historical evidence, show the previous outcome, and keep it paused. Check the budget and evaluator separately before an explicit restart.
3. Distinguish historical director conclusions from budget-only completion using receipts, incidents and cursor evidence. Preserve ambiguous cases for review. Do not infer success from the word “completed”. Reconcile legacy in-flight results once under their original approval before enabling new decisions. Retire the old conclusion tool, prompt and latch as live scheduling mechanisms. Leave the historical baseline reconciliation intact.
4. Keep schema changes additive through rehearsal. Validate with a disposable database and a release-compatible restore. On failure stop dispatch, retain journals, settle outstanding receipts and fix forward. Never restore an old scheduler over newer goals or replay paid calls.

## Delivery and acceptance

1. **Persist and observe.** Add agenda storage, graph history, migration and read models. Test fresh, imported, paused, active, budget-exhausted and stopped campaigns. Check unchanged approval digests and no new work on migration.
2. **Continue research.** Implement goal review, successor selection, scoped evaluator matching, wake repair and waiting. Demonstrate a goal completing, a distinct successor starting, and exhaustion producing a single actionable wait. Exercise late grades, stale plans, duplicate receipts, repeated proposals, review failure, restart and simultaneous pause.
3. **Steer from chat.** Add the Mission label, agenda, inline suggestion cards, history and incident actions. Verify the picker and its instructions are gone in setup and campaign chat. Exercise all six card kinds, including duplicate acceptance, draft recovery, preserved approval gates and the **More** fallback. Verify that saving a hypothesis queues nothing and accepting an investigation queues exactly one task. Test a long conversation with a correction, ambiguous intent, edit without acceptance, dismissed duplicates after reload, incomplete answers, changing work impact, concurrent accept and dismiss, competing edits, cross-workspace denial, read-only questions, deferred work, paused campaigns and a focus change during a live turn. Verify no ordinary goal edit demands reapproval. Check desktop and mobile in Obscura and run the existing Chromium suite.
4. **Release together.** Run the controller, scheduling, graph, chat and evolution suites against disposable PostgreSQL. Rehearse the same flow on fresh and upgraded owner and personal stacks, including a missing evaluator and a suspended stack. Update user docs, director instructions and recovery runbooks. No feature flag, live campaign restart or paid trial is authorised by this proposal.

## First independently testable slice

Append a migration to `storage.MIGRATIONS` after the current ledger entries. Leave the frozen `schema.sql` and previous migrations unchanged. Start the rehearsal in `tests/test_controller.py` and `tests/test_scheduling.py` on a development branch. Seed a synthetic completed input-validation task, a running campaign with queued work and a paused empty draft. Migrate twice and read the resulting agendas. Assert one initial goal per configured campaign, unchanged policy hashes and balances, preserved queue IDs, zero new reservations and no automatic resume. Then write the failing scheduler test for “first goal achieved, second goal ready, same approval”. Keep the slice off main until the full lifecycle is ready.

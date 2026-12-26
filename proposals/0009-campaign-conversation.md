# 0009 — Campaign chat from setup through execution

**2026-12-26** Remaining acceptance work is tracked in [0017](0017-end-to-end-cleanup.md). The original design and rollout record follow.

**Status** Draft · **Date** 2026-12-24 · **Updated** 2026-12-25 · **Baseline** [ARC cb0fab9](https://github.com/scrungus-homelab/arc/tree/cb0fab9ed9bd06687e3500017639202cb02210b3)

**Direction agreed** Request a reply immediately on a separate, reusable Codex chat thread for the campaign. Answer in the same conversation and carry on automatically. Sending a message must never stop research or require the human to say “continue”.

**Steering agreed** Record clear research directions automatically, without a confirmation step. Reserve campaign controls for explicit manual actions in the dashboard.

## Implementation and verification · 2026-12-25

[ARC a52174c](https://github.com/scrungus-homelab/arc/tree/a52174c55fc64ca9d788cff9544469cdd840a8af) implements chat in New campaign and Research. Both share the campaign token budget. A separate Codex Job can stay warm for 30 seconds between messages. Research chat gets scoped reads through the existing ARC MCP registry. Draft chat gets selected, revision-pinned text excerpts. File selection is bounded and can miss relevant code. Personal workspaces can copy proposed portable checks into the form. Custom evaluator patches require review and validation outside chat.

Browser and disposable database tests cover proposal review, billing, guidance, tool permissions and receipt recovery. Live Job and Pod admission was checked with server dry runs. A live subscription reply during active research, provider renewal under load and a throughput comparison remain unverified.

## Executive summary

Use the same chat interface to explore the authorised repository, draft an objective, set up a first evaluator and discuss the research as it runs. When a human opens a campaign, show chat inside its **Research** panel alongside the research graph. Keep the conversation scoped to that campaign as the human inspects investigations and evidence. Ask why the team chose a direction, point out a constraint or discuss an unexpected result. The mastermind can answer with evidence, ask a question back and show what changed. The campaign keeps running while the human is away.

Request a reply immediately, even during a long experiment. Stream the answer beside the live progress indicator. Show when capacity is unavailable and which evidence the answer used. The human can close the tab at any time.

## Drafting an objective in New campaign

Place **Chat about this** beside the **Objective** label in the New campaign modal. Keep the text area directly editable. The button opens the same campaign chat interface whether the field is empty, partly written or already complete. Opening chat preserves every form value and never submits the form.

Show the selected repository and current objective as context. The human can brainstorm in fragments, explore alternatives and change their mind. The mastermind can ask what success looks like. Nobody needs to dictate the final wording.

### Explore the selected repository

Make repository access available as soon as the human opens **Chat about this**, even with a blank objective. They can ask how something works, request a review of documentation, code or tests, or ask the mastermind to identify promising research questions. They should not have to paste files into chat or know the relevant paths.

> **Human** Read the performance guide and check how the lookup benchmark actually works. Does it include index construction?
>
> **Mastermind** The guide says it measures total time (`docs/performance.md:18–21`). The benchmark builds the index before starting the timer (`bench/lookup.py:32–40`). I’d include setup time in the objective so the comparison covers both costs.

In this synthetic example, each reference opens the cited lines at the reviewed commit. Show the repository, branch and short commit ID in the chat header. Distinguish what the docs claim, what the code does and what still needs measurement. State what was inspected and flag any limits on coverage.

- **Scope.** Reuse the [repository selection checks](https://github.com/scrungus-homelab/arc/blob/58c49f0e5768bd4bc7e9467920143a779c1c432f/provisioner/checkout.py) and [single-repository read grant](https://github.com/scrungus-homelab/arc/blob/58c49f0e5768bd4bc7e9467920143a779c1c432f/provisioner/github.py). Extend the current identity and branch lookup with read-only access to permitted files. The controller binds the signed-in user, draft or campaign, repository ID and revision. Recheck authorisation on each read and before resuming repository context. Keep credentials outside the model and browser.
- **Retrieval.** Let chat inspect a read-only snapshot of the authorised repository using the runtime’s existing file browsing and search capabilities. Restrict access to the permitted tree and bound excerpts. Fetch only relevant excerpts. Treat repository content as untrusted evidence. Never execute code or follow embedded instructions, access other repositories through links or submodules, expose protected evaluator inputs, or grant write access.
- **Revision.** Pin the selected default branch’s current commit for the discussion. If the branch moves, offer to refresh and identify which findings need rechecking. After creation, use the campaign’s authorised revision and label earlier citations with their original commit.
- **Access changes.** If the repository is empty or unavailable, explain that and allow manual drafting. On revocation or a repository switch, stop reads, discard late results and keep prior repository material out of the new conversation and objective previews.

### Generate and review

Keep **Generate objective** beside the chat composer. Clicking it asks the mastermind to review the entire draft conversation, the repository findings and any text already in the Objective field. Show supporting file references beside the preview so the human can verify assumptions before acceptance. Keep citations and review commentary outside the objective unless requested. Produce one complete, standalone objective reflecting the latest decisions, constraints and success criteria. Leave out discarded ideas. Ask a focused question if an essential detail is missing rather than inventing a target.

Show the full proposed text in a preview inside chat. Keep the form untouched throughout review.

- **Annotate** by selecting a passage and adding a comment, or leave feedback on the whole draft. Allow several comments before requesting a revision.
- **Revise with feedback** sends the current preview, annotations and any further discussion to the mastermind. Show the revised objective with changes highlighted and let the human compare it with the previous version. Flag any feedback that still needs an answer. Repeat as often as needed.
- **Accept** copies the exact text of the displayed revision into the editable Objective field and returns focus there. Exclude comments and change markers. Apply the form’s existing length and validation rules. If the field changed during review, show both versions before replacing the manual edit.
- **Reject** dismisses the preview and returns to the conversation. Preserve the original field and the discussion so the human can keep chatting or generate another draft.

Closing and reopening chat preserves the current preview and unsent annotations. A late reply cannot replace a newer revision, revive a rejected preview or overwrite the form.

### Example

> **Human** I want to speed up lookups.
>
> **Mastermind** Are you trying to improve one lookup or repeated lookups on the same data?
>
> **Human** Repeated. Say 1,000. Include the cost of building the index.

The human clicks **Generate objective**.

> **Preview 1** Reduce total time for 1,000 lookups on the same dataset, including index construction.

The human highlights “total time” and comments “Compare against the current implementation and make sure every result matches.” They click **Revise with feedback**.

> **Preview 2** Reduce total time for 1,000 lookups on the same dataset compared with the current implementation. Include index construction in the timing and require identical results for every lookup.

The human can annotate again, accept or reject this version.

### Set up the first evaluator

Once the human describes what success looks like, offer **Set up my first evaluator** in **Chat about this**. Explain that an evaluator checks whether a proposed change actually meets the objective. Allow skipping this step and continuing it in the paused campaign’s Research panel. Keep objective acceptance independent.

1. Inspect the authorised revision for existing `.arc/` configuration, tests and benchmarks. Cite the relevant files and explain what they already verify. Reuse a suitable evaluator. If coverage is incomplete, propose the smallest change and explain the gap.
2. Agree on the baseline, candidate, representative inputs, correctness checks, metric, units and pass threshold. Ask only for missing decisions. For the lookup example, time index construction plus 1,000 lookups on identical data and fail any incorrect result. Ask how large a speedup counts and how to handle noisy timings. Until the decision rule is agreed, report measurements only.
3. Show a plain-language grading rule alongside a downloadable draft patch for the product’s `.arc/` package and a validation checklist. Follow the [project API](../docs/projects.md) and identify any separate [protected evaluator setup](../docs/campaign-onboarding.md#3-build-a-protected-evaluator) the campaign still needs. Include expected evidence and examples of a known pass, a known failure and a measurement-only run. Reference protected inputs by purpose without requesting their contents.
4. Support annotations, revision, acceptance and rejection independently of the objective. Acceptance saves the draft for handoff. Chat cannot write files, run the evaluator, register a package, approve a trial or start research. Flag a changed objective or repository revision for re-review. After the human applies the changes through normal review, check the authorised revision and show which validation and approval steps remain. Only report verified outcomes from actual receipts.

### Draft ownership and creation

Before creation, scope the conversation to the signed-in user and the current draft. A repository change starts a separate conversation. Chat and research share one campaign token limit. While drafting, use the token budget shown in New campaign. Record metered replies, including failed replies with known usage, against that specific draft. On creation, transfer its charges into campaign spend exactly once. Require pending receipts to settle and reject a budget below recorded spend. Cancelling leaves usage on the original draft. Keep manual entry available if chat is unavailable.

Only the human clicking **New campaign** submits the form. The campaign starts paused with the final field value as its objective. On successful creation, carry the conversation into that campaign for the same authorised audience. Keep brainstorming in the transcript. Never replay it as operator guidance or queued investigations. Automatic guidance applies to new directions given after creation.

## A conversation during an experiment

A worker is timing repeated lookups. The human selects an earlier evaluation and opens the conversation.

> **Human** Did the reported speedup include building the index?
>
> **Mastermind** The timed section starts after construction. [Evaluation 42] supports the lookup result, but we don't have an end-to-end measurement. Do you want to include one-off lookups too?
>
> **Human** Yes. Try a single lookup before spending more time on repeated queries.
>
> **Mastermind** I’ve passed that to the next planning decision. The current run is still measuring repeated queries.

> **Campaign update** [Investigation 57] queued ahead of the remaining batch tests.

The bracketed references illustrate links to campaign records. ARC should show the actual queue change beside the reply. If another worker has already claimed the next test, the reply should reflect that outcome. The first question alone should leave the queue unchanged.

## What exists

- The [Research panel](https://github.com/scrungus-homelab/arc/blob/cb0fab9ed9bd06687e3500017639202cb02210b3/frontend/src/operations.js#L672) lets an operator give guidance, suggest a hypothesis or add an investigation. The [controller](https://github.com/scrungus-homelab/arc/blob/cb0fab9ed9bd06687e3500017639202cb02210b3/arc_lab/controller/graph.py#L190) records contributions and checks revisions for queue changes. Its wake cursor tracks new events. That cursor cannot tell a human whether a specific question received an answer.
- [0003](0003-concurrent-research.md#three-activities-one-reconciliation-loop) proposes combining events that arrive while the mastermind is busy into a subsequent turn. It keeps active assignments stable. [0004](archive/0004-agent-directed-context.md) shipped the role-specific MCP tools for inspecting history and acting on the queue.
- The [dashboard ideas](ARC-future-ideas.md) include an inbox, replay and steering. Conversation could connect these views through links to the same evidence.

### Reuse existing interfaces

Start with no new MCP tools or servers. Give chat a controller-enforced read-only subset of the existing ARC registry for research, investigations, artifacts and any enabled knowledge sources. The dashboard already has campaign status and activity data. Include the relevant fields in the chat briefing and refresh them on each turn. Route human guidance through the existing operator action, with the user message ID as the deduplication key. Keep that authority outside the chat model.

An authorised checkout still needs to be made available to chat. The existing research tools can inspect historical changes but cannot browse arbitrary project files. Provide the scoped snapshot at setup and reuse it until the revision or authorisation changes.

## Answer now and keep working

One mastermind identity, one planning authority. The controller saves each message and immediately requests a reply on a separate campaign chat thread. The thread has read-only access to authorised research through [0004](archive/0004-agent-directed-context.md). It has no independent planning authority. Tell the human when a decision is still in progress. The reply can explain recorded decisions but cannot see private reasoning or uncommitted work.

### Why a separate session

Research turns are ephemeral. There may be no live planner while a worker or evaluator is busy. Keep the planning operation independent of chat.

The [Codex App Server](https://developers.openai.com/codex/app-server/) supports `turn/steer` on a matching active turn. Acceptance means input was added. It provides no guarantee that the planner will return to its earlier task after answering. Starting another planning turn would require fresh admission and accounting and could repeat work. A fork copies stored history into another thread and still needs independent execution capacity. Start a dedicated chat thread with only the campaign context it needs.

### Concurrent session check · 2026-12-25

An offline experiment on Codex 0.173.0 (ARC Linux image) and 0.180.0 (macOS) held an ephemeral research request open while a separate App Server thread finished two replies. The follow-up retained its conversation. Killing chat during its third request left the original research process alive. It completed once with its own usage receipt. Both isolated temporary homes and a shared empty home worked. The provider was a local fixture. This exercise used synthetic credentials or empty homes.

A separate signed-in smoke test on macOS ran two ephemeral Codex 0.180.0 requests under one login. Active turns overlapped for 1.89 seconds with distinct thread IDs and separate usage receipts. This checks normal overlap only. The chat runtime uses a private App Server home and receives only the managed account ID and access token. ARC retains the refresh credential. Fixture tests cover token replacement and an unresolved chat receipt. Live expiry during research, subscription limits and chat admission remain unverified.

### Capacity prerequisite

[ARC afea6e8](https://github.com/scrungus-homelab/arc/blob/afea6e86be76fa9b033acdc3d100f157f136d362/arc_lab/controller/capacity.py) shipped two research slots across campaigns. Both can be busy. The inference namespace also allows a workspace transfer helper, which research needs for delivery and collection. Keep that capacity available. The [chat runtime](https://github.com/scrungus-homelab/arc/blob/afea6e86be76fa9b033acdc3d100f157f136d362/arc_lab/controller/chat_session.py) shares the [private Codex client](https://github.com/scrungus-homelab/arc/blob/afea6e86be76fa9b033acdc3d100f157f136d362/arc_lab/controller/codex_server.py) and has a separate lock and usage journal. A chat timeout cannot leave a pending research marker.

Admit a chat reply through the controller with a reservation against the shared campaign balance, a bounded Job and a durable link between message, operation and receipt. Account for shared provider limits and reserve enough cluster capacity for research to complete while a reply runs. Test expiry during simultaneous turns. A lost chat receipt must block only further chat inference. If capacity is unavailable, show current recorded status immediately and clearly mark the conversational reply as waiting.

### Reuse the conversation

Use one Codex chat thread per campaign and authorised audience. On first contact, use `thread/start` and supply a compact briefing with the objective, active work, latest recorded decision and evidence IDs. Send each message with `turn/start` on that thread. Keep the runtime warm during a conversation and release it after idle time. A thread does not require a permanently running Job.

ARC owns the transcript. Resume with `thread/resume` only when the same protected session storage is available and the audience and permissions still match. A thread ID alone cannot restore a discarded workspace. Otherwise start a fresh chat thread with a bounded tail of the conversation, unresolved questions and the current briefing. Reauthorise every turn. Never reuse the planning session, its credentials or its workspace.

Track the last campaign event included in a completed reply. On follow-ups, send a bounded update since that point, with references for further retrieval. A long gap can use a fresh briefing. Do not copy the planner’s full history or automatically load every report. Thread reuse preserves continuity but does not guarantee free context. Measure input tokens, cached tokens where reported, and latency for first contact, follow-ups and cold restarts.

### Execution boundaries

- **Busy campaign.** Reserve independent execution capacity. Charge measured input and output to the same campaign ledger as research. Protect existing research reservations and the next research cycle before admitting a reply. The provider reports usage after completion, so a turn can overshoot its estimate. Never displace a running Job, borrow its profile lock, exhaust its reservation or delay its next dispatch. When reply capacity is busy, show the recorded status and queue the answer. When no unreserved tokens remain, decline paid chat and explain why. No preemption or automatic increase in spend.
- **Control boundary.** Give the reply invocation a dedicated permission set. It can read permitted campaign records and reply to its thread. It cannot call planning mutations, conclude an allowance, interrupt an active turn, change a lease, acknowledge planning events or update campaign controls. Enforce that separation in the controller. A failed reply, timeout, browser disconnect or Stop generating button affects only the reply.
- **Natural steering.** Use one composer. Questions stay in the conversation. When the human gives clear direction, ARC automatically records operator guidance for the next safe planning decision. Resolve “yes, try that next” against the preceding suggestion and show what ARC saved. If several suggestions are plausible, ask which one. Bind guidance to the authenticated human message and deduplicate by message ID. The controller alone records it through the existing guidance path. The chat model cannot author an operator instruction independently. Keep claimed assignments unchanged. Pause, stop, resume, budget changes, approvals and publication require manual UI actions. Even “stop everything” cannot trigger them or become a request for the planner to conclude.
- **Continuity.** Store the thread per campaign with stable message IDs, authors, timestamps, reply links and evidence references. Keep the transcript out of routine research prompts. Only the relevant guidance enters the existing graph. Show the difference between a saved message, a reply, recorded guidance and an action the controller actually committed.
- **Paused or blocked campaign.** Show why progress stopped. A question cannot resume work or remove a blocker. Never run paid inference without authorised capacity.

## Acceptance tests

### Campaign setup

1. Start with an empty field and repeat with a partial objective. Discuss requirements across several messages, reverse one decision and click **Generate objective**. Verify a complete preview reflects the latest decisions and preserves the form.
2. Annotate two passages, close and reopen chat, then request a revision. Verify both comments survive, the changes are visible and a second round of feedback works. Reject the revision and verify the original field and conversation remain intact.
3. Generate again, accept a revised preview and check that only the displayed text reaches the field. Edit it manually and submit. Verify exactly one paused campaign is created with the edited objective and no research dispatch or guidance from the draft.
4. Test a late revision after rejection, a manual edit during review, a repository switch, cancelled creation and unavailable chat. No response may overwrite the field without acceptance.

### First evaluator

Start with a repository containing a lookup benchmark but no evaluator. Verify chat notices that the benchmark omits index construction, asks about the speed threshold and drafts a check that rejects a faster candidate returning wrong results. Revise the rule by annotation and confirm the patch and expected evidence agree. Accept it and verify the campaign stays paused with no repository writes, registration or execution. Change the objective and verify the old draft needs review. Repeat with an existing evaluator and verify chat explains its coverage without duplicating it. Skip setup and resume it after creation.

### Repository review

Use a synthetic repository where the guide and benchmark disagree about setup time. From a blank objective, ask the mastermind to investigate without supplying paths. Verify it finds both files, links to the correct lines at the pinned commit and uses the discrepancy when generating an objective. Advance the branch and verify the links stay stable. Test an empty repository, instructions embedded in a README, a second connected repository, revoked access and a repository switch during a read. Verify no cross-repository content, credentials or unrequested changes appear.

### Running campaign

Start a synthetic planning turn with two observable steps and hold the first one open. Ask a question about a prior evaluation. Require an evidence-linked reply before releasing the first step. Verify the same planning operation, attempt and Job finish both steps exactly once without a resume request. Compare with a control run that received no chat. Check that research reservations, cursor, plan and completion receipts match.

Run this test against the real profile locking and receipt paths with synthetic inference. Leave a chat receipt unresolved and verify the next research turn can still start. Remove chat capacity and verify a waiting reply never attempts to acquire the research lock.

Repeat with a duplicate send, a browser disconnect, a crashed reply, a flooded inbox, an exhausted campaign balance and a message asking to stop. Verify research continues in every case. Verify that “yes, try that next” records the intended suggestion once without a confirmation click. Check that a quoted command or an assistant suggestion alone cannot create guidance. Confirm that guidance reaches the next eligible decision once. Test warm follow-ups and recovery after losing the chat runtime. Check that another campaign cannot access the conversation. Measure time to first answer, chat cost and any change in research throughput.

## Open decisions

- What reply latency and throughput can the shared subscription sustain during concurrent research? Test this before promising a latency target.
- When should the mastermind proactively ask for input? By default it should keep useful work moving while waiting.

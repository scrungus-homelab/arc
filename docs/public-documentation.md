# Writing ARC's public documentation

Write for someone who has a research question and has never used ARC. By the end of a feature page, they should know what they can do, what ARC handles, and which decisions remain theirs.

## Plan the page around a question

Read the [overview](../website/index.mdx) and [first campaign](../website/campaigns.mdx) for tone. Check the current UI, code and tests before describing behavior. A proposal can inspire the explanation. Only describe capabilities people can use today.

Use the parts of this outline that answer real questions, in the order a newcomer asks them.

1. **What can I do?** Open with the outcome in one or two sentences. Explain a term when the reader first needs it.
2. **How do I start?** Say what access or tools are needed. Show the shortest path to a visible result. Name the actual controls and tell readers what to expect.
3. **What's included?** Use a small table for options or responsibilities. Use a diagram when the order or branching matters.
4. **How does this work in practice?** Follow one example through a decision, a setback and the next action. Show how earlier work helps.
5. **What if something goes wrong?** Describe the symptom, what ARC preserves or retries, any cost, and what the reader can safely do.
6. **What do I manage?** Identify approvals, spending, permissions and changes to the user's repository. Link to the next task.

For a reference page, put the lookup table or working example first. Keep setup, tutorials and implementation details in their own guides. Link to them where the reader needs them. Avoid turning an existing overview into a chronological list of feature releases.

## Example of the voice

> Suppose you run an online shop. You want to find products with fewer comparisons while returning exactly the same matches.
>
> The first attempt sorts the catalog before every search. It finds the right products, but sorting costs more than it saves. ARC keeps the failed attempt.
>
> A second investigation finds that the sample catalog already arrives in order. The next attempt can reuse the search code and skip sorting. Before you ship it, check whether every catalog you receive has that guarantee.

Use realistic fictional scenarios for explanations. Make them recognizable as illustrations. Use bundled synthetic fixtures for runnable examples and measured results. Link numbers to the command and workload that produced them. Never imply an integration, guarantee or performance gain based on a story.

## Before you publish

- Write directly to “you” in active voice. Use short paragraphs, descriptive headings and exact UI labels. Prefer a concrete example to a list of internal components.
- Distinguish the managed dashboard, the local CPU tutorial and scripted examples. Separate a suggestion from an authorized action, and a passing evaluation from permission to merge.
- Keep operator procedures, infrastructure details, private data and internal plans out of public MDX. Keep existing page URLs working when reorganizing navigation.
- Update the relevant MDX alongside the feature. Edit the generator for the experiments catalog. From the repository root run `python3 tools/update_reference.py` and check the generated diff.
- Check `website/docs.json`, run `mint validate` and `mint broken-links` in `website/`, and try changed examples on their supported platforms. Report any checks you skipped.
- After a release, compare Mintlify's live revision with the intended Git revision and open the changed page. A green repository check alone only confirms the checks it ran.

## Coverage review

Run `python3 tools/check_public_docs.py` from the ARC root. The Documentation workflow runs it on PRs, pushes to main and Mondays at 08:17 UTC. It compares top-level CLI commands with the CLI guide, checks static research tabs and disclosure headings against the site, and verifies that each MDX page appears once in navigation. The workflow also checks the generated experiments page and exercises local CPU campaigns and replay.

These checks cannot tell whether a reader can complete a task. Review changed controls in `frontend/src/`, dashboard copy, CLI arguments, campaign behavior and project contracts alongside the public pages. Look for outdated instructions as well as new features. A new setting may need a sentence in an existing guide, a new workflow may need its own page. In the PR, identify the pages and examples you checked and record any unverified behavior.

## Editorial backlog

Keep these topics out of public navigation until their implementation and availability are verified.

- **Campaign environments.** When automated provisioning ships, show a fictional research project adding a dependency, verifying a change and recovering from a failed installation. Confirm what persists across jobs and what needs approval. Today's workspace and access guides cover existing permissions.
- **Browser tooling.** When agents can request a browser in a campaign, show the prerequisites, a local preview and what evidence the reader can inspect. Contributor browser tests alone do not establish this capability.
- **Broader GPU jobs.** Recheck supported execution modes before extending the GPU guide beyond reviewed measurements and fixed diagnostics.

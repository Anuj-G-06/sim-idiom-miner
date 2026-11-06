# 09: Who wrote each commit

Issue #25. Decided on 5 November 2026, before any corpus commit is labelled. The values are in the
`ai:` block of [`criterion-v1.yaml`](../criterion-v1.yaml), and criterion B6 in
[`03-mining-criterion-v1.md`](03-mining-criterion-v1.md) carries a dated amendment pointing here.

AI tools tend to write the newest idioms, so a rise in modern idioms after 2021 could be
developers adopting them or tools writing them. This document fixes how every commit is sorted by
who wrote it, before any commit is counted.

## What gets a label

**The unit is a commit that changes at least one `.py` file.** Other commits get no label: the
study is about Python code.

**Two kinds of commit are labelled:**

- every commit on the main line (the first-parent walk the miner already uses);
- every commit that a main-line merge brings in, `git rev-list --no-merges M^1..M^2`.

The second kind matters. In NVIDIA/auto-ontology:

- 166 of the 314 main-line commits are merges, and they bring in 963 commits;
- a merge's own message is written by git ("Merge pull request #405 from ..."), so it never
  carries a mark;
- 16 merges bring in at least one marked commit, and 10 of those also bring in unmarked ones.

Labelling a whole merge by "any mark inside" would therefore call human commits AI in 10 of 16.
Each merged commit is labelled on its own, by its own author date and its own marks.

**Idioms are still counted on what lands on main** ([`07-pipeline.md`](07-pipeline.md),
unchanged). Merged commits give authorship, not measurements: a branch can add code and remove it
again before it merges, and counting branch states would count code that never reached main.

**A merge's code takes the labels of the merged commits that wrote it, file by file:**

- a file version changed only by commits with one label takes that label;
- a file changed by commits with different labels is `mixed`.

The pilot will show how common `mixed` is. Only then do we decide whether to split those files line
by line with `git blame`.

## The four labels

Checked in this order, and the first that applies wins:

1. **`declared_ai`:** the commit carries a mark from the catalogue below. A mark wins over the
   date.
2. **`bot`:** the author is an automation account (dependabot, renovate,
   pre-commit-ci, github-actions, or any `[bot]` login not in the catalogue), or a rule-based
   fixer (`sourcery-ai`, `deepsource-autofix`). These are not people, and not language models
   writing code either. Bots are left out of every human view.
3. **`human_era`:** the author date is before **2021-06-29**.
4. **`unknown`:** everything else. These commits were written on or after 2021-06-29 with no mark.
   **Unknown is never read as human.** Robbes et al. (2026, §5.2) find no commit-level marker in
   more than 40% of projects that show other signs of coding agents.

## Tier 1: the date

**`human_era_end` is 2021-06-29**, the GitHub Copilot technical preview. This was the first AI
code assistant broadly available to Python developers. Horikawa et al. (2026, §3.1) end their
pre-LLM era on the same date.

**Sensitivity test: 2022-11-30**, the public release of ChatGPT. It is fixed now, and every
result that uses `human_era` is reported at both dates. Further dates enter only by a dated
amendment.

**One limitation is stated, not modelled:** neural code completion existed before 2021 (Deep
TabNine, 2019).

**This is not the hypothesis date.** The pre-registered prediction, that idiom use changes after
ChatGPT, keeps `ai.breakpoint_date: 2022-11-30` in B6 and `time.analysis_windows.ai_era`. That
parameter decides which period is compared with which. `human_era_end` decides which commits count
as human-written. Neither changes the other.

## Tier 2: declared marks

**Only fields that tools write themselves are matched, never free text.** Searching messages for a
tool's name fails. In auto-ontology, "cursor" appears as a database cursor ("The connection,
cursor, bind parameters"), and Cursor is named in prose about MCP clients. Neither commit was
written by Cursor.

**The catalogue is Table 1 of Robbes et al. (2026)**, the commit author and co-author column. They
validated it with targeted searches and manual checks (§4). Four documented lines are added. The
exact strings are in the yaml. Matching ignores case, and a name must match exactly.

**Amended on 5 November 2026, after the pilot.** A first version also let a name match when more
words followed it, so that `Claude Opus 5.5` matched `Claude`. On the pilot that rule also matched a
person, Claude Vessaz, and labelled 13 of zappa's 2016 Python commits as declared AI. Names now
match only exactly. Trailers that carry a model name, such as `Claude Opus 5.5
<noreply@anthropic.com>`, are still caught by their e-mail address.

The same check found three names the loose rule had been catching, now listed exactly:

- `Copilot Autofix powered by AI`, GitHub's code-scanning fixer;
- `Gemini 2.5 Pro` and `Gemini 2.5 Flash`, from Robbes et al. Table 1.

**Amended on 5 November 2026, after frequency discovery (E9) and before any model was trained.**
Discovery over the pilot and run 2 listed 861 identities and trailer lines that recur in three or
more repositories, first appear after 29 June 2021, and that the catalogue missed. Most belong to
people who contribute to many projects. An entry joined only when the identity itself names an AI
coding product or vendor.

- **E-mails:**
  - `noreply@openai.com`, the Codex CLI (37 repositories, 1,538 commits);
  - `noreply@moonshot.cn` (Kimi Code);
  - `noreply@commandcode.ai` (Command Code);
  - `noreply@codebuff.com` (Codebuff);
  - `omx@oh-my-codex.dev` (oh-my-codex);
  - `github@multica.ai` (Multica);
  - `noreply@paperclip.ing` (Paperclip);
  - `yesreply@happy.engineering` (Happy, a client for Claude Code and Codex).
- **Accounts:**
  - `coderabbitai`, the account's real login, where Robbes et al. list `coderabbit`;
  - `greptile-apps`, `codeflash-ai`, `ellipsis-dev` and `cubic-dev-ai`.
- **Lines:** `Assisted-by: OpenAI Codex` and `Assisted-by: Claude`.
- **A new bot:** `autofix-ci` joins the rule-based fixers. It applies formatters such as ruff and
  pyupgrade, which modernise idioms, so its commits are not a person's.

**Seen and not added:**

- **A structured trailer template** (`Confidence:`, `Scope-risk:`, `Directive:`, `Tested:`), in
  12 repositories with 4,375 of its commits in one. It travels with agent commits, but no tool
  documents it as its mark.
- **Identities that could be a person or a company account** without naming a coding tool, for
  example `Aiden <aiden@weco.ai>`, `Isaac <no-reply@databricks.com>` and
  `PR Bot <pr-bot@minimaxi.com>`.

The full list is `data/processed/authorship/discover.csv`.

**Amended on 6 November 2026, after frequency discovery over the corpus of docs/11 and before tier 3
was retrained on it.** Discovery over the corpus listed 502 identities and trailer lines the
catalogue missed, under the same rule as before:

- **E-mails:**
  - `hermes@nousresearch.com`, Hermes Agent (3 repositories, 20 commits);
  - `agent@warp.dev` and `oz-agent@warp.dev`, Warp's agents (3 repositories each, 23 commits).
- **Lines:** the `Claude-Session:` prefix, a `claude.ai/code` session link written by Claude Code.
- **A bot:** `Mend Renovate`, Renovate under a display name the account rule missed (3 repositories,
  24 commits).

**Seen and not added, left to the user's decision:**

- `triepod-ai`, `breken-ai` and `LauraGPT`: accounts named for AI that may belong to people.
- `PR Bot <pr-bot@minimaxi.com>`: automation, but nothing says an AI wrote it.
- The template again (`Confidence:`, `Scope-risk:`, `Reversibility:`): 282 commits in 8 repositories.
- `renovate[bot]` and `pre-commit-ci-lite[bot]` as co-authors: whether a person's commit that
  automation co-wrote is the person's or the bot's is still open.

The list is `data/processed/authorship-corpus/discover.csv`.

**Amended on 5 November 2026, after reading the most frequent unknown commits.**

- **GitHub logins are now read.** A GitHub noreply address, `ID+login@users.noreply.github.com`,
  carries the account's login, and the matcher did not read it. So
  `Devin AI <…+devin-ai-integration[bot]@users.noreply.github.com>` stayed unknown on about 1,900
  commits, and `Copilot App <…+Copilot@…>` on 70.
- **Matching uses an explicit list of the tools' own logins** (`github_logins`). It does not use the
  name list, because logins are unique and display names are not: a person whose login is `claude`
  is not a mark.
- **Order:** the e-mail is checked first, then the login, then the display name, so the most specific
  evidence is recorded.
- **Discovery now judges every spelling of an identity on its own.** It used to decide by the first
  spelling it met, so the caught `devin-ai-integration[bot]` hid the missed `Devin AI` at the same
  address.

**Where a mark can be:**

- **A `Co-authored-by:` trailer** whose name or email is in the catalogue, for example
  `Claude <noreply@anthropic.com>`, `Cursor <cursoragent@cursor.com>` or
  `aider (<model>) <aider@aider.chat>`.
- **The author** is a catalogue account: `Copilot`, `copilot-swe-agent[bot]`,
  `devin-ai-integration[bot]`, `google-labs-jules[bot]`, `openhands-agent`, `Claude`, and others.
  An author name ending in `(aider)` also counts, from aider's documentation. The committer is
  never read: it names whoever applied the commit (a rebase, a cherry-pick, or GitHub itself on a
  squash merge), and Robbes et al. match only author and co-author.
- **A fixed line the tool writes:**
  - `Made-with: Cursor` (Cursor's git documentation; 26 commits in auto-ontology);
  - `Generated by: Claude` (Robbes et al. §4.2);
  - Claude Code's `Generated with [Claude Code]`;
  - Copilot's `Agent-Logs-Url:` trailer (GitHub changelog, 20 March 2026).
- **An agent branch prefix**, where git keeps one. That is only in a merge commit's subject
  ("Merge pull request #12 from owner/codex/..."). The commits that merge brings in take
  `declared_ai` with the source `branch`. The prefixes are `claude/`, `codex/`, `copilot/`,
  `cursor/`, `devin/`, `jules/`, `sweep/`, `codegen-bot/`, `gru/`, `openhands/` and `open-swe/`.

**There is no hand-rating of marks.** The strings are exact, and the list was checked by its
authors. Each run prints how many commits every catalogue entry matched, per repository, so a
stray entry stands out.

**The catalogue changes only by a dated amendment** that says what was added and why. A new tool
found after the first count does not quietly join the list.

**No pull-request data is collected** (decided 5 November 2026). Everything above comes from git.
That leaves two known gaps:

- **Squash merges.** A squash commit usually carries the PR's commit messages and their trailers,
  but never the branch name. When a repository sets its squash message to the PR description, the
  trailers go too.
- **Codex.** It mostly marks its work with a `codex/` branch: Robbes et al. count about 2.1 million
  such branches against 305 trailers. In git, that shows only in merge subjects.

Both make `declared_ai` a lower bound. If many squashed commits after 2025 end up `unknown`, the
`(#N)` at the end of their subject lets an amendment look up only those PRs. AIDev, a published
dataset of agent PRs, could do this from a download. #59 keeps it as an optional step.

## Repository level: agent config files

**Config files mark the repository, not any commit.** For each repository, the run records:

- the first commit that adds any agent configuration or context file (`CLAUDE.md`, `.claude/`,
  `AGENTS.md`, `.cursor/`, `.cursorrules`, `.github/copilot-instructions.md`, `GEMINI.md` and the
  rest of the file column of Robbes et al. Table 1, as listed in the yaml);
- which file it was.

Paths are read from the repository root, so a `docs/agent.md` in a library about agents does not
count. `CONVENTIONS.md` is left out, as Robbes et al. left it out: most such files are written for people.

**What it is for:** marking repositories as "uses AI tools since" a date, and as a possible input
if a tier 3 is ever built. A missing file means nothing, because about 20% of projects with agent
configuration exclude all of it from git (Robbes et al. §5.2).

## Tier 3: not built

**`unknown` stays `unknown`.** Whether anything more is needed is decided after the tier 1 and 2
distribution on the pilot has been seen.

**The evidence so far is against a detector:**

- Horikawa et al. (2026) trained detectors on 7.8 million commits. At the real agent share of
  5.9%, at most a third of the commits flagged were agent commits (precision 0.332).
- Most of their signal was message length, not code.
- An agent left out of training fell to an AUC of 0.524.
- Accuracy moved from month to month as the tools changed their message templates.

A share corrected by a detector's error rates needs those rates to hold steady, and here they do
not.

**If the AI era must be reported anyway, it is reported as a range:**

- the floor is `declared_ai`;
- the ceiling is `declared_ai` plus `unknown`.

### Amendment, 5 November 2026: a score for unknown commits

Decided after the pilot distribution (`notebooks/pilot_authorship.ipynb`) and before any model
is trained. Everything below, including the pass bar, is fixed now. A change needs another dated
amendment.

**What it gives.** Every `unknown` Python commit gets a score from 0 to 1, the calibrated chance
it was AI-written, with a 95% interval.

- `declared_ai` stays 1 and `human_era` stays 0. Bots are left out.
- The score is never cut into labels, and results use it only as corrected shares.
- Calibrated means a score of 0.3 is right about 30% of the time. Most unknown commits will sit
  near the base rate, not at 0.5. A commit is "unsure" when its interval contains 0.5.

**Two designs, trained and tested the same way.** The known commits come from different years:
known human before mid-2021, known AI from 2025. Human commits also grew over those years
(Horikawa et al., Finding #3), so a model trained on one against the other may learn the year
rather than the author. Both designs are built, and the test below decides between them.

- **A, known against known:** `declared_ai` against `human_era`.
- **B, same period:** `declared_ai` against the `unknown` commits of the same repositories and
  quarters, from 2025 on. This is positive-unlabelled learning (Elkan & Noto, KDD 2008): the
  chance of AI is the chance of being marked, divided by the share of AI commits that carry a
  mark, which is estimated on held-out marked commits.
  - It assumes marked AI commits look like unmarked ones.
  - The per-agent results show whether that holds.

**Inputs.** Every mark is removed from the message before any input is computed: trailers, tool
lines, branch names and agent account names. Horikawa et al. show that marks left in the text
inflate results.

- **Message:** characters, words, lines, bullet lines, Markdown headers, code fences, a
  conventional-commit prefix, section words ("Summary", "Changes", "Test plan").
- **Change:** files changed, added and deleted; lines added and deleted; lines per file; the
  `.py` share of files; test files touched; binary files.
- **Timing:** minutes since the same author's previous commit in the repository (capped at a
  day), and lines added per minute.
- **Relative to the author:** each message and change input divided by the same author's median
  over their earlier commits in that repository.
- **No context inputs.** A first draft used the author's and the repository's nearby
  declared-AI shares, and whether the repository had an agent config file. They were dropped the
  same day, before any training.
  - They measure whether people sign their AI commits, not whether they use AI. An author who
    always signs probably wrote their unsigned commits by hand, yet these inputs would push those
    commits toward AI.
  - That breaks design B's assumption that marking does not depend on the commit.
  - Exposure belongs in the repository comparison, not inside the score.
- **Never used:**
  - code content, or embeddings of code: they would let idiom use feed the score;
  - the commit's date, which is the confound;
  - the repository's identity.
- **A text embedding of the masked message** is allowed only as a challenger. It is used only if
  it beats the hand-made inputs on both held-out repositories and held-out agents.

**Model.** Gradient-boosted trees (scikit-learn's `HistGradientBoostingClassifier`) with balanced
class weights, calibrated by isotonic regression on held-out folds. The interval comes from 200
models, each trained on a resample of whole repositories.

**Test.**

- Five folds split by repository.
- Leave one agent out, for every agent with at least 20 commits in at least 2 repositories.
- Train on earlier quarters and test on later ones, from 2025 Q2 to 2026 Q3.
- Pairs matched on repository, quarter and size.
- Reported: ROC AUC, PR-AUC, precision and recall at the observed share, the Brier score and a
  calibration curve. All come with 95% intervals from resampling repositories.
- In design B the negatives are unknown commits, which include unmarked AI. Its measured AUC is
  therefore a lower bound on the true one.

**Pass bar.** A design's scores are used only if all of these hold:

- AUC at least 0.75 on held-out repositories;
- AUC at least 0.70 for Claude Code and for Copilot when each is left out of training;
- AUC at least 0.70 on later quarters;
- a Brier score better than always predicting the base rate.

If both designs pass, B is used, because it does not compare different years. If neither passes,
there is no tier 3 score, and AI-era figures stay the range above.

**Scope.** Scores count only for commits from 2025 on, where marked AI commits exist to test
against. Commits from mid-2021 to 2024 get a score in the table, flagged as outside the tested
period, and no result uses it.

### Data, deduplication, weights and the experiments (fixed 5 November 2026, before training)

**Data.**

- The pilot's 187 repositories (pins of 21 October).
- The run 2 draw's 1,325 repositories (pins of 5 November), which have no repository in common
  with the pilot.
- Every non-merge commit reachable from each pin, with its line counts.

**Deduplication, in this order, each step counted:**

1. A repository in both samples is kept once, from the pilot.
2. A commit id found in more than one repository, as forks and mirrors share history, is kept in
   the first repository in alphabetical order.
3. Commits with the same author e-mail, author time to the second and subject are one change,
   rebased or cherry-picked under a new id, and are kept once.
4. Bots are left out of training and of every share.

**Weights.**

- **In training**, so that no repository, agent or class dominates:
  - each class gets equal total weight;
  - within a class, each repository gets equal weight;
  - within declared AI, each agent gets equal weight before the repositories are balanced.
- **In the test**, metrics are weighted the same way, so one large repository cannot carry a
  result.
- **For population figures**, each run 2 repository is weighted by 1 over its chance of being
  drawn (`p_selection`). The pilot was not a random draw, so it feeds training and testing but no
  population figure.

**The pre-registered test** is the one above, run on both designs. Its pass bar decides whether
any score is used. The model's settings are fixed and not tuned (300 trees, learning rate 0.06, 31
leaves per tree, L2 penalty 1.0), so no setting is chosen on the test data.

**Four details, fixed before training:**

- **Design A's negatives:** at most 300 human-era commits per repository, drawn at random
  (seed 0). Every repository already carries equal weight, so further commits from the same
  repository add little, and the full set would make each fit many times slower. Design B uses
  all its commits.
- **Calibration:**
  - Design A is calibrated with its training weights, so its classes count equally. Its 0.5
    then means even odds, which is the "unsure" point.
  - Design B is calibrated with every commit counted once, because the positive-unlabelled
    correction needs the chance of being marked as it occurs.
- **The 95% interval per commit** comes from the 200 repository-resampled refits. The calibration
  map, and for design B the share of AI commits that carry a mark, are held fixed across the
  refits, so the interval shows how much the model itself varies. Calibrating each refit inside
  its own folds would take about 1,200 more fits.
- **The later-quarter bar** applies at each cutoff (2025 Q3, 2025 Q4, 2026 Q1, 2026 Q2) whose
  test part holds at least 200 marked commits. Every such cutoff must reach an AUC of 0.70. Test
  repositories are always ones the model did not train on.

**Amended on 5 November 2026, before any model was trained on the final data: the analysis window.**
Only commits from 1 January 2020 to the pins are analysed: 1,170,192 Python commits in 1,450
repositories. Mining still keeps all history, because each author's earlier commits feed the
author-relative inputs.

- **The human-era baseline is the 18 months from 1 January 2020 to 28 June 2021:** 185,369 commits
  in 745 repositories.
- **Design A's negatives come from those 18 months.** This also narrows the gap in years that design
  A could learn instead of authorship.
- **E2 and E3 run inside the window.** E10's shares were already from 2025 on.

**Exploratory experiments**, reported as such, which cannot change the pass or fail:

- E1. **What deduplication removed**, and the label counts per sample.
- E2. **How the inputs drift by year** within human-era commits, which measures how much of
  design A could be learning the year.
- E3. **Design A scores on human-era commits by year.** All of them are human, so any rise with
  the year is drift.
- E4. **Feature families removed one at a time**, and the three-input baseline of Horikawa et al.
  (message words, changed lines, changed files).
- E5. **Weighting:** none, classes only, classes and repositories, and classes, repositories and
  agents, compared on the same held-out repositories.
- E6. **A text challenger:** TF-IDF of the masked message with logistic regression, under the same
  test.
- E7. **Pairs matched on repository, quarter and size.**
- E8. **The human-era cutoff moved to 2022-11-30** for design A's negatives.
- E9. **Frequency discovery of marks across both samples** (identities and trailer lines in three
  or more repositories that the catalogue misses). Confirmed entries join by dated amendment
  before any model is trained.
- E10. **For a design that passes:** scores of unknown commits by year, and the share of AI among
  2025 and 2026 Python commits, weighted by the run 2 design weights, with intervals.

### Result, 5 November 2026: design A passes, design B fails

The pre-registered test ran once, on the analysis window, with seed 0.

- **Design A passes every check.**
  - Held-out repositories: AUC 0.936 (95% interval 0.915 to 0.954).
  - Claude Code held out: 0.918. Copilot held out: 0.843.
  - Later quarters: 0.894 at the lowest cutoff.
  - Brier score: 0.097, against 0.250 for the base rate.
  - Pairs matched on repository, quarter and size, which is not a pass condition: 0.829.
- **Design B fails.** Its held-out AUC is 0.784, but with Claude Code held out it reaches 0.698
  and with Copilot 0.682, both under the 0.70 bar. Its matched pairs reach 0.565. Design B is not
  used.

### Amendment, 5 November 2026, after the test: filling in unknown commits with design A

The plan above gave no population share from design A, because its scores are calibrated at even
odds rather than at the real mix. This amendment was written after the verdict was known, so
everything it produces is exploratory.

**The estimate.**

- Every unknown commit from 2020 on gets design A's score, and counts as flagged at 0.5 or above.
- Design A's out-of-fold scores give its catch rate (89.4%) and its false-alarm rate on human-era
  commits (14.1%).
- The flagged share in each quarter is corrected for both errors with the Rogan–Gladen estimator:
  AI share = (flagged − false alarms) / (catch rate − false alarms), clipped to 0 to 1.
- Thresholds 0.3 and 0.7 are shown as an ablation. They agree to within a few points.

**Drift.** Within the human-era baseline, design A's false alarms rise from 12.2% (2020 H1) to
14.2% and then 16.0% (2021 H1), about 3.8 points a year. After mid-2021 no commit is known to be
human, so the rate cannot be measured there. Every estimate is therefore a band between two
settings:

- **Upper:** false alarms held at the 2020–21 level.
- **Lower:** false alarms following a straight line through the three half-years, weighted by
  their commit counts.

Under the lower setting the AI share of unknown commits is near zero until mid-2024, then 3.5% in
2024 H2 and 6.0% in 2025 H1. Including declared AI, the band for 2026 Q3 is 82% to 87% of Python commits.

**What it is not, yet.** The counts are the sampled commits of the pilot and run 2, unweighted.
The design-weighted share with intervals that E10 describes has not been run.

## How results are shown

**Every figure that covers time after 2021-06-29 comes in three views:**

- all commits;
- without `declared_ai` and `bot`;
- `human_era` only.

The lower-bound caveat sits next to every AI number.

## Where this lives in the code

- **`sim_miner/corpus/merged_commits.py`** writes `merged_commits.jsonl`: every commit a main-line
  merge brought in, raw, with the merge (`via_merge`) and the `.py` paths it changed.
- **`sim_miner/corpus/agent_config.py`** records each repository's first agent config file in
  `repos.jsonl`.
- **`sim_miner/corpus/authorship.py`** reads both tables and `repo_commits.jsonl`, and gives each
  commit its label. Mining itself never classifies.
- **`sim_miner/authorship/`** holds tier 3: the inputs and masking (`features.py`), the
  deduplicated dataset (`dataset.py`), frequency discovery (`discover.py`), the test's metrics
  (`score.py`) and the experiments (`experiments.py`). `sim_miner/scripts/authorship_experiments.py`
  runs them in stages, and `notebooks/authorship_fill.ipynb` shows the fill.

`measure` runs the first two on every repository. Neither reads file contents, so a clone made
without them (`--filter=blob:none`) is enough, and the pilot can be labelled without being
measured again.

## Sources

- Robbes, Matricon, Degueule, Hora, Zacchiroli. *Promises, Perils, and (Timely) Heuristics for
  Mining Coding Agent Activity.* MSR 2026. arXiv 2601.18345v1. Read: Table 1, §4, §5.2 and §7.
- Horikawa, Li, Kashiwa, Ouatiti, Sayagh, Adams, Iida, Hassan. *Agent or Human? Detecting Commits
  by AI Coding Agents in the Absence of Authorship Signatures.* Preprint, arXiv 2610.36229v1,
  26 October 2026. Read: pp. 1 to 9 and 15 to 18; RQ2 and RQ3 results (pp. 10 to 14) not read.
- GitHub. *Introducing GitHub Copilot: your AI pair programmer,* 29 June 2021. OpenAI.
  *Introducing ChatGPT,* 30 November 2022.
- Cursor, *Git integration* (attribution trailer). GitHub changelog, *Trace any Copilot coding
  agent commit to its session logs,* 20 March 2026. Aider, *Git integration* (attribution).
- Bots: Dey et al., BIMAN (MSR 2020); Golzadeh et al., BoDeGHa (JSS 2021), as in B6.

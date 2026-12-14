# dobbyphus

A reusable GitHub Action that runs AI agents using
[opencode](https://github.com/sst/opencode) +
[oh-my-opencode](https://github.com/code-yeongyu/oh-my-opencode).

## Quick Start

```yaml
name: AI Agent

on:
  workflow_dispatch:
    inputs:
      prompt:
        description: Custom prompt to run
        required: false
      issue_number:
        description: Issue/PR number to comment on
        required: false

  issue_comment:
    types: [created]

  pull_request:
    types: [review_requested]

  pull_request_review:
    types: [submitted]

  pull_request_review_comment:
    types: [created]

jobs:
  agent:
    if: >-
      github.event_name == 'workflow_dispatch' ||
      (github.event_name == 'issue_comment' &&
       contains(github.event.comment.body, '@ai-agent') &&
       github.event.comment.user.login != 'github-actions[bot]' &&
       contains(fromJSON('["OWNER", "MEMBER", "COLLABORATOR"]'), github.event.comment.author_association)) ||
      (github.event_name == 'pull_request' &&
       github.event.requested_reviewer.login == 'github-actions[bot]') ||
      (github.event_name == 'pull_request_review' &&
       github.event.review.user.login != 'github-actions[bot]' &&
       contains(github.event.review.body, '@ai-agent')) ||
      (github.event_name == 'pull_request_review_comment' &&
       contains(github.event.comment.body, '@ai-agent') &&
       github.event.comment.user.login != 'github-actions[bot]' &&
       contains(fromJSON('["OWNER", "MEMBER", "COLLABORATOR"]'), github.event.comment.author_association))
    runs-on: ubuntu-latest
    permissions:
      contents: write
      issues: write
      pull-requests: write

    steps:
      - uses: actions/checkout@v6
        with:
          ref: ${{ github.head_ref || github.ref }}
          fetch-depth: 0

      - uses: dobbyphus/action@main
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
          bot_name: ai-agent
          bot_login: github-actions[bot]
```

See [`examples/agent.yaml`](./examples/agent.yaml) for a complete workflow with mode detection and GitHub App token comments.

## Inputs

| Input | Default | Description |
|-------|---------|-------------|
| `bot_name` | `ai-agent` | Bot name for labels and mentions |
| `bot_login` | `""` | Review author login; required for `pull_request` and `pull_request_target` events without a requested reviewer |
| `mention_users` | `false` | Whether to @mention users in comments (reduces notification noise when false) |
| `anthropic_api_key` | - | Anthropic API key |
| `openai_api_key` | - | OpenAI API key |
| `gemini_api_key` | - | Google Gemini API key |
| `provider_anthropic` | `max20` | Anthropic provider setting (no/yes/max20) |
| `provider_openai` | `no` | OpenAI provider setting (no/yes) |
| `provider_google` | `no` | Google provider setting (no/yes) |
| `provider_copilot` | `no` | GitHub Copilot provider setting (no/yes) |
| `provider_opencode_zen` | `no` | OpenCode Zen provider setting (no/yes) |
| `provider_zai_coding_plan` | `no` | Z.ai Coding Plan provider setting (no/yes) |
| `provider_kimi_for_coding` | `no` | Kimi for Coding provider setting (no/yes) |
| `provider_opencode_go` | `no` | OpenCode Go provider setting (no/yes) |
| `anthropic_base_url` | - | Custom Anthropic API base URL (for proxies) |
| `openai_base_url` | - | Custom OpenAI API base URL (for proxies) |
| `primary_model` | - | Override opencode.json model |
| `mode` | `agent` | Prompt mode (maps to `{prompt_path}/{mode}.md`) |
| `prompt` | - | Direct prompt text (alternative to mode) |
| `prompt_path` | `.github/prompts` | Path to prompts directory |
| `prompt_vars` | - | JSON object for template substitution |
| `github_token` | `github.token` | GitHub token for API access |
| `replay_token` | `""` | Optional token used only for signed replay and PR creation; defaults to `github_token`. With this input, multi-commit PR text uses the deterministic fallback rather than OpenCode. |
| `replay_new_branch_only` | `false` | Signed replay creates a new remote branch only; existing branches and concurrent name collisions fail without updating the ref. Does not restrict the agent's own GitHub commands. |
| `opencode_version` | `1.19.6` | OpenCode version to install |
| `oh_my_opencode_version` | `5.1.92` | oh-my-opencode version to install |
| `config_json` | - | Full opencode.json content (advanced) |
| `enabled_providers` | - | JSON array of provider IDs to enable |
| `disabled_providers` | - | JSON array of provider IDs to disable |
| `omo_config_json` | - | oh-my-opencode config merged over the presets (advanced); merged into the `[opencode]` block of `~/.omo/omo.jsonc` for oh-my-opencode 5 and later |
| `auth_json` | - | Full auth.json content (advanced) |
| `agent_keywords` | `ultrawork` | Keywords to prepend for agent mode (triggers oh-my-opencode modes) |
| `review_keywords` | `analyze` | Keywords to prepend for review mode (triggers oh-my-opencode modes) |
| `skill_enable_git_master` | `false` | Enable git-master builtin skill (true/false) |
| `skill_enable_playwright` | `false` | Enable playwright builtin skill (true/false) |
| `skill_enable_frontend_ui_ux` | `false` | Enable frontend-ui-ux builtin skill (true/false) |
| `format_output` | `true` | Format output with collapsible sections for GitHub Actions logs |
| `opencode_print_logs` | `false` | Include raw opencode runtime logs (`--print-logs`) in agent runs. GitHub debug reruns also enable this automatically. |
| `approve` | `true` | Approve passing reviews; `false` posts COMMENT and prohibits approval |
| `force_review` | `false` | Review even when `bot_login` already approved or requested changes on the current PR head |
| `verify_review` | `true` | Fail review runs that post no new review from `bot_login`. Set to `false` when the calling workflow posts the review itself. |

### Choosing a runtime

The default is OpenCode 1.19.6 with OMO 5.1.92. To use OpenCode's native agents
instead, set `opencode_version: "2.5.1"` (or another 2.x release). `latest`
selects the runtime according to the resolved OpenCode release.

OpenCode 2.x runs in standalone mode with fresh config and credentials for each
invocation. Use `auth_json` or the API key inputs, `primary_model` to choose a
model, and `config_json` for native agents, permissions and plugins. The action
still supplies the GitHub instructions, verifies reviews and replays commits.
It does not install OMO, use its provider cache, or apply OMO versions, presets,
skills, commit settings or mode keywords. OMO's current 2.x entry point does not
register Sisyphus, tools or hooks. Use 1.x if your prompts require them.

## How It Works

The action handles everything in a single step:

1. **Setup**: Collects context from the trigger event, configures git, adds 👀 reaction
2. **Run**: Executes the AI agent with the configured prompt
3. **Teardown**: Replays commits as signed, creates PRs, updates reaction to 👍 or 😕

### Runtime dependency warm-up

On OpenCode 1.x the action preinstalls registry npm plugins and freezes its generated global OpenCode
config directories before startup. Jobs running as root, or on filesystems where
that freeze is ineffective, keep writable config and emit a warning. Custom
`XDG_CONFIG_HOME` values fall back to OpenCode's native dependency install.
Concurrent action runs must use separate `HOME` directories. The existing
180-second provider deadline still applies. Repository-local `.opencode`
directories retain OpenCode's native dependency-install behavior and may still
require a cold install.

### Modes

The action supports two modes via the `mode` input:

| Mode | Use Case | Prompt |
|------|----------|--------|
| `agent` | Issue comments, PR comments, workflow dispatch | Work on requests, make changes |
| `review` | PR review requests and review comments | Review code, provide feedback |

`pull_request` and `pull_request_target` always select `review`, including
`labeled`, `opened`, and `synchronize` activities. This takes precedence over
the `mode` input, even a custom mode such as `triage`. For other events, an
explicit `@bot review` command takes precedence over `mode`; otherwise the
action uses the supplied mode, defaulting to `agent`.

Review mode skips a PR head where `bot_login` already approved or requested
changes. With `approve: false`, a comment review also counts if it ends with
a `### Verdict` heading followed by `COMMENT` on its own line. For older
reviews without a verdict heading, the action recognizes `No blocking issues found.`
in the body. Skipping happens before installation and sets `review_skipped`
to `true`. Set `force_review: true` to review that
head again. To keep two triggers from reviewing one head in parallel, put the
job in a per-PR `concurrency` group without `cancel-in-progress`; the queued
run then sees the first review and skips.

#### Review runs must finish their own work

A run is one-shot. Once the agent's response ends there is no follow-up turn
and no `<system-reminder>` notification, so anything still pending is simply
lost. That is how a delegated review analysis could leave the session idle
with no review posted at all.

On OpenCode 2.x, use native subagents and wait for their reports before
submitting the review. On 1.x, delegation stays available in every mode,
and your own `omo_config_json` `disabled_tools`
entries pass through untouched. The constraint lives in the prompts instead:
the agent may spawn background agents and keep working while they run, but it
must collect every result before finishing, either by delegating synchronously
with `run_in_background=false` or by collecting in-turn with
`background_output(task_id=..., block=true)`. The non-obvious part is that the
prompts have to explicitly override the `background_output` tool's own
instruction to wait for a `<system-reminder>` before collecting, because in a
one-shot run that notification never arrives.

The bundled review prompt submits exactly one review: any `BLOCKER` finding
means `--request-changes`; otherwise `approve: true` (the default) uses
`--approve` and `approve: false` uses `--comment`. If GitHub rejects the
review, for example on a PR authored by the bot, the prompt falls back to
`--comment` without changing the verdict. A `REQUEST_CHANGES` verdict posted
as a comment is not a pass.

Set `approve: false` in both agent and review calls to prohibit approval in the
shared instructions, including requests from comments or custom prompts.
Custom `prompt` and `prompt_path` can replace bundled instructions; prompts
are not a permission boundary. Callers requiring human-only approvals must
also give the model a token with `pull-requests: read`. To post reviews,
collect a verdict from the read-only model and use a separate job without a
model or checkout to map pass to COMMENT and block to REQUEST_CHANGES.

### Trigger Conditions

Use job-level `if` to control when the agent runs. The example covers:

- `workflow_dispatch`: Always run on manual trigger
- `issue_comment`: @mention by authorized user
- `pull_request`: Review requested / reviewer assigned
- `pull_request_review`: @mention in review body
- `pull_request_review_comment`: @mention in inline diff comment

### Label reviews with `pull_request_target`

For label-driven reviews using the default-branch workflow, configure both
`on.pull_request_target` and a matching job condition. This is an optional
alternative to the quick-start triggers.

`pull_request_target` can access repository secrets and write credentials,
including for fork PRs. The caller must authorize the request and control
what the agent reads and executes. Do not check out or execute untrusted PR
head code in a privileged job. Keep the action, workspace, agent configuration,
prompt templates, and base snippets on trusted revisions. In particular,
consumer files under `prompt_path` override bundled prompts and base snippets;
checking out a trusted copy of the action alone does not protect those inputs.
Treat PR titles, descriptions, and diffs as untrusted data.

This example accepts `ai-review` labels only on open, same-repository PRs and
checks out the trusted workflow commit. The same-repository guard excludes
forks; it does not make unreviewed branch contents trusted. Inspect the PR with
commands such as `gh pr diff` rather than switching the workspace to its head.
Replace `REVIEWED_ACTION_SHA` with a reviewed commit supporting this event.

```yaml
name: Label review

"on":
  pull_request_target:
    types: [labeled]

jobs:
  review:
    if: >-
      github.event_name == 'pull_request_target' &&
      github.event.action == 'labeled' &&
      github.event.label.name == 'ai-review' &&
      github.event.pull_request.state == 'open' &&
      github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    permissions:
      contents: read
      issues: write
      pull-requests: write
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.sha }}
          persist-credentials: false

      - uses: dobbyphus/action@REVIEWED_ACTION_SHA
        with:
          anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
          bot_name: ai-agent
          bot_login: github-actions[bot]
          prompt_path: ${{ github.workspace }}/.github/prompts
```

The absolute `prompt_path` points into the trusted checkout. If those files
are absent, the action falls back to its bundled prompts. Set `bot_login` to
the account that will actually post the review: `github-actions[bot]` for the
default token, or your app's login when supplying an app token.

### Branch & PR Workflow

The agent must create a branch for any changes. Direct commits to the default branch are blocked.

1. Agent creates a branch: `git checkout -b fix/issue-42`
2. Agent makes commits with meaningful messages
3. Action automatically:
   - Replays commits as signed via GitHub API
   - Creates the branch on remote if new
   - Opens a pull request to the default branch

### Signed Commits

All commits are signed and verified by GitHub. The agent commits normally using `git commit`, and the action replays each commit through the GitHub API, which signs them automatically.

With `replay_new_branch_only: true`, signed replay rejects existing destination branches, including PR-comment runs that target the PR branch. Leave the default `false` for those workflows.

### Workflow by Trigger

| Trigger | Mode | Agent Should | Action Does |
|---------|------|--------------|-------------|
| Issue comment | `agent` | Create branch, commit | Push branch, create PR |
| PR comment | `agent` | Commit to PR branch | Push to PR branch |
| PR inline comment | `review` | Review code, respond | Reply in thread |
| Workflow dispatch | `agent` | Create branch, commit | Push branch, create PR |
| Review request | `review` | Review code | Post review comment |
| Review body mention | `review` | Review code | Post review comment |

## Configuration

### Repository Variables

Set these in Settings → Secrets and variables → Variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `BOT_NAME` | `ai-agent` | Bot mention trigger and label prefix |
| `BOT_LOGIN` | `github-actions[bot]` | Bot login to prevent self-triggering |

For `pull_request` and `pull_request_target`, the action resolves the review
author from `bot_login`, falling back to `requested_reviewer.login` when
present. Label, open, and synchronize events have no requested reviewer, so
pass `bot_login` explicitly. If neither value is available, context collection
fails immediately, before running the agent. Review-output verification
remains mandatory.

## Authentication

The action accepts a `github_token` input. Choose the right token for your use case:

### Default Token

The simplest option. Uses the automatic `GITHUB_TOKEN`:

```yaml
- uses: dobbyphus/action@main
  with:
    anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
```

**Limitations**: Cannot trigger other workflows, limited API rate, commits attributed to `github-actions[bot]`.

### GitHub App Token

For production use. Provides higher API limits, can trigger workflows, and commits are attributed to your app:

```yaml
- uses: actions/create-github-app-token@v1
  id: app-token
  with:
    app-id: ${{ vars.APP_ID }}
    private-key: ${{ secrets.APP_PRIVATE_KEY }}

- uses: actions/checkout@v6
  with:
    ref: ${{ github.head_ref || github.ref }}
    fetch-depth: 0
    token: ${{ steps.app-token.outputs.token }}

- uses: dobbyphus/action@main
  with:
    anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
    github_token: ${{ steps.app-token.outputs.token }}
    bot_login: my-app[bot]
```

**Setup**: Create a GitHub App with `contents: write`, `issues: write`, `pull-requests: write` permissions. Store the App ID in a variable and the private key as a secret.

The `<bot_name>: working` label is always managed with the job's `GITHUB_TOKEN`, so its label events do not start new workflow runs. Grant the job `issues: write` and `pull-requests: write` to keep that label on pull requests.

See the commented section in [`examples/agent.yaml`](./examples/agent.yaml) for the complete pattern.

### Separate replay token

Keep the model's App token at `pull-requests: read` and mint a separate token for signed replay and PR creation in a workflow step outside the model. The replay token needs `contents: write` and `pull-requests: write`; pass it only through `replay_token`, never through the job environment, checkout credentials, prompt variables or OpenCode config. The App itself must have these permissions.

```yaml
- name: Generate model token
  id: app-token
  # yamllint disable-line rule:line-length rule:comments
  uses: actions/create-github-app-token@bcd2ba49218906704ab6c1aa796996da409d3eb1 # v3.2.0
  with:
    app-id: ${{ secrets.APP_ID }}
    private-key: ${{ secrets.APP_PRIVATE_KEY }}
    permission-contents: write
    permission-issues: write
    permission-pull-requests: read

- name: Generate replay token
  id: replay-token
  # yamllint disable-line rule:line-length rule:comments
  uses: actions/create-github-app-token@bcd2ba49218906704ab6c1aa796996da409d3eb1 # v3.2.0
  with:
    app-id: ${{ secrets.APP_ID }}
    private-key: ${{ secrets.APP_PRIVATE_KEY }}
    permission-contents: write
    permission-pull-requests: write

- uses: actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd # v6.0.2
  with:
    fetch-depth: 0
    persist-credentials: false

- uses: dobbyphus/action@main
  with:
    anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
    github_token: ${{ steps.app-token.outputs.token }}
    replay_token: ${{ steps.replay-token.outputs.token }}
    bot_login: my-app[bot]
    approve: false
```

With `replay_token`, multi-commit PR titles and bodies use the existing deterministic fallback so the replay step never starts OpenCode with the privileged token. Single-commit PR text still comes from the commit message. Omitting the input or passing an empty value preserves the existing token and PR-text behavior. This does not recover PRs missing from branches pushed by earlier failed runs.

### Personal Access Token

For individual use or cross-repository access:

```yaml
- uses: dobbyphus/action@main
  with:
    anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
    github_token: ${{ secrets.PAT_TOKEN }}
```

## Prompt Templating

Templates use `{{ variable }}` syntax with multi-pass resolution:

```markdown
# {{ title }}

{{ base_github_env }}

Hello @{{ author }}, working on {{ task }}...
```

### Base Snippets

Place `.md` files in `prompts/base/` to create reusable snippets:

```
.github/prompts/
├── base/
│   └── my_rules.md   → {{ base_my_rules }}
├── agent.md
└── review.md
```

For project conventions, use `AGENTS.md` in the repository root instead. The agent checks for `AGENTS.md`, `CLAUDE.md`, and `COPILOT.md` automatically.

### Override Priority

Variables are merged with later sources overriding earlier ones:

1. Action's `prompts/base/*.md` (lowest priority)
2. Consumer's `prompt_path/base/*.md`
3. User-provided `prompt_vars` (highest priority)

## Development

```bash
python -m pytest tests/ -v
```

## License

MIT

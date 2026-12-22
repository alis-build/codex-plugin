# Alis Build plugin for Codex

<p align="center">
  <img src="plugins/tools/assets/connectivity.svg" alt="Codex connected to Alis Build" width="760">
</p>

<p align="center">
  <strong>Connect Codex to Alis Build.</strong>
</p>

Use this plugin to let Codex work with build environments, products, services, builds, and deploys through the `alis` CLI, with workspace-aware context injected into every session.

## What You Get

- A workspace-gated Define → Build → Deploy primer: the full primer inside an `alis.build` workspace, a compressed digest elsewhere when the `alis` CLI is installed, and zero tokens on unrelated projects
- Quiet, local-first skill discovery: a `discover` skill that fires on platform-shaped work (never on generic coding just because you are inside a workspace), probes the local catalogue in ~40ms, and loads the right registry skill; plus a `capture` skill that saves just-completed work as a reusable team skill
- Wake phrases (`alis, …`, `capture this as a skill`) route to skill discovery or capture from any directory (a `UserPromptSubmit` hook backed by `alis skills suggest --hook`)
- A skill the Skill store ranks as a match for your request is noted beside the prompt, so Codex can load it: one skill at most, up to three in plan mode, and nothing when no skill fits (the same hook; needs `alis` 1.187.18 or later, and with an older `alis` only plan mode is covered). It costs each prompt most of a second and sends the prompt text to the Skill store; `ALIS_SUGGEST_ALWAYS=0` keeps it to wake phrases and plan mode. The CLI's local word-overlap guesses are dropped, because matching whole prompts suggested unrelated skills too often
- Catalogue metadata refreshed quietly when a new session starts; the plugin never installs or prunes native user skills
- Workspace-aware context injection through Codex hooks
- The `alis` CLI runnable without per-command approval prompts (with destructive commands double-keyed)

## Before You Start

You need:

- Codex CLI or the Codex IDE extension
- The `alis` CLI installed, on your `PATH`, and signed in (`alis login`)
- An Alis Build account with access to the build environments and products you want to use

## Install

Install the Alis Build plugin:

```sh
codex plugin marketplace add https://github.com/alis-build/codex-plugin && codex plugin add tools@alis && codex
```

## Use It

Ask Codex to use Alis Build:

```text
find a skill for adding tracing to my service
```

```text
capture this as a skill
```

```text
Use Alis Build to list the build environments I can access.
```

```text
Show recent builds for product os in build environment alis.
```

```text
Review the latest deploy logs for this service and suggest the next action.
```

Codex runs these through the `alis` CLI without asking for approval on every command.

When an Alis step fails, Codex can check `alis friction list` for a shared workaround and report the problem during the same session. See `alis docs friction` for the report fields and how to verify a shipped fix.

## Workflow Skills

This plugin includes Alis Build workflow skills:

- **`discover`** — finds and loads the right Alis Build skill for platform-shaped work. It fires on your own words (Codex routes on the skill's description) when the task touches the platform — proto contracts, services, Define/Build/Deploy, Spanner, Pub/Sub, ADK agents — but not on generic coding (Makefiles, ordinary bugs, tests, git) just because you are inside a workspace. It probes the local catalogue first (`alis skills suggest --json`, ~40ms, no network), loads a skill only on a distinctive match, and hands execution to it; the registry search (`alis skills search`) is reserved for explicit "find me a skill" asks. No match means silence — it never narrates discovery that found nothing.
- **`capture`** — turns work just completed in the session into a reusable team skill ("capture this as a skill"): dedupe against the registry, register a draft with `alis skills capture`, distill generalised steps, and publish on your approval.
- **`frontend-preview`** — shows a service's web frontend in the browser Codex's own tools drive and checks it there (`alis preview --json` for the address, then the Codex browser or a Playwright MCP to snapshot, click, fill and read the console in your own browser). The CLI installs and launches nothing; on a workstation the shell's Preview pane shows the browser the agent drives. Never used for logs or operation status.
- **`getting-started`** — a guided Alis Build setup and optional quickstart:

```text
Use the Alis Build - Getting Started skill to help me get started on Alis Build.
```

## Workspace Context

This plugin ships Codex hooks that keep sessions grounded in the Alis Build workflow:

- **DBD primer (workspace-gated).** A `SessionStart` hook loads the Define → Build → Deploy
  primer (so Codex frames help around the platform lifecycle), together with the skills
  contract: discovery is native — the `discover` skill fires on your own words when the task
  touches the platform; direct DBD commands (`define it` / `build it` / `deploy it` on a known
  target) run the `alis` CLI with no skill. The full primer loads only when the session's
  working directory is inside an `alis.build` workspace; outside a workspace, a machine with
  the `alis` CLI on `PATH` gets a compressed digest instead, and a machine with neither gets
  nothing — unrelated projects pay zero tokens. Set `ALIS_PRIMER=full|digest|off` to override
  the gate. Codex runs it for `startup`, `resume`, `clear`, and `compact`, so context is restored
  whenever a session is opened or its model context is rebuilt.
- **Wake phrases and Skill store matches.** A `UserPromptSubmit` hook pipes the prompt's
  payload to `alis skills suggest --hook --harness codex`, which prints plain-text context or
  nothing. Wake phrases ("alis, …", "capture this as a skill") yield deterministic routing
  instructions and work from any directory. Every other prompt reaches the CLI too, which
  asks the Skill store to rank it once it passes the CLI's gates (about a second at most) and
  notes a match beside the prompt, so Codex can use a skill your team already has. The note
  asks Codex to name the skill even when it answers without loading it. Set
  `ALIS_SUGGEST_ALWAYS=0` to ask only for prompts that could hold a wake phrase, and in plan
  mode. The CLI's local word-overlap guesses ("Possibly relevant Alis skill") are
  dropped in every mode. Silent on every failure path — a missing or failing `alis` CLI never
  breaks a prompt.
- **Skills catalogue refresh.** On `startup`, a `SessionStart` hook runs
  `alis skills sync --cache-only` through Codex's managed background-hook support. The CLI uses
  its 24-hour cache, and this explicit compatibility flag ensures older CLIs also refresh metadata
  only—native user skills are never installed or pruned. Resume, clear, and compact events do not
  start duplicate refresh jobs.
- **Service context (workspace-aware).** A `SessionStart` hook detects when the session is opened
  inside an Alis Build service folder (`~/alis.build/<org>/build|define/…`) and injects the package id
  plus a pointer to the matching definitions ⇄ implementation counterpart. It runs for `startup`,
  `resume`, `clear`, and `compact`, and is silent outside a workspace.
- **`alis` CLI access.** On `startup`, a `SessionStart` hook ensures Codex can run the `alis` CLI
  without per-command approval prompts. `alis` subcommands need network access and your local session, which Codex's
  sandbox blocks; the only lever that runs a command unrestricted is an execpolicy allow rule, and a
  plugin manifest cannot declare one. So the hook writes a dedicated, version-stamped
  `~/.codex/rules/alis.rules` (v8) containing a broad `prefix_rule(pattern=["alis"],
  decision="allow")` (skipped if your own rules already grant it), plus prompt rules for
  `alis blocks|block uninstall`, for a flag placed ahead of the block verb (`alis blocks --json
  uninstall …`), for the commands that print or write environment secret values
  (`alis environment|env variables|vars|refresh`, and a flag placed ahead of that verb), and for
  invocations whose first argument is a root persistent flag that can precede a verb (`--approve`,
  `--json`, `--verbose`). Help and version flags (`--help`, `-h`, `--version`, `-v`) stay on the
  broad allow wherever they appear: cobra rejects any subcommand placed after them, so they can
  never carry a destructive verb, and the primer asks agents to consult `--help`. Execpolicy's
  most-restrictive-wins therefore prompts every
  uninstall spelling, including explicit `--yes`/`--approve` attempts, and every reveal of
  environment values (the CLI masks them by default since 1.146.1 and prints them only behind
  `--reveal`; a rule cannot see the CLI version or a trailing flag, so the bare verbs prompt too),
  while `alis blocks install|list|versions|upgrade|merge`, `alis environment list|set|unset|new`
  and canonical commands such as `alis build … --json` retain the broad allow. That narrowness matters: under Codex's on-request
  approval a prompt rule does not prompt by itself — a command the agent has not flagged for
  escalation runs silently inside the sandbox, where every platform call fails on DNS. v4 covered
  the whole `blocks` namespace and so turned a plain `alis blocks install` into a network error.
  The rules take effect from the next session if Codex loads them
  before the hook runs. To remove it, delete that file (and the `["alis"]` entry from
  `~/.codex/rules/default.rules` if you also approved it interactively). The approval-record hook
  independently excludes every `blocks|block uninstall` flag permutation from automatic standing
  grants. Production stays safe
  regardless — the CLI itself refuses to deploy to a production deployment environment
  (exit code 3) until re-run with `--confirm-production`, which the agent is instructed to add only
  after your explicit approval (`alis docs safety`). Use one standalone `alis <command> … --json` invocation per tool call, with the
  working directory passed separately. Complex shell wrappers may be reviewed as a whole
  and will not reliably match the `alis` prefix rule.
- **Approval record for the alis CLI.** A `PreToolUse` hook on the shell tool records each clean,
  single `alis …` invocation at `~/.alis/agent-approval.json` (coding agent `codex`, the session's
  permission mode, session ID, and exact command). It is an observer only — execpolicy owns shell
  approval — and lets the alis CLI treat a fresh record from the same `CODEX_THREAD_ID` in
  `acceptEdits`, `dontAsk`, or `bypassPermissions` mode as a standing grant for non-production
  approvals. Destructive block uninstalls and the commands that print or write environment
  secret values (`environment variables|vars|refresh`, any `--reveal`) never receive that
  automatic grant, regardless of flag order, so the CLI's own approval ladder needs an explicit
  `--approve` that you see in the execpolicy prompt. `default` and `plan` do not grant approval.
  Production deploys always require explicit user approval before the agent supplies
  `--confirm-production`.
- **Production approval in Codex.** The bundled `alis-production` MCP server uses
  Python 3 to show the full pinned Alis commands and ask for one-time approval.
  Each request accepts one to four single-line Alis commands, each up to 1,000 characters.
  For production commands from other CLIs, or on clients without form support,
  the agent shows the exact commands in chat and waits for your explicit approval.
  The shell hook reminds the agent to obtain that consent for deployments and
  production secret reveals. The tool returns the user's decision for the current
  call and includes the approved commands. The agent then executes those commands
  and verifies the outcome. The CLI still requires `--confirm-production`.
  While a request waits for a decision, the server keeps it at
  `~/.alis/production-confirmations/<server pid>.json` (the form's message, its
  commands and when it was asked, oldest first; mode 0600) and removes it once
  the request is answered or cancelled. A terminal Codex draws the form only
  on its screen, so an Alis workstation reads this record to show the same
  commands in the Alis console and on the phone, where the form would otherwise
  appear as a list reading True and False. The record decides nothing: the
  decision is still the one given to the form.
- **Secrets warning.** After every tool call, a `PostToolUse` hook (`warn-secrets.sh`) looks for
  secret-looking values in the result and in the call's own arguments: Stripe, GitHub, npm, PyPI,
  Linear, SendGrid, AWS, Google and Slack keys, connection strings with passwords, private keys,
  `NAME=value` lines whose upper-case name says secret, and every row an
  `alis environment … --reveal` printed. A hit cannot be unprinted, so the hook shows you which
  kinds landed and that they need rotating (`systemMessage`), and tells the agent not to repeat
  them (`additionalContext`). Values never appear in the warning, and a value already warned about
  in the session (hashes under `~/.alis/claude-secrets-seen/<session>`) is not warned about again.
  The CLI masks its own uploads and `environment variables` output since 1.146.1; this covers
  `cat .env`, `printenv`, a written `.env` and the like.

Hooks are enabled by default in Codex. If you have disabled them globally, re-enable them by removing
`[features].hooks = false` from `~/.codex/config.toml`.

## Primer sync

`plugins/tools/context/dbd-primer.md` and `plugins/tools/context/dbd-digest.md` are synced
from the canonical primer and digest in the Alis Build Claude Code plugin
(`claude-plugin/plugins/alis-build/context/`). The local differences are coding agent adaptations
only: the Skills sections name this plugin's `discover` / `capture` skills instead of
Claude's `alis:*` skills, and the primer gate reads Codex's hook environment
(`PLUGIN_ROOT`, `CODEX_PROJECT_DIR`). Lifecycle routing lives in `hooks.json`: primer and
service context run for `startup`, `resume`, `clear`, and `compact`, while rule installation
and catalogue refresh run only on `startup`. Sync the bodies on each claude-plugin primer release.
`hooks/warn-secrets.sh` calls the native CLI scanner. Warning patterns and
host response adapters are maintained in the CLI instead of copied Python
files. Publish the CLI with hook protocol 1 before this plugin release.

## Conversation reading and package setup

Read referenced conversations before proposing changes: use
`alis specialist get ID --json` (omit the `tickets/` prefix), or find the title with
`alis specialist tickets --state all --json`. Use `alis packages install`
for private package setup during Build. Read command results and help in full.

If this guidance is absent after updating, confirm the Alis plugin is enabled
and restart the agent. The CLI alone does not activate the agent plugin.
For immediate guidance, read `alis docs specialist` and
`alis packages install --help`.

## Troubleshooting

The plugin uses native hook protocol 1 in the `alis` binary. Upgrade the CLI
first with `alis upgrade`; `alis hooks capabilities` must report `"protocol":1`.
Restart the coding agent after updating. Python is not a runtime dependency.
Older CLIs receive one startup upgrade notice; optional native checks wait for
the upgrade, and existing handoff claims remain fenced by the compatibility
adapter. Bash and `jq` are still used by the other plugin hooks.

If the primer or hooks do not take effect, confirm that the plugin install completed successfully:

```sh
codex plugin add tools@alis
```

After updating or reinstalling the plugin, start a new Codex thread. Active threads retain the
versioned plugin paths they originally loaded, while reinstalling may prune that cached version;
continuing an old thread can therefore leave its hooks or skills pointing at missing files.

**Restart the Codex desktop app (and any long-running `codex app-server`) after an upgrade too.**
The app-server resolves plugin paths once, at launch, and new threads inherit them. If the
plugin cache is upgraded while the app is running (for example by a `codex` CLI session that
refreshes the marketplace), the old version directory is pruned and every hook of the running
app — primer, service context, skill suggestions, approval record, production guard — silently
stops working for each new thread, while the skill list still advertises the old paths. The
symptom is a session that starts with no "Alis Build — Define, Build, Deploy" primer block and a
`No such file or directory` error when the agent opens a `discover`/`capture` skill. Hooks exit 0
on every failure by design, so nothing else warns you. Until the app is restarted, treat such a
session as having no Alis Build context at all, and in particular do not rely on it to respect
the production gate.

If `alis` commands fail with an auth error, run `alis login` (or `alis authorise <org>.<product>` for git/package credentials) and retry.

If an `alis` command fails with `can't reach alis.build` or a DNS resolver error in a
restricted sandbox, retry the same standalone command with network permission once.
Set the tool's working directory separately; chained commands and shell wrappers may
not match the prefix rule. If the retry fails, inspect connectivity and the response.
A resolver error alone establishes neither a platform outage nor expired authentication.

`alis doctor --json` reports cached Alis plugin versions, missing hook files, the rule
stamp, and the last successful plugin-health observation. Missing or pruned paths call
for a reinstall or full Codex restart. The observation is shared between sessions and
does not prove that the current app-server loaded those paths.

If `alis define|build|deploy` rejects `--json` with `unknown flag`, or prints an interactive
`You are not logged in.  Log in now? (y|n)` prompt, an older `alis` binary is answering — the current
CLI never prompts, it exits 4. `alis login` and escalation will not help; run `which -a alis` and
`type alis` in that directory and remove or unshadow the old install.

## Workstation handoff and Claude parity

Shared CLI guidance is synced with [Claude plugin v0.23.0](https://github.com/alis-build/claude-plugin/commit/2cb12b52d2d74c642f58ccd5bee58cd12b9dacfe):
standalone commands, environment discovery without variable values, asynchronous
operations, complete JSON results, logs/cancellation and pinned production approval.
Native hook payloads and permission mechanisms remain specific to this agent.

Handoff opens the continuation in herdr, grouped by dotted dimensions: space
`alis.os`, tab `cli.v1`, with a separate pane and paired build/Define worktrees
for each session. The independent progress window must report `safe_to_close`
before the laptop closes; a terminal being open is not agent acceptance.

Codex uses an explicitly chosen summary fallback in this release. It starts
a new session with continuation context; native cross-machine resume is not
advertised. Hooks register the CLI session, enforce the source claim, and
acknowledge the destination. Unknown background inventory blocks transfer.

Requires the matching CLI, workstation runtime and agent integration on both
machines, enrolled SSH and independent destination authentication. Use
`alis workstation handoff status <id> --watch --json`, `open <id>`, or `cancel <id>`.
Preserve exact Alis operation IDs and continue monitoring them rather than
restarting a Define, Build or Deploy. Original local files and history remain.

## Native hook development checks

Run `ALIS_TEST_CLI=/absolute/path/to/alis-dev python3 -B tests/test_native_hooks.py`
to check the bridges against a built CLI with Python absent from the hook PATH.
Python is only a development test runner. Native handler tests live in the CLI.

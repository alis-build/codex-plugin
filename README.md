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
- Local wake phrases (`alis, …`, `capture this as a skill`) and optional Skill store ranking. Remote prompt suggestions are off by default.
- Catalogue metadata refreshed quietly when a new session starts; the plugin never installs or prunes native user skills
- Workspace-aware context injection through Codex hooks
- Codex keeps control of CLI permissions. You can opt into a limited set of read-only commands.

## Before You Start

You need:

- Codex CLI or the Codex IDE extension
- Bash and `jq` for the hooks
- `python3` on your `PATH` for the bundled production approval MCP server, which uses only the standard library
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

Codex runs these through the `alis` CLI. You may see a request for network access or command approval.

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
- **Wake phrases and Skill store matches.** By default the suggestion hook recognizes explicit
  wake phrases such as `alis, …` or `capture this as a skill` locally. Set
  `ALIS_SUGGEST_ALWAYS=0` or `off` to disable these hints too. Normal skill discovery,
  catalogue sync and handoff continue.
  To enable Skill store ranking in a trusted workspace, launch `ALIS_SUGGEST_ALWAYS=1 codex`
  there. The hook passes each prompt in that process, including plan mode, to the local
  CLI along with session ID, directory and permission mode. Eligible prompt text goes
  to the Skill store. Avoid enabling this globally or for sensitive sessions.
- **Skills catalogue refresh.** On `startup`, a `SessionStart` hook runs
  `alis skills sync --cache-only` through Codex's managed background-hook support. The CLI uses
  its 24-hour cache, and this explicit compatibility flag ensures older CLIs also refresh metadata
  only—native user skills are never installed or pruned. Resume, clear, and compact events do not
  start duplicate refresh jobs.
- **Service context (workspace-aware).** A `SessionStart` hook detects when the session is opened
  inside an Alis Build service folder (`~/alis.build/<org>/build|define/…`) and injects the package id
  plus a pointer to the matching definitions ⇄ implementation counterpart. It runs for `startup`,
  `resume`, `clear`, and `compact`, and is silent outside a workspace.
- **CLI permissions.** Since 0.40.0 the plugin adds no allow rules by default.
  The startup hook writes review rules for builds, deployments, block uninstalls
  and sensitive environment commands to `$CODEX_HOME/rules/alis-access.rules`
  (normally `~/.codex/rules/alis-access.rules`). Codex and your administrator
  determine how sandboxed commands and escalations are handled. The plugin
  no longer turns an automatic session mode into a standing CLI approval or
  saves commands in `~/.alis/agent-approval.json`. Commands that need approval
  may now ask you before they run.
- **Optional read access.** Set `ALIS_CODEX_ALLOW_CLI=1` before starting Codex
  to allow top-level help and version flags, `whoami`, `context view`, block
  list and versions, and environment list outside the sandbox without a
  separate prompt. This is a persistent user-wide change. Unset the variable
  or set it to `0` and start Codex to remove the plugin's read grants.
  Restart Codex after any change so it reloads the updated rules.
- **Upgrading from earlier versions.** At startup the plugin removes its exact
  broad `alis` grant in version-stamped `alis-build.rules` and `alis.rules`
  files. Restart Codex after the migration, including any long-running app
  server. Review any independent grants in `default.rules`, unstamped files
  and custom rules yourself. They are left intact. After uninstalling,
  remove the plugin's marked block in `alis-access.rules` to clear its policy.
- **Production approval in Codex.** The bundled `alis-production` MCP server uses
  Python 3 to show the full pinned Alis commands and ask for one-time approval.
  Routine log reads, operation status checks and environment listings skip
  this prompt even in production. If sent to the tool, a batch of recognised
  standalone reads returns `confirmation_not_required` without a form or
  chat fallback. This grants no shell permissions. Mixed batches and unknown
  commands still require review in full.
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
Restart the coding agent after updating. The native hooks run without Python.
The `alis-production` confirmation server requires `python3`.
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
app — primer, service context, skill suggestions, production guard — silently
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
Native handler tests live in the CLI. The production confirmation server is tested
separately by `python3 -B tests/test_production_confirmation.py`.
Run `RELEASE_GUARD_STRICT=1 bash tests/release-guard.sh` before tagging. The
guard checks the manifests, hooks, permission rules and confirmation server.
CI uses an isolated home directory and the Codex CLI locked in `.github/ci`.

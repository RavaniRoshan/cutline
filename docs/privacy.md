# Privacy and data

Cutline is local-first and has no analytics, telemetry or hosted account.

## What is stored locally

- Project briefs and immutable revision artifacts under `.cutline/` or the private data directory.
- Selections, exported bundles, evidence packs, review job reports and logs.
- A disposable SQLite search index built from the packaged catalogue.
- Removal tombstones in the data directory.

Private files are created with user-only permissions where the platform supports it. Public artifact IDs never encode a personal filesystem path.

## What leaves the machine

Nothing, by default. The local workflow makes no network request.

If an administrator enables an optional reference provider, only a normalized `PublicQuery` is sent. See [providers.md](providers.md). The provider has its own logs and terms.

The host coding agent is a separate product. If you give it repository context, its provider's policy applies to that conversation. Cutline itself does not transmit the repository for ranking.

## Browser review

- A fresh browser context is used for every scenario.
- No personal cookies, saved credentials or browser profile are loaded.
- Only the configured target origin and allowed routes may be reached.
- Service workers, downloads and popups are blocked.
- Evidence screenshots stay in the local job directory and expire with the job.

## Resource limits

Defaults: one active browser job per project, two contexts, 30 seconds per scenario, 180 seconds per job, 25 MiB per evidence import, 100 MiB expanded, 25 megapixels per image and 120 frames. Temporary captures expire after seven days unless kept.

## Removal and retention

- `cutline catalog remove --id <record-id> --dry-run` lists dependants first. Applying writes a local tombstone; the record disappears from new searches and exports. Existing exported files are not rewritten.
- `cutline cleanup --project <id> --dry-run` lists old exports, evidence and jobs with age and size. Only those categories are removed.
- Project revisions are kept until you delete them. Delete a project directory only when you mean to destroy its history.
- A contributor removal request uses the template in `docs/contributing.md`. Cutline never sends or publishes such a request automatically.

## Secrets

Provider credentials belong in environment variables or the OS credential store. They are never written into artifacts, manifests, reports or crash messages. Share exports exclude the brief, plan, selection-options, logs and any media without recorded permission.

## Your data directory

| Platform | Default |
|---|---|
| Linux/WSL | `$XDG_DATA_HOME/cutline` or `~/.local/share/cutline` |
| macOS | `~/Library/Application Support/Cutline` |
| Windows | `%LOCALAPPDATA%\Cutline` |

Set `CUTLINE_DATA_DIR` to choose another private location.

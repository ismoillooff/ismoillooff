# Profile analytics

The profile reads generated SVGs from the `profile-metrics` branch. GitHub Actions
fetches a fresh repository inventory and contribution calendar every 15 minutes,
then publishes the cards only after a successful fetch. New repositories are
discovered on the next run; no repository list needs editing. Scheduled runs and
GitHub's image cache can be delayed, so this is periodic refresh, not a live stream.
The timestamp is the API fetch time in UTC, not the last contribution date.

## One-time credential setup

The GitHub connection in ChatGPT/Codex is separate from the credentials available
to GitHub Actions. The automatic `GITHUB_TOKEN` can access only this repository;
it cannot inventory the account's other private repositories.

1. In GitHub Settings → Developer settings → Personal access tokens → Fine-grained
   tokens, create a token for the `ismoillooff` resource owner.
2. Choose **All repositories** so future repositories are included automatically.
   Grant repository **Contents: Read-only** (Metadata read access is automatic).
   Choose an expiry and renew it before it expires. Never put the token in code,
   an issue, or a chat message.
3. In this repository's Settings → Secrets and variables → Actions, add a
   repository secret named **METRICS_TOKEN** containing that token.
4. In Actions → Refresh profile → Run workflow, run the `main` branch once.
   Verify that **Analytics cards → Fetch GitHub data and check websites** succeeds
   and `profile-metrics/assets/stats.json` has a new `updated_at` timestamp.

The token must belong to the configured user. Pagination counts and duplicate
repositories are checked before publishing. GitHub only returns repositories the
token can access: these checks cannot detect private repositories deliberately
excluded from a fine-grained token. **All repositories** is therefore essential.
Organization-owned repositories are not included in personal owned-repo totals.

Missing/expired credentials and incomplete API responses fail the workflow and
preserve the last successful cards. The failed run shows in the Actions tab;
the timestamp on the domains sheet shows when the data was actually fetched.
The `profile-metrics` branch must exist before the first run (initially copied
from `main`). Frequent generated commits stay off `main` and do not inflate its
default-branch history.

The dedicated read-only token configured on December 2, 2026 expires on January 1,
2027. Renew it and update METRICS_TOKEN before that date to keep automatic refresh
working. From 14 days before expiry, each run adds a **Renew METRICS_TOKEN** warning
to the workflow summary (read from GitHub's token-expiration response header).
The workflow deliberately does not reuse unrelated repository secrets.

## Sheets

The README uses the "waybill" design of ismoillooff.uz: carbon indigo, paper white and
one violet stamp ink. The ground is neither black nor white, so one drawing serves
GitHub's light and dark themes. Every sheet has a wide and a `-compact` drawing; the
README switches at 1011 px with `<picture>`.

- **Fixed sheets** (`assets/`): hero, projects, contact sheet and buttons. Edit
  `scripts/profile.config.json`, run `python scripts/generate.py --static` and commit.
  A test fails when the committed files do not match the config.
- **Live sheets** (`activity`, `domains`): written to `live/` by the workflow and
  published to `profile-metrics/assets/`. They are not committed on `main`.
- **Screenshots** (`scripts/brand/shots/`): 1440×900 captures of the live sites, stored
  as WebP at 1040×650 (projects) or 560×350 (contact sheet). Replace the file after a
  site is redesigned.
- **Fonts** (`scripts/brand/fonts.json`): Sofia Sans, Sofia Sans Extra Condensed and
  Martian Mono, subset to Latin and embedded, because an SVG shown as an image cannot
  load anything. Licensed under the SIL OFL 1.1, see `scripts/brand/OFL-*.txt`.

## What each number means

| Card | Source and definition |
| --- | --- |
| Repositories | All token-accessible repositories owned by this user, including forks, archives and empty repositories. Public/private split comes from API visibility. |
| Default-branch commits | Sum of default-branch histories for non-fork owned repos, all authors. Not the user's personal commit count. Copies/mirrors can share commits. |
| Contributions | GitHub contribution-calendar total for the trailing 12 months, with the token's permitted visibility. GitHub contribution eligibility rules apply. |
| Project groups | Non-fork repositories after exclusions and family regexes in `scripts/profile.config.json`. New unmatched repos form new groups. This does not certify that a product shipped. |
| Domains answering | Every site under `live` in the config that returned HTTP 2xx/3xx to the runner, out of all checked. A check mark means it answered; a crossed-out name means it did not. This is a reachability check, not an uptime guarantee. |
| Languages | GitHub language bytes, using the largest repo per project group to reduce duplicate versions. Each repo's top 25 languages are requested. |
| Longest streak | Activity in the trailing 12-month calendar using UTC dates; not lifetime records. A current streak may end yesterday if today has no contributions yet. |

The public `assets/stats.json` snapshot contains aggregate counts and configured
public website checks. Raw API payloads and uncurated private repository names
are never published.

## Editing and validation

Edit `scripts/profile.config.json` for copy, projects, family grouping and the website
list. Repository counts do not depend on the project entries.

```sh
python -m unittest discover -s tests -v
METRICS_TOKEN=<owner-token> python scripts/generate.py
```

`PROFILE_CACHE` is an optional local development cache, never set by the workflow.
It contains private metadata: keep it outside the repository and never commit or
upload it. Tests use synthetic fixtures and need no network/token.

References: [GITHUB_TOKEN scope](https://docs.github.com/en/actions/concepts/security/github_token),
[fine-grained tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens),
[scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule).

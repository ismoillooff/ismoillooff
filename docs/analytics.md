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
preserve the last successful cards. The README workflow badge reports the failure;
the timestamp on the cards continues to show when the data was actually fetched.
The `profile-metrics` branch must exist before the first run (initially copied
from `main`). Frequent generated commits stay off `main` and do not inflate its
default-branch history.

The dedicated read-only token configured on December 2, 2026 expires on January 1,
2027. Renew it and update METRICS_TOKEN before that date to keep automatic refresh
working. From 14 days before expiry, each run adds a **Renew METRICS_TOKEN** warning
to the workflow summary (read from GitHub's token-expiration response header).
The workflow deliberately does not reuse unrelated repository secrets.

## Badges

GitHub loads README images from other hosts through its camo proxy, which
intermittently answers 504 for img.shields.io and skillicons.dev and then shows a
broken image. The README therefore never links those hosts directly: every badge
is listed under `badges` in `scripts/profile.config.json` and each refresh copies it
to `assets/badges/<id>.svg` on `profile-metrics`, which the README loads.

- To add or change a badge, edit its `url` in the config, run
  `python scripts/generate.py` once locally (or copy the SVG by hand) and commit the
  file to `assets/badges/` on `main`, then reference
  `.../profile-metrics/assets/badges/<id>.svg` in the README.
- The committed copy on `main` is the fallback: if a download fails, that badge
  keeps its last good version and the run adds a **Badges kept from last copy**
  warning. A test fails if any configured badge has no committed copy.
- The followers badge is the dynamic shields endpoint, so its count updates on
  each successful refresh. The profile-views counter (komarev.com) stays
  external on purpose: a copy would stop counting views.

## What each number means

| Card | Source and definition |
| --- | --- |
| Repositories | All token-accessible repositories owned by this user, including forks, archives and empty repositories. Public/private split comes from API visibility. |
| Repo commits | Sum of default-branch histories for non-fork owned repos, all authors. Not the user's personal commit count. Copies/mirrors can share commits. |
| Contributions | GitHub contribution-calendar total for the trailing 12 months, with the token's permitted visibility. GitHub contribution eligibility rules apply. |
| Project groups | Non-fork repositories after exclusions and family regexes in `scripts/profile.config.json`. New unmatched repos form new groups. This does not certify that a product shipped. |
| Sites responding | Configured HTTPS websites returning HTTP 2xx/3xx from the runner, shown as responding/checked. Telegram links are excluded: a landing page cannot verify bot health. This is a reachability check, not an uptime guarantee. |
| Live-table status pills | `assets/status/<site>.svg`, one per configured website, from the same runner check: `online` (2xx/3xx), `HTTP <code>` (other HTTP answer) or `offline` (no answer). Generated here because third-party badge services often cannot reach `.uz` hosts. |
| Languages | GitHub language bytes, using the largest repo per project group to reduce duplicate versions. Each repo's top 25 languages are requested. |
| Active days / longest streak | Activity in the trailing 12-month calendar using UTC dates; not lifetime records. A current streak may end yesterday if today has no contributions yet. |

The public `assets/stats.json` snapshot contains aggregate counts and configured
public website checks. Raw API payloads and uncurated private repository names
are never published. Only explicitly curated private project cards are generated.

## Editing and validation

Edit `scripts/profile.config.json` for copy, featured projects, family grouping and
the website list. Repository counts do not depend on featured-project entries.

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

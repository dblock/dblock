# Agent Instructions

This repository is the GitHub profile README for [@dblock](https://github.com/dblock), shown at the top of https://github.com/dblock. `README.md` is the only rendered file.

## Content Rules

- Keep the first line as the positioning sentence: "I build and maintain open-source libraries other developers build on: Grape for REST APIs, Hashie, JNA, and the Slack and Strava API clients. I write at [code.dblock.org](https://code.dblock.org)." Do not make it Ruby-centric. Below it, an animated image linked to https://code.dblock.org draws the contribution graph as GitHub's profile page does, with the total stars of the projects listed in `README.md`, and cartoon crocodiles that peek one at a time over the bottom edge of the graph's box, with their hands on it, sway, breathe, glance around and some wink, then lunge with their jaws wide open and drooling, eat every square in their mouths, and duck back out; eaten squares stay gone until the loop starts over. `scripts/banner.py` generates `assets/banner-light.svg` and `assets/banner-dark.svg` with `--theme light` and `--theme dark`; it needs `gh` and, on macOS, Google Chrome to lay out the labels. Its alt text is the graph's header and star count; regenerate both images and update the alt text after star counts change.
- Never mention [fui](https://github.com/dblock/fui), even though it is the most-starred owned repository.
- Leave out agent-marketplace, hiring-with-ai, websites, demos, samples and walkthroughs, course material, hackathon projects, personal scripts, OpenSearch project infrastructure, dotfiles and homebrew-tap. Record each exclusion with its reason in `projects.json`.
- [megaboot](https://github.com/dblock/megaboot) was written by David Jilli; keep crediting him. Only list a 1990s project after confirming from its README that dblock or Vestris wrote it.
- Use one line per entry, in the form `- [name](https://github.com/owner/repo) (X stars, Z contributors) - description.`, keep Markdown paragraphs on one line, and use title-case headings.

## Structure

- `## Projects` has no intro sentence. Groups are AI Agents, then one group per language or ecosystem (Rust, JavaScript, Ruby with APIs, API Clients, Slack, Discord and Teams, Data and Models, Testing, Linting and Releases and Other subgroups, Java, PHP, Objective-C, .NET, C++, Python). Within a group, put the newest projects first and projects that are no longer updated last, newest to oldest.
- `## Written in the 1990s` lists software from before GitHub, recovered from backups.

## Updating the Project List

A weekly unattended run does this, as [DESIGN.md](DESIGN.md) describes; the steps below are the same ones to follow by hand.

Run the tool, which needs an authenticated `gh`:

```bash
python3 -I scripts/profile.py
```

It fetches dblock's owned repositories, yearly commit contributions since the account was created, repository details and contributor ranks, and caches them in `data/github.json`. Commit the cache with every update: past years are cached permanently, so reruns only fetch the current year and data older than `--ttl` hours (default 24). Use `--refresh` to refetch everything, `--offline` to use only the cache, and `--check` to exit with status 1 without writing when anything would change.

The tool rewrites `README.md` in place, then reports:

- Projects that qualify but are not listed. Add each to its group in `README.md` with a one-line description, or add it to `exclude` in `projects.json` with a reason.
- Listed projects that no longer qualify. Remove each from `README.md`, or add it to `include` in `projects.json` with a reason.

Rerun it until the report is empty and `--check` passes.

### Rules

- A project is active when it was pushed in the last 5 years and is not archived. Inactive and archived projects qualify only with more than 25 stars.
- Every owned repository that is not a fork qualifies under those rules.
- A repository owned by someone else qualifies when dblock is one of its top 3 contributors or has 100 or more commits in it. Only repositories with at least 20 of dblock's commits are considered. The contribution history comes from GitHub's yearly `contributionsCollection`, which also covers organizations where dblock is not a public member. Private repositories are skipped so their names never reach the committed cache.

### Annotations

The tool writes both annotations; do not edit them by hand.

- `(X stars, Z contributors)` follows each link to a repository with more than 20 stars or more than 20 contributors.
- `_(last updated YYYY)_` ends each entry whose newest linked repository was last pushed more than a year ago, as `_(archived, last updated YYYY)_` when all of its repositories are archived.

# Agent Instructions

This repository is the GitHub profile README for [@dblock](https://github.com/dblock), shown at the top of https://github.com/dblock. `README.md` is the only rendered file.

## Content Rules

- Keep the first line as the positioning sentence: "I build and maintain open-source libraries other developers build on: Grape for REST APIs, Hashie, JNA, and the Slack and Strava API clients. I write at [code.dblock.org](https://code.dblock.org)." Do not make it Ruby-centric.
- Never mention [fui](https://github.com/dblock/fui), even though it is the most-starred owned repository.
- Leave out agent-marketplace, hiring-with-ai, personal and event websites (`*.dblock.org`, `*.com`, `*.org` site repositories), demos and samples (`*-demo`, `*-hello-world`, course code), hackathon projects, dotfiles and homebrew-tap.
- [megaboot](https://github.com/dblock/megaboot) was written by David Jilli; keep crediting him. Only list a 1990s project after confirming from its README that dblock or Vestris wrote it.
- Use one line per entry, in the form `- [name](https://github.com/owner/repo) (X stars, Z contributors) - description.`, keep Markdown paragraphs on one line, and use title-case headings.

## Structure

- `## Projects` has no intro sentence. Groups are AI Agents, then one group per language or ecosystem (Rust, JavaScript, Ruby with APIs, API Clients, Slack, Discord and Teams, Data and Models, Testing, Linting and Releases and Other subgroups, Java, PHP, Objective-C, .NET, C++, Python). Within a group, put the newest projects first and projects that are no longer updated last.
- `## Written in the 1990s` lists software from before GitHub, recovered from backups.

## Collecting Projects

List every project with any activity in the last 5 years: a non-fork, non-archived repository pushed since the cutoff date. Set the cutoff first, for example `CUTOFF=$(date -v-5y +%F)` on macOS.

Owned repositories, most starred first:

```bash
gh api --paginate "users/dblock/repos?type=owner&per_page=100" \
  --jq ".[] | select(.fork==false and .archived==false and .pushed_at>=\"$CUTOFF\") | [.stargazers_count, .full_name, (.language // \"-\"), .pushed_at[:10], (.description // \"\")] | @tsv" \
  | sort -rn
```

Organization repositories: list the organizations, then check dblock's contributor rank in each recently pushed repository. Skip large organizations where dblock is a minor contributor (jenkinsci, opensearch-project) and add their maintained repositories by hand (AnsiColor, the OpenSearch clients). Include a repository when dblock is a maintainer or a top contributor with substantial commits, not for a handful of commits. `repositoriesContributedTo` only covers about the last year, so also check long-maintained projects such as Grape and JNA by hand.

```bash
gh api "users/dblock/orgs" --jq '.[].login'
gh api --paginate "orgs/<org>/repos?per_page=100" \
  --jq ".[] | select(.fork==false and .archived==false and .pushed_at>=\"$CUTOFF\") | .full_name"
gh api "repos/<owner>/<repo>/contributors?per_page=100" \
  --jq 'to_entries[] | select(.value.login=="dblock") | "rank \(.key+1), \(.value.contributions) commits"'
```

Organizations enforcing SAML single sign-on return errors until the token is authorized for them; report which ones were skipped.

Compare the candidates with the links already in `README.md` (`grep -oE 'https://github.com/[^)]+' README.md | sort -u`), add the missing ones, and verify that each link is used once and that no listed repository is archived or a fork.

## Last Updated Markers

End the line of each project whose last push is more than a year old with `_(last updated YYYY)_`, using the year of its last push. Remove the marker when a project becomes active again.

## Stars and Contributors

Projects with more than 20 stars or more than 20 contributors show `(X stars, Z contributors)` after their link. Refresh all counts with:

```bash
python3 -I scripts/stats.py README.md /tmp/stats.json 20
```

The script fetches counts with `gh`, caches them in the JSON file (delete it to refetch), replaces existing annotations, and prints every repository with its counts. Rerunning it with unchanged counts leaves the README unchanged.

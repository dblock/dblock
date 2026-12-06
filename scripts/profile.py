#!/usr/bin/env python3
"""Collect GitHub data for the profile README, update its annotations and report changes.

Usage: python3 -I scripts/profile.py [--refresh] [--offline] [--ttl HOURS] [--check]

Fetches owned repositories, yearly commit contributions, repository details and
contributor ranks with `gh`, caching them in data/github.json, which is committed
so that reruns only fetch what changed; private repositories are never cached. Past years are cached permanently;
everything else is refetched when older than --ttl hours (default 24).
--refresh ignores the cache, --offline uses only the cache.

Rewrites README.md in place:
- '(X stars, Z contributors)' after each link with more than 20 of either;
- '_(last updated YYYY)_' at the end of entries whose newest repository was last
  pushed more than a year ago, with 'archived, ' when all of them are archived.

Then prints projects that qualify but are not listed, and listed projects that no
longer qualify. Exclusions and manual inclusions live in projects.json. --check
exits with status 1 when the README would change or the report is not empty,
without writing.
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

USER = "dblock"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
CONFIG = os.path.join(ROOT, "projects.json")
CACHE = os.path.join(ROOT, "data", "github.json")

STATS_THRESHOLD = 20  # annotate when stars or contributors exceed this
OLD_STARS = 25  # inactive projects need more stars than this
ACTIVE_YEARS = 5  # a project is active when pushed within this many years
MIN_COMMITS = 20  # commits before an external repository is considered
TOP_RANK = 3  # external repositories qualify for a top contributor...
MANY_COMMITS = 100  # ...or for this many commits

LINK = re.compile(r"\[([^\]]+)\]\(https://github\.com/([^/)\s]+/[^/)\s]+)\)")
ANNOTATION = re.compile(r"(\]\(https://github\.com/[^)]+\)) \([0-9,]+ stars?, [0-9,]+ contributors?\)")
MARKER = re.compile(r" _\((?:archived, )?last updated \d{4}\)_$")

NOW = dt.datetime.now(dt.timezone.utc)


def years_ago(n):
    try:
        return NOW.replace(year=NOW.year - n).date().isoformat()
    except ValueError:  # February 29
        return NOW.replace(year=NOW.year - n, day=28).date().isoformat()


class GitHub:
    def __init__(self, cache, ttl, offline):
        self.cache, self.ttl, self.offline = cache, ttl, offline
        self.calls = 0

    def fresh(self, entry):
        if entry is None:
            return False
        if self.offline or entry.get("permanent"):
            return True
        fetched = dt.datetime.fromisoformat(entry["fetched"])
        return (NOW - fetched).total_seconds() < self.ttl * 3600

    def api(self, args, headers=False):
        if self.offline:
            raise RuntimeError("Missing from the cache in offline mode: %s." % " ".join(args))
        self.calls += 1
        r = subprocess.run(["gh", "api"] + (["-i"] if headers else []) + args, capture_output=True, text=True)
        if r.returncode and not headers:
            raise RuntimeError("The gh api %s call failed: %s." % (" ".join(args), (r.stderr or r.stdout).strip()))
        return r.stdout

    def stamp(self, data, permanent=False):
        data["fetched"] = NOW.isoformat(timespec="seconds")
        if permanent:
            data["permanent"] = True
        return data

    def created_year(self):
        entry = self.cache.get("user")
        if not self.fresh(entry):
            created = json.loads(self.api(["users/" + USER]))["created_at"]
            entry = self.cache["user"] = self.stamp({"created": created}, permanent=True)
        return int(entry["created"][:4])

    def owned(self):
        entry = self.cache.get("owned")
        if not self.fresh(entry):
            out = self.api(["--paginate", "users/%s/repos?type=owner&per_page=100" % USER,
                            "--jq", ".[] | {name: .full_name, meta: {stars: .stargazers_count, archived: .archived, fork: .fork, pushed: .pushed_at[:10], language: .language, description: .description}}"])
            names = []
            for line in out.splitlines():
                item = json.loads(line)
                names.append(item["name"])
                self.cache.setdefault("repos", {}).setdefault(item["name"].lower(), {})["meta"] = self.stamp(item["meta"])
            entry = self.cache["owned"] = self.stamp({"names": sorted(names, key=str.lower)})
        return entry["names"]

    def commits(self, year):
        """Commits by USER per public repository in a calendar year; private names never reach the committed cache."""
        years = self.cache.setdefault("years", {})
        entry = years.get(str(year))
        if not self.fresh(entry):
            query = ('{ user(login: "%s") { contributionsCollection(from: "%d-01-01T00:00:00Z", to: "%d-12-31T23:59:59Z") '
                     '{ commitContributionsByRepository(maxRepositories: 100) { repository { nameWithOwner isPrivate } contributions { totalCount } } } } }') % (USER, year, year)
            data = json.loads(self.api(["graphql", "-f", "query=" + query]))
            rows = data["data"]["user"]["contributionsCollection"]["commitContributionsByRepository"]
            counts = {r["repository"]["nameWithOwner"]: r["contributions"]["totalCount"] for r in rows if not r["repository"]["isPrivate"]}
            entry = years[str(year)] = self.stamp({"commits": counts}, permanent=year < NOW.year)
        return entry["commits"]

    def repo(self, name):
        entry = self.cache.setdefault("repos", {}).setdefault(name.lower(), {})
        if not self.fresh(entry.get("meta")):
            r = json.loads(self.api(["repos/" + name]))
            entry["meta"] = self.stamp({"stars": r["stargazers_count"], "archived": r["archived"], "fork": r["fork"],
                                        "pushed": (r["pushed_at"] or "")[:10], "language": r["language"], "description": r["description"]})
        if not self.fresh(entry.get("contributors")):
            entry["contributors"] = self.stamp(self.contributors(name))
        return entry

    def page(self, name, n):
        out = self.api(["repos/%s/contributors?per_page=100&page=%d" % (name, n)], headers=True)
        head, _, body = out.replace("\r\n", "\n").partition("\n\n")
        if " 200" not in head.split("\n", 1)[0]:
            return n, None
        last = re.search(r'[?&]page=(\d+)>; rel="last"', head)
        return (int(last.group(1)) if last else n), json.loads(body or "[]")

    def contributors(self, name):
        last, first = self.page(name, 1)
        if first is None:  # empty repository, or too many contributors to list
            return {"count": None, "rank": None, "commits": None}
        count = len(first)
        if last > 1:
            _, tail = self.page(name, last)
            count = (last - 1) * 100 + len(tail or [])
        for i, c in enumerate(first):
            if (c.get("login") or "").lower() == USER:
                return {"count": count, "rank": i + 1, "commits": c["contributions"]}
        return {"count": count, "rank": None, "commits": None}


def plural(n, word):
    return "%s %s%s" % (format(n, ","), word, "" if n == 1 else "s")


def annotate(text, info):
    one_year = years_ago(1)
    out = []
    for line in text.split("\n"):
        line = MARKER.sub("", ANNOTATION.sub(r"\1", line))
        repos = [m.group(2) for m in LINK.finditer(line)]
        if line.startswith("- ") and repos:
            metas = [info[r.lower()]["meta"] for r in repos]
            newest = max(m["pushed"] for m in metas)
            if newest < one_year:
                archived = "archived, " if all(m["archived"] for m in metas) else ""
                line += " _(%slast updated %s)_" % (archived, newest[:4])

        def stats(m):
            entry = info[m.group(2).lower()]
            stars, count = entry["meta"]["stars"], entry["contributors"]["count"] or 0
            if stars > STATS_THRESHOLD or count > STATS_THRESHOLD:
                return "%s (%s, %s)" % (m.group(0), plural(stars, "star"), plural(count, "contributor"))
            return m.group(0)

        out.append(LINK.sub(stats, line))
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description="Update the profile README from cached GitHub data.")
    parser.add_argument("--refresh", action="store_true", help="ignore the cache and refetch everything")
    parser.add_argument("--offline", action="store_true", help="use only cached data")
    parser.add_argument("--ttl", type=float, default=24, help="hours before cached data is refetched (default 24)")
    parser.add_argument("--check", action="store_true", help="exit with status 1 if anything would change, without writing")
    args = parser.parse_args()

    cache = {} if args.refresh or not os.path.exists(CACHE) else json.load(open(CACHE))
    config = json.load(open(CONFIG))
    exclude = {k.lower(): v for k, v in config.get("exclude", {}).items()}
    include = {k.lower(): v for k, v in config.get("include", {}).items()}
    gh = GitHub(cache, args.ttl, args.offline)

    def save():
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w") as f:
            json.dump(cache, f, indent=1, sort_keys=True)
            f.write("\n")

    cutoff = years_ago(ACTIVE_YEARS)

    def qualifies(key):
        meta = info[key]["meta"]
        if meta["fork"]:
            return False, "fork"
        if (meta["pushed"] < cutoff or meta["archived"]) and meta["stars"] <= OLD_STARS:
            return False, "inactive, %d stars" % meta["stars"]
        if key in owned:
            return True, "owned"
        rank = (info[key].get("contributors") or {}).get("rank")
        commits = totals.get(key, 0)
        why = "rank %s, %d commits" % (rank or "100+", commits)
        return (rank or 999) <= TOP_RANK or commits >= MANY_COMMITS, why

    try:
        owned = {n.lower(): n for n in gh.owned()}
        totals = {}
        for year in range(gh.created_year(), NOW.year + 1):
            for name, n in gh.commits(year).items():
                if name.lower() not in owned:
                    totals[name.lower()] = totals.get(name.lower(), 0) + n
        text = open(README).read()
        listed = {}
        for _, name in LINK.findall(text):
            listed.setdefault(name.lower(), name)
        external = {k for k, c in totals.items() if c >= MIN_COMMITS}
        names = {k: k for k in external}
        names.update({k: k for k in include})
        names.update(listed)
        info = {key: gh.repo(name) for key, name in sorted(names.items())}
        for key in owned:
            info.setdefault(key, cache["repos"][key])
        if not args.offline:
            # Cache contributors of the projects about to be reported, so an offline rerun works once they are listed.
            for key in sorted(owned):
                if key not in listed and key not in exclude and qualifies(key)[0]:
                    info[key] = gh.repo(owned[key])
    finally:
        if not args.offline:
            save()

    missing = [(k, why) for k in sorted(set(owned) | external) if k not in listed and k not in exclude for ok, why in [qualifies(k)] if ok]
    extra = [(k, why) for k in listed if k not in include for ok, why in [qualifies(k)] if not ok]

    updated = annotate(text, info)
    changed = updated != text
    if changed and not args.check:
        open(README, "w").write(updated)

    def show(title, rows):
        if rows:
            print(title)
            for key, why in sorted(rows, key=lambda r: -info[r[0]]["meta"]["stars"]):
                meta = info[key]["meta"]
                print("  %s (%d stars, pushed %s, %s) - %s" % (owned.get(key, key), meta["stars"], meta["pushed"], why, meta["description"] or ""))

    show("Qualify but not listed (add to README.md or exclude in projects.json):", missing)
    show("Listed but no longer qualify (remove from README.md or include in projects.json):", extra)
    print("README.md %s; %d API calls; cache in %s." % (
        ("would change" if args.check else "updated") if changed else "unchanged", gh.calls, os.path.relpath(CACHE, ROOT)))
    if args.check and (changed or missing or extra):
        sys.exit(1)


if __name__ == "__main__":
    main()

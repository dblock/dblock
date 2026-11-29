"""Annotate GitHub links in a README with star and contributor counts.

Usage: python3 -I scripts/stats.py README.md /tmp/stats.json [threshold]

Fetches stars and contributors for every https://github.com/<owner>/<repo> link
(cached in the JSON file; delete it to refetch), replaces existing annotations, and appends
' (X stars, Z contributors)' after each link whose stars or contributors exceed
the threshold (default 20).
"""

import json
import os
import re
import subprocess
import sys

LINK = re.compile(r"\[([^\]]+)\]\(https://github\.com/([^/)]+/[^/)]+)\)")
OLD = re.compile(r"(\]\(https://github\.com/[^)]+\)) \([0-9,]+ stars?, [0-9,]+ contributors?\)")


def gh(args):
    return subprocess.run(["gh", "api"] + args, capture_output=True, text=True, check=True).stdout


def contributors(repo):
    out = subprocess.run(
        ["gh", "api", "-i", "repos/%s/contributors?per_page=1&anon=false" % repo],
        capture_output=True, text=True,
    ).stdout
    m = re.search(r'[?&]page=(\d+)>; rel="last"', out)
    if m:
        return int(m.group(1))
    body = out.split("\r\n\r\n", 1)[-1] if "\r\n\r\n" in out else out.split("\n\n", 1)[-1]
    try:
        return len(json.loads(body))
    except ValueError:
        return 0


def plural(n, word):
    return "%s %s%s" % (format(n, ","), word, "" if n == 1 else "s")


def main():
    readme, cache_path = sys.argv[1], sys.argv[2]
    threshold = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    text = OLD.sub(r"\1", open(readme).read())
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    for _, repo in LINK.findall(text):
        if repo not in cache:
            stars = json.loads(gh(["repos/" + repo]))["stargazers_count"]
            cache[repo] = {"stars": stars, "contributors": contributors(repo)}
    json.dump(cache, open(cache_path, "w"), indent=1, sort_keys=True)


    def annotate(m):
        s = cache[m.group(2)]
        if s["stars"] > threshold or s["contributors"] > threshold:
            return "%s (%s, %s)" % (m.group(0), plural(s["stars"], "star"), plural(s["contributors"], "contributor"))
        return m.group(0)

    open(readme, "w").write(LINK.sub(annotate, text))
    for repo, s in sorted(cache.items(), key=lambda kv: -kv[1]["stars"]):
        mark = "*" if s["stars"] > threshold or s["contributors"] > threshold else " "
        print("%s %-55s %6d stars %4d contributors" % (mark, repo, s["stars"], s["contributors"]))


if __name__ == "__main__":
    main()

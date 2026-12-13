"""Refresh the public profile cards. Requires Python 3 and authenticated gh."""
from collections import Counter
from html import escape
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DISPLAY_NAME = "h1ccup"
SUMMARY = """
query($login:String!) {
  user(login:$login) {
    followers {totalCount}
    contributionsCollection {
      commitContributionsByRepository(maxRepositories:100) {
        repository {isPrivate}
        contributions {totalCount}
      }
      pullRequestReviewContributionsByRepository(maxRepositories:100) {
        repository {isPrivate}
        contributions {totalCount}
      }
    }
  }
}
"""
OWNED = """
query($login:String!, $endCursor:String) {
  user(login:$login) {
    repos:repositories(first:100, after:$endCursor, ownerAffiliations:OWNER,
                 privacy:PUBLIC, isFork:false) {
      nodes {nameWithOwner stargazerCount primaryLanguage {name}}
      pageInfo {hasNextPage endCursor}
    }
  }
}
"""
CONTRIBUTED = """
query($login:String!, $endCursor:String) {
  user(login:$login) {
    repos:repositoriesContributedTo(first:100, after:$endCursor, includeUserRepositories:true,
      privacy:PUBLIC, contributionTypes:[COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      nodes {nameWithOwner isFork primaryLanguage {name}}
      pageInfo {hasNextPage endCursor}
    }
  }
}
"""


def query(document, **variables):
    command = ["gh", "api", "graphql", "-f", "query=" + document]
    for key, value in variables.items():
        command.extend(["-f", f"{key}={value}"])
    data = json.loads(subprocess.check_output(command))
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]


def repositories(login, document):
    args = dict(login=login)
    while True:
        page = query(document, **args)["user"]["repos"]
        for repo in page["nodes"]:
            if not repo.get("isFork", False):
                yield repo
        if not page["pageInfo"]["hasNextPage"]:
            break
        args["endCursor"] = page["pageInfo"]["endCursor"]


def public_count(rows):
    if len(rows) >= 100:
        raise RuntimeError("Check the yearly repository limit before refreshing the cards")
    return sum(row["contributions"]["totalCount"] for row in rows if not row["repository"]["isPrivate"])


def authored_count(login, kind):
    # Validate the search result type before publishing a count with the Actions token.
    search = ["gh", "api", "--method", "GET", "search/issues",
              "-f", f"q=is:{kind} is:public author:{login}", "-f", "per_page=1"]
    result = json.loads(subprocess.check_output(search))
    if result["incomplete_results"]:
        raise RuntimeError(f"Incomplete {kind} search")
    if result["total_count"]:
        sample = result["items"][0]
        if ("pull_request" in sample) != (kind == "pr") or sample["user"]["login"].casefold() != login.casefold():
            raise RuntimeError(f"Unexpected {kind} search results for {login}")
    return result["total_count"]


def fetch(login):
    data = query(SUMMARY, login=login)
    activity = data["user"]["contributionsCollection"]
    commits = public_count(activity["commitContributionsByRepository"])
    reviews = public_count(activity["pullRequestReviewContributionsByRepository"])
    owned = list(repositories(login, OWNED))
    contributed = list(repositories(login, CONTRIBUTED))
    unique = {repo["nameWithOwner"].casefold(): repo for repo in owned + contributed}
    languages = Counter(repo["primaryLanguage"]["name"] for repo in unique.values() if repo["primaryLanguage"])
    stats = [sum(repo["stargazerCount"] for repo in owned), commits,
             authored_count(login, "pr"), authored_count(login, "issue"), len(unique)]
    return stats, languages, reviews, data["user"]["followers"]["totalCount"]


# GitHub Readme Stats rank calculation, default trailing-year commit setting.
# https://github.com/anuraghazra/github-readme-stats/blob/master/src/calculateRank.js
def rank(counts, reviews, followers):
    stars, commits, prs, issues, _ = counts
    remaining = (2 * 2**(-commits / 250) + 3 * 2**(-prs / 50)
                 + 2**(-issues / 25) + 2**(-reviews / 2)
                 + 4 * 50 / (50 + stars) + 10 / (10 + followers))
    percentile = remaining * 100 / 12
    grades = [(1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+"),
              (62.5, "B"), (75, "B-"), (87.5, "C+"), (100, "C")]
    return next(letter for limit, letter in grades if percentile <= limit), percentile


# GitHub Octicons. Source and MIT license are also embedded in the stats card.
ICONS = {
    "star": "<path d=\"M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Zm0 2.445L6.615 5.5a.75.75 0 0 1-.564.41l-3.097.45 2.24 2.184a.75.75 0 0 1 .216.664l-.528 3.084 2.769-1.456a.75.75 0 0 1 .698 0l2.77 1.456-.53-3.084a.75.75 0 0 1 .216-.664l2.24-2.183-3.096-.45a.75.75 0 0 1-.564-.41L8 2.694Z\"></path>",
    "git-commit": "<path d=\"M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z\"></path>",
    "git-pull-request": "<path d=\"M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z\"></path>",
    "issue-opened": "<path d=\"M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z\"></path><path d=\"M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z\"></path>",
    "repo": "<path d=\"M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8ZM5 12.25a.25.25 0 0 1 .25-.25h3.5a.25.25 0 0 1 .25.25v3.25a.25.25 0 0 1-.4.2l-1.45-1.087a.249.249 0 0 0-.3 0L5.4 15.7a.25.25 0 0 1-.4-.2Z\"></path>",
}
LICENSE = "MIT License\n\nCopyright (c) 2026 GitHub Inc.\n\nPermission is hereby granted, free of charge, to any person obtaining a copy\nof this software and associated documentation files (the \"Software\"), to deal\nin the Software without restriction, including without limitation the rights\nto use, copy, modify, merge, publish, distribute, sublicense, and/or sell\ncopies of the Software, and to permit persons to whom the Software is\nfurnished to do so, subject to the following conditions:\n\nThe above copyright notice and this permission notice shall be included in all\ncopies or substantial portions of the Software.\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\nIMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\nFITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\nAUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\nLIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\nOUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\nSOFTWARE."
RANK_LICENSE = "MIT License\n\nCopyright (c) 2020 Anurag Hazra\n\nPermission is hereby granted, free of charge, to any person obtaining a copy\nof this software and associated documentation files (the \"Software\"), to deal\nin the Software without restriction, including without limitation the rights\nto use, copy, modify, merge, publish, distribute, sublicense, and/or sell\ncopies of the Software, and to permit persons to whom the Software is\nfurnished to do so, subject to the following conditions:\n\nThe above copyright notice and this permission notice shall be included in all\ncopies or substantial portions of the Software.\n\nTHE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\nIMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\nFITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\nAUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\nLIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\nOUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\nSOFTWARE."
STYLE = """
  <style>
    text {font: 16px -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif; fill:#213d36}
    .panel {fill:#edf8f2;stroke:#c9e5d7}
    .title {font-size:24px;font-weight:650;fill:#0965b3;letter-spacing:-.5px}
    .number {font-weight:650;font-variant-numeric:tabular-nums;fill:#165949}
    .icon {fill:#29836e}
    .rank {font-size:52px;font-weight:700;fill:#146950}
    .rim {stroke:#c9e7d9}
    .arc {stroke:#209678}
    .muted {fill:#526e66;font-size:14px}
    .total {font-size:30px;font-weight:650}
    .c0 {fill:#1676ce;stroke:#1676ce}
    .c1 {fill:#29a684;stroke:#29a684}
    .c2 {fill:#f2ac40;stroke:#f2ac40}
    .c3 {fill:#dd7782;stroke:#dd7782}
    .c4 {fill:#8e76ce;stroke:#8e76ce}
    @media (prefers-color-scheme:dark) {
      text {fill:#dbe9e6}
      .panel {fill:#112623;stroke:#284943}
      .title,.c0 {fill:#69b4ff}
      .number,.icon,.rank {fill:#80d7b6}
      .rim {stroke:#284943}
      .arc {stroke:#57cca7}
      .muted {fill:#a0c2bb}
      .c0 {stroke:#69b4ff}
      .c1 {fill:#4fc6a3;stroke:#4fc6a3}
    }
  </style>"""


def card(title, description, contents, credit=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="480" height="260" viewBox="0 0 480 260" role="img" aria-labelledby="title details">
  <title id="title">{escape(title)}</title>
  <desc id="details">{escape(description)}</desc>{STYLE}
  <rect class="panel" x=".5" y=".5" width="479" height="259" rx="12"/>
  <text class="title" x="27" y="42">{escape(title)}</text>
{chr(10).join('  ' + part for part in contents)}
</svg>
{credit}"""


def stats_card(counts, reviews, followers):
    labels = ["Stars earned", "Commits (past year)", "Pull requests", "Issues opened", "Repos contributed to"]
    keys = ["star", "git-commit", "git-pull-request", "issue-opened", "repo"]
    parts = []
    for i, (label, key, value) in enumerate(zip(labels, keys, counts)):
        y = 86 + i * 35
        parts.extend([f'<g class="icon" transform="translate(27 {y - 15}) scale(1.2)">{ICONS[key]}</g>',
                      f'<text x="57" y="{y}">{label}</text>',
                      f'<text class="number" text-anchor="end" x="246" y="{y}">{value:,}</text>'])
    grade, percentile = rank(counts, reviews, followers)
    parts.extend([
        '<circle class="rim" cx="361" cy="150" r="63" fill="none" stroke-width="10"/>',
        f'<circle class="arc" cx="361" cy="150" r="63" fill="none" stroke-width="10" '
        f'stroke-linecap="round" pathLength="100" stroke-dasharray="{100-percentile:.4f} 100" '
        'transform="rotate(-90 361 150)"/>',
        f'<text class="rank" x="361" y="168" text-anchor="middle">{grade}</text>'])
    desc = ", ".join(f"{label} {value}" for label, value in zip(labels, counts))
    credit = f"<!-- GitHub Octicons\n{LICENSE}\nGitHub Readme Stats\n{RANK_LICENSE}\n-->\n"
    return card(f"{DISPLAY_NAME}’s GitHub Stats", f"Public activity. {desc}. GitHub Readme Stats rank {grade}.", parts, credit)


def languages_card(languages):
    total = sum(languages.values())
    if not total:
        raise ValueError("No public non-fork repositories with a primary language")
    entries = sorted(languages.items(), key=lambda item: (-item[1], item[0]))
    if len(entries) > 5:
        entries = entries[:4] + [("Other", sum(v for _, v in entries[4:]))]
    parts = []
    start = 0
    n = len(entries)
    gap = 0.65 if n > 1 else 0
    for i, (name, count) in enumerate(entries):
        share = 100 * count / total
        y = 155 + (i - (n-1)/2) * (40 if n <= 3 else 33)
        parts.extend([f'<rect class="c{i}" x="28" y="{y-13:g}" width="14" height="14" rx="3"/>',
                      f'<text x="54" y="{y:g}">{escape(name)}</text>',
                      f'<text x="236" y="{y:g}" text-anchor="end" class="number">{share:.1f}%</text>'])
        length = share - min(gap, share * .15)
        parts.append(f'<circle class="c{i}" style="fill:none" r="62" cx="361" cy="150" stroke-width="27" '
                     f'pathLength="100" stroke-dasharray="{length:.5f} {100-length:.5f}" '
                     f'transform="rotate({-90 + (start+(share-length)/2)*3.6:.5f} 361 150)"/>')
        start += share
    parts.extend([f'<text class="total" x="361" y="151" text-anchor="middle">{total}</text>',
                  f'<text class="muted" x="361" y="171" text-anchor="middle">{"repos" if total != 1 else "repo"}</text>'])
    desc = "Primary languages of public original repositories owned or contributed to. " + ", ".join(f"{k} {v}" for k,v in entries)
    return card("Top Languages by Repo", desc, parts)


def save(counts, languages, reviews, followers):
    assets = ROOT / "assets"
    stats = stats_card(counts, reviews, followers)
    langs = languages_card(languages)
    (assets / "github-stats.svg").write_text(stats, encoding="utf-8")
    (assets / "github-languages.svg").write_text(langs, encoding="utf-8")


if __name__ == "__main__":
    owner = sys.argv[1] if len(sys.argv) > 1 else "2SinceJuly"
    save(*fetch(owner))

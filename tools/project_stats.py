"""Refresh profile stats while preserving inline PR links and project order."""
import json
import re
import subprocess
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
PINNED = ("REA", "Orca", "Qwen Code", "AgentScope", "DeerFlow", "Flink Agents", "OpenJudge")
ROW = re.compile(
    r"(?m)^(?P<prefix>- <img [^>]+> <samp>\[(?P<name>[^\]]+)\]\(https://github.com/"
    r"(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)\))(?:&nbsp;)*★&nbsp;"
    r"[\d.]+K?(?:&nbsp;)*</samp>(?P<topic> — .+?)"
    r"(?:&nbsp;…)?"
    r"(?: \(merged [\d,]+\+ PRs\))?$"
)


def format_stats(row, stars, merged):
    label = f"{stars / 1000:.1f}K" if stars >= 1000 else str(stars)
    step = 10 ** (len(str(merged)) - 1)
    milestone = merged // step * step
    suffix = f" (merged {milestone:,}+ PRs)" if milestone >= 10 else ""
    if merged > row["topic"].count("/pull/"):
        suffix = "&nbsp;…" + suffix
    # The project and star columns are monospace. Pad outside the link.
    gap = "&nbsp;" * (15 - len(row["name"]))
    padding = "&nbsp;" * (7 - len(label))
    return f'{row["prefix"]}{gap}★&nbsp;{label}{padding}</samp>{row["topic"]}{suffix}'


def refresh():
    source = README.read_text(encoding="utf-8")
    fields = []
    for i, row in enumerate(ROW.finditer(source)):
        owner, repo = row["owner"], row["repo"]
        fields.append(f'r{i}:repository(owner:"{owner}",name:"{repo}"){{stargazerCount}}')
        fields.append(
            f'p{i}:search(query:"repo:{owner}/{repo} author:2SinceJuly is:pr is:merged",'
            'type:ISSUE,first:1){issueCount}'
        )
    if not fields:
        raise ValueError("No contribution rows found")
    query = "query { " + " ".join(fields) + " }"
    result = subprocess.check_output(["gh", "api", "graphql", "-f", "query=" + query])
    data = json.loads(result)["data"]
    stars, lines = {}, {}
    for i, row in enumerate(ROW.finditer(source)):
        name = row["name"]
        stars[name] = data[f"r{i}"]["stargazerCount"]
        lines[name] = format_stats(row, stars[name], data[f"p{i}"]["issueCount"])

    rest = (name for name in lines if name not in PINNED)
    order = [name for name in PINNED if name in lines] + sorted(rest, key=stars.get, reverse=True)
    projects = iter(lines[name] for name in order)
    updated = ROW.sub(lambda _: next(projects), source)
    if updated != source:
        README.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    refresh()

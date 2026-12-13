"""Refresh only the star counts on the two featured project lines."""
from pathlib import Path
import re
import subprocess


def refresh(readme):
    text = readme.read_text(encoding="utf-8")
    changes = {}
    for repo in ("morluto/rea", "stablyai/orca"):
        pattern = rf"https://github\.com/{re.escape(repo)}/pulls\?[^\n]*?(\d+\.\d)K Stars"
        matches = list(re.finditer(pattern, text))
        if len(matches) != 1:
            raise ValueError(f"Expected one star count for {repo}")
        stars = int(subprocess.check_output([
            "gh", "api", f"repos/{repo}", "--jq", ".stargazers_count"
        ]))
        start, end = matches[0].span(1)
        value = f"{stars / 1000:.1f}"
        text = text[:start] + value + text[end:]
        label = readme.parent / "assets" / (repo.split("/")[1] + "-stars.svg")
        svg = label.read_text(encoding="utf-8")
        changes[label], count = re.subn(r"\d+\.\dK Stars", value + "K Stars", svg)
        if count != 1:
            raise ValueError(f"Expected one star count in {label}")
    for label, svg in changes.items():
        label.write_text(svg, encoding="utf-8")
    readme.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parents[1] / "README.md")

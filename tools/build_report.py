#!/usr/bin/env python3
"""Assemble the editable research documents into one portable Markdown report."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "docs/project-plan.md",
    "docs/literature-review.md",
    "docs/hfss-configurations.md",
    "docs/blocker-control.md",
    "docs/software-validation.md",
)


def section(name: str) -> str:
    source = ROOT / name
    body = source.read_text()
    # Source documents live in docs/; report-relative links live at project root.
    def relocate(match: re.Match) -> str:
        label, target = match.groups()
        if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith(("#", "/")):
            return match.group(0)
        path, separator, anchor = target.partition("#")
        absolute = (source.parent / path).resolve()
        relocated = absolute.relative_to(ROOT).as_posix()
        return f"[{label}]({relocated}{separator}{anchor})"

    body = re.sub(r"\[([^\]]+)\]\(([^\s)]+)\)", relocate, body)
    # Promote each document to a report section without editing fenced examples.
    lines, fenced = [], False
    for line in body.splitlines():
        if line.startswith(("```", "~~~")):
            fenced = not fenced
        if not fenced and re.match(r"^#{1,5} ", line):
            line = "#" + line
        lines.append(line)
    return "\n".join(lines)


def main() -> None:
    front = (
        "# Variable 2–8 GHz microstrip notch: research and design scaffold\n\n"
        "Prepared 30 September 2026. Literature review, three HFSS candidates, "
        "and an ESP32/MAX30102 controller integration plan.\n\n"
        "The configurations are unvalidated starting designs. The accompanying "
        "[firmware scaffold](firmware/README.md) requires measured calibration "
        "before enabling RF control.\n"
    )
    (ROOT / "REPORT.md").write_text(front + "\n\n" + "\n\n---\n\n".join(map(section, SOURCES)) + "\n")
    print("Wrote REPORT.md")


if __name__ == "__main__":
    main()

"""Decide which CI jobs a change needs, from the paths it touches.

Usage: python -m tools.ci.changes BASE HEAD
       python -m tools.ci.changes --all

Prints `code=true|false` and `harness=true|false`, and appends them to
$GITHUB_OUTPUT when it is set. `code` runs every test job; `harness` runs the
roadmap harness job. A change that touches only documentation needs neither.
Whenever the changed paths cannot be listed (a force push, an empty diff),
every job runs.
"""

import os
import re
import subprocess
import sys

# Text that no code and no test reads. Everything not listed here, including
# the agent prompts in agents/, categories/, control/ and skills/, is code.
DOCUMENTATION = re.compile(
    r"^(README\.md|AGENTS\.md|CLAUDE\.md"
    r"|.+/README\.md"
    r"|\.agents/.+"
    r"|docs/.+\.(md|png|svg|dot|pdf))$"
)
# Documentation paths that the tests or the generators check.
CHECKED_DOCUMENTATION = re.compile(r"^docs/(plans/|aimpro/generated[^/]*/|aimpro/evidence/)")
# Files checked by `./aim selfcheck` and the harness tests only.
HARNESS = re.compile(r"^(aim|tools/harness/.+|docs/plans/.+|tests/test_aim_harness\.py)$")
PROMPTS = re.compile(r"^(agents|categories|control|skills)/")


def classify(paths):
    """Return which jobs the changed paths need; an empty list needs them all."""
    if not paths:
        return {"code": True, "harness": True}
    harness = code = False
    for path in paths:
        if HARNESS.match(path):
            harness = True
        elif DOCUMENTATION.match(path) and not CHECKED_DOCUMENTATION.match(path) and not PROMPTS.match(path):
            continue
        else:
            code = True
    return {"code": code, "harness": harness or code}


def changed_paths(base, head, cwd=None):
    """The paths changed since the merge base of BASE and HEAD, or [] when git cannot tell.

    The first push of a branch has no BASE (all zeros): it is compared with origin/main.
    """
    if not base or set(base) == {"0"}:
        base = "origin/main"
    result = subprocess.run(["git", "diff", "--name-only", f"{base}...{head}"],
                            capture_output=True, text=True, check=False, cwd=cwd)
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line]


def main(argv):
    if argv == ["--all"]:
        scope = classify([])
    elif len(argv) == 2:
        scope = classify(changed_paths(*argv))
    else:
        sys.exit(__doc__)
    lines = [f"{name}={'true' if value else 'false'}" for name, value in scope.items()]
    print("\n".join(lines))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])

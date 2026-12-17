## Description
Briefly describe the proposed changes and rationale.

## Related Issue
Closes # (issue number, if applicable)

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Template or skill improvement
- [ ] Documentation update

## Pre-Submission Checklist
- [ ] Tests pass: `python tests/run_parallel.py` — the same battery as the serial `python -m unittest discover -s tests -p "test_*.py"`
- [ ] Boundary gate passes on the working tree: `python scripts/check_boundaries.py --boundaries .agents/project_knowledge/boundaries.md --diff HEAD --allow-red-zone` (the verification commands are listed in `AGENTS.md`, section 5)
- [ ] Red Zone files (the Red Zone section of `.agents/project_knowledge/boundaries.md`): none touched, or listed here and touched with the maintainer's direct confirmation
- [ ] All new skills have valid YAML frontmatter (`name`, `description`) and the canonical body sections (`When to invoke skill`, `Execution steps`)
- [ ] Templates contain no hardcoded project-specific paths
- [ ] `CHANGELOG.md` updated (if applicable)

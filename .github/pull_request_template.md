## What changed

Describe the protocol, API, benchmark, documentation, or packaging change.

## Verification

- [ ] `python -m unittest discover -s tests -v`
- [ ] `python -m pytest -q`
- [ ] `python -m ruff check .`
- [ ] `python scripts/check_release.py`
- [ ] `mkdocs build --strict` when documentation changed

## Safety and reproducibility

- [ ] No credentials, private data, or execution traces are included.
- [ ] Test-split isolation is unchanged or explicitly discussed.
- [ ] Failed privacy stages still fail closed.
- [ ] Merge behavior remains deterministic or the new decision record is documented.
- [ ] `CHANGELOG.md` is updated for user-visible changes.

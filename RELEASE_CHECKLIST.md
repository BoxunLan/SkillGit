# Release checklist

- [ ] Version is identical in `pyproject.toml`, `skillgit.__version__`, and
      `CITATION.cff`.
- [ ] `python scripts/check_release.py` passes.
- [ ] `python -m unittest discover -s tests -v` passes.
- [ ] `python -m pytest -q` passes with development dependencies.
- [ ] `python -m ruff check .` passes.
- [ ] `python -m build` succeeds.
- [ ] `mkdocs build --strict` succeeds.
- [ ] Run `skillgit demo` from a clean wheel environment.
- [ ] Run `skillgit check-config` on every shipped real-run configuration.
- [ ] Verify no output, credential, client data, or personal path is tracked.
- [ ] Update `CHANGELOG.md`.
- [ ] Confirm the paper author list and repository/DOI links.
- [ ] Tag the release using Semantic Versioning.

# Contributing to Kairotest

Thanks for your interest! Bug reports, ideas and pull requests are welcome.

## Development setup

```bash
git clone https://github.com/mnjaay/kairotest.git
cd kairotest
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

The test suite runs real Robot Framework campaigns. No browser or device is needed, because the tests use `generic` environments.

To try the web template end to end:

```bash
pip install -e ".[web]" && rfbrowser init chromium
kairotest init web /tmp/demo && kairotest -p /tmp/demo run -e demo
```

## Pull requests

- Keep changes focused, and add or update tests for any behaviour change.
- Run `pytest` before pushing. CI runs it on Linux and Windows, with Python 3.10 to 3.13.
- Add an entry under **Unreleased** in `CHANGELOG.md`.
- User-facing messages and docs are in English. The French guide lives in `docs/guide-fr.md`.

## Reporting bugs

Please include your OS, Python and Robot Framework versions, the command you ran, and the relevant part of `kairotest.yaml`. Remove secrets first.

## Releasing (maintainers)

1. Bump `__version__` in `src/kairotest/__init__.py` and move the **Unreleased** notes to the new version in `CHANGELOG.md`.
2. Commit, then tag: `git tag v0.2.0 && git push --tags`.
3. The `release` workflow builds the package and publishes it to PyPI through Trusted Publishing.

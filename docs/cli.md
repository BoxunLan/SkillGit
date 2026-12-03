# Command-line reference

## `skillgit demo`

```bash
skillgit demo [--output-dir PATH] [--config PATH]
```

With no config, the command generates self-contained synthetic inputs in the
output directory. This path works from a wheel and makes no network calls.

## `skillgit train`

```bash
skillgit train --config PATH
```

Starts or resumes a run. The output directory is defined by the config.
Existing state is loaded only when the semantic configuration identity matches.

## `skillgit eval`

```bash
skillgit eval --config PATH --skill PATH \
  --split validation|test [--output PATH]
```

Evaluates a frozen skill without modifying training state. `validation` uses
the exact reconstructed private-client partition. `test` evaluates the sealed
split once.

## `skillgit check-config`

```bash
skillgit check-config --config PATH [--require-data] [--json]
```

Checks paths, backend credentials, data loadability, and split disjointness.
Exit code is `0` for pass, `1` for failed health checks, and `2` for invalid
configuration or runtime errors.

## `skillgit --version`

Prints the installed package version.

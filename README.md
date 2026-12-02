[![PyPI](https://img.shields.io/pypi/v/vprof.svg)](https://pypi.org/project/vprof/)

# vprof

`vprof` is a Python package providing rich and interactive visualizations for
various Python program characteristics such as running time and memory usage.
It supports Python 3.10+ and is distributed under the BSD 2-Clause license.

![vprof](https://raw.githubusercontent.com/nvdv/vprof/main/docs/vprof.gif)

## Installation

Install from PyPI or run directly without installing via `uvx`:

```sh
uv tool install vprof
# or
pip install vprof
# or run without installing
uvx vprof -c cmhp script.py
```

## Usage

```sh
vprof -c <config> <src>
```

`<config>` combines one or more modes:

* `c` — CPU flame graph ⚠️ **Not available on Windows ([#62](https://github.com/nvdv/vprof/issues/62))**
* `p` — built-in Python profiler (`cProfile`)
* `m` — memory graph (line-by-line process RSS and remaining GC-tracked objects)
* `h` — code heatmap (per-line run times and execution counts)

`<src>` is a Python file (`script.py`) or package directory (`myproject/pkg`). Quote scripts with arguments:

```sh
vprof -c cmh "script.py --foo --bar"
```

### Profiling functions

Start the remote server (opens a browser tab and waits for stats):

```sh
vprof -r
```

Run the target function:

```python
from vprof import rprofile

@rprofile('cmhp')
def foo(x):
    ...
```

Or invoke directly via `runner.run(foo, 'cmhp', args=(arg1, arg2), host='localhost', port=8000)`.

`host` and `port` default to `VPROF_HOST` / `VPROF_PORT` (or `localhost:8000`) for both `vprof` CLI and `runner.run()`.

### Saving and loading profiles

```sh
vprof -c cmh src.py --output-file profile.json
vprof --input-file profile.json
```

Run `vprof -h` for all options. In the UI, click `?` (top-left) or press `h` for help. See `examples/` for sample scripts.

## Development

Requires Python 3.10+, `uv`, and Node.js / `npm` (source builds only; see `pyproject.toml` and `package.json`).

```sh
uv sync && npm install && npm run build
```

`npm run build` generates `vprof/ui/vprof_min.js` (required before running from source or running `uv build`).

### Tests

```sh
uv run python -m vprof.tests unit && npm test && uv run python -m vprof.tests e2e
```

### Lint & Typecheck

```sh
uv run ruff check vprof examples/log_pipeline.py && uv run ty check vprof examples/log_pipeline.py && npm run lint && npm run typecheck
```

## Contributing

See [CONTRIBUTING.md](.github/CONTRIBUTING.md).

## License

[BSD 2-Clause](LICENSE)

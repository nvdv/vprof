[![PyPI](https://img.shields.io/pypi/v/vprof.svg)](https://pypi.org/project/vprof/)

# vprof

`vprof` is a Python package providing rich and interactive visualizations for
various Python program characteristics such as running time and memory usage.
It supports Python 3.10+ and is distributed under the BSD 2-Clause license.

## Screenshots
![vprof-gif](https://i.imgur.com/ikBlfvQ.gif)

## Installation
`vprof` can be installed from PyPI or run directly with `uvx`:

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
`<config>` is a combination of supported modes:

* `c` - CPU flame graph  ⚠️ **Not available for Windows [#62](https://github.com/nvdv/vprof/issues/62)**

Shows CPU flame graph for `<src>`.

* `p` - profiler

Runs built-in Python profiler on `<src>` and displays results.

* `m` - memory graph

Shows objects that are tracked by CPython GC and left in memory after code
execution. Also shows process memory usage after execution of each line of `<src>`.

* `h` - code heatmap

Displays all executed code of `<src>` with line run times and execution counts.

`<src>` can be Python source file (e.g. `testscript.py`) or path to package
(e.g. `myproject/test_package`).

To run scripts with arguments use double quotes

```sh
vprof -c cmh "testscript.py --foo --bar"
```

Modes can be combined

```sh
vprof -c cm testscript.py
```

`vprof` can also profile functions. In order to do this,
launch `vprof` in remote mode:

```sh
vprof -r
```

`vprof` will open new tab in default web browser and then wait for stats.

To profile a function run

```python
from vprof import runner

def foo(arg1, arg2):
    ...

runner.run(foo, 'cmhp', args=(arg1, arg2), host='localhost', port=8000)
```

where `cmhp` is profiling mode, `host` and `port` are hostname and port of
`vprof` server launched in remote mode. Obtained stats will be rendered in new
tab of default web browser, opened by `vprof -r` command.

`vprof` can save profile stats to file and render visualizations from
previously saved file.

```sh
vprof -c cmh src.py --output-file profile.json
```

writes profile to file and

```sh
vprof --input-file profile.json
```
renders visualizations from previously saved file.

Check `vprof -h` for full list of supported parameters.

To show UI help, click the `?` button in the top-left corner or press `h` when visualizations are displayed.

Also you can check `examples` directory for more profiling examples.

## Development

Building `vprof` from source requires Python 3.10+, `uv`, and Node.js / `npm`
(only needed when building from source; dependencies are listed in
`pyproject.toml` and `package.json`):

```sh
uv sync && npm install && npm run build
```

Note that `npm run build` generates `vprof/ui/vprof_min.js` and must be run
before running `vprof` from source or building a wheel (`uv build`).

### Testing

```sh
uv run python -m vprof.tests unit && npm test && uv run python -m vprof.tests e2e
```

### Linting & Type Checking

```sh
uv run ruff check vprof examples/log_pipeline.py && uv run mypy vprof examples/log_pipeline.py && npm run lint && npm run typecheck
```

## Contributing
All contributions are highly encouraged. See [CONTRIBUTING.md](.github/CONTRIBUTING.md)
for details, or feel free to open an issue or send a pull request.

## License

[BSD 2-Clause](LICENSE)

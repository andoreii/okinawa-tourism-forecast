# 0007 lightgbm build and ci

Status: accepted

## Decision
- The LightGBM wheel for macOS needs Homebrew's libomp. `pyproject.toml` builds LightGBM from source with `USE_OPENMP=OFF`, so a Mac without Homebrew works. It's single-threaded, which is fine at this data size.
- CI runs `uv sync --no-install-package lightgbm`. The tests don't import it, and building from source is slow.

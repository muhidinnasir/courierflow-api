# Contributing

Thanks for taking a look at CourierFlow API.

## Development Workflow

1. Create a virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -e ".[dev,postgres]"
   ```
2. Run static checks and tests before opening a pull request:
   ```bash
   make lint
   make test
   ```
3. Keep commits small, single-purpose, and self-contained (each commit should pass linting and tests on its own).
4. Add or update an ADR under `docs/adr/` for significant architectural or security trade-offs.

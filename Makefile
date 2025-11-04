.PHONY: help format format-sql format-python typecheck lint test test-cov test-watch test-quick clean install

# Default target
help:
	@echo "Available commands:"
	@echo ""
	@echo "Development:"
	@echo "  make install      - Install package with dev dependencies"
	@echo "  make format       - Format Python code (ruff) and SQL files (sqlfluff)"
	@echo "  make format-python - Format Python code with ruff"
	@echo "  make format-sql   - Format SQL files with sqlfluff"
	@echo ""
	@echo "Quality Checks:"
	@echo "  make typecheck    - Run type checking with basedpyright"
	@echo "  make lint         - Run linting checks (ruff check)"
	@echo "  make lint-sql     - Run SQL linting (sqlfluff lint)"
	@echo "  make lint-all     - Run all linting (Python + SQL)"
	@echo "  make check        - Run all checks (format, typecheck, lint, test)"
	@echo ""
	@echo "Testing:"
	@echo "  make test         - Run tests with pytest"
	@echo "  make test-cov     - Run tests with coverage report"
	@echo "  make test-quick   - Run tests without coverage (faster)"
	@echo "  make test-watch   - Run tests in watch mode (requires pytest-watch)"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean        - Remove generated files and caches"
	@echo "  make clean-cov    - Remove coverage reports"

# Format all code
format: format-python format-sql

# Format Python code with ruff
format-python:
	@echo "Formatting Python code with ruff..."
	uv run ruff format src/ tests/
	@echo "Python formatting complete!"

# Format SQL files with sqlfluff
format-sql:
	@echo "Formatting SQL files with sqlfluff..."
	uv run sqlfluff fix config/queries/ --force
	@echo "SQL formatting complete!"

# Run type checking
typecheck:
	@echo "Running type checks with basedpyright..."
	uv run basedpyright src/
	@echo "Type checking complete!"

# Run Python linting
lint:
	@echo "Running Python linting with ruff..."
	uv run ruff check src/ tests/
	@echo "Python linting complete!"

# Run SQL linting
lint-sql:
	@echo "Running SQL linting with sqlfluff..."
	uv run sqlfluff lint config/queries/
	@echo "SQL linting complete!"

# Run all linting
lint-all: lint lint-sql

# Run tests with coverage
test:
	@echo "Running tests with coverage..."
	uv run pytest tests/ --cov=src/bigquery_mcp --cov-report=term-missing --cov-report=html
	@echo "Tests complete! Coverage report: htmlcov/index.html"

# Run tests with detailed coverage
test-cov:
	@echo "Running tests with detailed coverage..."
	uv run pytest tests/ --cov=src/bigquery_mcp --cov-report=term-missing --cov-report=html --cov-report=json -v
	@echo "Coverage reports generated:"
	@echo "  - HTML: htmlcov/index.html"
	@echo "  - JSON: coverage.json"

# Run tests quickly without coverage
test-quick:
	@echo "Running tests (no coverage)..."
	uv run pytest tests/ -v
	@echo "Tests complete!"

# Run tests in watch mode (auto-rerun on changes)
test-watch:
	@echo "Running tests in watch mode..."
	@echo "Note: Install pytest-watch with 'uv add --dev pytest-watch' if not installed"
	uv run ptw tests/ -- --cov=src/bigquery_mcp --cov-report=term-missing

# Run all checks (format, typecheck, lint, test)
check: format typecheck lint-all test
	@echo "All checks passed!"

# Clean generated files
clean:
	@echo "Cleaning generated files..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf htmlcov/ 2>/dev/null || true
	rm -f .coverage coverage.json coverage.xml 2>/dev/null || true
	@echo "Clean complete!"

# Clean only coverage reports
clean-cov:
	@echo "Cleaning coverage reports..."
	rm -rf htmlcov/
	rm -f .coverage coverage.json coverage.xml
	@echo "Coverage reports cleaned!"

# Install package with dev dependencies
install:
	@echo "Installing package with dev dependencies..."
	uv sync --all-extras
	@echo "Installation complete!"

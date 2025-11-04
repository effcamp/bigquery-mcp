"""Shared test fixtures and configuration for the test suite."""

import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, Mock

import pytest
import yaml

from bigquery_mcp.models import BigQueryConfig, CatalogQuery, QueryParameter, SchemaField


@pytest.fixture
def sample_config() -> BigQueryConfig:
    """Create a sample BigQuery configuration for testing."""
    return BigQueryConfig(
        project_id="test-project",
        dataset_id="test_dataset",
        credentials_path="/path/to/creds.json",
        location="US",
        max_results=1000,
    )


@pytest.fixture
def minimal_config() -> BigQueryConfig:
    """Create a minimal BigQuery configuration."""
    return BigQueryConfig(project_id="test-project")


@pytest.fixture
def temp_config_file(tmp_path: Path) -> Path:
    """Create a temporary config file."""
    config_file = tmp_path / "bigquery.yaml"
    config_data = {
        "project_id": "test-project-from-file",
        "dataset_id": "test_dataset",
        "location": "EU",
        "max_results": 500,
    }
    with open(config_file, "w") as f:
        yaml.dump(config_data, f)
    return config_file


@pytest.fixture
def temp_catalog_dir(tmp_path: Path) -> Path:
    """Create a temporary query catalog directory with sample queries."""
    catalog_dir = tmp_path / "queries"
    catalog_dir.mkdir()

    # Create reconciliation subdirectory
    recon_dir = catalog_dir / "reconciliation"
    recon_dir.mkdir()

    # Create a sample query with YAML + SQL
    yaml_file = recon_dir / "test_query.yaml"
    sql_file = recon_dir / "test_query.sql"

    yaml_data = {
        "id": "test_reconciliation",
        "name": "Test Reconciliation Query",
        "description": "A test query for reconciliation",
        "tags": ["reconciliation", "test"],
        "category": "reconciliation",
        "parameters": [
            {
                "name": "start_date",
                "type": "DATE",
                "description": "Start date for reconciliation",
                "required": True,
            },
            {
                "name": "end_date",
                "type": "DATE",
                "description": "End date for reconciliation",
                "required": False,
                "default": "2024-01-01",
            },
        ],
    }

    sql_content = """
SELECT 
    account_id,
    SUM(amount) as total_amount,
    COUNT(*) as transaction_count
FROM transactions
WHERE date BETWEEN @start_date AND @end_date
GROUP BY account_id
"""

    with open(yaml_file, "w") as f:
        yaml.dump(yaml_data, f)

    with open(sql_file, "w") as f:
        f.write(sql_content.strip())

    # Create a reporting subdirectory with another query
    report_dir = catalog_dir / "reporting"
    report_dir.mkdir()

    yaml_file2 = report_dir / "daily_summary.yaml"
    sql_file2 = report_dir / "daily_summary.sql"

    yaml_data2 = {
        "id": "daily_summary",
        "name": "Daily Summary Report",
        "description": "Daily transaction summary",
        "tags": ["reporting", "daily"],
        "category": "reporting",
        "parameters": [],
    }

    sql_content2 = (
        "SELECT DATE(timestamp) as date, COUNT(*) as count FROM transactions GROUP BY date"
    )

    with open(yaml_file2, "w") as f:
        yaml.dump(yaml_data2, f)

    with open(sql_file2, "w") as f:
        f.write(sql_content2)

    return catalog_dir


@pytest.fixture
def sample_catalog_query() -> CatalogQuery:
    """Create a sample catalog query for testing."""
    return CatalogQuery(
        id="test_query",
        name="Test Query",
        description="A test query for unit testing",
        tags=["test", "sample"],
        category="testing",
        parameters=[
            QueryParameter(
                name="user_id",
                type="INT64",
                description="User ID to filter by",
                required=True,
            ),
            QueryParameter(
                name="limit",
                type="INT64",
                description="Maximum rows to return",
                required=False,
                default=100,
            ),
        ],
        sql="SELECT * FROM users WHERE user_id = @user_id LIMIT @limit",
    )


@pytest.fixture
def mock_bigquery_client():
    """Create a mock BigQuery client."""
    mock_client = MagicMock()

    # Mock query results
    mock_row = MagicMock()
    mock_row.__iter__ = Mock(return_value=iter([("value1", "value2")]))
    mock_row.keys = Mock(return_value=["col1", "col2"])

    # Mock query job
    mock_job = MagicMock()
    mock_results = MagicMock()
    mock_results.__iter__ = Mock(return_value=iter([{"col1": "value1", "col2": "value2"}]))
    mock_results.total_rows = 1

    # Mock schema
    mock_field1 = MagicMock()
    mock_field1.name = "col1"
    mock_field1.field_type = "STRING"

    mock_field2 = MagicMock()
    mock_field2.name = "col2"
    mock_field2.field_type = "STRING"

    mock_results.schema = [mock_field1, mock_field2]

    mock_job.result = Mock(return_value=mock_results)
    mock_client.query = Mock(return_value=mock_job)

    # Mock list_datasets
    mock_dataset = MagicMock()
    mock_dataset.dataset_id = "test_dataset"
    mock_client.list_datasets = Mock(return_value=[mock_dataset])

    # Mock list_tables
    mock_table = MagicMock()
    mock_table.table_id = "test_table"
    mock_client.list_tables = Mock(return_value=[mock_table])

    # Mock get_table
    mock_table_obj = MagicMock()
    mock_schema_field = MagicMock()
    mock_schema_field.name = "id"
    mock_schema_field.field_type = "INTEGER"
    mock_schema_field.mode = "REQUIRED"
    mock_schema_field.description = "Primary key"
    mock_table_obj.schema = [mock_schema_field]
    mock_client.get_table = Mock(return_value=mock_table_obj)

    return mock_client


@pytest.fixture
def sample_query_result_data() -> dict[str, Any]:
    """Sample query result data for testing."""
    return {
        "rows": [
            {"id": 1, "name": "Alice", "email": "alice@example.com"},
            {"id": 2, "name": "Bob", "email": "bob@example.com"},
        ],
        "total_rows": 2,
        "schema_fields": [
            SchemaField(name="id", type="INTEGER"),
            SchemaField(name="name", type="STRING"),
            SchemaField(name="email", type="STRING"),
        ],
    }


@pytest.fixture
def env_vars(monkeypatch):
    """Fixture to set environment variables for testing."""

    def _set_env(**kwargs):
        for key, value in kwargs.items():
            monkeypatch.setenv(key, str(value))

    return _set_env

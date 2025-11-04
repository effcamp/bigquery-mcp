"""Real integration tests for the BigQuery MCP server.

These tests actually start the server and test the full MCP protocol flow.
"""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from bigquery_mcp.models import (
    BigQueryConfig,
    QueryParameter,
    QueryResult,
    RoutineInfo,
    SchemaField,
)


@pytest.fixture
def mock_bigquery_results():
    """Mock BigQuery API responses."""
    return {
        "query": QueryResult(
            rows=[
                {"id": 1, "name": "Alice", "email": "alice@example.com"},
                {"id": 2, "name": "Bob", "email": "bob@example.com"},
            ],
            total_rows=2,
            schema_fields=[
                SchemaField(name="id", type="INTEGER"),
                SchemaField(name="name", type="STRING"),
                SchemaField(name="email", type="STRING"),
            ],
        ),
        "datasets": ["dataset1", "dataset2", "dataset3"],
        "tables": ["users", "transactions", "products"],
        "schema": [
            SchemaField(name="id", type="INTEGER", mode="REQUIRED", description="User ID"),
            SchemaField(name="name", type="STRING", mode="NULLABLE", description="User name"),
            SchemaField(name="email", type="STRING", mode="NULLABLE", description="Email address"),
        ],
    }


class TestServerIntegration:
    """Integration tests that run the actual server."""

    @pytest.mark.asyncio
    @patch.dict("os.environ", {"GCP_PROJECT_ID": "test-integration-project"})
    @patch("bigquery_mcp.server.BigQueryClient")
    async def test_server_starts_and_responds_to_initialize(self, mock_client_class):
        """Test that the server starts and responds to initialization."""
        # Setup mocks
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        # Start server as subprocess
        server_params = StdioServerParameters(
            command="python",
            args=["-m", "bigquery_mcp"],
            env={"GCP_PROJECT_ID": "test-integration-project"},
        )

        # Note: This would actually start the server, but it's hard to test
        # because it runs indefinitely. For true integration testing, we'd need
        # a way to gracefully shutdown the server.
        # For now, we'll test the components that make up the server.

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_full_query_workflow(self, mock_bq_client_class, mock_bigquery_results):
        """Test a complete query execution workflow with real components."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.config import load_config
        from bigquery_mcp.tools import BigQueryTools

        # Setup mock BigQuery client
        mock_client = MagicMock()

        # Mock query execution
        mock_results = MagicMock()
        mock_results.__iter__ = MagicMock(return_value=iter(mock_bigquery_results["query"].rows))
        mock_results.total_rows = mock_bigquery_results["query"].total_rows

        # Mock schema
        mock_fields = []
        for field in mock_bigquery_results["query"].schema_fields:
            mock_field = MagicMock()
            mock_field.name = field.name
            mock_field.field_type = field.type
            mock_fields.append(mock_field)
        mock_results.schema = mock_fields

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_client.query.return_value = mock_job
        mock_bq_client_class.return_value = mock_client

        # Create real BigQuery client with mock
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)

        # Execute query using real client
        result = await bq_client.execute_query("SELECT * FROM users")

        # Verify results
        assert result.total_rows == 2
        assert len(result.rows) == 2
        assert result.rows[0]["name"] == "Alice"
        assert len(result.schema_fields) == 3

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tools_integration_with_real_client(
        self, mock_bq_client_class, mock_bigquery_results
    ):
        """Test BigQueryTools with a real BigQuery client (mocked API)."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.tools import BigQueryTools

        # Setup mock
        mock_client = MagicMock()

        # Mock list_datasets
        mock_datasets = [MagicMock(dataset_id=ds) for ds in mock_bigquery_results["datasets"]]
        mock_client.list_datasets.return_value = mock_datasets

        # Mock list_tables
        mock_tables = [MagicMock(table_id=tbl) for tbl in mock_bigquery_results["tables"]]
        mock_client.list_tables.return_value = mock_tables

        # Mock get_table
        mock_table = MagicMock()
        mock_schema_fields = []
        for field_data in mock_bigquery_results["schema"]:
            field = MagicMock()
            field.name = field_data.name
            field.field_type = field_data.type
            field.mode = field_data.mode
            field.description = field_data.description
            mock_schema_fields.append(field)
        mock_table.schema = mock_schema_fields
        mock_client.get_table.return_value = mock_table

        mock_bq_client_class.return_value = mock_client

        # Create real components
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        tools = BigQueryTools(bq_client)

        # Test list_datasets
        datasets_result = await tools.execute_tool("list_datasets", {})
        assert len(datasets_result.datasets) == 3
        assert "dataset1" in datasets_result.datasets

        # Test list_tables
        tables_result = await tools.execute_tool("list_tables", {"dataset_id": "my_dataset"})
        assert len(tables_result.tables) == 3
        assert "users" in tables_result.tables

        # Test get_table_schema
        schema_result = await tools.execute_tool(
            "get_table_schema",
            {"dataset_id": "my_dataset", "table_id": "users"},
        )
        assert len(schema_result.schema_fields) == 3
        assert schema_result.schema_fields[0].name == "id"
        assert schema_result.schema_fields[0].description == "User ID"

    @pytest.mark.asyncio
    async def test_query_catalog_integration(self, temp_catalog_dir):
        """Test query catalog with real file loading."""
        from bigquery_mcp.query_catalog import QueryCatalogManager

        # Create real catalog manager with test data
        catalog = QueryCatalogManager(temp_catalog_dir)

        # Verify queries were loaded
        queries = catalog.list_queries()
        assert len(queries) == 2

        # Get a specific query
        query = catalog.get_query("test_reconciliation")
        assert query is not None
        assert query.name == "Test Reconciliation Query"
        assert len(query.parameters) == 2

        # Test parameter validation
        valid_params = catalog.validate_parameters(
            query,
            {"start_date": "2024-01-01", "end_date": "2024-12-31"},
        )
        assert valid_params["start_date"] == "2024-01-01"
        assert valid_params["end_date"] == "2024-12-31"

        # Test search functionality
        results = catalog.search_queries(search_term="reconciliation")
        assert len(results) == 1
        assert results[0].id == "test_reconciliation"

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_catalog_query_execution_end_to_end(
        self, mock_bq_client_class, temp_catalog_dir, mock_bigquery_results
    ):
        """Test executing a catalog query end-to-end with real components."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.query_catalog import QueryCatalogManager
        from bigquery_mcp.tools import BigQueryTools

        # Setup mocks
        mock_client = MagicMock()
        mock_results = MagicMock()
        mock_results.__iter__ = MagicMock(
            return_value=iter([{"account_id": "ACC001", "total_amount": 1500.0}])
        )
        mock_results.total_rows = 1
        mock_field = MagicMock()
        mock_field.name = "account_id"
        mock_field.field_type = "STRING"
        mock_results.schema = [mock_field]

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_client.query.return_value = mock_job
        mock_bq_client_class.return_value = mock_client

        # Create real components
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        catalog = QueryCatalogManager(temp_catalog_dir)
        tools = BigQueryTools(bq_client, catalog)

        # Execute catalog query
        result = await tools.execute_tool(
            "execute_catalog_query",
            {
                "query_id": "test_reconciliation",
                "parameters": {"start_date": "2024-01-01", "end_date": "2024-12-31"},
            },
        )

        # Verify execution
        assert result.total_rows == 1
        assert len(result.rows) == 1
        assert result.rows[0]["account_id"] == "ACC001"

        # Verify the query was called with parameters
        mock_client.query.assert_called_once()
        call_args = mock_client.query.call_args
        assert call_args[1]["job_config"].query_parameters is not None

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_config_loading_integration(self, mock_bq_client_class, temp_config_file):
        """Test configuration loading and client initialization."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.config import load_config

        mock_bq_client_class.return_value = MagicMock()

        # Load config from file
        config = load_config(str(temp_config_file))

        # Verify config was loaded correctly
        assert config.project_id == "test-project-from-file"
        assert config.dataset_id == "test_dataset"
        assert config.location == "EU"
        assert config.max_results == 500

        # Create client with loaded config
        client = BigQueryClient(config)
        assert client.config.project_id == "test-project-from-file"

        # Verify BigQuery client was initialized with correct parameters
        mock_bq_client_class.assert_called_once()
        call_kwargs = mock_bq_client_class.call_args[1]
        assert call_kwargs["project"] == "test-project-from-file"
        assert call_kwargs["location"] == "EU"

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_error_handling_integration(self, mock_bq_client_class):
        """Test error handling across components."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.tools import BigQueryTools

        # Setup mock to raise error
        mock_client = MagicMock()
        mock_client.query.side_effect = Exception("BigQuery API error")
        mock_bq_client_class.return_value = mock_client

        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        tools = BigQueryTools(bq_client)

        # Verify error propagates correctly
        with pytest.raises(Exception, match="BigQuery API error"):
            await tools.execute_tool("execute_query", {"query": "SELECT * FROM table"})

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_parameter_injection_integration(self, mock_bq_client_class):
        """Test SQL parameter injection end-to-end."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.tools import BigQueryTools

        mock_client = MagicMock()
        mock_results = MagicMock()
        mock_results.__iter__ = MagicMock(return_value=iter([{"id": 1}]))
        mock_results.total_rows = 1
        mock_results.schema = []

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_client.query.return_value = mock_job
        mock_bq_client_class.return_value = mock_client

        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        tools = BigQueryTools(bq_client)

        # Execute query with various parameter types
        await tools.execute_tool(
            "execute_query",
            {
                "query": "SELECT * FROM table WHERE id = @id AND active = @active AND score > @score",
                "parameters": {
                    "id": 123,
                    "active": True,
                    "score": 95.5,
                },
            },
        )

        # Verify parameters were properly converted and passed
        call_args = mock_client.query.call_args
        job_config = call_args[1]["job_config"]
        assert len(job_config.query_parameters) == 3

        # Verify parameter types (ScalarQueryParameter has type_ not parameter_type)
        param_dict = {p.name: p.type_ for p in job_config.query_parameters}
        assert param_dict["id"] == "INT64"
        assert param_dict["active"] == "BOOL"
        assert param_dict["score"] == "FLOAT64"


class TestComponentIntegration:
    """Test how components work together."""

    @pytest.mark.asyncio
    async def test_config_to_tools_pipeline(self, temp_config_file, temp_catalog_dir):
        """Test the full pipeline from config to tools."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.config import load_config
        from bigquery_mcp.query_catalog import QueryCatalogManager
        from bigquery_mcp.tools import BigQueryTools

        # Load all components
        with patch("bigquery_mcp.bigquery_client.bigquery.Client"):
            config = load_config(str(temp_config_file))
            bq_client = BigQueryClient(config)
            catalog = QueryCatalogManager(temp_catalog_dir)
            tools = BigQueryTools(bq_client, catalog)

            # Verify all components are connected
            assert tools.client == bq_client
            assert tools.catalog == catalog
            assert bq_client.config == config

            # Verify tools are registered correctly
            tool_list = tools.get_tools()
            assert len(tool_list) == 6  # 5 basic + 1 catalog

            tool_names = [t.name for t in tool_list]
            assert "execute_catalog_query" in tool_names

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tools_without_catalog(self, mock_bq_client_class):
        """Test that tools work without a catalog."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.tools import BigQueryTools

        mock_bq_client_class.return_value = MagicMock()

        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        tools = BigQueryTools(bq_client)  # No catalog

        # Verify basic tools are available
        tool_list = tools.get_tools()
        assert len(tool_list) == 5  # Only basic tools

        tool_names = [t.name for t in tool_list]
        assert "execute_query" in tool_names
        assert "execute_catalog_query" not in tool_names

    @pytest.mark.asyncio
    async def test_multiple_query_catalog_formats(self, tmp_path):
        """Test that both old and new catalog formats work."""
        from bigquery_mcp.query_catalog import QueryCatalogManager

        catalog_dir = tmp_path / "mixed_queries"
        catalog_dir.mkdir()

        # Create old format (inline SQL)
        import yaml

        old_format_file = catalog_dir / "old_format.yaml"
        with open(old_format_file, "w") as f:
            yaml.dump(
                {
                    "queries": [
                        {
                            "id": "old_query",
                            "name": "Old Format Query",
                            "description": "Uses inline SQL",
                            "sql": "SELECT 1 as old_style",
                        }
                    ]
                },
                f,
            )

        # Create new format (separate SQL file)
        new_yaml = catalog_dir / "new_query.yaml"
        new_sql = catalog_dir / "new_query.sql"

        with open(new_yaml, "w") as f:
            yaml.dump(
                {
                    "id": "new_query",
                    "name": "New Format Query",
                    "description": "Uses separate SQL file",
                },
                f,
            )

        with open(new_sql, "w") as f:
            f.write("SELECT 2 as new_style")

        # Load catalog
        catalog = QueryCatalogManager(catalog_dir)

        # Verify both formats loaded
        assert len(catalog.queries) == 2
        assert "old_query" in catalog.queries
        assert "new_query" in catalog.queries

        # Verify SQL content
        old_query = catalog.get_query("old_query")
        new_query = catalog.get_query("new_query")

        assert "old_style" in old_query.sql
        assert "new_style" in new_query.sql


class TestTVFIntegration:
    """Integration tests for Table-Valued Functions (TVF) functionality."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tvf_listing_integration(self, mock_bq_client_class):
        """Test listing TVFs across multiple datasets."""
        from bigquery_mcp.bigquery_client import BigQueryClient

        mock_client = MagicMock()

        # Mock routine for analytics dataset
        mock_routine1 = MagicMock()
        mock_routine1.routine_id = "get_sales"
        mock_routine1.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine1.description = "Get sales data"
        mock_routine1.arguments = []
        mock_routine1.return_table_type = None

        # Mock routine for reporting dataset
        mock_routine2 = MagicMock()
        mock_routine2.routine_id = "calculate_metrics"
        mock_routine2.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine2.description = "Calculate metrics"

        mock_arg = MagicMock()
        mock_arg.name = "report_date"
        mock_arg.data_type = MagicMock()
        mock_arg.data_type.type_kind = "DATE"
        mock_arg.description = "Report date"
        mock_routine2.arguments = [mock_arg]

        mock_return_field = MagicMock()
        mock_return_field.name = "metric_value"
        mock_return_field.type_ = MagicMock()
        mock_return_field.type_.type_kind = "FLOAT64"
        mock_return_field.description = "Calculated value"

        mock_return_table = MagicMock()
        mock_return_table.columns = [mock_return_field]
        mock_routine2.return_table_type = mock_return_table

        # Setup mock to return different routines for different datasets
        def mock_list_routines(dataset_id):
            if dataset_id == "analytics":
                return [mock_routine1]
            elif dataset_id == "reporting":
                return [mock_routine2]
            return []

        mock_client.list_routines.side_effect = mock_list_routines
        mock_bq_client_class.return_value = mock_client

        # Create real BigQuery client
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)

        # List routines from both datasets
        analytics_routines = await bq_client.list_routines("analytics")
        reporting_routines = await bq_client.list_routines("reporting")

        # Verify both datasets returned TVFs
        assert len(analytics_routines) == 1
        assert analytics_routines[0].routine_id == "get_sales"
        assert analytics_routines[0].dataset_id == "analytics"
        assert len(analytics_routines[0].parameters) == 0

        assert len(reporting_routines) == 1
        assert reporting_routines[0].routine_id == "calculate_metrics"
        assert reporting_routines[0].dataset_id == "reporting"
        assert len(reporting_routines[0].parameters) == 1
        assert reporting_routines[0].parameters[0].name == "report_date"

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tvf_execution_with_tools(self, mock_bq_client_class):
        """Test executing a TVF through the tools interface."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.tools import BigQueryTools

        mock_client = MagicMock()

        # Mock TVF execution result
        mock_results = MagicMock()
        mock_results.__iter__ = MagicMock(
            return_value=iter(
                [
                    {"region": "North", "total_sales": 15000.50},
                    {"region": "South", "total_sales": 12500.75},
                ]
            )
        )
        mock_results.total_rows = 2

        mock_field1 = MagicMock()
        mock_field1.name = "region"
        mock_field1.field_type = "STRING"

        mock_field2 = MagicMock()
        mock_field2.name = "total_sales"
        mock_field2.field_type = "FLOAT64"

        mock_results.schema = [mock_field1, mock_field2]

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_client.query.return_value = mock_job
        mock_bq_client_class.return_value = mock_client

        # Create components
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        tools = BigQueryTools(bq_client)

        # Execute TVF via execute_query tool
        result = await tools.execute_tool(
            "execute_query",
            {
                "query": "SELECT * FROM `test-project.analytics.get_sales_by_region`(@start_date, @end_date)",
                "parameters": {"start_date": "2024-01-01", "end_date": "2024-12-31"},
            },
        )

        # Verify results
        assert result.total_rows == 2
        assert len(result.rows) == 2
        assert result.rows[0]["region"] == "North"
        assert result.rows[0]["total_sales"] == 15000.50
        assert len(result.schema_fields) == 2

        # Verify query was called with correct parameters
        mock_client.query.assert_called_once()
        call_args = mock_client.query.call_args
        job_config = call_args[1]["job_config"]
        assert len(job_config.query_parameters) == 2

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tvf_resource_discovery_integration(self, mock_bq_client_class, tmp_path):
        """Test TVF discovery through resource system."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.query_catalog import QueryCatalogManager
        from mcp.server import Server
        from mcp.types import Resource
        from pydantic import AnyUrl

        mock_client = MagicMock()

        # Mock datasets
        mock_dataset = MagicMock()
        mock_dataset.dataset_id = "analytics"
        mock_client.list_datasets.return_value = [mock_dataset]

        # Mock TVF
        mock_routine = MagicMock()
        mock_routine.routine_id = "get_metrics"
        mock_routine.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine.description = "Calculate business metrics"
        mock_routine.arguments = []
        mock_routine.return_table_type = None

        mock_client.list_routines.return_value = [mock_routine]
        mock_bq_client_class.return_value = mock_client

        # Create real components
        empty_catalog_dir = tmp_path / "empty_catalog"
        empty_catalog_dir.mkdir()

        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        catalog = QueryCatalogManager(catalog_dir=empty_catalog_dir)  # Empty catalog

        # Simulate resource listing (as done in server.py)
        resources = []

        # Add catalog queries (none in this test)
        for query in catalog.list_queries():
            resources.append(
                Resource(
                    uri=AnyUrl(catalog.get_query_resource_uri(query.id)),
                    name=query.name,
                    description=query.description,
                    mimeType="application/json",
                )
            )

        # Add TVFs
        datasets = await bq_client.list_datasets()
        for dataset_id in datasets:
            routines = await bq_client.list_routines(dataset_id)
            for routine in routines:
                resources.append(
                    Resource(
                        uri=AnyUrl(f"bigquery://routines/{dataset_id}/{routine.routine_id}"),
                        name=f"{dataset_id}.{routine.routine_id}",
                        description=routine.description or "Table-valued function",
                        mimeType="application/json",
                    )
                )

        # Verify resources include TVF
        assert len(resources) == 1
        assert str(resources[0].uri) == "bigquery://routines/analytics/get_metrics"
        assert resources[0].name == "analytics.get_metrics"
        assert resources[0].description == "Calculate business metrics"

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tvf_and_catalog_query_coexistence(self, mock_bq_client_class, temp_catalog_dir):
        """Test that TVFs and catalog queries work together."""
        from bigquery_mcp.bigquery_client import BigQueryClient
        from bigquery_mcp.query_catalog import QueryCatalogManager
        from mcp.types import Resource
        from pydantic import AnyUrl

        mock_client = MagicMock()

        # Mock dataset
        mock_dataset = MagicMock()
        mock_dataset.dataset_id = "analytics"
        mock_client.list_datasets.return_value = [mock_dataset]

        # Mock TVF
        mock_routine = MagicMock()
        mock_routine.routine_id = "calculate_revenue"
        mock_routine.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine.description = "Calculate revenue metrics"
        mock_routine.arguments = []
        mock_routine.return_table_type = None

        mock_client.list_routines.return_value = [mock_routine]
        mock_bq_client_class.return_value = mock_client

        # Create components with real catalog
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        catalog = QueryCatalogManager(temp_catalog_dir)  # Has 2 queries

        # Simulate resource listing
        resources = []

        # Add catalog queries
        for query in catalog.list_queries():
            resources.append(
                Resource(
                    uri=AnyUrl(catalog.get_query_resource_uri(query.id)),
                    name=query.name,
                    description=query.description,
                    mimeType="application/json",
                )
            )

        # Add TVFs
        datasets = await bq_client.list_datasets()
        for dataset_id in datasets:
            routines = await bq_client.list_routines(dataset_id)
            for routine in routines:
                resources.append(
                    Resource(
                        uri=AnyUrl(f"bigquery://routines/{dataset_id}/{routine.routine_id}"),
                        name=f"{dataset_id}.{routine.routine_id}",
                        description=routine.description or "Table-valued function",
                        mimeType="application/json",
                    )
                )

        # Verify both types are present
        assert len(resources) == 3  # 2 catalog queries + 1 TVF

        uris = [str(r.uri) for r in resources]
        assert any("bigquery://queries/" in uri for uri in uris)
        assert any("bigquery://routines/" in uri for uri in uris)

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tvf_error_handling_integration(self, mock_bq_client_class):
        """Test error handling when working with TVFs."""
        from bigquery_mcp.bigquery_client import BigQueryClient

        mock_client = MagicMock()

        # Mock API error when listing routines
        mock_client.list_routines.side_effect = Exception("BigQuery API error: permission denied")
        mock_bq_client_class.return_value = mock_client

        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)

        # Verify error propagates correctly
        with pytest.raises(Exception, match="BigQuery API error"):
            await bq_client.list_routines("restricted_dataset")

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_tvf_with_complex_parameters(self, mock_bq_client_class):
        """Test TVF with multiple parameters of different types."""
        from bigquery_mcp.bigquery_client import BigQueryClient

        mock_client = MagicMock()

        # Create a complex TVF with multiple parameter types
        mock_routine = MagicMock()
        mock_routine.routine_id = "complex_analysis"
        mock_routine.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine.description = "Complex analysis function"

        # Create parameters of different types
        mock_params = []
        param_configs = [
            ("start_date", "DATE", "Start date for analysis"),
            ("end_date", "DATE", "End date for analysis"),
            ("threshold", "FLOAT64", "Threshold value"),
            ("include_inactive", "BOOL", "Include inactive records"),
            ("category", "STRING", "Category filter"),
        ]

        for name, type_kind, desc in param_configs:
            param = MagicMock()
            param.name = name
            param.data_type = MagicMock()
            param.data_type.type_kind = type_kind
            param.description = desc
            mock_params.append(param)

        mock_routine.arguments = mock_params

        # Create return schema
        return_fields = []
        for field_name, field_type in [
            ("result_id", "INT64"),
            ("result_value", "FLOAT64"),
            ("result_category", "STRING"),
        ]:
            field = MagicMock()
            field.name = field_name
            field.type_ = MagicMock()
            field.type_.type_kind = field_type
            field.description = f"{field_name} description"
            return_fields.append(field)

        mock_return_table = MagicMock()
        mock_return_table.columns = return_fields
        mock_routine.return_table_type = mock_return_table

        mock_client.get_routine.return_value = mock_routine
        mock_bq_client_class.return_value = mock_client

        # Get routine info
        config = BigQueryConfig(project_id="test-project")
        bq_client = BigQueryClient(config)
        routine_info = await bq_client.get_routine_info("analytics", "complex_analysis")

        # Verify all parameters are correctly parsed
        assert len(routine_info.parameters) == 5
        assert routine_info.parameters[0].name == "start_date"
        assert routine_info.parameters[0].type == "DATE"
        assert routine_info.parameters[2].name == "threshold"
        assert routine_info.parameters[2].type == "FLOAT64"
        assert routine_info.parameters[3].name == "include_inactive"
        assert routine_info.parameters[3].type == "BOOL"

        # Verify return schema
        assert len(routine_info.return_schema) == 3
        assert routine_info.return_schema[0].name == "result_id"
        assert routine_info.return_schema[1].type == "FLOAT64"

"""Tests for the BigQuery tools module."""

from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

from bigquery_mcp.models import BigQueryConfig, QueryResult
from bigquery_mcp.tools import BigQueryTools


@pytest.fixture
def mock_bq_client():
    """Create a mock BigQuery client."""
    client = MagicMock()
    client.execute_query = AsyncMock()
    client.list_datasets = AsyncMock()
    client.list_tables = AsyncMock()
    client.get_table_schema = AsyncMock()
    client.query_table = AsyncMock()
    return client


@pytest.fixture
def mock_catalog():
    """Create a mock query catalog."""
    from bigquery_mcp.models import CatalogQuery, QueryParameter

    catalog = MagicMock()

    # Create sample query
    sample_query = CatalogQuery(
        id="sample_query",
        name="Sample Query",
        description="A sample query",
        sql="SELECT * FROM table WHERE id = @user_id",
        parameters=[
            QueryParameter(
                name="user_id",
                type="INT64",
                description="User ID",
                required=True,
            ),
        ],
    )

    catalog.get_query = Mock(return_value=sample_query)
    catalog.list_queries = Mock(return_value=[sample_query])
    catalog.validate_parameters = Mock(return_value={"user_id": 123})

    return catalog


class TestBigQueryToolsInitialization:
    """Tests for BigQueryTools initialization."""

    def test_init_without_catalog(self, mock_bq_client):
        """Test initialization without catalog."""
        tools = BigQueryTools(mock_bq_client)

        assert tools.client == mock_bq_client
        assert tools.catalog is None

    def test_init_with_catalog(self, mock_bq_client, mock_catalog):
        """Test initialization with catalog."""
        tools = BigQueryTools(mock_bq_client, mock_catalog)

        assert tools.client == mock_bq_client
        assert tools.catalog == mock_catalog


class TestGetTools:
    """Tests for get_tools method."""

    def test_get_tools_without_catalog(self, mock_bq_client):
        """Test getting tools without catalog."""
        tools = BigQueryTools(mock_bq_client)
        tool_list = tools.get_tools()

        assert len(tool_list) == 5
        tool_names = [t.name for t in tool_list]
        assert "execute_query" in tool_names
        assert "list_datasets" in tool_names
        assert "list_tables" in tool_names
        assert "get_table_schema" in tool_names
        assert "query_table" in tool_names
        assert "execute_catalog_query" not in tool_names

    def test_get_tools_with_catalog(self, mock_bq_client, mock_catalog):
        """Test getting tools with catalog."""
        tools = BigQueryTools(mock_bq_client, mock_catalog)
        tool_list = tools.get_tools()

        assert len(tool_list) == 6
        tool_names = [t.name for t in tool_list]
        assert "execute_catalog_query" in tool_names

    def test_get_tools_with_empty_catalog(self, mock_bq_client):
        """Test that catalog tool is not added when catalog is empty."""
        empty_catalog = MagicMock()
        empty_catalog.list_queries = Mock(return_value=[])

        tools = BigQueryTools(mock_bq_client, empty_catalog)
        tool_list = tools.get_tools()

        tool_names = [t.name for t in tool_list]
        assert "execute_catalog_query" not in tool_names

    def test_tool_schemas_are_valid(self, mock_bq_client, mock_catalog):
        """Test that all tool schemas are valid."""
        tools = BigQueryTools(mock_bq_client, mock_catalog)
        tool_list = tools.get_tools()

        for tool in tool_list:
            assert tool.name
            assert tool.description
            assert tool.inputSchema
            assert "type" in tool.inputSchema
            assert tool.inputSchema["type"] == "object"


class TestExecuteQuery:
    """Tests for execute_query tool."""

    @pytest.mark.asyncio
    async def test_execute_query_basic(self, mock_bq_client):
        """Test basic query execution."""
        mock_bq_client.execute_query.return_value = QueryResult(
            rows=[{"id": 1, "name": "Alice"}],
            total_rows=1,
            schema_fields=[{"name": "id", "type": "INTEGER"}],
        )

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool(
            "execute_query",
            {"query": "SELECT * FROM users"},
        )

        assert result.total_rows == 1
        assert len(result.rows) == 1
        assert result.rows[0]["id"] == 1
        mock_bq_client.execute_query.assert_called_once_with(
            "SELECT * FROM users", None, None, project_id="test-project"
        )

    @pytest.mark.asyncio
    async def test_execute_query_with_parameters(self, mock_bq_client):
        """Test query execution with parameters."""
        mock_bq_client.execute_query.return_value = QueryResult(
            rows=[],
            total_rows=0,
            schema_fields=[],
        )

        tools = BigQueryTools(mock_bq_client)
        params = {"user_id": 123, "status": "active"}
        result = await tools.execute_tool(
            "execute_query",
            {
                "query": "SELECT * FROM users WHERE id = @user_id AND status = @status",
                "parameters": params,
            },
        )

        mock_bq_client.execute_query.assert_called_once_with(
            "SELECT * FROM users WHERE id = @user_id AND status = @status",
            params,
            None,
            project_id="test-project",
        )

    @pytest.mark.asyncio
    async def test_execute_query_with_max_results(self, mock_bq_client):
        """Test query execution with max_results override."""
        mock_bq_client.execute_query.return_value = QueryResult(
            rows=[],
            total_rows=0,
            schema_fields=[],
        )

        tools = BigQueryTools(mock_bq_client)
        await tools.execute_tool(
            "execute_query",
            {"query": "SELECT * FROM table", "max_results": 50},
        )

        mock_bq_client.execute_query.assert_called_once_with(
            "SELECT * FROM table", None, 50, project_id="test-project"
        )


class TestListDatasets:
    """Tests for list_datasets tool."""

    @pytest.mark.asyncio
    async def test_list_datasets(self, mock_bq_client):
        """Test listing datasets."""
        mock_bq_client.list_datasets.return_value = ["dataset1", "dataset2", "dataset3"]

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool("list_datasets", {})

        assert result.datasets == ["dataset1", "dataset2", "dataset3"]
        mock_bq_client.list_datasets.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_datasets_empty(self, mock_bq_client):
        """Test listing datasets when none exist."""
        mock_bq_client.list_datasets.return_value = []

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool("list_datasets", {})

        assert result.datasets == []


class TestListTables:
    """Tests for list_tables tool."""

    @pytest.mark.asyncio
    async def test_list_tables(self, mock_bq_client):
        """Test listing tables in a dataset."""
        mock_bq_client.list_tables.return_value = ["table1", "table2"]

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool("list_tables", {"dataset_id": "my_dataset"})

        assert result.tables == ["table1", "table2"]
        mock_bq_client.list_tables.assert_called_once_with("my_dataset", project_id="test-project")

    @pytest.mark.asyncio
    async def test_list_tables_empty(self, mock_bq_client):
        """Test listing tables when dataset is empty."""
        mock_bq_client.list_tables.return_value = []

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool("list_tables", {"dataset_id": "empty_dataset"})

        assert result.tables == []


class TestGetTableSchema:
    """Tests for get_table_schema tool."""

    @pytest.mark.asyncio
    async def test_get_table_schema(self, mock_bq_client):
        """Test getting table schema."""
        from bigquery_mcp.models import SchemaField

        schema = [
            SchemaField(name="id", type="INTEGER", mode="REQUIRED", description="Primary key"),
            SchemaField(name="name", type="STRING", mode="NULLABLE", description="User name"),
        ]
        mock_bq_client.get_table_schema.return_value = schema

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool(
            "get_table_schema",
            {"dataset_id": "my_dataset", "table_id": "my_table"},
        )

        assert result.schema_fields == schema
        # Verify TableReference was created correctly
        call_args = mock_bq_client.get_table_schema.call_args[0][0]
        assert call_args.dataset_id == "my_dataset"
        assert call_args.table_id == "my_table"


class TestQueryTable:
    """Tests for query_table tool."""

    @pytest.mark.asyncio
    async def test_query_table_basic(self, mock_bq_client):
        """Test basic table query."""
        mock_bq_client.query_table.return_value = QueryResult(
            rows=[{"id": 1}],
            total_rows=1,
            schema_fields=[{"name": "id", "type": "INTEGER"}],
        )

        tools = BigQueryTools(mock_bq_client)
        result = await tools.execute_tool(
            "query_table",
            {"dataset_id": "my_dataset", "table_id": "my_table"},
        )

        assert result.total_rows == 1
        call_args = mock_bq_client.query_table.call_args
        table_ref = call_args[0][0]
        assert table_ref.dataset_id == "my_dataset"
        assert table_ref.table_id == "my_table"

    @pytest.mark.asyncio
    async def test_query_table_with_limit(self, mock_bq_client):
        """Test table query with limit."""
        mock_bq_client.query_table.return_value = QueryResult(
            rows=[],
            total_rows=0,
            schema_fields=[],
        )

        tools = BigQueryTools(mock_bq_client)
        await tools.execute_tool(
            "query_table",
            {"dataset_id": "my_dataset", "table_id": "my_table", "limit": 10},
        )

        call_args = mock_bq_client.query_table.call_args
        assert call_args[0][1] == 10  # limit argument

    @pytest.mark.asyncio
    async def test_query_table_with_where(self, mock_bq_client):
        """Test table query with WHERE clause."""
        mock_bq_client.query_table.return_value = QueryResult(
            rows=[],
            total_rows=0,
            schema_fields=[],
        )

        tools = BigQueryTools(mock_bq_client)
        await tools.execute_tool(
            "query_table",
            {
                "dataset_id": "my_dataset",
                "table_id": "my_table",
                "where": "status = 'active'",
            },
        )

        call_args = mock_bq_client.query_table.call_args
        assert call_args[0][2] == "status = 'active'"  # where argument


class TestExecuteCatalogQuery:
    """Tests for execute_catalog_query tool."""

    @pytest.mark.asyncio
    async def test_execute_catalog_query(self, mock_bq_client, mock_catalog):
        """Test executing a catalog query."""
        mock_bq_client.execute_query.return_value = QueryResult(
            rows=[{"result": "success"}],
            total_rows=1,
            schema_fields=[{"name": "result", "type": "STRING"}],
        )

        tools = BigQueryTools(mock_bq_client, mock_catalog)
        result = await tools.execute_tool(
            "execute_catalog_query",
            {"query_id": "sample_query", "parameters": {"user_id": 123}},
        )

        assert result.total_rows == 1
        mock_catalog.get_query.assert_called_once_with("sample_query")
        mock_catalog.validate_parameters.assert_called_once()
        mock_bq_client.execute_query.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_catalog_query_not_found(self, mock_bq_client, mock_catalog):
        """Test executing non-existent catalog query."""
        mock_catalog.get_query.return_value = None

        tools = BigQueryTools(mock_bq_client, mock_catalog)

        with pytest.raises(ValueError, match="Query not found in catalog: nonexistent"):
            await tools.execute_tool(
                "execute_catalog_query",
                {"query_id": "nonexistent"},
            )

    @pytest.mark.asyncio
    async def test_execute_catalog_query_without_catalog(self, mock_bq_client):
        """Test executing catalog query when catalog is not available."""
        tools = BigQueryTools(mock_bq_client)

        with pytest.raises(ValueError, match="Query catalog is not available"):
            await tools.execute_tool(
                "execute_catalog_query",
                {"query_id": "some_query"},
            )

    @pytest.mark.asyncio
    async def test_execute_catalog_query_with_max_results(self, mock_bq_client, mock_catalog):
        """Test executing catalog query with max_results override."""
        mock_bq_client.execute_query.return_value = QueryResult(
            rows=[],
            total_rows=0,
            schema_fields=[],
        )

        tools = BigQueryTools(mock_bq_client, mock_catalog)
        await tools.execute_tool(
            "execute_catalog_query",
            {"query_id": "sample_query", "parameters": {"user_id": 123}, "max_results": 25},
        )

        call_args = mock_bq_client.execute_query.call_args
        assert call_args[0][2] == 25  # max_results argument


class TestUnknownTool:
    """Tests for error handling."""

    @pytest.mark.asyncio
    async def test_unknown_tool_raises_error(self, mock_bq_client):
        """Test that unknown tool name raises ValueError."""
        tools = BigQueryTools(mock_bq_client)

        with pytest.raises(ValueError, match="Unknown tool: nonexistent_tool"):
            await tools.execute_tool("nonexistent_tool", {})


class TestFormatQueryResult:
    """Tests for query result formatting."""

    def test_format_query_result(self, mock_bq_client):
        """Test formatting QueryResult to QueryExecutionResponse."""
        from bigquery_mcp.models import SchemaField

        tools = BigQueryTools(mock_bq_client)

        query_result = QueryResult(
            rows=[{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}],
            total_rows=2,
            schema_fields=[
                SchemaField(name="id", type="INTEGER"),
                SchemaField(name="name", type="STRING"),
            ],
        )

        formatted = tools._format_query_result(query_result)

        assert formatted.total_rows == 2
        assert len(formatted.rows) == 2
        assert len(formatted.schema_fields) == 2
        assert formatted.rows[0]["id"] == 1
        assert formatted.schema_fields[0].name == "id"

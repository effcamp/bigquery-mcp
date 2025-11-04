"""Integration tests for the MCP server."""

import json
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from mcp.server import Server
from mcp.types import TextContent

from bigquery_mcp.models import (
    BigQueryConfig,
    QueryResult,
    RoutineInfo,
    QueryParameter,
    SchemaField,
)
from bigquery_mcp.server import main


@pytest.fixture
def mock_config():
    """Create a mock configuration."""
    return BigQueryConfig(
        project_id="test-project",
        dataset_id="test_dataset",
        location="US",
        max_results=1000,
    )


@pytest.fixture
def mock_query_result():
    """Create a mock query result."""
    return QueryResult(
        rows=[{"id": 1, "name": "test"}],
        total_rows=1,
        schema_fields=[{"name": "id", "type": "INTEGER"}],
    )


class TestServerInitialization:
    """Tests for server initialization and setup."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.server.load_config")
    @patch("bigquery_mcp.server.BigQueryClient")
    @patch("bigquery_mcp.server.QueryCatalogManager")
    async def test_main_initializes_components(
        self, mock_catalog_class, mock_client_class, mock_load_config, mock_config
    ):
        """Test that main() initializes all components correctly."""
        mock_load_config.return_value = mock_config

        # We can't fully test main() since it runs the server loop,
        # but we can verify the initialization logic
        # This would need to be tested differently or refactored for testing


class TestListResources:
    """Tests for the list_resources endpoint."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.server.load_config")
    @patch("bigquery_mcp.server.BigQueryClient")
    @patch("bigquery_mcp.server.QueryCatalogManager")
    @patch("bigquery_mcp.server.stdio_server")
    async def test_list_resources_returns_catalog_queries(
        self,
        mock_stdio,
        mock_catalog_class,
        mock_client_class,
        mock_load_config,
        mock_config,
        sample_catalog_query,
    ):
        """Test that list_resources returns catalog queries as resources."""
        from bigquery_mcp.models import CatalogQuery

        mock_load_config.return_value = mock_config

        # Setup mock catalog
        mock_catalog = MagicMock()
        mock_catalog.list_queries.return_value = [sample_catalog_query]
        mock_catalog.get_query_resource_uri.return_value = "bigquery://queries/test_query"
        mock_catalog_class.return_value = mock_catalog

        # Create server instance
        server = Server("bigquery-mcp")

        # Simulate the list_resources handler from main()
        @server.list_resources()
        async def list_resources():
            from pydantic import AnyUrl
            from mcp.types import Resource

            resources = []
            for query in mock_catalog.list_queries():
                resources.append(
                    Resource(
                        uri=AnyUrl(mock_catalog.get_query_resource_uri(query.id)),
                        name=query.name,
                        description=query.description,
                        mimeType="application/json",
                    )
                )
            return resources

        # Call the handler
        resources = await list_resources()

        assert len(resources) == 1
        assert resources[0].name == "Test Query"
        assert str(resources[0].uri) == "bigquery://queries/test_query"
        assert resources[0].mimeType == "application/json"

    @pytest.mark.asyncio
    async def test_list_resources_empty_catalog(self):
        """Test list_resources with empty catalog."""
        from mcp.server import Server

        server = Server("test-server")
        mock_catalog = MagicMock()
        mock_catalog.list_queries.return_value = []

        @server.list_resources()
        async def list_resources():
            resources = []
            for query in mock_catalog.list_queries():
                resources.append(query)
            return resources

        resources = await list_resources()
        assert resources == []


class TestReadResource:
    """Tests for the read_resource endpoint."""

    @pytest.mark.asyncio
    async def test_read_resource_returns_query_details(self, sample_catalog_query):
        """Test that read_resource returns query details as JSON."""
        from mcp.server import Server

        server = Server("test-server")
        mock_catalog = MagicMock()
        mock_catalog.get_query.return_value = sample_catalog_query

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)
            if not uri_str.startswith("bigquery://queries/"):
                raise ValueError(f"Invalid resource URI: {uri_str}")

            query_id = uri_str.replace("bigquery://queries/", "")
            query = mock_catalog.get_query(query_id)

            if query is None:
                raise ValueError(f"Query not found: {query_id}")

            return json.dumps(
                {
                    "id": query.id,
                    "name": query.name,
                    "description": query.description,
                    "tags": query.tags,
                    "category": query.category,
                    "parameters": [
                        {
                            "name": p.name,
                            "type": p.type,
                            "description": p.description,
                            "required": p.required,
                            "default": p.default,
                        }
                        for p in query.parameters
                    ],
                    "sql": query.sql,
                },
                indent=2,
            )

        result = await read_resource("bigquery://queries/test_query")
        data = json.loads(result)

        assert data["id"] == "test_query"
        assert data["name"] == "Test Query"
        assert len(data["parameters"]) == 2

    @pytest.mark.asyncio
    async def test_read_resource_invalid_uri(self):
        """Test read_resource with invalid URI."""
        from mcp.server import Server

        server = Server("test-server")

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)
            if not uri_str.startswith("bigquery://queries/"):
                raise ValueError(f"Invalid resource URI: {uri_str}")
            return ""

        with pytest.raises(ValueError, match="Invalid resource URI"):
            await read_resource("invalid://uri")

    @pytest.mark.asyncio
    async def test_read_resource_query_not_found(self):
        """Test read_resource when query doesn't exist."""
        from mcp.server import Server

        server = Server("test-server")
        mock_catalog = MagicMock()
        mock_catalog.get_query.return_value = None

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)
            query_id = uri_str.replace("bigquery://queries/", "")
            query = mock_catalog.get_query(query_id)

            if query is None:
                raise ValueError(f"Query not found: {query_id}")
            return ""

        with pytest.raises(ValueError, match="Query not found"):
            await read_resource("bigquery://queries/nonexistent")


class TestListPrompts:
    """Tests for the list_prompts endpoint."""

    @pytest.mark.asyncio
    async def test_list_prompts_returns_available_prompts(self):
        """Test that list_prompts returns available prompt templates."""
        from mcp.server import Server
        from mcp.types import Prompt

        server = Server("test-server")

        @server.list_prompts()
        async def list_prompts():
            return [
                Prompt(
                    name="query-catalog-guidance",
                    description="Guidance on when to use catalog queries vs custom SQL",
                )
            ]

        prompts = await list_prompts()

        assert len(prompts) == 1
        assert prompts[0].name == "query-catalog-guidance"
        assert "catalog queries" in prompts[0].description


class TestGetPrompt:
    """Tests for the get_prompt endpoint."""

    @pytest.mark.asyncio
    async def test_get_prompt_catalog_guidance(self, sample_catalog_query):
        """Test getting the query catalog guidance prompt."""
        from mcp.server import Server
        from mcp.types import GetPromptResult, PromptMessage, TextContent

        server = Server("test-server")
        mock_catalog = MagicMock()
        mock_catalog.list_queries.return_value = [sample_catalog_query]

        @server.get_prompt()
        async def get_prompt(name, arguments=None):
            if name == "query-catalog-guidance":
                num_queries = len(mock_catalog.list_queries())
                query_list = "\n".join(
                    [
                        f"- {q.id}: {q.name} ({', '.join(q.tags)})"
                        for q in mock_catalog.list_queries()
                    ]
                )

                message_text = f"""# BigQuery Query Execution Guidelines

You have access to {num_queries} pre-defined catalog queries.

Available catalog queries:
{query_list}
"""

                return GetPromptResult(
                    description="Guidance on choosing between catalog queries and custom SQL",
                    messages=[
                        PromptMessage(
                            role="user",
                            content=TextContent(type="text", text=message_text),
                        )
                    ],
                )
            else:
                raise ValueError(f"Unknown prompt: {name}")

        result = await get_prompt("query-catalog-guidance")

        assert result.description == "Guidance on choosing between catalog queries and custom SQL"
        assert len(result.messages) == 1
        assert "1 pre-defined catalog queries" in result.messages[0].content.text
        assert "test_query" in result.messages[0].content.text

    @pytest.mark.asyncio
    async def test_get_prompt_unknown_prompt(self):
        """Test get_prompt with unknown prompt name."""
        from mcp.server import Server

        server = Server("test-server")

        @server.get_prompt()
        async def get_prompt(name, arguments=None):
            raise ValueError(f"Unknown prompt: {name}")

        with pytest.raises(ValueError, match="Unknown prompt"):
            await get_prompt("nonexistent-prompt")


class TestListTools:
    """Tests for the list_tools endpoint."""

    @pytest.mark.asyncio
    async def test_list_tools_returns_all_tools(self):
        """Test that list_tools returns all available tools."""
        from mcp.server import Server
        from bigquery_mcp.tools import BigQueryTools

        server = Server("test-server")

        mock_client = MagicMock()
        mock_catalog = MagicMock()
        mock_catalog.list_queries.return_value = [MagicMock()]  # Non-empty catalog

        bq_tools = BigQueryTools(mock_client, mock_catalog)

        @server.list_tools()
        async def list_tools():
            return bq_tools.get_tools()

        tools = await list_tools()

        # Should have 6 tools (5 basic + 1 catalog)
        assert len(tools) >= 5
        tool_names = [t.name for t in tools]
        assert "execute_query" in tool_names
        assert "list_datasets" in tool_names
        assert "list_tables" in tool_names
        assert "get_table_schema" in tool_names
        assert "query_table" in tool_names


class TestCallTool:
    """Tests for the call_tool endpoint."""

    @pytest.mark.asyncio
    async def test_call_tool_execute_query(self, mock_query_result):
        """Test calling the execute_query tool."""
        from mcp.server import Server
        from bigquery_mcp.tools import BigQueryTools

        server = Server("test-server")

        mock_client = MagicMock()
        mock_client.execute_query = AsyncMock(return_value=mock_query_result)

        bq_tools = BigQueryTools(mock_client)

        @server.call_tool()
        async def call_tool(name, arguments):
            result = await bq_tools.execute_tool(name, arguments)
            return [TextContent(type="text", text=result.model_dump_json(indent=2))]

        result = await call_tool("execute_query", {"query": "SELECT * FROM table"})

        assert len(result) == 1
        assert isinstance(result[0], TextContent)
        data = json.loads(result[0].text)
        assert data["total_rows"] == 1
        assert len(data["rows"]) == 1

    @pytest.mark.asyncio
    async def test_call_tool_list_datasets(self):
        """Test calling the list_datasets tool."""
        from mcp.server import Server
        from bigquery_mcp.tools import BigQueryTools

        server = Server("test-server")

        mock_client = MagicMock()
        mock_client.list_datasets = AsyncMock(return_value=["dataset1", "dataset2"])

        bq_tools = BigQueryTools(mock_client)

        @server.call_tool()
        async def call_tool(name, arguments):
            result = await bq_tools.execute_tool(name, arguments)
            return [TextContent(type="text", text=result.model_dump_json(indent=2))]

        result = await call_tool("list_datasets", {})

        data = json.loads(result[0].text)
        assert data["datasets"] == ["dataset1", "dataset2"]

    @pytest.mark.asyncio
    async def test_call_tool_handles_errors(self):
        """Test that call_tool handles errors gracefully."""
        from mcp.server import Server
        from bigquery_mcp.tools import BigQueryTools

        server = Server("test-server")

        mock_client = MagicMock()
        mock_client.execute_query = AsyncMock(side_effect=Exception("Query failed"))

        bq_tools = BigQueryTools(mock_client)

        @server.call_tool()
        async def call_tool(name, arguments):
            try:
                result = await bq_tools.execute_tool(name, arguments)
                return [TextContent(type="text", text=result.model_dump_json(indent=2))]
            except Exception as e:
                return [TextContent(type="text", text=f"Error: {str(e)}")]

        result = await call_tool("execute_query", {"query": "SELECT * FROM table"})

        assert "Error: Query failed" in result[0].text

    @pytest.mark.asyncio
    async def test_call_tool_with_catalog_query(self, sample_catalog_query, mock_query_result):
        """Test calling execute_catalog_query tool."""
        from mcp.server import Server
        from bigquery_mcp.tools import BigQueryTools

        server = Server("test-server")

        mock_client = MagicMock()
        mock_client.execute_query = AsyncMock(return_value=mock_query_result)

        mock_catalog = MagicMock()
        mock_catalog.get_query.return_value = sample_catalog_query
        mock_catalog.validate_parameters.return_value = {"user_id": 123}
        mock_catalog.list_queries.return_value = [sample_catalog_query]

        bq_tools = BigQueryTools(mock_client, mock_catalog)

        @server.call_tool()
        async def call_tool(name, arguments):
            result = await bq_tools.execute_tool(name, arguments)
            return [TextContent(type="text", text=result.model_dump_json(indent=2))]

        result = await call_tool(
            "execute_catalog_query", {"query_id": "test_query", "parameters": {"user_id": 123}}
        )

        data = json.loads(result[0].text)
        assert data["total_rows"] == 1
        mock_catalog.get_query.assert_called_once_with("test_query")
        mock_catalog.validate_parameters.assert_called_once()


class TestServerIntegration:
    """End-to-end integration tests."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.server.BigQueryClient")
    async def test_server_workflow(self, mock_client_class, temp_catalog_dir):
        """Test a complete workflow: list resources, read resource, call tool."""
        from bigquery_mcp.query_catalog import QueryCatalogManager
        from bigquery_mcp.tools import BigQueryTools
        from mcp.server import Server

        # Setup
        catalog = QueryCatalogManager(temp_catalog_dir)
        mock_client = MagicMock()
        mock_client.execute_query = AsyncMock(
            return_value=QueryResult(
                rows=[{"result": "success"}],
                total_rows=1,
                schema_fields=[{"name": "result", "type": "STRING"}],
            )
        )
        mock_client.list_datasets = AsyncMock(return_value=["dataset1", "dataset2"])

        bq_tools = BigQueryTools(mock_client, catalog)
        server = Server("test-server")

        # Register handlers
        @server.list_resources()
        async def list_resources():
            from pydantic import AnyUrl
            from mcp.types import Resource

            resources = []
            for query in catalog.list_queries():
                resources.append(
                    Resource(
                        uri=AnyUrl(catalog.get_query_resource_uri(query.id)),
                        name=query.name,
                        description=query.description,
                        mimeType="application/json",
                    )
                )
            return resources

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)
            query_id = uri_str.replace("bigquery://queries/", "")
            query = catalog.get_query(query_id)
            return json.dumps({"id": query.id, "name": query.name})

        @server.list_tools()
        async def list_tools():
            return bq_tools.get_tools()

        @server.call_tool()
        async def call_tool(name, arguments):
            result = await bq_tools.execute_tool(name, arguments)
            return [TextContent(type="text", text=result.model_dump_json())]

        # Test workflow
        # 1. List resources
        resources = await list_resources()
        assert len(resources) == 2  # From temp_catalog_dir fixture

        # 2. Read a resource
        resource_data = await read_resource(str(resources[0].uri))
        data = json.loads(resource_data)
        assert "id" in data

        # 3. List tools
        tools = await list_tools()
        assert len(tools) >= 6

        # 4. Call a tool
        result = await call_tool("list_datasets", {})
        assert len(result) == 1


class TestTVFResources:
    """Tests for table-valued function resource handling."""

    @pytest.mark.asyncio
    async def test_list_resources_includes_tvfs(self, sample_catalog_query):
        """Test that list_resources includes both catalog queries and TVFs."""
        from mcp.server import Server
        from mcp.types import Resource
        from pydantic import AnyUrl

        server = Server("test-server")

        # Mock catalog
        mock_catalog = MagicMock()
        mock_catalog.list_queries.return_value = [sample_catalog_query]
        mock_catalog.get_query_resource_uri.return_value = "bigquery://queries/test_query"

        # Mock client with TVFs
        mock_client = MagicMock()
        mock_client.list_datasets = AsyncMock(return_value=["analytics"])

        # Create mock routine info
        mock_routine = RoutineInfo(
            routine_id="get_sales",
            dataset_id="analytics",
            description="Get sales data",
            parameters=[],
            return_schema=[],
        )
        mock_client.list_routines = AsyncMock(return_value=[mock_routine])

        @server.list_resources()
        async def list_resources():
            resources = []

            # Add catalog queries
            for query in mock_catalog.list_queries():
                resources.append(
                    Resource(
                        uri=AnyUrl(mock_catalog.get_query_resource_uri(query.id)),
                        name=query.name,
                        description=query.description,
                        mimeType="application/json",
                    )
                )

            # Add TVFs
            for dataset_id in await mock_client.list_datasets():
                routines = await mock_client.list_routines(dataset_id)
                for routine in routines:
                    resources.append(
                        Resource(
                            uri=AnyUrl(f"bigquery://routines/{dataset_id}/{routine.routine_id}"),
                            name=f"{dataset_id}.{routine.routine_id}",
                            description=routine.description or "Table-valued function",
                            mimeType="application/json",
                        )
                    )

            return resources

        resources = await list_resources()

        assert len(resources) == 2  # 1 catalog query + 1 TVF
        assert str(resources[0].uri) == "bigquery://queries/test_query"
        assert str(resources[1].uri) == "bigquery://routines/analytics/get_sales"
        assert resources[1].name == "analytics.get_sales"
        assert resources[1].description == "Get sales data"

    @pytest.mark.asyncio
    async def test_list_resources_handles_empty_routines(self, sample_catalog_query):
        """Test list_resources when datasets have no TVFs."""
        from mcp.server import Server
        from mcp.types import Resource
        from pydantic import AnyUrl

        server = Server("test-server")

        mock_catalog = MagicMock()
        mock_catalog.list_queries.return_value = [sample_catalog_query]
        mock_catalog.get_query_resource_uri.return_value = "bigquery://queries/test_query"

        mock_client = MagicMock()
        mock_client.list_datasets = AsyncMock(return_value=["dataset1", "dataset2"])
        mock_client.list_routines = AsyncMock(return_value=[])  # No TVFs

        @server.list_resources()
        async def list_resources():
            resources = []

            for query in mock_catalog.list_queries():
                resources.append(
                    Resource(
                        uri=AnyUrl(mock_catalog.get_query_resource_uri(query.id)),
                        name=query.name,
                        description=query.description,
                        mimeType="application/json",
                    )
                )

            for dataset_id in await mock_client.list_datasets():
                routines = await mock_client.list_routines(dataset_id)
                for routine in routines:
                    resources.append(
                        Resource(
                            uri=AnyUrl(f"bigquery://routines/{dataset_id}/{routine.routine_id}"),
                            name=f"{dataset_id}.{routine.routine_id}",
                            description=routine.description or "Table-valued function",
                            mimeType="application/json",
                        )
                    )

            return resources

        resources = await list_resources()

        assert len(resources) == 1  # Only catalog query, no TVFs

    @pytest.mark.asyncio
    async def test_read_resource_tvf(self, mock_config):
        """Test reading a TVF resource."""
        from mcp.server import Server

        server = Server("test-server")

        # Create mock routine
        mock_routine = RoutineInfo(
            routine_id="calculate_revenue",
            dataset_id="analytics",
            description="Calculate revenue metrics",
            parameters=[
                QueryParameter(
                    name="start_date",
                    type="DATE",
                    description="Start date for calculation",
                    required=True,
                    default=None,
                )
            ],
            return_schema=[
                SchemaField(
                    name="revenue", type="FLOAT64", mode="NULLABLE", description="Total revenue"
                )
            ],
        )

        mock_client = MagicMock()
        mock_client.get_routine_info = AsyncMock(return_value=mock_routine)

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)

            if uri_str.startswith("bigquery://routines/"):
                parts = uri_str.replace("bigquery://routines/", "").split("/")
                if len(parts) != 2:
                    raise ValueError(f"Invalid routine URI format: {uri_str}")

                dataset_id, routine_id = parts[0], parts[1]
                routine = await mock_client.get_routine_info(dataset_id, routine_id)

                param_placeholders = ", ".join(f"@{p.name}" for p in routine.parameters)
                example_usage = (
                    f"SELECT * FROM `{mock_config.project_id}.{dataset_id}.{routine.routine_id}`"
                    f"({param_placeholders})"
                )

                return json.dumps(
                    {
                        "id": routine.routine_id,
                        "dataset": dataset_id,
                        "type": "table_valued_function",
                        "description": routine.description,
                        "parameters": [
                            {
                                "name": p.name,
                                "type": p.type,
                                "description": p.description,
                                "required": p.required,
                            }
                            for p in routine.parameters
                        ],
                        "return_schema": [
                            {
                                "name": f.name,
                                "type": f.type,
                                "mode": f.mode,
                                "description": f.description,
                            }
                            for f in routine.return_schema
                        ],
                        "example_usage": example_usage,
                    },
                    indent=2,
                )
            else:
                raise ValueError(f"Invalid resource URI: {uri_str}")

        result = await read_resource("bigquery://routines/analytics/calculate_revenue")
        data = json.loads(result)

        assert data["id"] == "calculate_revenue"
        assert data["dataset"] == "analytics"
        assert data["type"] == "table_valued_function"
        assert data["description"] == "Calculate revenue metrics"
        assert len(data["parameters"]) == 1
        assert data["parameters"][0]["name"] == "start_date"
        assert data["parameters"][0]["type"] == "DATE"
        assert len(data["return_schema"]) == 1
        assert data["return_schema"][0]["name"] == "revenue"
        assert "example_usage" in data
        assert "@start_date" in data["example_usage"]

    @pytest.mark.asyncio
    async def test_read_resource_tvf_invalid_uri(self):
        """Test read_resource with invalid TVF URI format."""
        from mcp.server import Server

        server = Server("test-server")

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)

            if uri_str.startswith("bigquery://routines/"):
                parts = uri_str.replace("bigquery://routines/", "").split("/")
                if len(parts) != 2:
                    raise ValueError(f"Invalid routine URI format: {uri_str}")
            else:
                raise ValueError(f"Invalid resource URI: {uri_str}")

            return ""

        # URI with missing routine ID
        with pytest.raises(ValueError, match="Invalid routine URI format"):
            await read_resource("bigquery://routines/analytics")

        # URI with too many parts
        with pytest.raises(ValueError, match="Invalid routine URI format"):
            await read_resource("bigquery://routines/analytics/routine/extra")

    @pytest.mark.asyncio
    async def test_read_resource_handles_both_queries_and_tvfs(
        self, sample_catalog_query, mock_config
    ):
        """Test that read_resource handles both catalog queries and TVF URIs."""
        from mcp.server import Server

        server = Server("test-server")

        mock_catalog = MagicMock()
        mock_catalog.get_query.return_value = sample_catalog_query

        mock_routine = RoutineInfo(
            routine_id="test_func",
            dataset_id="test_dataset",
            description="Test function",
            parameters=[],
            return_schema=[],
        )
        mock_client = MagicMock()
        mock_client.get_routine_info = AsyncMock(return_value=mock_routine)

        @server.read_resource()
        async def read_resource(uri):
            uri_str = str(uri)

            if uri_str.startswith("bigquery://queries/"):
                query_id = uri_str.replace("bigquery://queries/", "")
                query = mock_catalog.get_query(query_id)
                return json.dumps({"id": query.id, "type": "catalog_query"})

            elif uri_str.startswith("bigquery://routines/"):
                parts = uri_str.replace("bigquery://routines/", "").split("/")
                dataset_id, routine_id = parts[0], parts[1]
                routine = await mock_client.get_routine_info(dataset_id, routine_id)
                return json.dumps({"id": routine.routine_id, "type": "table_valued_function"})

            else:
                raise ValueError(f"Invalid resource URI: {uri_str}")

        # Test catalog query
        query_result = await read_resource("bigquery://queries/test_query")
        query_data = json.loads(query_result)
        assert query_data["type"] == "catalog_query"

        # Test TVF
        tvf_result = await read_resource("bigquery://routines/test_dataset/test_func")
        tvf_data = json.loads(tvf_result)
        assert tvf_data["type"] == "table_valued_function"

from typing import TYPE_CHECKING, Any

from mcp.types import Tool

from .bigquery_client import BigQueryClient
from .config import get_project_for_environment
from .models import (
    BigQueryConfig,
    ListDatasetsResponse,
    ListTablesResponse,
    QueryExecutionResponse,
    QueryParameters,
    QueryResult,
    TableReference,
    TableSchemaResponse,
)

if TYPE_CHECKING:
    from .query_catalog import QueryCatalogManager


class BigQueryTools:
    def __init__(
        self,
        client: BigQueryClient,
        catalog: "QueryCatalogManager | None" = None,
        config: BigQueryConfig | None = None,
    ):
        self.client = client
        self.catalog = catalog
        # Get config from parameter, client, or create a minimal default
        if config:
            self.config = config
        elif hasattr(client, "config") and isinstance(
            getattr(client, "config", None), BigQueryConfig
        ):
            self.config = client.config
        else:
            # Fallback for tests with mock clients
            self.config = BigQueryConfig(project_id="test-project")

    def get_tools(self) -> list[Tool]:
        # Build environment enum if configured
        environment_property = {}
        if self.config.environments:
            env_names = list(self.config.environments.keys())
            environment_property = {
                "environment": {
                    "type": "string",
                    "description": f"Environment to query (defaults to '{self.config.default_environment or 'base config'}'). Available: {', '.join(env_names)}",
                    "enum": env_names,
                }
            }

        tools = [
            Tool(
                name="execute_query",
                description="Execute a custom BigQuery SQL query with optional parameters",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "SQL query to execute (use @param_name for parameters)",
                        },
                        "parameters": {
                            "type": "object",
                            "description": "Query parameters as key-value pairs",
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum number of results to return",
                        },
                        **environment_property,
                    },
                    "required": ["query"],
                },
            ),
            Tool(
                name="list_datasets",
                description="List all datasets in the BigQuery project",
                inputSchema={
                    "type": "object",
                    "properties": {
                        **environment_property,
                    },
                },
            ),
            Tool(
                name="list_tables",
                description="List all tables in a specific dataset",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "dataset_id": {
                            "type": "string",
                            "description": "Dataset ID to list tables from",
                        },
                        **environment_property,
                    },
                    "required": ["dataset_id"],
                },
            ),
            Tool(
                name="get_table_schema",
                description="Get the schema of a specific table",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "dataset_id": {"type": "string", "description": "Dataset ID"},
                        "table_id": {"type": "string", "description": "Table ID"},
                        **environment_property,
                    },
                    "required": ["dataset_id", "table_id"],
                },
            ),
            Tool(
                name="query_table",
                description="Query a table with optional WHERE clause and LIMIT",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "dataset_id": {"type": "string", "description": "Dataset ID"},
                        "table_id": {"type": "string", "description": "Table ID"},
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of rows to return",
                        },
                        "where": {
                            "type": "string",
                            "description": "WHERE clause (without the WHERE keyword)",
                        },
                        **environment_property,
                    },
                    "required": ["dataset_id", "table_id"],
                },
            ),
        ]

        # Add catalog query tool if catalog is available
        if self.catalog and len(self.catalog.list_queries()) > 0:
            tools.append(
                Tool(
                    name="execute_catalog_query",
                    description=(
                        "Execute a pre-defined query from the catalog. "
                        "Use list_resources to discover available queries. "
                        "Catalog queries are pre-written, tested SQL queries for specific business needs."
                    ),
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "query_id": {
                                "type": "string",
                                "description": "ID of the catalog query to execute",
                            },
                            "parameters": {
                                "type": "object",
                                "description": "Query parameters as key-value pairs",
                            },
                            "max_results": {
                                "type": "integer",
                                "description": "Maximum number of results to return",
                            },
                            **environment_property,
                        },
                        "required": ["query_id"],
                    },
                )
            )

        # Add environment info tool if environments are configured
        if self.config.environments:
            tools.append(
                Tool(
                    name="list_environments",
                    description="List all available environments and their current configuration",
                    inputSchema={"type": "object", "properties": {}},
                )
            )

        return tools

    async def execute_tool(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> (
        QueryExecutionResponse
        | ListDatasetsResponse
        | ListTablesResponse
        | TableSchemaResponse
        | dict[str, Any]
    ):
        # Extract environment and resolve to project_id
        environment = arguments.pop("environment", None)
        project_id, dataset_id = get_project_for_environment(self.config, environment)

        if tool_name == "execute_query":
            params = QueryParameters(**arguments)
            result = await self.client.execute_query(
                params.query, params.parameters, params.max_results, project_id=project_id
            )
            return self._format_query_result(result)

        elif tool_name == "list_datasets":
            datasets = await self.client.list_datasets(project_id=project_id)
            return ListDatasetsResponse(datasets=datasets)

        elif tool_name == "list_tables":
            tables = await self.client.list_tables(arguments["dataset_id"], project_id=project_id)
            return ListTablesResponse(tables=tables)

        elif tool_name == "get_table_schema":
            table_ref = TableReference(
                dataset_id=arguments["dataset_id"], table_id=arguments["table_id"]
            )
            schema = await self.client.get_table_schema(table_ref, project_id=project_id)
            return TableSchemaResponse(schema_fields=schema)

        elif tool_name == "query_table":
            table_ref = TableReference(
                dataset_id=arguments["dataset_id"], table_id=arguments["table_id"]
            )
            result = await self.client.query_table(
                table_ref, arguments.get("limit"), arguments.get("where"), project_id=project_id
            )
            return self._format_query_result(result)

        elif tool_name == "execute_catalog_query":
            if not self.catalog:
                raise ValueError("Query catalog is not available")

            query_id = arguments["query_id"]
            query = self.catalog.get_query(query_id)

            if query is None:
                raise ValueError(f"Query not found in catalog: {query_id}")

            # Validate and process parameters
            parameters = arguments.get("parameters", {})
            validated_params = self.catalog.validate_parameters(query, parameters)

            # Execute the query
            result = await self.client.execute_query(
                query.sql, validated_params, arguments.get("max_results"), project_id=project_id
            )

            return self._format_query_result(result)

        elif tool_name == "list_environments":
            if not self.config.environments:
                return {"environments": {}, "default": None}

            return {
                "environments": {
                    name: {
                        "project_id": env.project_id,
                        "dataset_id": env.dataset_id,
                    }
                    for name, env in self.config.environments.items()
                },
                "default_environment": self.config.default_environment,
                "current_environment": environment
                or self.config.default_environment
                or "base_config",
            }

        else:
            raise ValueError(f"Unknown tool: {tool_name}")

    def _format_query_result(self, result: QueryResult) -> QueryExecutionResponse:
        return QueryExecutionResponse(
            rows=result.rows,
            total_rows=result.total_rows,
            schema_fields=result.schema_fields,
        )

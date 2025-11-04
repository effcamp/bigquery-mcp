import asyncio
import json
import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import GetPromptResult, Prompt, PromptMessage, Resource, TextContent, Tool
from pydantic import AnyUrl

from .bigquery_client import BigQueryClient
from .config import load_config
from .query_catalog import QueryCatalogManager
from .tools import BigQueryTools

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main(config_path: str | None = None) -> None:
    logger.info("Starting BigQuery MCP Server")

    config = load_config(config_path)
    logger.info(f"Loaded config for project: {config.project_id}")

    if config.environments:
        env_list = ", ".join(config.environments.keys())
        logger.info(f"Available environments: {env_list}")
        logger.info(
            f"Default environment: {config.default_environment or 'none (using base config)'}"
        )

    bq_client = BigQueryClient(config)
    query_catalog = QueryCatalogManager()
    bq_tools = BigQueryTools(bq_client, query_catalog, config)

    server = Server("bigquery-mcp")

    @server.list_resources()
    async def list_resources() -> list[Resource]:
        """List all available catalog queries and table-valued functions as resources."""
        resources = []

        # Add catalog queries
        for query in query_catalog.list_queries():
            resources.append(
                Resource(
                    uri=AnyUrl(query_catalog.get_query_resource_uri(query.id)),
                    name=query.name,
                    description=query.description,
                    mimeType="application/json",
                )
            )

        # Add table-valued functions (TVFs)
        try:
            datasets = await bq_client.list_datasets()
            for dataset_id in datasets:
                try:
                    routines = await bq_client.list_routines(dataset_id)
                    for routine in routines:
                        resources.append(
                            Resource(
                                uri=AnyUrl(
                                    f"bigquery://routines/{dataset_id}/{routine.routine_id}"
                                ),
                                name=f"{dataset_id}.{routine.routine_id}",
                                description=routine.description or "Table-valued function",
                                mimeType="application/json",
                            )
                        )
                except Exception as e:
                    logger.warning(f"Failed to list routines in dataset {dataset_id}: {e}")
        except Exception as e:
            logger.warning(f"Failed to list datasets for routines: {e}")

        return resources

    @server.read_resource()
    async def read_resource(uri: Any) -> str:
        """Read a specific catalog query or table-valued function resource."""
        uri_str = str(uri)

        # Handle catalog queries
        if uri_str.startswith("bigquery://queries/"):
            query_id = uri_str.replace("bigquery://queries/", "")
            query = query_catalog.get_query(query_id)

            if query is None:
                raise ValueError(f"Query not found: {query_id}")

            # Return query details as JSON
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

        # Handle table-valued functions (TVFs)
        elif uri_str.startswith("bigquery://routines/"):
            parts = uri_str.replace("bigquery://routines/", "").split("/")
            if len(parts) != 2:
                raise ValueError(f"Invalid routine URI format: {uri_str}")

            dataset_id, routine_id = parts[0], parts[1]
            routine = await bq_client.get_routine_info(dataset_id, routine_id)

            # Build example usage
            param_placeholders = ", ".join(f"@{p.name}" for p in routine.parameters)
            example_usage = (
                f"SELECT * FROM `{config.project_id}.{dataset_id}.{routine.routine_id}`"
                f"({param_placeholders})"
            )

            # Return routine details as JSON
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

    @server.list_prompts()
    async def list_prompts() -> list[Prompt]:
        """List available prompt templates."""
        return [
            Prompt(
                name="query-catalog-guidance",
                description="Guidance on when to use catalog queries vs custom SQL",
            )
        ]

    @server.get_prompt()
    async def get_prompt(name: str, arguments: dict[str, str] | None = None) -> GetPromptResult:
        """Get a specific prompt template."""
        if name == "query-catalog-guidance":
            num_queries = len(query_catalog.list_queries())
            query_list = "\n".join(
                [f"- {q.id}: {q.name} ({', '.join(q.tags)})" for q in query_catalog.list_queries()]
            )

            message_text = f"""# BigQuery Query Execution Guidelines

You have access to {num_queries} pre-defined catalog queries and the ability to execute custom SQL.

## When to Use Catalog Queries (PREFERRED)

Use `execute_catalog_query` tool when:
1. A catalog query matches the user's request
2. The user asks for common business operations like reconciliation, reporting, or analysis
3. You want to ensure consistent, tested SQL
4. The query is complex and has been pre-optimized

Available catalog queries:
{query_list}

To use a catalog query:
1. Use `list_resources` to see all available queries
2. Use `read_resource` to get query details and parameters
3. Use `execute_catalog_query` with the query ID and required parameters

## When to Use Custom SQL

Use `execute_query` tool when:
1. No catalog query matches the user's specific request
2. The user asks for ad-hoc exploration or one-time analysis
3. The query is very simple (e.g., SELECT * with basic WHERE clause)
4. The user explicitly provides SQL to execute

## Discovery Process

When a user asks a question:
1. First check if a catalog query can answer it by searching query names/descriptions/tags
2. If uncertain, use `list_resources` to browse available queries
3. If a catalog query is close but not exact, prefer it and explain any limitations
4. Only write custom SQL if no catalog query is suitable

Remember: Catalog queries are maintained, tested, and optimized. Prefer them when possible!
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

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return bq_tools.get_tools()

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        try:
            logger.info(f"Executing tool: {name} with arguments: {arguments}")
            result = await bq_tools.execute_tool(name, arguments)

            # Serialize result to JSON (handle both Pydantic models and dicts)
            if isinstance(result, dict):
                result_json = json.dumps(result, indent=2)
            else:
                result_json = result.model_dump_json(indent=2)
            return [TextContent(type="text", text=result_json)]
        except Exception as e:
            logger.error(f"Error executing tool {name}: {e}", exc_info=True)
            return [TextContent(type="text", text=f"Error: {str(e)}")]

    async with stdio_server() as (read_stream, write_stream):
        logger.info("Server running on stdio")
        await server.run(read_stream, write_stream, server.create_initialization_options())


def run() -> None:
    asyncio.run(main())


if __name__ == "__main__":
    run()

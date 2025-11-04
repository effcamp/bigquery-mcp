from typing import Any, Literal

from pydantic import BaseModel, Field


class EnvironmentMapping(BaseModel):
    """Maps environment names to GCP project IDs."""

    project_id: str = Field(..., description="GCP project ID for this environment")
    dataset_id: str | None = Field(None, description="Default dataset ID for this environment")


class BigQueryConfig(BaseModel):
    project_id: str = Field(..., description="GCP project ID (used if no environments defined)")
    dataset_id: str | None = Field(default=None, description="Default dataset ID")
    credentials_path: str | None = Field(default=None, description="Path to service account JSON")
    location: str = Field(default="US", description="BigQuery location/region")
    max_results: int = Field(default=1000, description="Maximum number of results to return")
    environments: dict[str, EnvironmentMapping] | None = Field(
        default=None, description="Map of environment names to project IDs"
    )
    default_environment: str | None = Field(default=None, description="Default environment to use")


class QueryParameters(BaseModel):
    query: str = Field(..., description="SQL query to execute")
    parameters: dict[str, Any] | None = Field(None, description="Query parameters")
    max_results: int | None = Field(None, description="Override max results for this query")


class TableReference(BaseModel):
    dataset_id: str = Field(..., description="Dataset ID")
    table_id: str = Field(..., description="Table ID")


class SchemaField(BaseModel):
    """Represents a BigQuery schema field."""

    name: str = Field(..., description="Field name")
    type: str = Field(..., description="Field type (STRING, INTEGER, FLOAT, etc.)")
    mode: str | None = Field(None, description="Field mode (NULLABLE, REQUIRED, REPEATED)")
    description: str | None = Field(None, description="Field description")


class QueryResult(BaseModel):
    rows: list[dict[str, Any]]
    total_rows: int
    schema_fields: list[SchemaField]


class QueryParameter(BaseModel):
    name: str = Field(..., description="Parameter name")
    type: str = Field(
        ..., description="Parameter type (STRING, INT64, FLOAT64, BOOL, DATE, TIMESTAMP)"
    )
    description: str = Field(..., description="Human-readable parameter description")
    required: bool = Field(True, description="Whether this parameter is required")
    default: Any | None = Field(None, description="Default value if not provided")


class CatalogQuery(BaseModel):
    id: str = Field(..., description="Unique identifier for the query")
    name: str = Field(..., description="Human-readable query name")
    description: str = Field(..., description="Detailed description of what the query does")
    tags: list[str] = Field(default_factory=list, description="Tags for categorization and search")
    parameters: list[QueryParameter] = Field(default_factory=list, description="Query parameters")
    sql: str = Field(..., description="SQL query template")
    category: str | None = Field(
        None, description="Query category (e.g., 'reconciliation', 'reporting')"
    )


class QueryCatalog(BaseModel):
    queries: list[CatalogQuery] = Field(default_factory=list, description="List of catalog queries")


class RoutineInfo(BaseModel):
    """Information about a table-valued function (TVF)."""

    routine_id: str = Field(..., description="Routine/function ID")
    dataset_id: str = Field(..., description="Dataset containing this routine")
    description: str | None = Field(None, description="Function description")
    parameters: list[QueryParameter] = Field(
        default_factory=list, description="Function parameters"
    )
    return_schema: list[SchemaField] = Field(
        default_factory=list, description="Schema of the table returned by this function"
    )


# Tool response models for type safety


class ListDatasetsResponse(BaseModel):
    """Response from list_datasets tool."""

    datasets: list[str] = Field(..., description="List of dataset IDs")


class ListTablesResponse(BaseModel):
    """Response from list_tables tool."""

    tables: list[str] = Field(..., description="List of table IDs")


class TableSchemaResponse(BaseModel):
    """Response from get_table_schema tool."""

    schema_fields: list[SchemaField] = Field(..., description="Table schema fields")


class QueryExecutionResponse(BaseModel):
    """Response from query execution tools."""

    rows: list[dict[str, Any]] = Field(..., description="Query result rows")
    total_rows: int = Field(..., description="Total number of rows")
    schema_fields: list[SchemaField] = Field(..., description="Result schema")

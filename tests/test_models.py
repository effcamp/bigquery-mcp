"""Tests for data models."""

import pytest
from pydantic import ValidationError

from bigquery_mcp.models import (
    BigQueryConfig,
    CatalogQuery,
    QueryCatalog,
    QueryParameter,
    QueryParameters,
    QueryResult,
    TableReference,
)


class TestBigQueryConfig:
    """Tests for BigQueryConfig model."""

    def test_bigquery_config_creation(self):
        """Test creating a config with all fields."""
        config = BigQueryConfig(
            project_id="test-project",
            dataset_id="test_dataset",
            credentials_path="/path/to/creds.json",
            location="EU",
            max_results=100,
        )
        assert config.project_id == "test-project"
        assert config.dataset_id == "test_dataset"
        assert config.credentials_path == "/path/to/creds.json"
        assert config.location == "EU"
        assert config.max_results == 100

    def test_bigquery_config_minimal(self):
        """Test creating config with only required fields."""
        config = BigQueryConfig(project_id="test-project")
        assert config.project_id == "test-project"
        assert config.dataset_id is None
        assert config.credentials_path is None
        assert config.location == "US"
        assert config.max_results == 1000

    def test_bigquery_config_missing_project_id(self):
        """Test that missing project_id raises validation error."""
        with pytest.raises(ValidationError):
            BigQueryConfig()

    def test_bigquery_config_custom_location(self):
        """Test config with custom location."""
        config = BigQueryConfig(project_id="test-project", location="EU")
        assert config.location == "EU"


class TestQueryParameters:
    """Tests for QueryParameters model."""

    def test_query_parameters_basic(self):
        """Test basic query parameters."""
        params = QueryParameters(query="SELECT * FROM table", parameters={"id": 123})
        assert params.query == "SELECT * FROM table"
        assert params.parameters == {"id": 123}
        assert params.max_results is None

    def test_query_parameters_with_max_results(self):
        """Test query parameters with max_results."""
        params = QueryParameters(
            query="SELECT * FROM table",
            parameters={"id": 123},
            max_results=500,
        )
        assert params.max_results == 500

    def test_query_parameters_no_parameters(self):
        """Test query without parameters."""
        params = QueryParameters(query="SELECT * FROM table")
        assert params.query == "SELECT * FROM table"
        assert params.parameters is None

    def test_query_parameters_missing_query(self):
        """Test that missing query raises validation error."""
        with pytest.raises(ValidationError):
            QueryParameters()


class TestTableReference:
    """Tests for TableReference model."""

    def test_table_reference(self):
        """Test creating a table reference."""
        ref = TableReference(dataset_id="my_dataset", table_id="my_table")
        assert ref.dataset_id == "my_dataset"
        assert ref.table_id == "my_table"

    def test_table_reference_missing_fields(self):
        """Test that missing fields raise validation error."""
        with pytest.raises(ValidationError):
            TableReference(dataset_id="my_dataset")

        with pytest.raises(ValidationError):
            TableReference(table_id="my_table")


class TestQueryResult:
    """Tests for QueryResult model."""

    def test_query_result(self):
        """Test creating a query result."""
        result = QueryResult(
            rows=[{"id": 1, "name": "test"}],
            total_rows=1,
            schema_fields=[{"name": "id", "type": "INTEGER"}, {"name": "name", "type": "STRING"}],
        )
        assert len(result.rows) == 1
        assert result.total_rows == 1
        assert len(result.schema_fields) == 2

    def test_query_result_empty(self):
        """Test query result with no rows."""
        result = QueryResult(rows=[], total_rows=0, schema_fields=[])
        assert result.rows == []
        assert result.total_rows == 0
        assert result.schema_fields == []

    def test_query_result_complex_data(self):
        """Test query result with complex nested data."""
        result = QueryResult(
            rows=[
                {"id": 1, "nested": {"key": "value"}},
                {"id": 2, "nested": {"key": "value2"}},
            ],
            total_rows=2,
            schema_fields=[
                {"name": "id", "type": "INTEGER"},
                {"name": "nested", "type": "RECORD"},
            ],
        )
        assert len(result.rows) == 2
        assert result.rows[0]["nested"]["key"] == "value"


class TestQueryParameter:
    """Tests for QueryParameter model."""

    def test_query_parameter_required(self):
        """Test creating a required query parameter."""
        param = QueryParameter(
            name="user_id",
            type="INT64",
            description="User ID to filter by",
            required=True,
        )
        assert param.name == "user_id"
        assert param.type == "INT64"
        assert param.description == "User ID to filter by"
        assert param.required is True
        assert param.default is None

    def test_query_parameter_with_default(self):
        """Test creating parameter with default value."""
        param = QueryParameter(
            name="limit",
            type="INT64",
            description="Maximum rows",
            required=False,
            default=100,
        )
        assert param.required is False
        assert param.default == 100

    def test_query_parameter_defaults(self):
        """Test parameter with default values."""
        param = QueryParameter(
            name="test",
            type="STRING",
            description="Test parameter",
        )
        assert param.required is True
        assert param.default is None

    def test_query_parameter_types(self):
        """Test different parameter types."""
        types = ["STRING", "INT64", "FLOAT64", "BOOL", "DATE", "TIMESTAMP"]
        for param_type in types:
            param = QueryParameter(
                name="test_param",
                type=param_type,
                description="Test",
            )
            assert param.type == param_type


class TestCatalogQuery:
    """Tests for CatalogQuery model."""

    def test_catalog_query_full(self):
        """Test creating a full catalog query."""
        query = CatalogQuery(
            id="test_query",
            name="Test Query",
            description="A test query",
            tags=["test", "sample"],
            category="testing",
            parameters=[
                QueryParameter(
                    name="param1",
                    type="STRING",
                    description="First parameter",
                    required=True,
                ),
            ],
            sql="SELECT * FROM table WHERE col = @param1",
        )
        assert query.id == "test_query"
        assert query.name == "Test Query"
        assert "test" in query.tags
        assert query.category == "testing"
        assert len(query.parameters) == 1
        assert "@param1" in query.sql

    def test_catalog_query_minimal(self):
        """Test creating catalog query with minimal fields."""
        query = CatalogQuery(
            id="minimal",
            name="Minimal Query",
            description="Minimal",
            sql="SELECT 1",
        )
        assert query.tags == []
        assert query.parameters == []
        assert query.category is None

    def test_catalog_query_no_parameters(self):
        """Test catalog query without parameters."""
        query = CatalogQuery(
            id="no_params",
            name="No Parameters",
            description="Query without parameters",
            sql="SELECT * FROM table",
        )
        assert query.parameters == []

    def test_catalog_query_multiple_tags(self):
        """Test catalog query with multiple tags."""
        query = CatalogQuery(
            id="multi_tag",
            name="Multi Tag Query",
            description="Query with many tags",
            tags=["tag1", "tag2", "tag3"],
            sql="SELECT 1",
        )
        assert len(query.tags) == 3


class TestQueryCatalog:
    """Tests for QueryCatalog model."""

    def test_query_catalog_empty(self):
        """Test creating empty catalog."""
        catalog = QueryCatalog()
        assert catalog.queries == []

    def test_query_catalog_with_queries(self):
        """Test creating catalog with queries."""
        catalog = QueryCatalog(
            queries=[
                CatalogQuery(
                    id="query1",
                    name="Query 1",
                    description="First query",
                    sql="SELECT 1",
                ),
                CatalogQuery(
                    id="query2",
                    name="Query 2",
                    description="Second query",
                    sql="SELECT 2",
                ),
            ]
        )
        assert len(catalog.queries) == 2
        assert catalog.queries[0].id == "query1"
        assert catalog.queries[1].id == "query2"

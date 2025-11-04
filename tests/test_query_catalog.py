"""Tests for the query catalog module."""

from pathlib import Path

import pytest
import yaml

from bigquery_mcp.models import CatalogQuery, QueryParameter
from bigquery_mcp.query_catalog import QueryCatalogManager


class TestQueryCatalogManagerInitialization:
    """Tests for query catalog manager initialization."""

    def test_init_with_valid_catalog_dir(self, temp_catalog_dir):
        """Test initialization with a valid catalog directory."""
        manager = QueryCatalogManager(temp_catalog_dir)

        assert len(manager.queries) == 2
        assert "test_reconciliation" in manager.queries
        assert "daily_summary" in manager.queries

    def test_init_with_nonexistent_dir(self, tmp_path):
        """Test initialization with non-existent directory."""
        nonexistent = tmp_path / "nonexistent"
        manager = QueryCatalogManager(nonexistent)

        # Should not raise error, just log warning
        assert len(manager.queries) == 0

    def test_init_with_default_dir(self):
        """Test initialization with default directory path."""
        manager = QueryCatalogManager()

        # Should not raise error even if default doesn't exist
        assert isinstance(manager.queries, dict)

    def test_init_with_string_path(self, temp_catalog_dir):
        """Test initialization with string path instead of Path object."""
        manager = QueryCatalogManager(str(temp_catalog_dir))

        assert len(manager.queries) == 2


class TestQueryCatalogLoading:
    """Tests for loading queries from files."""

    def test_load_query_yaml_sql_format(self, temp_catalog_dir):
        """Test loading query from separate YAML and SQL files."""
        manager = QueryCatalogManager(temp_catalog_dir)

        query = manager.get_query("test_reconciliation")
        assert query is not None
        assert query.name == "Test Reconciliation Query"
        assert query.category == "reconciliation"
        assert "reconciliation" in query.tags
        assert len(query.parameters) == 2
        assert "SELECT" in query.sql
        assert "@start_date" in query.sql

    def test_load_query_without_sql_file(self, tmp_path):
        """Test loading YAML without corresponding SQL file."""
        catalog_dir = tmp_path / "queries"
        catalog_dir.mkdir()

        # Create YAML without SQL
        yaml_file = catalog_dir / "orphan.yaml"
        with open(yaml_file, "w") as f:
            yaml.dump(
                {
                    "id": "orphan_query",
                    "name": "Orphan Query",
                    "description": "Query without SQL file",
                },
                f,
            )

        manager = QueryCatalogManager(catalog_dir)

        # Should skip this query
        assert "orphan_query" not in manager.queries

    def test_load_query_old_format_inline_sql(self, tmp_path):
        """Test loading queries in old format with inline SQL."""
        catalog_dir = tmp_path / "queries"
        catalog_dir.mkdir()

        yaml_file = catalog_dir / "old_format.yaml"
        with open(yaml_file, "w") as f:
            yaml.dump(
                {
                    "queries": [
                        {
                            "id": "query1",
                            "name": "Query 1",
                            "description": "First query",
                            "sql": "SELECT 1",
                        },
                        {
                            "id": "query2",
                            "name": "Query 2",
                            "description": "Second query",
                            "sql": "SELECT 2",
                        },
                    ]
                },
                f,
            )

        manager = QueryCatalogManager(catalog_dir)

        assert len(manager.queries) == 2
        assert "query1" in manager.queries
        assert "query2" in manager.queries
        assert manager.queries["query1"].sql == "SELECT 1"

    def test_load_queries_from_subdirectories(self, temp_catalog_dir):
        """Test that queries are loaded recursively from subdirectories."""
        manager = QueryCatalogManager(temp_catalog_dir)

        # Should find queries in both reconciliation/ and reporting/
        assert "test_reconciliation" in manager.queries
        assert "daily_summary" in manager.queries

    def test_duplicate_query_id_warning(self, tmp_path):
        """Test handling of duplicate query IDs."""
        catalog_dir = tmp_path / "queries"
        catalog_dir.mkdir()

        # Create first query
        yaml1 = catalog_dir / "query1.yaml"
        sql1 = catalog_dir / "query1.sql"
        with open(yaml1, "w") as f:
            yaml.dump(
                {
                    "id": "duplicate_id",
                    "name": "First Query",
                    "description": "First one",
                },
                f,
            )
        with open(sql1, "w") as f:
            f.write("SELECT 1")

        # Create second query with same ID
        yaml2 = catalog_dir / "query2.yaml"
        sql2 = catalog_dir / "query2.sql"
        with open(yaml2, "w") as f:
            yaml.dump(
                {
                    "id": "duplicate_id",
                    "name": "Second Query",
                    "description": "Second one",
                },
                f,
            )
        with open(sql2, "w") as f:
            f.write("SELECT 2")

        manager = QueryCatalogManager(catalog_dir)

        # Should only have one (last one loaded overwrites previous)
        assert len(manager.queries) == 1
        assert "duplicate_id" in manager.queries
        # The SQL will be from whichever file was loaded last (file order is not guaranteed)
        assert manager.queries["duplicate_id"].sql in ["SELECT 1", "SELECT 2"]

    def test_skip_readme_files(self, tmp_path):
        """Test that README files are skipped."""
        catalog_dir = tmp_path / "queries"
        catalog_dir.mkdir()

        # Create README.yaml (should be skipped)
        readme = catalog_dir / "README.yaml"
        with open(readme, "w") as f:
            yaml.dump(
                {
                    "id": "readme_query",
                    "name": "Should be skipped",
                },
                f,
            )

        # Create normal query
        yaml_file = catalog_dir / "normal.yaml"
        sql_file = catalog_dir / "normal.sql"
        with open(yaml_file, "w") as f:
            yaml.dump(
                {
                    "id": "normal_query",
                    "name": "Normal Query",
                    "description": "Should be loaded",
                },
                f,
            )
        with open(sql_file, "w") as f:
            f.write("SELECT 1")

        manager = QueryCatalogManager(catalog_dir)

        assert "readme_query" not in manager.queries
        assert "normal_query" in manager.queries

    def test_invalid_yaml_handling(self, tmp_path):
        """Test handling of invalid YAML files."""
        catalog_dir = tmp_path / "queries"
        catalog_dir.mkdir()

        # Create invalid YAML
        yaml_file = catalog_dir / "invalid.yaml"
        with open(yaml_file, "w") as f:
            f.write("{ invalid yaml content: [")

        # Should not crash, just log error
        manager = QueryCatalogManager(catalog_dir)
        assert len(manager.queries) == 0


class TestQueryCatalogRetrieval:
    """Tests for retrieving queries from the catalog."""

    def test_get_query_existing(self, temp_catalog_dir):
        """Test retrieving an existing query."""
        manager = QueryCatalogManager(temp_catalog_dir)
        query = manager.get_query("test_reconciliation")

        assert query is not None
        assert isinstance(query, CatalogQuery)
        assert query.id == "test_reconciliation"

    def test_get_query_nonexistent(self, temp_catalog_dir):
        """Test retrieving a non-existent query returns None."""
        manager = QueryCatalogManager(temp_catalog_dir)
        query = manager.get_query("nonexistent_id")

        assert query is None

    def test_list_queries(self, temp_catalog_dir):
        """Test listing all queries."""
        manager = QueryCatalogManager(temp_catalog_dir)
        queries = manager.list_queries()

        assert len(queries) == 2
        assert all(isinstance(q, CatalogQuery) for q in queries)
        query_ids = [q.id for q in queries]
        assert "test_reconciliation" in query_ids
        assert "daily_summary" in query_ids

    def test_list_queries_empty(self, tmp_path):
        """Test listing queries when catalog is empty."""
        manager = QueryCatalogManager(tmp_path / "nonexistent")
        queries = manager.list_queries()

        assert queries == []


class TestQueryCatalogSearch:
    """Tests for searching queries."""

    def test_search_by_name(self, temp_catalog_dir):
        """Test searching queries by name."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(search_term="Reconciliation")

        assert len(results) == 1
        assert results[0].id == "test_reconciliation"

    def test_search_by_description(self, temp_catalog_dir):
        """Test searching queries by description."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(search_term="Daily")

        assert len(results) == 1
        assert results[0].id == "daily_summary"

    def test_search_by_tag(self, temp_catalog_dir):
        """Test searching queries by tag."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(search_term="reporting")

        assert len(results) == 1
        assert results[0].id == "daily_summary"

    def test_search_case_insensitive(self, temp_catalog_dir):
        """Test that search is case-insensitive."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(search_term="DAILY")

        assert len(results) == 1

    def test_search_no_matches(self, temp_catalog_dir):
        """Test search with no matches."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(search_term="nonexistent")

        assert results == []

    def test_search_by_tags_list(self, temp_catalog_dir):
        """Test searching by specific tags list."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(tags=["reconciliation"])

        assert len(results) == 1
        assert results[0].id == "test_reconciliation"

    def test_search_by_multiple_tags(self, temp_catalog_dir):
        """Test searching with multiple tags (any match)."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(tags=["reconciliation", "reporting"])

        # Should match queries with either tag
        assert len(results) == 2

    def test_search_by_term_and_tags(self, temp_catalog_dir):
        """Test searching by both term and tags."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries(search_term="reconciliation", tags=["test"])

        # Should match queries that satisfy both conditions
        assert len(results) == 1
        assert results[0].id == "test_reconciliation"

    def test_search_returns_all_when_no_criteria(self, temp_catalog_dir):
        """Test that search with no criteria returns all queries."""
        manager = QueryCatalogManager(temp_catalog_dir)
        results = manager.search_queries()

        assert len(results) == 2


class TestQueryCatalogResourceURI:
    """Tests for resource URI generation."""

    def test_get_query_resource_uri(self, temp_catalog_dir):
        """Test generating resource URI for a query."""
        manager = QueryCatalogManager(temp_catalog_dir)
        uri = manager.get_query_resource_uri("test_query")

        assert uri == "bigquery://queries/test_query"

    def test_get_query_resource_uri_special_chars(self, temp_catalog_dir):
        """Test resource URI with special characters in ID."""
        manager = QueryCatalogManager(temp_catalog_dir)
        uri = manager.get_query_resource_uri("query_with-special.chars")

        assert uri == "bigquery://queries/query_with-special.chars"


class TestParameterValidation:
    """Tests for parameter validation."""

    def test_validate_parameters_all_provided(self, sample_catalog_query):
        """Test validation when all required parameters are provided."""
        manager = QueryCatalogManager()
        params = {"user_id": 123, "limit": 50}

        validated = manager.validate_parameters(sample_catalog_query, params)

        assert validated["user_id"] == 123
        assert validated["limit"] == 50

    def test_validate_parameters_use_defaults(self, sample_catalog_query):
        """Test that default values are used when parameters not provided."""
        manager = QueryCatalogManager()
        params = {"user_id": 123}

        validated = manager.validate_parameters(sample_catalog_query, params)

        assert validated["user_id"] == 123
        assert validated["limit"] == 100  # default value

    def test_validate_parameters_missing_required(self, sample_catalog_query):
        """Test validation fails when required parameter is missing."""
        manager = QueryCatalogManager()
        params = {}  # Missing required user_id

        with pytest.raises(ValueError, match="Required parameter 'user_id' is missing"):
            manager.validate_parameters(sample_catalog_query, params)

    def test_validate_parameters_type_conversion(self):
        """Test parameter type conversion."""
        manager = QueryCatalogManager()
        query = CatalogQuery(
            id="test",
            name="Test",
            description="Test",
            parameters=[
                QueryParameter(name="count", type="INT64", description="Count", required=True),
                QueryParameter(name="price", type="FLOAT64", description="Price", required=True),
                QueryParameter(name="active", type="BOOL", description="Active", required=True),
                QueryParameter(name="name", type="STRING", description="Name", required=True),
            ],
            sql="SELECT 1",
        )

        params = {
            "count": "42",  # String to int
            "price": "19.99",  # String to float
            "active": "true",  # String to bool
            "name": "test",
        }

        validated = manager.validate_parameters(query, params)

        assert validated["count"] == 42
        assert isinstance(validated["count"], int)
        assert validated["price"] == 19.99
        assert isinstance(validated["price"], float)
        assert validated["active"] is True
        assert isinstance(validated["active"], bool)
        assert validated["name"] == "test"

    def test_validate_parameters_invalid_type(self):
        """Test validation fails with invalid type conversion."""
        manager = QueryCatalogManager()
        query = CatalogQuery(
            id="test",
            name="Test",
            description="Test",
            parameters=[
                QueryParameter(name="count", type="INT64", description="Count", required=True),
            ],
            sql="SELECT 1",
        )

        params = {"count": "not_a_number"}

        with pytest.raises(ValueError, match="Invalid value for parameter 'count'"):
            manager.validate_parameters(query, params)

    def test_validate_parameters_optional_not_provided(self):
        """Test optional parameters that aren't provided are not included."""
        manager = QueryCatalogManager()
        query = CatalogQuery(
            id="test",
            name="Test",
            description="Test",
            parameters=[
                QueryParameter(
                    name="optional_param",
                    type="STRING",
                    description="Optional",
                    required=False,
                ),
            ],
            sql="SELECT 1",
        )

        validated = manager.validate_parameters(query, {})

        assert "optional_param" not in validated


class TestParameterTypeConversion:
    """Tests for the parameter type conversion helper."""

    def test_convert_string_type(self):
        """Test STRING type conversion."""
        manager = QueryCatalogManager()
        assert manager._convert_parameter_type(123, "STRING") == "123"
        assert manager._convert_parameter_type("hello", "STRING") == "hello"

    def test_convert_int64_type(self):
        """Test INT64 type conversion."""
        manager = QueryCatalogManager()
        assert manager._convert_parameter_type("42", "INT64") == 42
        assert manager._convert_parameter_type(42, "INT64") == 42

    def test_convert_float64_type(self):
        """Test FLOAT64 type conversion."""
        manager = QueryCatalogManager()
        assert manager._convert_parameter_type("3.14", "FLOAT64") == 3.14
        assert manager._convert_parameter_type(3.14, "FLOAT64") == 3.14

    def test_convert_bool_type(self):
        """Test BOOL type conversion."""
        manager = QueryCatalogManager()
        assert manager._convert_parameter_type(True, "BOOL") is True
        assert manager._convert_parameter_type(False, "BOOL") is False
        assert manager._convert_parameter_type("true", "BOOL") is True
        assert manager._convert_parameter_type("TRUE", "BOOL") is True
        assert manager._convert_parameter_type("1", "BOOL") is True
        assert manager._convert_parameter_type("yes", "BOOL") is True
        assert manager._convert_parameter_type("false", "BOOL") is False
        assert manager._convert_parameter_type("0", "BOOL") is False
        assert manager._convert_parameter_type(1, "BOOL") is True
        assert manager._convert_parameter_type(0, "BOOL") is False

    def test_convert_date_type(self):
        """Test DATE type (kept as string)."""
        manager = QueryCatalogManager()
        result = manager._convert_parameter_type("2024-01-01", "DATE")
        assert result == "2024-01-01"
        assert isinstance(result, str)

    def test_convert_timestamp_type(self):
        """Test TIMESTAMP type (kept as string)."""
        manager = QueryCatalogManager()
        result = manager._convert_parameter_type("2024-01-01 12:00:00", "TIMESTAMP")
        assert result == "2024-01-01 12:00:00"
        assert isinstance(result, str)

    def test_convert_unknown_type(self):
        """Test unknown type defaults to STRING."""
        manager = QueryCatalogManager()
        result = manager._convert_parameter_type(123, "UNKNOWN_TYPE")
        assert result == "123"
        assert isinstance(result, str)

    def test_convert_case_insensitive(self):
        """Test type conversion is case-insensitive."""
        manager = QueryCatalogManager()
        assert manager._convert_parameter_type("42", "int64") == 42
        assert manager._convert_parameter_type("3.14", "float64") == 3.14
        assert manager._convert_parameter_type("hello", "string") == "hello"

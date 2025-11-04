"""Tests for the BigQuery client module."""

from unittest.mock import MagicMock, Mock, patch

import pytest
from google.cloud import bigquery

from bigquery_mcp.bigquery_client import BigQueryClient
from bigquery_mcp.models import BigQueryConfig, QueryResult, RoutineInfo, TableReference


@pytest.fixture
def client_config():
    """Create a test configuration for BigQuery client."""
    return BigQueryConfig(
        project_id="test-project",
        dataset_id="test_dataset",
        location="US",
        max_results=1000,
    )


@pytest.fixture
def client_with_credentials_config():
    """Create a test configuration with credentials path."""
    return BigQueryConfig(
        project_id="test-project",
        credentials_path="/path/to/credentials.json",
        location="US",
        max_results=500,
    )


class TestBigQueryClientInitialization:
    """Tests for BigQuery client initialization."""

    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_init_without_credentials(self, mock_client_class, client_config):
        """Test client initialization without credentials file."""
        client = BigQueryClient(client_config)

        assert client.config == client_config
        mock_client_class.assert_called_once_with(
            project="test-project",
            location="US",
        )

    @patch("bigquery_mcp.bigquery_client.service_account.Credentials")
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_init_with_credentials(
        self, mock_client_class, mock_creds_class, client_with_credentials_config
    ):
        """Test client initialization with credentials file."""
        mock_credentials = MagicMock()
        mock_creds_class.from_service_account_file.return_value = mock_credentials

        client = BigQueryClient(client_with_credentials_config)

        assert client.config == client_with_credentials_config
        mock_creds_class.from_service_account_file.assert_called_once_with(
            "/path/to/credentials.json"
        )
        mock_client_class.assert_called_once_with(
            project="test-project",
            credentials=mock_credentials,
            location="US",
        )


class TestBigQueryClientQueries:
    """Tests for BigQuery client query execution."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_execute_query_simple(self, mock_client_class, client_config):
        """Test executing a simple query without parameters."""
        # Setup mock
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Mock query results
        mock_results = MagicMock()
        mock_results.__iter__ = Mock(
            return_value=iter(
                [
                    {"id": 1, "name": "Alice"},
                    {"id": 2, "name": "Bob"},
                ]
            )
        )
        mock_results.total_rows = 2

        # Mock schema
        mock_field1 = MagicMock()
        mock_field1.name = "id"
        mock_field1.field_type = "INTEGER"

        mock_field2 = MagicMock()
        mock_field2.name = "name"
        mock_field2.field_type = "STRING"

        mock_results.schema = [mock_field1, mock_field2]

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        # Execute
        client = BigQueryClient(client_config)
        result = await client.execute_query("SELECT * FROM table")

        # Verify
        assert isinstance(result, QueryResult)
        assert len(result.rows) == 2
        assert result.total_rows == 2
        assert len(result.schema_fields) == 2
        assert result.schema_fields[0].name == "id"
        assert result.schema_fields[0].type == "INTEGER"

        mock_bq_client.query.assert_called_once()
        mock_job.result.assert_called_once_with(max_results=1000)

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_execute_query_with_parameters(self, mock_client_class, client_config):
        """Test executing a query with parameters."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Setup mock results
        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([{"id": 1, "value": 100}]))
        mock_results.total_rows = 1
        mock_field = MagicMock()
        mock_field.name = "id"
        mock_field.field_type = "INTEGER"
        mock_results.schema = [mock_field]

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        # Execute with parameters
        client = BigQueryClient(client_config)
        parameters = {"user_id": 123, "threshold": 50.5, "active": True, "name": "test"}
        result = await client.execute_query(
            "SELECT * FROM table WHERE id = @user_id", parameters=parameters
        )

        # Verify parameters were set
        assert isinstance(result, QueryResult)
        call_args = mock_bq_client.query.call_args
        job_config = call_args[1]["job_config"]
        assert job_config.query_parameters is not None
        assert len(job_config.query_parameters) == 4

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_execute_query_with_max_results(self, mock_client_class, client_config):
        """Test executing a query with custom max_results."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([]))
        mock_results.total_rows = 0
        mock_results.schema = []

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        client = BigQueryClient(client_config)
        await client.execute_query("SELECT * FROM table", max_results=50)

        mock_job.result.assert_called_once_with(max_results=50)

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_execute_query_empty_results(self, mock_client_class, client_config):
        """Test executing a query that returns no results."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([]))
        mock_results.total_rows = None  # Sometimes BigQuery returns None
        mock_results.schema = []

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        client = BigQueryClient(client_config)
        result = await client.execute_query("SELECT * FROM empty_table")

        assert result.rows == []
        assert result.total_rows == 0  # Should use len(rows) when total_rows is None


class TestBigQueryClientDatasets:
    """Tests for dataset operations."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_list_datasets(self, mock_client_class, client_config):
        """Test listing datasets."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Mock datasets
        mock_dataset1 = MagicMock()
        mock_dataset1.dataset_id = "dataset1"
        mock_dataset2 = MagicMock()
        mock_dataset2.dataset_id = "dataset2"

        mock_bq_client.list_datasets.return_value = [mock_dataset1, mock_dataset2]

        client = BigQueryClient(client_config)
        datasets = await client.list_datasets()

        assert datasets == ["dataset1", "dataset2"]
        mock_bq_client.list_datasets.assert_called_once()

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_list_datasets_empty(self, mock_client_class, client_config):
        """Test listing datasets when none exist."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client
        mock_bq_client.list_datasets.return_value = []

        client = BigQueryClient(client_config)
        datasets = await client.list_datasets()

        assert datasets == []


class TestBigQueryClientTables:
    """Tests for table operations."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_list_tables(self, mock_client_class, client_config):
        """Test listing tables in a dataset."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_table1 = MagicMock()
        mock_table1.table_id = "table1"
        mock_table2 = MagicMock()
        mock_table2.table_id = "table2"

        mock_bq_client.list_tables.return_value = [mock_table1, mock_table2]

        client = BigQueryClient(client_config)
        tables = await client.list_tables("test_dataset")

        assert tables == ["table1", "table2"]
        mock_bq_client.list_tables.assert_called_once_with("test_dataset")

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_get_table_schema(self, mock_client_class, client_config):
        """Test getting table schema."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Mock table with schema
        mock_field1 = MagicMock()
        mock_field1.name = "id"
        mock_field1.field_type = "INTEGER"
        mock_field1.mode = "REQUIRED"
        mock_field1.description = "Primary key"

        mock_field2 = MagicMock()
        mock_field2.name = "email"
        mock_field2.field_type = "STRING"
        mock_field2.mode = "NULLABLE"
        mock_field2.description = None

        mock_table = MagicMock()
        mock_table.schema = [mock_field1, mock_field2]
        mock_bq_client.get_table.return_value = mock_table

        client = BigQueryClient(client_config)
        table_ref = TableReference(dataset_id="test_dataset", table_id="test_table")
        schema = await client.get_table_schema(table_ref)

        assert len(schema) == 2
        assert schema[0].name == "id"
        assert schema[0].type == "INTEGER"
        assert schema[0].mode == "REQUIRED"
        assert schema[0].description == "Primary key"
        assert schema[1].description == ""  # None converted to empty string

        mock_bq_client.get_table.assert_called_once_with("test-project.test_dataset.test_table")

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_query_table_basic(self, mock_client_class, client_config):
        """Test querying a table without filters."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Mock query execution
        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([{"id": 1}]))
        mock_results.total_rows = 1
        mock_field = MagicMock()
        mock_field.name = "id"
        mock_field.field_type = "INTEGER"
        mock_results.schema = [mock_field]

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        client = BigQueryClient(client_config)
        table_ref = TableReference(dataset_id="my_dataset", table_id="my_table")
        result = await client.query_table(table_ref)

        # Verify the query was constructed correctly
        call_args = mock_bq_client.query.call_args
        query = call_args[0][0]
        assert "SELECT * FROM `test-project.my_dataset.my_table`" in query
        assert "WHERE" not in query
        assert "LIMIT" not in query

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_query_table_with_where(self, mock_client_class, client_config):
        """Test querying a table with WHERE clause."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([]))
        mock_results.total_rows = 0
        mock_results.schema = []

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        client = BigQueryClient(client_config)
        table_ref = TableReference(dataset_id="my_dataset", table_id="my_table")
        await client.query_table(table_ref, where="status = 'active'")

        call_args = mock_bq_client.query.call_args
        query = call_args[0][0]
        assert "WHERE status = 'active'" in query

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_query_table_with_limit(self, mock_client_class, client_config):
        """Test querying a table with LIMIT."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([]))
        mock_results.total_rows = 0
        mock_results.schema = []

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        client = BigQueryClient(client_config)
        table_ref = TableReference(dataset_id="my_dataset", table_id="my_table")
        await client.query_table(table_ref, limit=10)

        call_args = mock_bq_client.query.call_args
        query = call_args[0][0]
        assert "LIMIT 10" in query

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_query_table_with_where_and_limit(self, mock_client_class, client_config):
        """Test querying a table with both WHERE and LIMIT."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_results = MagicMock()
        mock_results.__iter__ = Mock(return_value=iter([]))
        mock_results.total_rows = 0
        mock_results.schema = []

        mock_job = MagicMock()
        mock_job.result.return_value = mock_results
        mock_bq_client.query.return_value = mock_job

        client = BigQueryClient(client_config)
        table_ref = TableReference(dataset_id="my_dataset", table_id="my_table")
        await client.query_table(table_ref, where="id > 100", limit=50)

        call_args = mock_bq_client.query.call_args
        query = call_args[0][0]
        assert "WHERE id > 100" in query
        assert "LIMIT 50" in query


class TestParameterTypeConversion:
    """Tests for parameter type detection."""

    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_get_parameter_type_bool(self, mock_client_class, client_config):
        """Test boolean parameter type detection."""
        client = BigQueryClient(client_config)
        assert client._get_parameter_type(True) == "BOOL"
        assert client._get_parameter_type(False) == "BOOL"

    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_get_parameter_type_int(self, mock_client_class, client_config):
        """Test integer parameter type detection."""
        client = BigQueryClient(client_config)
        assert client._get_parameter_type(42) == "INT64"
        assert client._get_parameter_type(0) == "INT64"
        assert client._get_parameter_type(-100) == "INT64"

    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_get_parameter_type_float(self, mock_client_class, client_config):
        """Test float parameter type detection."""
        client = BigQueryClient(client_config)
        assert client._get_parameter_type(3.14) == "FLOAT64"
        assert client._get_parameter_type(0.0) == "FLOAT64"
        assert client._get_parameter_type(-99.9) == "FLOAT64"

    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_get_parameter_type_string(self, mock_client_class, client_config):
        """Test string parameter type detection."""
        client = BigQueryClient(client_config)
        assert client._get_parameter_type("hello") == "STRING"
        assert client._get_parameter_type("") == "STRING"

    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    def test_get_parameter_type_other(self, mock_client_class, client_config):
        """Test unknown type defaults to STRING."""
        client = BigQueryClient(client_config)
        assert client._get_parameter_type([1, 2, 3]) == "STRING"
        assert client._get_parameter_type({"key": "value"}) == "STRING"
        assert client._get_parameter_type(None) == "STRING"


class TestBigQueryClientRoutines:
    """Tests for table-valued function (TVF) operations."""

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_list_routines(self, mock_client_class, client_config):
        """Test listing table-valued functions in a dataset."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Mock routine (TVF)
        mock_routine = MagicMock()
        mock_routine.routine_id = "get_sales_by_region"
        mock_routine.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine.description = "Get sales data by region"

        # Mock routine arguments
        mock_arg1 = MagicMock()
        mock_arg1.name = "start_date"
        mock_arg1.data_type = MagicMock()
        mock_arg1.data_type.type_kind = "DATE"
        mock_arg1.description = "Start date for range"

        mock_arg2 = MagicMock()
        mock_arg2.name = "end_date"
        mock_arg2.data_type = MagicMock()
        mock_arg2.data_type.type_kind = "DATE"
        mock_arg2.description = "End date for range"

        mock_routine.arguments = [mock_arg1, mock_arg2]

        # Mock return table type
        mock_return_field1 = MagicMock()
        mock_return_field1.name = "region"
        mock_return_field1.type_ = MagicMock()
        mock_return_field1.type_.type_kind = "STRING"
        mock_return_field1.description = "Region name"

        mock_return_field2 = MagicMock()
        mock_return_field2.name = "total_sales"
        mock_return_field2.type_ = MagicMock()
        mock_return_field2.type_.type_kind = "FLOAT64"
        mock_return_field2.description = None

        mock_return_table = MagicMock()
        mock_return_table.columns = [mock_return_field1, mock_return_field2]
        mock_routine.return_table_type = mock_return_table

        # Mock non-TVF routine (should be filtered out)
        mock_scalar_function = MagicMock()
        mock_scalar_function.type_ = "SCALAR_FUNCTION"

        mock_bq_client.list_routines.return_value = [mock_routine, mock_scalar_function]

        client = BigQueryClient(client_config)
        routines = await client.list_routines("analytics")

        assert len(routines) == 1  # Only TVF, not scalar function
        assert isinstance(routines[0], RoutineInfo)
        assert routines[0].routine_id == "get_sales_by_region"
        assert routines[0].dataset_id == "analytics"
        assert routines[0].description == "Get sales data by region"
        assert len(routines[0].parameters) == 2
        assert routines[0].parameters[0].name == "start_date"
        assert routines[0].parameters[0].type == "DATE"
        assert routines[0].parameters[1].name == "end_date"
        assert len(routines[0].return_schema) == 2
        assert routines[0].return_schema[0].name == "region"
        assert routines[0].return_schema[1].name == "total_sales"

        mock_bq_client.list_routines.assert_called_once_with("analytics")

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_list_routines_empty(self, mock_client_class, client_config):
        """Test listing routines when dataset has no TVFs."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client
        mock_bq_client.list_routines.return_value = []

        client = BigQueryClient(client_config)
        routines = await client.list_routines("empty_dataset")

        assert routines == []

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_list_routines_filters_non_tvf(self, mock_client_class, client_config):
        """Test that list_routines filters out non-TVF routines."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Create multiple routine types
        mock_scalar = MagicMock()
        mock_scalar.type_ = "SCALAR_FUNCTION"

        mock_procedure = MagicMock()
        mock_procedure.type_ = "PROCEDURE"

        mock_bq_client.list_routines.return_value = [mock_scalar, mock_procedure]

        client = BigQueryClient(client_config)
        routines = await client.list_routines("test_dataset")

        assert routines == []  # No TVFs in the list

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_get_routine_info(self, mock_client_class, client_config):
        """Test getting detailed info about a specific TVF."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        # Mock routine
        mock_routine = MagicMock()
        mock_routine.routine_id = "calculate_metrics"
        mock_routine.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine.description = "Calculate various metrics"

        # Mock argument
        mock_arg = MagicMock()
        mock_arg.name = "metric_date"
        mock_arg.data_type = MagicMock()
        mock_arg.data_type.type_kind = "DATE"
        mock_arg.description = "Date for metrics"
        mock_routine.arguments = [mock_arg]

        # Mock return schema
        mock_return_field = MagicMock()
        mock_return_field.name = "metric_value"
        mock_return_field.type_ = MagicMock()
        mock_return_field.type_.type_kind = "FLOAT64"
        mock_return_field.description = "Calculated metric value"

        mock_return_table = MagicMock()
        mock_return_table.columns = [mock_return_field]
        mock_routine.return_table_type = mock_return_table

        mock_bq_client.get_routine.return_value = mock_routine

        client = BigQueryClient(client_config)
        routine_info = await client.get_routine_info("analytics", "calculate_metrics")

        assert isinstance(routine_info, RoutineInfo)
        assert routine_info.routine_id == "calculate_metrics"
        assert routine_info.dataset_id == "analytics"
        assert routine_info.description == "Calculate various metrics"
        assert len(routine_info.parameters) == 1
        assert routine_info.parameters[0].name == "metric_date"
        assert routine_info.parameters[0].required is True  # TVF params always required
        assert len(routine_info.return_schema) == 1
        assert routine_info.return_schema[0].name == "metric_value"

        mock_bq_client.get_routine.assert_called_once_with(
            "test-project.analytics.calculate_metrics"
        )

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_get_routine_info_no_parameters(self, mock_client_class, client_config):
        """Test getting info for a TVF with no parameters."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        mock_routine = MagicMock()
        mock_routine.routine_id = "simple_tvf"
        mock_routine.type_ = "TABLE_VALUED_FUNCTION"
        mock_routine.description = "Simple TVF with no params"
        mock_routine.arguments = None  # No arguments
        mock_routine.return_table_type = None  # No return schema defined

        mock_bq_client.get_routine.return_value = mock_routine

        client = BigQueryClient(client_config)
        routine_info = await client.get_routine_info("test_dataset", "simple_tvf")

        assert routine_info.routine_id == "simple_tvf"
        assert routine_info.parameters == []
        assert routine_info.return_schema == []

    @pytest.mark.asyncio
    @patch("bigquery_mcp.bigquery_client.bigquery.Client")
    async def test_routine_to_info_conversion(self, mock_client_class, client_config):
        """Test the _routine_to_info helper method."""
        mock_bq_client = MagicMock()
        mock_client_class.return_value = mock_bq_client

        client = BigQueryClient(client_config)

        # Create a mock routine
        mock_routine = MagicMock()
        mock_routine.routine_id = "test_func"
        mock_routine.description = "Test function"

        # Mock parameter with all fields
        mock_param = MagicMock()
        mock_param.name = "test_param"
        mock_param.data_type = MagicMock()
        mock_param.data_type.type_kind = "STRING"
        mock_param.description = "Test parameter description"
        mock_routine.arguments = [mock_param]

        # Mock return type
        mock_return_col = MagicMock()
        mock_return_col.name = "result"
        mock_return_col.type_ = MagicMock()
        mock_return_col.type_.type_kind = "INT64"
        mock_return_col.description = "Result column"

        mock_return_table = MagicMock()
        mock_return_table.columns = [mock_return_col]
        mock_routine.return_table_type = mock_return_table

        # Convert
        routine_info = client._routine_to_info(mock_routine, "my_dataset")

        assert routine_info.routine_id == "test_func"
        assert routine_info.dataset_id == "my_dataset"
        assert routine_info.description == "Test function"
        assert len(routine_info.parameters) == 1
        assert routine_info.parameters[0].name == "test_param"
        assert routine_info.parameters[0].type == "STRING"
        assert routine_info.parameters[0].description == "Test parameter description"
        assert routine_info.parameters[0].default is None
        assert len(routine_info.return_schema) == 1
        assert routine_info.return_schema[0].name == "result"
        assert routine_info.return_schema[0].type == "INT64"

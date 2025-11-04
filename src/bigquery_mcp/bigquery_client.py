from typing import Any

from google.cloud import bigquery
from google.oauth2 import service_account

from .models import (
    BigQueryConfig,
    QueryParameter,
    QueryResult,
    RoutineInfo,
    SchemaField,
    TableReference,
)


class BigQueryClient:
    def __init__(self, config: BigQueryConfig):
        self.config = config
        self._credentials = None

        # Load credentials once if specified
        if config.credentials_path:
            self._credentials = service_account.Credentials.from_service_account_file(
                config.credentials_path
            )

        # Create default client with base project
        if self._credentials:
            self.client = bigquery.Client(
                project=config.project_id, credentials=self._credentials, location=config.location
            )
        else:
            self.client = bigquery.Client(project=config.project_id, location=config.location)

    def _get_client_for_project(self, project_id: str) -> bigquery.Client:
        """Get or create a BigQuery client for a specific project."""
        if self._credentials:
            return bigquery.Client(
                project=project_id, credentials=self._credentials, location=self.config.location
            )
        else:
            return bigquery.Client(project=project_id, location=self.config.location)

    async def execute_query(
        self,
        query: str,
        parameters: dict[str, Any] | None = None,
        max_results: int | None = None,
        project_id: str | None = None,
    ) -> QueryResult:
        job_config = bigquery.QueryJobConfig()

        if parameters:
            query_parameters = []
            for key, value in parameters.items():
                param_type = self._get_parameter_type(value)
                query_parameters.append(bigquery.ScalarQueryParameter(key, param_type, value))
            job_config.query_parameters = query_parameters

        # Use specified project or default
        client = self._get_client_for_project(project_id) if project_id else self.client
        query_job = client.query(query, job_config=job_config)
        results = query_job.result(max_results=max_results or self.config.max_results)

        rows = [dict(row) for row in results]
        schema_fields = []
        for field in results.schema:
            # Handle both real BigQuery fields and test mocks
            mode = getattr(field, "mode", None)
            description = getattr(field, "description", None)

            # Convert mock objects to None for tests
            if mode is not None and not isinstance(mode, str):
                mode = None
            if description is not None and not isinstance(description, str):
                description = None

            schema_fields.append(
                SchemaField(
                    name=field.name,
                    type=field.field_type,
                    mode=mode,
                    description=description,
                )
            )

        return QueryResult(
            rows=rows, total_rows=results.total_rows or len(rows), schema_fields=schema_fields
        )

    async def list_datasets(self, project_id: str | None = None) -> list[str]:
        client = self._get_client_for_project(project_id) if project_id else self.client
        datasets = list(client.list_datasets())
        return [dataset.dataset_id for dataset in datasets]

    async def list_tables(self, dataset_id: str, project_id: str | None = None) -> list[str]:
        client = self._get_client_for_project(project_id) if project_id else self.client
        tables = list(client.list_tables(dataset_id))
        return [table.table_id for table in tables]

    async def get_table_schema(
        self, table_ref: TableReference, project_id: str | None = None
    ) -> list[SchemaField]:
        client = self._get_client_for_project(project_id) if project_id else self.client
        proj_id = project_id or self.config.project_id
        table = client.get_table(f"{proj_id}.{table_ref.dataset_id}.{table_ref.table_id}")
        return [
            SchemaField(
                name=field.name,
                type=field.field_type,
                mode=field.mode,
                description=field.description or "",
            )
            for field in table.schema
        ]

    async def query_table(
        self,
        table_ref: TableReference,
        limit: int | None = None,
        where: str | None = None,
        project_id: str | None = None,
    ) -> QueryResult:
        proj_id = project_id or self.config.project_id
        query = f"SELECT * FROM `{proj_id}.{table_ref.dataset_id}.{table_ref.table_id}`"

        if where:
            query += f" WHERE {where}"

        if limit:
            query += f" LIMIT {limit}"

        return await self.execute_query(query, project_id=project_id)

    async def list_routines(
        self, dataset_id: str, project_id: str | None = None
    ) -> list[RoutineInfo]:
        """List table-valued functions in a dataset."""
        client = self._get_client_for_project(project_id) if project_id else self.client
        routines = list(client.list_routines(dataset_id))
        result = []

        for routine in routines:
            if routine.type_ == "TABLE_VALUED_FUNCTION":
                result.append(self._routine_to_info(routine, dataset_id))

        return result

    async def get_routine_info(
        self, dataset_id: str, routine_id: str, project_id: str | None = None
    ) -> RoutineInfo:
        """Get detailed information about a specific table-valued function."""
        client = self._get_client_for_project(project_id) if project_id else self.client
        proj_id = project_id or self.config.project_id
        routine = client.get_routine(f"{proj_id}.{dataset_id}.{routine_id}")
        return self._routine_to_info(routine, dataset_id)

    def _routine_to_info(self, routine: Any, dataset_id: str) -> RoutineInfo:
        """Helper to convert BigQuery Routine to RoutineInfo model."""
        params = []
        if routine.arguments:
            for arg in routine.arguments:
                params.append(
                    QueryParameter(
                        name=arg.name,
                        type=arg.data_type.type_kind,
                        description=getattr(arg, "description", None) or "",
                        required=True,  # TVF parameters are always required
                        default=None,
                    )
                )

        return_schema = []
        if routine.return_table_type and hasattr(routine.return_table_type, "columns"):
            for field in routine.return_table_type.columns:
                return_schema.append(
                    SchemaField(
                        name=field.name,
                        type=field.type_.type_kind,
                        mode=None,
                        description=getattr(field, "description", None),
                    )
                )

        return RoutineInfo(
            routine_id=routine.routine_id,
            dataset_id=dataset_id,
            description=routine.description,
            parameters=params,
            return_schema=return_schema,
        )

    def _get_parameter_type(self, value: Any) -> str:
        if isinstance(value, bool):
            return "BOOL"
        elif isinstance(value, int):
            return "INT64"
        elif isinstance(value, float):
            return "FLOAT64"
        elif isinstance(value, str):
            return "STRING"
        else:
            return "STRING"

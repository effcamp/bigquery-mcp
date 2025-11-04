import logging
from pathlib import Path
from typing import Any

import yaml

from .models import CatalogQuery, QueryCatalog

logger = logging.getLogger(__name__)


class QueryCatalogManager:
    """Manages a catalog of pre-defined BigQuery queries."""

    def __init__(self, catalog_dir: Path | str | None = None):
        """
        Initialize the query catalog manager.

        Args:
            catalog_dir: Directory containing query YAML files. Defaults to config/queries/
        """
        if catalog_dir is None:
            catalog_dir = Path("config/queries")
        self.catalog_dir = Path(catalog_dir)
        self.queries: dict[str, CatalogQuery] = {}
        self._load_catalog()

    def _load_catalog(self) -> None:
        """Load all query definitions from YAML+SQL files in the catalog directory."""
        if not self.catalog_dir.exists():
            logger.warning(f"Query catalog directory not found: {self.catalog_dir}")
            logger.info("No catalog queries will be available. Create queries in config/queries/")
            return

        # Find all YAML metadata files (recursively search subdirectories)
        yaml_files = list(self.catalog_dir.rglob("*.yaml")) + list(self.catalog_dir.rglob("*.yml"))

        if not yaml_files:
            logger.warning(f"No YAML files found in query catalog directory: {self.catalog_dir}")
            return

        for yaml_file in yaml_files:
            # Skip README files
            if yaml_file.name.upper().startswith("README"):
                continue

            try:
                with open(yaml_file) as f:
                    data = yaml.safe_load(f)

                # New format: single query per file with SQL in separate file
                if data and "id" in data:
                    query_data = data

                    # Look for corresponding .sql file
                    sql_file = yaml_file.with_suffix(".sql")
                    if sql_file.exists():
                        with open(sql_file) as f:
                            sql_content = f.read()
                        query_data["sql"] = sql_content
                    else:
                        logger.warning(
                            f"No SQL file found for {yaml_file.name}, expected {sql_file.name}"
                        )
                        continue

                    query = CatalogQuery(**query_data)
                    if query.id in self.queries:
                        logger.warning(
                            f"Duplicate query ID '{query.id}' in {yaml_file}, overwriting previous"
                        )
                    self.queries[query.id] = query
                    logger.info(
                        f"Loaded query: {query.id} from {yaml_file.relative_to(self.catalog_dir)}"
                    )

                # Old format: multiple queries in one YAML with inline SQL
                elif data and "queries" in data:
                    catalog = QueryCatalog(**data)
                    for query in catalog.queries:
                        if query.id in self.queries:
                            logger.warning(
                                f"Duplicate query ID '{query.id}' in {yaml_file}, overwriting previous"
                            )
                        self.queries[query.id] = query
                        logger.info(f"Loaded query: {query.id} from {yaml_file.name}")
                else:
                    logger.warning(
                        f"Skipping {yaml_file}: invalid format (needs 'id' or 'queries' key)"
                    )

            except Exception as e:
                logger.error(f"Error loading query from {yaml_file}: {e}")

        logger.info(f"Loaded {len(self.queries)} queries from catalog")

    def get_query(self, query_id: str) -> CatalogQuery | None:
        """Get a specific query by ID."""
        return self.queries.get(query_id)

    def list_queries(self) -> list[CatalogQuery]:
        """List all available queries."""
        return list(self.queries.values())

    def search_queries(
        self, search_term: str | None = None, tags: list[str] | None = None
    ) -> list[CatalogQuery]:
        """
        Search queries by term or tags.

        Args:
            search_term: Search in query name, description, and tags
            tags: Filter by specific tags (any match)

        Returns:
            List of matching queries
        """
        results = self.list_queries()

        if search_term:
            search_lower = search_term.lower()
            results = [
                q
                for q in results
                if search_lower in q.name.lower()
                or search_lower in q.description.lower()
                or any(search_lower in tag.lower() for tag in q.tags)
            ]

        if tags:
            tag_set = {t.lower() for t in tags}
            results = [q for q in results if any(t.lower() in tag_set for t in q.tags)]

        return results

    def get_query_resource_uri(self, query_id: str) -> str:
        """Get the MCP resource URI for a query."""
        return f"bigquery://queries/{query_id}"

    def validate_parameters(
        self, query: CatalogQuery, parameters: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Validate and process parameters for a catalog query.

        Args:
            query: The catalog query
            parameters: User-provided parameters

        Returns:
            Validated parameters with defaults applied

        Raises:
            ValueError: If required parameters are missing or invalid
        """
        validated = {}

        for param_def in query.parameters:
            param_name = param_def.name
            param_value = parameters.get(param_name)

            # Check required parameters
            if param_value is None:
                if param_def.required and param_def.default is None:
                    raise ValueError(f"Required parameter '{param_name}' is missing")
                param_value = param_def.default

            # Skip if still None (optional parameter not provided)
            if param_value is None:
                continue

            # Type validation (basic)
            try:
                validated[param_name] = self._convert_parameter_type(param_value, param_def.type)
            except (ValueError, TypeError) as e:
                raise ValueError(f"Invalid value for parameter '{param_name}': {e}") from e

        return validated

    def _convert_parameter_type(self, value: Any, param_type: str) -> Any:
        """Convert parameter value to the expected type."""
        param_type = param_type.upper()

        if param_type == "STRING":
            return str(value)
        elif param_type == "INT64":
            return int(value)
        elif param_type == "FLOAT64":
            return float(value)
        elif param_type == "BOOL":
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes")
            return bool(value)
        elif param_type in ("DATE", "TIMESTAMP"):
            # Keep as string, BigQuery will handle the conversion
            return str(value)
        else:
            # Unknown type, pass through as string
            return str(value)

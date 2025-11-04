import os
from pathlib import Path

import yaml

from .models import BigQueryConfig


def load_config(config_path: str | None = None) -> BigQueryConfig:
    if config_path is None:
        config_path = os.getenv("BIGQUERY_MCP_CONFIG", "config/bigquery.yaml")

    config_file = Path(config_path)

    if not config_file.exists():
        project_id = os.getenv("GCP_PROJECT_ID")
        if not project_id:
            raise ValueError(f"Config file not found at {config_path} and GCP_PROJECT_ID not set")

        return BigQueryConfig(
            project_id=project_id,
            dataset_id=os.getenv("GCP_DATASET_ID"),
            credentials_path=os.getenv("GOOGLE_APPLICATION_CREDENTIALS"),
            location=os.getenv("GCP_LOCATION", "US"),
            max_results=int(os.getenv("GCP_MAX_RESULTS", "1000")),
            environments=None,
            default_environment=None,
        )

    with open(config_file) as f:
        config_data = yaml.safe_load(f)

    return BigQueryConfig(**config_data)


def get_project_for_environment(
    config: BigQueryConfig, environment: str | None = None
) -> tuple[str, str | None]:
    """
    Get the project_id and dataset_id for a given environment.

    Args:
        config: The BigQuery configuration
        environment: The environment name (e.g., 'dev', 'qa', 'alpha', 'prod')
                    If None, uses default_environment or base project_id

    Returns:
        Tuple of (project_id, dataset_id)

    Raises:
        ValueError: If environment is specified but not found in config
    """
    # If no environment specified, use default
    if environment is None:
        environment = config.default_environment

    # If still no environment, use base config
    if environment is None:
        return config.project_id, config.dataset_id

    # Look up environment in mappings
    if config.environments is None or environment not in config.environments:
        available = list(config.environments.keys()) if config.environments else []
        raise ValueError(
            f"Environment '{environment}' not found. Available environments: {available}"
        )

    env_config = config.environments[environment]
    # Use environment-specific dataset or fall back to default
    dataset_id = env_config.dataset_id or config.dataset_id

    return env_config.project_id, dataset_id

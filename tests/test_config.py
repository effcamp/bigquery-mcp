"""Tests for the config module."""

import os
from pathlib import Path

import pytest

from bigquery_mcp.config import load_config
from bigquery_mcp.models import BigQueryConfig


def test_load_config_from_file(temp_config_file):
    """Test loading configuration from a YAML file."""
    config = load_config(str(temp_config_file))

    assert config.project_id == "test-project-from-file"
    assert config.dataset_id == "test_dataset"
    assert config.location == "EU"
    assert config.max_results == 500


def test_load_config_from_env_vars(env_vars, monkeypatch):
    """Test loading configuration from environment variables when file doesn't exist."""
    env_vars(
        GCP_PROJECT_ID="env-project",
        GCP_DATASET_ID="env_dataset",
        GOOGLE_APPLICATION_CREDENTIALS="/path/to/env/creds.json",
        GCP_LOCATION="EU",
        GCP_MAX_RESULTS="2000",
    )

    # Point to non-existent file to force env var loading
    config = load_config("nonexistent.yaml")

    assert config.project_id == "env-project"
    assert config.dataset_id == "env_dataset"
    assert config.credentials_path == "/path/to/env/creds.json"
    assert config.location == "EU"
    assert config.max_results == 2000


def test_load_config_env_vars_with_defaults(env_vars):
    """Test loading config from env vars uses defaults for optional fields."""
    env_vars(GCP_PROJECT_ID="env-project-minimal")

    config = load_config("nonexistent.yaml")

    assert config.project_id == "env-project-minimal"
    assert config.dataset_id is None
    assert config.credentials_path is None
    assert config.location == "US"  # default
    assert config.max_results == 1000  # default


def test_load_config_missing_file_and_env_raises_error(monkeypatch):
    """Test that missing config file and env var raises ValueError."""
    # Ensure GCP_PROJECT_ID is not set
    monkeypatch.delenv("GCP_PROJECT_ID", raising=False)

    with pytest.raises(ValueError, match="Config file not found.*and GCP_PROJECT_ID not set"):
        load_config("nonexistent.yaml")


def test_load_config_default_path(temp_config_file, monkeypatch):
    """Test loading config from default path."""
    # Create config directory and file
    config_dir = temp_config_file.parent.parent / "config"
    config_dir.mkdir(exist_ok=True)
    default_config = config_dir / "bigquery.yaml"

    # Copy temp file content to default location
    default_config.write_text(temp_config_file.read_text())

    # Change to parent directory so default path resolves correctly
    monkeypatch.chdir(temp_config_file.parent.parent)

    config = load_config()

    assert config.project_id == "test-project-from-file"


def test_load_config_custom_env_var_path(temp_config_file, monkeypatch):
    """Test loading config from path specified in BIGQUERY_MCP_CONFIG env var."""
    monkeypatch.setenv("BIGQUERY_MCP_CONFIG", str(temp_config_file))

    config = load_config()

    assert config.project_id == "test-project-from-file"


def test_load_config_explicit_path_overrides_env(temp_config_file, tmp_path, monkeypatch):
    """Test that explicit path parameter takes precedence over env var."""
    # Create another config file
    other_config = tmp_path / "other.yaml"
    import yaml

    with open(other_config, "w") as f:
        yaml.dump({"project_id": "other-project", "max_results": 777}, f)

    # Set env var to temp_config_file
    monkeypatch.setenv("BIGQUERY_MCP_CONFIG", str(temp_config_file))

    # Load with explicit path to other_config
    config = load_config(str(other_config))

    assert config.project_id == "other-project"
    assert config.max_results == 777


def test_load_config_validates_yaml_structure(tmp_path):
    """Test that config validation works for Pydantic models."""
    config_file = tmp_path / "invalid.yaml"
    import yaml

    # Missing required project_id field
    with open(config_file, "w") as f:
        yaml.dump({"dataset_id": "some_dataset"}, f)

    with pytest.raises(Exception):  # Pydantic will raise a validation error
        load_config(str(config_file))


def test_config_file_with_minimal_fields(tmp_path):
    """Test config file with only required fields."""
    config_file = tmp_path / "minimal.yaml"
    import yaml

    with open(config_file, "w") as f:
        yaml.dump({"project_id": "minimal-project"}, f)

    config = load_config(str(config_file))

    assert config.project_id == "minimal-project"
    assert config.dataset_id is None
    assert config.credentials_path is None
    assert config.location == "US"
    assert config.max_results == 1000

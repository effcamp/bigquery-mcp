# BigQuery sample queries

# List all tables in a dataset
SELECT table_name, table_type, creation_time
FROM `project.dataset.INFORMATION_SCHEMA.TABLES`
ORDER BY creation_time DESC;

# Query with parameters (use @param_name syntax)
SELECT *
FROM `project.dataset.table`
WHERE name = @name
  AND created_date >= @start_date
LIMIT @limit;

# Get table row count
SELECT COUNT(*) as row_count
FROM `project.dataset.table`;

# Sample data query
SELECT *
FROM `project.dataset.table`
LIMIT 10;

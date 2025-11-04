# BigQuery MCP Query Catalog

This directory contains pre-defined BigQuery queries that can be executed through the MCP server without writing SQL ad-hoc. The query catalog helps reduce LLM context window usage and ensures consistent, tested queries for common business operations.

## Directory Structure

Queries are organized in subdirectories by category, with each query consisting of two files:

```
config/queries/
├── README.md
├── reconciliation/
│   ├── account_balance_reconciliation.yaml  # Query metadata
│   ├── account_balance_reconciliation.sql   # SQL query
│   ├── wallet_balance_reconciliation.yaml
│   └── wallet_balance_reconciliation.sql
└── reporting/
    ├── daily_transaction_summary.yaml
    ├── daily_transaction_summary.sql
    ├── customer_lifetime_value.yaml
    └── customer_lifetime_value.sql
```

## File Format

Each query consists of **two files**:

### 1. YAML Metadata File (`query_name.yaml`)

Contains query metadata and parameters:

```yaml
id: unique_query_identifier
name: Human Readable Query Name
description: |
  Detailed description of what this query does.
  Can be multiple lines.
category: category_name  # e.g., "reconciliation", "reporting"
tags:  # For search and discovery
  - tag1
  - tag2
parameters:  # Optional: query parameters
  - name: param_name
    type: STRING|INT64|FLOAT64|BOOL|DATE|TIMESTAMP
    description: Parameter description
    required: true|false
    default: default_value  # Optional
```

### 2. SQL File (`query_name.sql`)

Contains the actual SQL query:

```sql
-- Query description comment

SELECT
    column1,
    column2
FROM `{project_id}.{dataset}.table_name`
WHERE date = @param_name
ORDER BY column1
```

## Benefits of Separate SQL Files

✅ **Editor Support**: Syntax highlighting, autocomplete, and linting  
✅ **SQL Linting**: Use sqlfluff for consistent formatting  
✅ **Version Control**: Better diffs and merge conflict resolution  
✅ **Testing**: Easier to test SQL in BigQuery console  
✅ **Maintainability**: Clear separation of metadata and logic

## Template Variables

Your SQL can use these template variables (replaced at runtime):

- `{project_id}` - The configured GCP project ID
- `{dataset}` - The configured dataset ID (if set)

## Parameter Placeholders

Use BigQuery's named parameter syntax:

- `@param_name` - Will be replaced with the parameter value
- Parameters are type-safe based on the `type` field in YAML

## Creating a New Query

### 1. Choose a Category

Organize your query in an appropriate subdirectory:
- `reconciliation/` - Balance checks, transaction matching
- `reporting/` - Business reports and analytics
- Create new subdirectories as needed

### 2. Create Metadata File

Create `your_query_name.yaml`:

```yaml
id: your_query_name
name: Your Query Name
description: |
  What this query does and when to use it.
  Help the LLM understand when this query is appropriate.
category: your_category
tags:
  - keyword1
  - keyword2
parameters:
  - name: start_date
    type: DATE
    description: Start date (YYYY-MM-DD)
    required: true
```

### 3. Create SQL File

Create `your_query_name.sql`:

```sql
-- Your Query Name
-- Brief description of what the query does

SELECT
    column1,
    column2
FROM `{project_id}.{dataset}.table_name`
WHERE date >= @start_date
ORDER BY column1
```

### 4. Test Your Query

Before adding to the catalog:

```bash
# Lint the SQL
make lint-sql

# Format the SQL
make format-sql
```

Then test in BigQuery console with sample parameters.

### 5. Reload the Server

Restart the MCP server to load the new query:

```bash
uv run bigquery-mcp
```

## Development Tools

### Format SQL

```bash
make format-sql
```

This uses `sqlfluff` to format all SQL files according to the BigQuery dialect.

### Lint SQL

```bash
make lint-sql
```

Checks SQL files for style issues and potential problems.

### Format Everything

```bash
make format
```

Formats both Python and SQL files.

## SQL Style Guide

Follow these conventions for consistency:

### Keywords and Functions
```sql
-- Use UPPERCASE for SQL keywords and functions
SELECT COUNT(*), SUM(amount)
FROM table_name
WHERE status = 'active'
```

### Indentation
```sql
-- Use 4 spaces for indentation
SELECT
    column1,
    column2,
    SUM(column3) AS total
FROM table_name
WHERE condition = true
GROUP BY column1, column2
```

### CTEs (Common Table Expressions)
```sql
-- Use CTEs for complex queries
WITH daily_totals AS (
    SELECT
        DATE(timestamp) AS date,
        SUM(amount) AS total
    FROM transactions
    GROUP BY date
),

monthly_totals AS (
    SELECT
        DATE_TRUNC(date, MONTH) AS month,
        SUM(total) AS monthly_total
    FROM daily_totals
    GROUP BY month
)

SELECT *
FROM monthly_totals
WHERE month >= @start_month
```

## Best Practices

1. **Use Descriptive IDs**: Make query IDs clear and searchable
2. **Add Good Descriptions**: Help the LLM understand when to use your query
3. **Tag Appropriately**: Tags help with discovery and organization
4. **Parameterize Wisely**: Use parameters for values that change (dates, thresholds)
5. **Test Your SQL**: Validate queries in BigQuery before adding to the catalog
6. **Document Parameters**: Clear parameter descriptions help users provide correct values
7. **Set Sensible Defaults**: For optional parameters, provide reasonable defaults

## Examples

See the included examples:

- **reconciliation/** - Account, wallet, and transaction reconciliation queries
- **reporting/** - Daily summaries, LTV reports, revenue breakdowns

## Troubleshooting

### Query Not Loading

1. Check YAML syntax: `python -c "import yaml; yaml.safe_load(open('your_query.yaml'))"`
2. Ensure SQL file exists with same base name
3. Check server logs for errors
4. Verify file is not named `README.yaml`

### SQL Linting Errors

```bash
# See specific errors
make lint-sql

# Auto-fix formatting issues
make format-sql
```

### Parameter Issues

- Verify parameter names match between YAML and SQL (`@param_name`)
- Check parameter types (DATE needs YYYY-MM-DD format)
- Ensure required parameters are marked correctly

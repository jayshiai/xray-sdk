# X-Ray API: `/api/query` Endpoint Documentation

## Overview

The `/api/query` endpoint provides advanced querying capabilities for cross-pipeline analysis. It allows filtering, sorting, and retrieving runs, steps, and their associated metrics in a single request.

---

## Endpoint Details

- **Method**: `POST`
- **URL**: `/api/query`
- **Content-Type**: `application/json`

---

## Request Format

```json
{
  "filters": {
    "run.<field>": <value>,
    "step.<field>": <value>,
    "metrics.<field>": <value>
  },
  "sort": {
    "<field>": "asc|desc"
  },
  "limit": <number>
}
```

### Fields

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `filters` | Object | No | `{}` | Filter criteria for the query |
| `sort` | Object | No | `{"started_at": "desc"}` | Sort order for results |
| `limit` | Number | No | `100` | Maximum number of results (max 1000) |

---

## Available Filters

### 1. Run Filters (`run.<field>`)

Filters by fields in the `runs` table.

| Field | Type | Operators | Description |
|-------|------|-----------|-------------|
| `run_id` | String | `$eq`, `$contains` | Unique identifier of the run |
| `name` | String | `$eq`, `$contains` | Name of the run/pipeline |
| `metadata` | JSONB | N/A | Metadata object (not directly filterable) |
| `started_at` | Timestamp | N/A | When the run started |
| `ended_at` | Timestamp | N/A | When the run ended |

### 2. Step Filters (`step.<field>`)

Filters by fields in the `steps` table.

| Field | Type | Operators | Description |
|-------|------|-----------|-------------|
| `step_id` | String | `$eq`, `$contains` | Unique identifier of the step |
| `run_id` | String | `$eq`, `$contains` | Parent run identifier |
| `parent_step_id` | String | `$eq`, `$contains` | Parent step identifier |
| `depth` | Integer | `$eq`, `$gt`, `$lt`, `$gte`, `$lte`, `$ne` | Depth in the step hierarchy |
| `name` | String | `$eq`, `$contains` | Name of the step |
| `input` | JSONB | N/A | Input data object |
| `output` | JSONB | N/A | Output data object |
| `metadata` | JSONB | N/A | Metadata object |
| `started_at` | Timestamp | N/A | When the step started |
| `ended_at` | Timestamp | N/A | When the step ended |

### 3. Metrics Filters (`metrics.<field>`)

Filters by aggregated metrics from the `decision_summary` materialized view.

| Field | Type | Operators | Description |
|-------|------|-----------|-------------|
| `total_decisions` | Integer | `$eq`, `$gt`, `$lt`, `$gte`, `$lte`, `$ne` | Total number of decisions for the step |
| `accepted_count` | Integer | `$eq`, `$gt`, `$lt`, `$gte`, `$lte`, `$ne` | Number of accepted decisions |
| `rejected_count` | Integer | `$eq`, `$gt`, `$lt`, `$gte`, `$lte`, `$ne` | Number of rejected decisions |
| `rejection_rate` | Decimal | `$eq`, `$gt`, `$lt`, `$gte`, `$lte`, `$ne` | Ratio of rejected to total (0.0 to 1.0) |

---

## Operators

### Numeric Operators (for Metrics and Step Depth)

| Operator | Meaning | Example |
|----------|---------|---------|
| `$eq` | Equal to | `{"$eq": 5}` |
| `$gt` | Greater than | `{"$gt": 0.5}` |
| `$lt` | Less than | `{"$lt": 100}` |
| `$gte` | Greater than or equal to | `{"$gte": 0}` |
| `$lte` | Less than or equal to | `{"$lte": 1}` |
| `$ne` | Not equal to | `{"$ne": 0}` |

### String Operators (for Run and Step Fields)

| Operator | Meaning | Example |
|----------|---------|---------|
| `$eq` | Exact match | `{"$eq": "my_pipeline"}` |
| `$contains` | Contains substring (case-insensitive) | `{"$contains": "filter"}` |

**Note**: For string fields, you can also use direct values without operators for exact matches:
```json
{"run.name": "competitor_selection"}
```

---

## Sorting Options

| Field | Direction | Description |
|-------|-----------|-------------|
| `started_at` | `asc`, `desc` | Sort by run start time (default: desc) |
| `rejection_rate` | `asc`, `desc` | Sort by rejection rate (only available when using metrics filters) |

---

## Response Format

```json
{
  "results": [
    {
      // Run fields
      "run_id": "uuid",
      "name": "pipeline_name",
      "metadata": {},
      "started_at": "2024-01-01T00:00:00Z",
      "ended_at": "2024-01-01T00:01:00Z",

      // Step fields
      "step_id": "uuid",
      "run_id": "uuid",
      "parent_step_id": "uuid",
      "depth": 0,
      "name": "step_name",
      "input": {},
      "output": {},
      "metadata": {},
      "started_at": "2024-01-01T00:00:00Z",
      "ended_at": "2024-01-01T00:00:10Z",

      // Metrics fields (only when using metrics filters)
      "total_decisions": 10,
      "accepted_count": 8,
      "rejected_count": 2,
      "rejection_rate": 0.2
    }
  ],
  "count": 1
}
```

---

## Example Queries

### 1. Get All Steps (No Filters)

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{}'
```

### 2. Filter by Run Name

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "run.name": "competitor_selection"
    }
  }'
```

### 3. Filter by Step Name (Contains)

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "step.name": {"$contains": "filter"}
    }
  }'
```

### 4. Filter by Rejection Rate

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.rejection_rate": {"$gt": 0.50}
    },
    "limit": 50
  }'
```

### 5. Filter by Multiple Metrics

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.rejection_rate": {"$gte": 0.0},
      "metrics.total_decisions": {"$gt": 5}
    },
    "limit": 100
  }'
```

### 6. Find High-Rejection Steps in a Specific Pipeline

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "run.name": "competitor_selection",
      "metrics.rejection_rate": {"$gt": 0.75}
    },
    "sort": {"rejection_rate": "desc"},
    "limit": 20
  }'
```

### 7. Get Steps with Many Decisions

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.total_decisions": {"$gte": 10}
    },
    "sort": {"metrics.total_decisions": "desc"},
    "limit": 50
  }'
```

### 8. Filter by Step Depth

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "step.depth": {"$eq": 0}
    },
    "limit": 100
  }'
```

### 9. Combined Filters (Run + Metrics)

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "run.name": {"$contains": "selection"},
      "metrics.accepted_count": {"$gt": 0}
    },
    "sort": {"started_at": "desc"},
    "limit": 100
  }'
```

### 10. Find Zero-Rejection Steps

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.rejection_rate": {"$eq": 0}
    },
    "sort": {"started_at": "desc"},
    "limit": 50
  }'
```

---

## Common Use Cases

### Finding Problematic Steps (High Rejection Rate)

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.rejection_rate": {"$gt": 0.8}
    },
    "sort": {"rejection_rate": "desc"},
    "limit": 50
  }'
```

### Finding Successful Steps (Zero Rejection)

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.rejection_rate": {"$eq": 0}
    },
    "sort": {"started_at": "desc"},
    "limit": 100
  }'
```

### Analyzing a Specific Pipeline

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "run.name": "my_pipeline",
      "metrics.rejection_rate": {"$gte": 0}
    },
    "sort": {"started_at": "desc"},
    "limit": 1000
  }'
```

### Finding High-Volume Steps

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {
      "metrics.total_decisions": {"$gt": 50}
    },
    "sort": {"metrics.total_decisions": "desc"},
    "limit": 20
  }'
```

### Finding Recent Activity

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "filters": {},
    "sort": {"started_at": "desc"},
    "limit": 50
  }'
```

---

## Important Notes

### Metrics Filtering Behavior

- When using any `metrics.*` filter, the endpoint automatically performs an `INNER JOIN` with the `decision_summary` materialized view.
- This means **only steps with decisions** will be returned when using metrics filters.
- Steps without any decisions will not appear in results when metrics filters are applied.

### Materialized View Refresh

The `decision_summary` materialized view is automatically refreshed after each batch ingest. This ensures metrics are up-to-date.

### Pagination

- Use the `limit` parameter to control the number of results.
- Maximum limit is 1000.
- For pagination, you would need to implement offset-based pagination (currently not supported directly in this endpoint).

### Error Handling

The endpoint returns `500` status code with an error message if:
- Invalid JSON in request body
- Invalid operator for field type
- Database errors

---

## TypeScript Types (for Frontend Integration)

```typescript
type Operator =
  | "$eq"
  | "$gt"
  | "$lt"
  | "$gte"
  | "$lte"
  | "$ne"
  | "$contains";

type FilterValue = string | number | { [K in Operator]?: string | number };

interface QueryRequest {
  filters?: {
    [key: `${"run"|"step"|"metrics"}.${string}`]: FilterValue;
  };
  sort?: {
    "started_at"?: "asc" | "desc";
    "rejection_rate"?: "asc" | "desc";
  };
  limit?: number;
}

interface QueryResponse {
  results: Array<{
    // Run fields
    run_id: string;
    name: string;
    metadata: Record<string, unknown>;
    started_at: string;
    ended_at: string | null;

    // Step fields
    step_id: string;
    run_id: string;
    parent_step_id: string | null;
    depth: number;
    name: string;
    input: Record<string, unknown> | null;
    output: Record<string, unknown> | null;
    metadata: Record<string, unknown>;
    started_at: string;
    ended_at: string | null;

    // Metrics fields (optional)
    total_decisions?: number;
    accepted_count?: number;
    rejected_count?: number;
    rejection_rate?: number;
  }>;
  count: number;
}
```

---

## Quick Reference

### All Operators Summary

| Category | Operators |
|----------|-----------|
| Numeric (metrics, depth) | `$eq`, `$gt`, `$lt`, `$gte`, `$lte`, `$ne` |
| String (run, step) | `$eq`, `$contains` |

### All Sortable Fields

| Field | Requires Metrics |
|-------|------------------|
| `started_at` | No |
| `rejection_rate` | Yes |

### All Filterable Fields

| Prefix | Fields |
|--------|--------|
| `run.` | `run_id`, `name` |
| `step.` | `step_id`, `run_id`, `parent_step_id`, `depth`, `name` |
| `metrics.` | `total_decisions`, `accepted_count`, `rejected_count`, `rejection_rate` |
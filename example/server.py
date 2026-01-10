import hashlib
import json
import logging
import os
import time
import traceback
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2 import pool, sql
from psycopg2.extras import Json, RealDictCursor
from flask import Flask, jsonify, request, g
from flask.json.provider import DefaultJSONProvider
from datetime import datetime, date

# Load .env file if it exists
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class CustomJSONProvider(DefaultJSONProvider):
    def default(self, obj):
        if isinstance(obj, datetime):
            # Return ISO format with microseconds
            return obj.isoformat()
        if isinstance(obj, date):
            return obj.isoformat()
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)


app = Flask(__name__)
app.json = CustomJSONProvider(app)

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "xray")
DB_USER = os.getenv("DB_USER", "xray")
DB_PASSWORD = os.getenv("DB_PASSWORD", "xray_password")
API_PORT = int(os.getenv("API_PORT", "8000"))
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

db_pool = None


def get_db_connection():
    """Get a connection from the pool."""
    if db_pool:
        conn = db_pool.getconn()
        return conn
    raise RuntimeError("Database pool not initialized")


def release_db_connection(conn):
    """Return a connection to the pool."""
    if db_pool:
        db_pool.putconn(conn)


@app.teardown_appcontext
def close_db(error):
    """Close database connection at end of request."""
    conn = getattr(g, "_database", None)
    if conn is not None:
        release_db_connection(conn)


def init_db_pool():
    """Initialize the database connection pool."""
    global db_pool
    db_pool = pool.SimpleConnectionPool(
        minconn=1,
        maxconn=20,
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )
    print(f"Database pool initialized: {DB_HOST}:{DB_PORT}/{DB_NAME}")


def _hash_data(data: Any) -> str:
    """Compute SHA256 hash of JSON-serialized data."""
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    db_status = "ok"
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        release_db_connection(conn)
    except Exception as e:
        db_status = f"error: {str(e)}"

    return jsonify({
        "status": "healthy" if db_status == "ok" else "degraded",
        "database": db_status,
        "timestamp": datetime.utcnow().isoformat(),
    })


@app.route("/api/ingest/batch", methods=["POST"])
def ingest_batch():
    """
    Ingest a batch of X-Ray data.

    Request body:
    {
        "items": [
            {"type": "run", "run_id": "...", ...},
            {"type": "step", "step_id": "...", ...}
        ]
    }
    """
    try:
        payload = request.get_json()
        if not payload or "items" not in payload:
            return jsonify({"error": "Missing 'items' in request body"}), 400

        items = payload["items"]
        processed = 0

        logger.info(f"Processing batch with {len(items)} items")

        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                for item in items:
                    item_type = item.get("type")
                    logger.debug(f"Processing item: {item_type} - {item}")

                    if item_type == "run":
                        cur.execute("""
                            INSERT INTO runs (run_id, name, metadata, started_at, ended_at)
                            VALUES (%s, %s, %s, to_timestamp(%s), to_timestamp(%s))
                            ON CONFLICT (run_id) DO UPDATE SET
                                name = EXCLUDED.name,
                                metadata = EXCLUDED.metadata,
                                ended_at = EXCLUDED.ended_at
                        """, (
                            item["run_id"],
                            item.get("name"),
                            Json(item.get("metadata", {})),
                            item.get("started_at"),
                            item.get("ended_at"),
                        ))
                        processed += 1

                    elif item_type == "step":
                        parent_id = item.get("parent_step_id")
                        depth = 0
                        if parent_id:
                            cur.execute("SELECT depth FROM steps WHERE step_id = %s", (parent_id,))
                            result = cur.fetchone()
                            if result:
                                depth = result[0] + 1

                        cur.execute("""
                            INSERT INTO steps (
                                step_id, run_id, parent_step_id, depth, name,
                                input, output, metadata, started_at, ended_at
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, to_timestamp(%s), to_timestamp(%s))
                            ON CONFLICT (step_id) DO UPDATE SET
                                input = EXCLUDED.input,
                                output = EXCLUDED.output,
                                metadata = EXCLUDED.metadata,
                                ended_at = EXCLUDED.ended_at
                        """, (
                            item["step_id"],
                            item.get("run_id"),
                            parent_id,
                            depth,
                            item.get("name"),
                            Json(item.get("input")),
                            Json(item.get("output")),
                            Json(item.get("metadata", {})),
                            item.get("started_at"),
                            item.get("ended_at"),
                        ))

                        decisions = item.get("decisions", [])
                        for decision in decisions:
                            cur.execute("""
                                INSERT INTO decisions (
                                    decision_id, step_id, candidate_id, status, reason, score, metadata
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (decision_id) DO NOTHING
                            """, (
                                str(uuid.uuid4()),
                                item["step_id"],
                                decision.get("candidate_id"),
                                decision.get("status"),
                                decision.get("reason"),
                                decision.get("score"),
                                Json(decision.get("metadata", {})),
                            ))

                        processed += 1

            conn.commit()

            # Refresh decision_summary materialized view after decisions are inserted
            try:
                with conn.cursor() as cur:
                    # Check if view has been initialized (has any rows from before this transaction)
                    # We check decisions count instead since REFRESH clears the view temporarily
                    cur.execute("SELECT COUNT(*) FROM decisions")
                    decisions_count = cur.fetchone()[0]

                    if decisions_count == 0:
                        # No decisions yet, nothing to refresh
                        pass
                    else:
                        # View exists (or we're creating it), refresh it
                        # Use non-concurrent refresh for simplicity - it's fast for small datasets
                        cur.execute("REFRESH MATERIALIZED VIEW decision_summary")
                        logger.info(f"Refreshed decision_summary ({decisions_count} decisions)")
                        # Explicitly commit the refresh
                        conn.commit()
            except Exception as e:
                # Log error but don't fail the ingest
                logger.error(f"Failed to refresh decision_summary: {e}")
                import traceback
                logger.error(traceback.format_exc())
        finally:
            release_db_connection(conn)

        return jsonify({"status": "ok", "processed": processed})

    except Exception as e:
        logger.error(f"Error ingesting batch: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({"error": str(e)}), 500


@app.route("/api/runs", methods=["GET"])
def list_runs():
    """
    List runs with optional filtering.

    Query params:
        - name: Filter by run name
        - limit: Maximum number of results (default: 100)
        - offset: Pagination offset (default: 0)
    """
    name_filter = request.args.get("name")
    limit = min(int(request.args.get("limit", 100)), 1000)
    offset = int(request.args.get("offset", 0))

    try:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                query = "SELECT * FROM runs WHERE 1=1"
                params = []

                if name_filter:
                    query += " AND name = %s"
                    params.append(name_filter)

                count_query = query.replace("*", "COUNT(*)")
                cur.execute(count_query, params)
                total = cur.fetchone()["count"]

                query += " ORDER BY started_at DESC LIMIT %s OFFSET %s"
                params.extend([limit, offset])

                cur.execute(query, params)
                runs = cur.fetchall()

        finally:
            release_db_connection(conn)

        return jsonify({
            "runs": [dict(r) for r in runs],
            "total": total,
            "offset": offset,
            "limit": limit,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/runs/<run_id>", methods=["GET"])
def get_run(run_id: str):
    """Get a specific run by ID with all steps."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM runs WHERE run_id = %s", (run_id,))
                run = cur.fetchone()

                if not run:
                    return jsonify({"error": "Run not found"}), 404

                run = dict(run)

                cur.execute("""
                    SELECT * FROM steps
                    WHERE run_id = %s
                    ORDER BY started_at
                """, (run_id,))
                run["steps"] = [dict(s) for s in cur.fetchall()]

        finally:
            release_db_connection(conn)

        return jsonify(run)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/runs/<run_id>/steps", methods=["GET"])
def get_run_steps(run_id: str):
    """Get all steps for a specific run."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT * FROM steps
                    WHERE run_id = %s
                    ORDER BY started_at
                """, (run_id,))
                steps = cur.fetchall()

        finally:
            release_db_connection(conn)

        return jsonify({"steps": [dict(s) for s in steps]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/steps/<step_id>", methods=["GET"])
def get_step(step_id: str):
    """Get a specific step by ID."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM steps WHERE step_id = %s", (step_id,))
                step = cur.fetchone()

                if not step:
                    return jsonify({"error": "Step not found"}), 404

        finally:
            release_db_connection(conn)

        return jsonify(dict(step))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/steps/<step_id>/decisions", methods=["GET"])
def get_step_decisions(step_id: str):
    """Get all decisions for a specific step with summary."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT * FROM decisions
                    WHERE step_id = %s
                    ORDER BY score DESC NULLS LAST
                """, (step_id,))
                decisions = [dict(d) for d in cur.fetchall()]

                # Get summary from materialized view
                cur.execute("""
                    SELECT * FROM decision_summary
                    WHERE step_id = %s
                """, (step_id,))
                summary_row = cur.fetchone()

        finally:
            release_db_connection(conn)

        summary = dict(summary_row) if summary_row else {
            "total_decisions": len(decisions),
            "accepted_count": sum(1 for d in decisions if d["status"] == "accepted"),
            "rejected_count": sum(1 for d in decisions if d["status"] == "rejected"),
            "rejection_rate": 0,
        }

        return jsonify({
            "decisions": decisions,
            "summary": summary,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/query", methods=["POST"])
def query():
    """
    Advanced query endpoint for cross-pipeline analysis.

    Request body:
    {
        "filters": {
            "run.name": "competitor_selection",
            "step.name": {"$contains": "filter"},
            "metrics.rejection_rate": {"$gt": 0.90},
            "metrics.accepted_count": {"$lt": 100}
        },
        "sort": {"started_at": "desc"},
        "limit": 100
    }

    Supported operators for metrics: $gt, $lt, $gte, $lte, $eq
    Supported operators for strings: $contains, $eq (or direct value)
    """
    try:
        payload = request.get_json()
        filters = payload.get("filters", {})
        sort = payload.get("sort", {"started_at": "desc"})
        limit = min(payload.get("limit", 100), 1000)

        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Check if metrics filters are present - need to join decision_summary
                use_metrics = any(k.startswith("metrics.") for k in filters.keys())

                # Build base query
                if use_metrics:
                    base_query = """
                        SELECT r.*, s.*, ds.total_decisions, ds.accepted_count,
                               ds.rejected_count, ds.rejection_rate
                        FROM runs r
                        JOIN steps s ON r.run_id = s.run_id
                        INNER JOIN decision_summary ds ON s.step_id = ds.step_id
                        WHERE 1=1
                    """
                else:
                    base_query = """
                        SELECT r.*, s.*
                        FROM runs r
                        JOIN steps s ON r.run_id = s.run_id
                        WHERE 1=1
                    """
                params = []

                # Operator mapping for comparisons
                op_map = {
                    "$gt": ">",
                    "$lt": "<",
                    "$gte": ">=",
                    "$lte": "<=",
                    "$eq": "=",
                    "$ne": "!="
                }

                # Apply filters
                for filter_key, filter_value in filters.items():
                    parts = filter_key.split(".")

                    # Metrics filtering (from decision_summary)
                    if parts[0] == "metrics":
                        if len(parts) < 2:
                            continue

                        metric_name = parts[1]  # e.g., "rejection_rate", "accepted_count"

                        if isinstance(filter_value, dict):
                            # Handle operators like {"$gt": 0.90}
                            for op_key, op_val in filter_value.items():
                                if op_key in op_map:
                                    base_query += f" AND ds.{metric_name} {op_map[op_key]} %s"
                                    params.append(op_val)
                        else:
                            # Direct equality
                            base_query += f" AND ds.{metric_name} = %s"
                            params.append(filter_value)

                    elif parts[0] == "run":
                        attr = parts[1]
                        if isinstance(filter_value, dict):
                            if "$contains" in filter_value:
                                base_query += f" AND r.{attr} ILIKE %s"
                                params.append(f"%{filter_value['$contains']}%")
                            elif "$eq" in filter_value:
                                base_query += f" AND r.{attr} = %s"
                                params.append(filter_value["$eq"])
                        else:
                            base_query += f" AND r.{attr} = %s"
                            params.append(filter_value)

                    elif parts[0] == "step":
                        attr = parts[1]
                        if isinstance(filter_value, dict):
                            if "$contains" in filter_value:
                                base_query += f" AND s.{attr} ILIKE %s"
                                params.append(f"%{filter_value['$contains']}%")
                            elif "$eq" in filter_value:
                                base_query += f" AND s.{attr} = %s"
                                params.append(filter_value["$eq"])
                        else:
                            base_query += f" AND s.{attr} = %s"
                            params.append(filter_value)

                # Add sorting
                sort_key, sort_dir = next(iter(sort.items()))
                sort_dir_upper = sort_dir.upper() if sort_dir.upper() in ("ASC", "DESC") else "DESC"

                if sort_key == "started_at":
                    base_query += f" ORDER BY r.started_at {sort_dir_upper}"
                elif sort_key == "rejection_rate" and use_metrics:
                    base_query += f" ORDER BY ds.rejection_rate {sort_dir_upper}"

                base_query += " LIMIT %s"
                params.append(limit)

                cur.execute(base_query, params)
                results = cur.fetchall()

        finally:
            release_db_connection(conn)

        return jsonify({
            "results": [dict(r) for r in results],
            "count": len(results),
        })
    except Exception as e:
        logger.error(f"Query error: {str(e)}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/stats", methods=["GET"])
def get_stats():
    """Get overall statistics."""
    try:
        conn = get_db_connection()
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # Run stats
                cur.execute("SELECT COUNT(*) as count FROM runs")
                total_runs = cur.fetchone()["count"]

                # Step stats
                cur.execute("SELECT COUNT(*) as count FROM steps")
                total_steps = cur.fetchone()["count"]

                # Decision stats
                cur.execute("""
                    SELECT
                        COUNT(*) as total,
                        COUNT(*) FILTER (WHERE status = 'accepted') as accepted,
                        COUNT(*) FILTER (WHERE status = 'rejected') as rejected
                    FROM decisions
                """)
                decision_stats = cur.fetchone()

                # Unique pipeline names
                cur.execute("SELECT DISTINCT name FROM runs ORDER BY name")
                run_names = [r["name"] for r in cur.fetchall()]

        finally:
            release_db_connection(conn)

        return jsonify({
            "total_runs": total_runs,
            "total_steps": total_steps,
            "total_decisions": decision_stats["total"],
            "total_accepted": decision_stats["accepted"],
            "total_rejected": decision_stats["rejected"],
            "unique_pipeline_names": run_names,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("=" * 60)
    print("X-Ray API Server (PostgreSQL)")
    print("=" * 60)
    print(f"Database: {DB_HOST}:{DB_PORT}/{DB_NAME}")
    print(f"Port: {API_PORT}")
    print(f"Debug: {DEBUG}")
    print("\nInitializing database pool...")
    init_db_pool()
    print("\nAvailable endpoints:")
    print("  GET  /health")
    print("  POST /api/ingest/batch")
    print("  GET  /api/runs")
    print("  GET  /api/runs/<run_id>")
    print("  GET  /api/runs/<run_id>/steps")
    print("  GET  /api/steps/<step_id>")
    print("  GET  /api/steps/<step_id>/decisions")
    print("  POST /api/query")
    print("  GET  /api/stats")
    print("=" * 60)

    app.run(host="0.0.0.0", port=API_PORT, debug=DEBUG)

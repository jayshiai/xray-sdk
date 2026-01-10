import json
import queue
import threading
import time
import uuid
from contextlib import contextmanager
from functools import wraps
from typing import Any, Callable, Dict, Generator, List, Optional, Union


_sdk_instance: Optional["XRaySDK"] = None


def init(
    api_url: str = "http://localhost:8000/api",
    batch_size: int = 50,
    batch_timeout_ms: int = 5000,
    max_retries: int = 3,
    truncate_threshold: int = 100_000,
    enabled: bool = True,
) -> "XRaySDK":
    """
    Initialize the X-Ray SDK.

    Args:
        api_url: Base URL of the X-Ray API
        batch_size: Number of items to batch before sending
        batch_timeout_ms: Maximum time to wait before flushing batch
        max_retries: Maximum number of retry attempts for failed requests
        truncate_threshold: Size in bytes after which data is truncated
        enabled: Whether X-Ray tracing is enabled
    """
    global _sdk_instance
    _sdk_instance = XRaySDK(
        api_url=api_url,
        batch_size=batch_size,
        batch_timeout_ms=batch_timeout_ms,
        max_retries=max_retries,
        truncate_threshold=truncate_threshold,
        enabled=enabled,
    )
    return _sdk_instance


def get_sdk() -> Optional["XRaySDK"]:
    """Get the global SDK instance."""
    return _sdk_instance


def start_run(
    name: str,
    metadata: Optional[Dict[str, Any]] = None,
    run_id: Optional[str] = None,
) -> "Run":
    """
    Start a new X-Ray run.

    Args:
        name: Pipeline name (e.g., "competitor_selection")
        metadata: Optional metadata to attach to the run
        run_id: Optional custom run ID. If not provided, a UUID will be generated.
                 Use this to correlate with external systems (e.g., request ID, job ID).

    Returns:
        Run instance with a unique run_id

    Example:
        run = xray.start_run("competitor_selection", run_id="req_12345")
        print(f"Run ID: {run.run_id}")  # "req_12345"
    """
    if _sdk_instance is None:
        raise RuntimeError("X-Ray SDK not initialized. Call xray.init() first.")
    return _sdk_instance.start_run(name, metadata, run_id)


@contextmanager
def step(name: str, metadata: Optional[Dict[str, Any]] = None) -> Generator["Step", None, None]:
    """
    Context manager for creating a step.

    Args:
        name: Name of the step
        metadata: Optional metadata to attach to the step

    Yields:
        Step instance for logging
    """
    if _sdk_instance is None:
        raise RuntimeError("X-Ray SDK not initialized. Call xray.init() first.")

    s = _sdk_instance.start_step(name, metadata)
    try:
        yield s
    finally:
        s.end()


def current_step() -> Optional["Step"]:
    """Get the current active step from the context."""
    if _sdk_instance is None:
        return None
    return _sdk_instance._get_current_step()


def trace(
    name: Optional[str] = None,
    capture_io: bool = False,
    truncate: bool = True,
    metadata: Optional[Dict[str, Any]] = None,
) -> Callable:
    """
    Decorator for automatic function tracing.

    Args:
        name: Step name (defaults to function name)
        capture_io: Automatically capture function input/output
        truncate: Truncate large data when capturing
        metadata: Additional metadata to attach

    Example:
        @xray.trace()
        def generate_keywords(product):
            return llm.generate(product.title)

        @xray.trace(capture_io=True)
        def search_products(keywords):
            return database.search(keywords)
    """

    def decorator(func: Callable) -> Callable:
        step_name = name or func.__name__

        @wraps(func)
        def wrapper(*args, **kwargs):
            if _sdk_instance is None or not _sdk_instance.enabled:
                return func(*args, **kwargs)

            s = _sdk_instance.start_step(step_name, metadata)

            try:
                if capture_io:
                    inputs = {
                        "args": args if len(args) < 10 else f"<{len(args)} args>",
                        "kwargs": kwargs,
                    }
                    s.log_input(inputs, truncate=truncate)

                result = func(*args, **kwargs)

                if capture_io:
                    s.log_output(result, truncate=truncate)

                return result
            except Exception as e:
                s.set_metadata({"error": str(e), "error_type": type(e).__name__})
                raise
            finally:
                s.end()

        return wrapper

    return decorator


def shutdown() -> None:
    """
    Shutdown the SDK and flush any pending data.

    This should be called before the program exits to ensure all data
    is sent to the API server.
    """
    global _sdk_instance
    if _sdk_instance is not None:
        _sdk_instance.shutdown()


class Run:
    """
    Represents a single pipeline execution.

    A run contains multiple steps that represent the decision-making process.
    """

    def __init__(
        self,
        name: str,
        sdk: "XRaySDK",
        run_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.run_id = run_id or str(uuid.uuid4())
        self.name = name
        self.sdk = sdk
        self.metadata = metadata or {}
        self.started_at = time.time()
        self.ended_at: Optional[float] = None
        self._steps: List[str] = []

        # Enqueue the run immediately so it exists before steps
        self._enqueue_initial()

    def set_metadata(self, metadata: Dict[str, Any]) -> None:
        """Set or update metadata for this run."""
        self.metadata.update(metadata)

    def _enqueue_initial(self) -> None:
        """Enqueue the initial run record (without ended_at)."""
        payload = {
            "type": "run",
            "run_id": self.run_id,
            "name": self.name,
            "metadata": self.metadata,
            "started_at": self.started_at,
            "ended_at": None,  # Not ended yet
        }
        self.sdk._enqueue(payload)

    def end(self) -> None:
        """End the run and send the update to the API."""
        self.ended_at = time.time()

        payload = {
            "type": "run",
            "run_id": self.run_id,
            "name": self.name,
            "metadata": self.metadata,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
        }

        self.sdk._enqueue(payload)
        self.sdk._pop_run()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.set_metadata({"error": str(exc_val), "error_type": exc_type.__name__})
        self.end()


class Step:
    """
    Represents a single operation within a pipeline.

    Steps can be nested and contain decisions about candidates.
    """

    def __init__(
        self,
        name: str,
        sdk: "XRaySDK",
        parent: Optional["Step"] = None,
        step_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.step_id = step_id or str(uuid.uuid4())
        self.name = name
        self.sdk = sdk
        self.parent = parent
        self.metadata = metadata or {}

        self.input_data: Optional[Any] = None
        self.output_data: Optional[Any] = None
        self.decisions: List[Dict[str, Any]] = []

        self.started_at = time.time()
        self.ended_at: Optional[float] = None

    def log_input(self, data: Any, truncate: bool = True) -> None:
        """Log input data for this step."""
        if truncate:
            self.input_data = self.sdk._truncate(data)
        else:
            self.input_data = data

    def log_output(self, data: Any, truncate: bool = True) -> None:
        """Log output data for this step."""
        if truncate:
            self.output_data = self.sdk._truncate(data)
        else:
            self.output_data = data

    def set_metadata(self, metadata: Dict[str, Any]) -> None:
        """Set or update metadata for this step."""
        self.metadata.update(metadata)

    def accept(
        self,
        candidate_id: str,
        reason: str,
        score: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log an accepted candidate decision."""
        self.decisions.append(
            {
                "candidate_id": candidate_id,
                "status": "accepted",
                "reason": reason,
                "score": score,
                "metadata": metadata or {},
            }
        )

    def reject(
        self,
        candidate_id: str,
        reason: str,
        score: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log a rejected candidate decision."""
        self.decisions.append(
            {
                "candidate_id": candidate_id,
                "status": "rejected",
                "reason": reason,
                "score": score,
                "metadata": metadata or {},
            }
        )

    def log_summary(self, summary: Dict[str, Any]) -> None:
        """Log summary statistics for this step."""
        self.metadata.update(summary)

    def end(self) -> None:
        """End the step and send it to the API."""
        self.ended_at = time.time()

        # Get run_id from context
        run_id = self.sdk._get_current_run_id()

        payload = {
            "type": "step",
            "step_id": self.step_id,
            "run_id": run_id,
            "parent_step_id": self.parent.step_id if self.parent else None,
            "name": self.name,
            "input": self.input_data,
            "output": self.output_data,
            "metadata": self.metadata,
            "decisions": self.decisions,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
        }

        self.sdk._enqueue(payload)

        self.sdk._pop_step()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.set_metadata({"error": str(exc_val), "error_type": exc_type.__name__})
        self.end()


class XRaySDK:
    """
    Main X-Ray SDK class.

    Handles initialization, context management, batching, and communication
    with the X-Ray API.
    """

    def __init__(
        self,
        api_url: str = "http://localhost:8000/api",
        batch_size: int = 50,
        batch_timeout_ms: int = 5000,
        max_retries: int = 3,
        truncate_threshold: int = 100_000,
        enabled: bool = True,
    ):
        self.api_url = api_url
        self.batch_size = batch_size
        self.batch_timeout_ms = batch_timeout_ms
        self.max_retries = max_retries
        self.truncate_threshold = truncate_threshold
        self.enabled = enabled

        self.buffer: queue.Queue = queue.Queue(maxsize=1000)

        self.context = threading.local()

        self._stop_event = threading.Event()
        self.worker = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker.start()

    def _worker_loop(self):
        """Background thread that batches and sends data to the API."""
        batch: List[Dict[str, Any]] = []
        last_send = time.time()

        while not self._stop_event.is_set():
            try:
                elapsed = time.time() - last_send
                timeout = (self.batch_timeout_ms / 1000) - elapsed
                timeout = max(0.1, timeout)

                try:
                    item = self.buffer.get(timeout=timeout)

                    # Handle flush marker - send batch immediately
                    if isinstance(item, dict) and item.get("_flush"):
                        if batch:
                            self._send_batch(batch)
                            batch = []
                            last_send = time.time()
                        continue

                    batch.append(item)
                except queue.Empty:
                    pass

                if batch and (len(batch) >= self.batch_size or time.time() - last_send >= self.batch_timeout_ms / 1000):
                    self._send_batch(batch)
                    batch = []
                    last_send = time.time()

            except Exception as e:
                print(f"[XRAY] Worker error: {e}")

        # Final flush when stopping - drain the entire queue
        while True:
            try:
                item = self.buffer.get_nowait()
                if isinstance(item, dict) and item.get("_flush"):
                    continue
                batch.append(item)
            except queue.Empty:
                break

        if batch:
            self._send_batch(batch)

    def _send_batch(self, batch: List[Dict[str, Any]]) -> None:
        """Send batch to the API with retry logic."""
        if not self.enabled:
            return

        for attempt in range(self.max_retries):
            try:
                import urllib.request
                import urllib.error

                data = json.dumps({"items": batch}).encode("utf-8")
                req = urllib.request.Request(
                    f"{self.api_url}/ingest/batch",
                    data=data,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )

                with urllib.request.urlopen(req, timeout=10) as response:
                    if response.status < 400:
                        return

            except (urllib.error.URLError, urllib.error.HTTPError, ConnectionError, TimeoutError) as e:
                if attempt == self.max_retries - 1:
                    print(f"[XRAY] Failed to send batch after {self.max_retries} attempts: {e}")
                else:
                    time.sleep(min(2 ** attempt, 10))

    def _truncate(self, data: Any) -> Any:
        """
        Truncate large data structures.

        For lists/arrays: keeps first N items with metadata about truncation.
        For dicts: marks as truncated if too large.
        """
        if data is None:
            return None

        try:
            serialized = json.dumps(data, default=str)
        except (TypeError, ValueError):
            return data

        if len(serialized) <= self.truncate_threshold:
            return data

        if isinstance(data, (list, tuple)):
            sample_size = min(100, len(data))
            truncated_list = list(data[:sample_size])

            summary = {"_truncated": True, "_original_size": len(data), "_stored_size": sample_size}

            if data and all(isinstance(x, (int, float)) for x in data):
                import statistics
                try:
                    summary["stats"] = {
                        "min": min(data),
                        "max": max(data),
                        "mean": statistics.mean(data),
                    }
                except statistics.StatisticsError:
                    pass

            return {"sample": truncated_list, "summary": summary}

        if isinstance(data, dict):
            truncated_dict = {}
            size = 0
            for k, v in data.items():
                v_serialized = json.dumps(v, default=str)
                if size + len(v_serialized) > self.truncate_threshold:
                    truncated_dict[k] = {"_truncated": True, "_size": len(v_serialized)}
                else:
                    truncated_dict[k] = v
                    size += len(v_serialized)

            truncated_dict["_truncated"] = True
            truncated_dict["_original_size"] = len(serialized)
            return truncated_dict

        return {
            "_truncated": True,
            "_original_size": len(serialized),
            "_type": type(data).__name__,
            "note": "Data too large, not stored",
        }

    def start_run(
        self,
        name: str,
        metadata: Optional[Dict[str, Any]] = None,
        run_id: Optional[str] = None,
    ) -> Run:
        """Start a new run."""
        run = Run(name, sdk=self, run_id=run_id, metadata=metadata)

        if not hasattr(self.context, "run_stack"):
            self.context.run_stack = []
        self.context.run_stack.append(run)

        return run

    def _get_current_run_id(self) -> Optional[str]:
        """Get the current run ID from context."""
        if hasattr(self.context, "run_stack") and self.context.run_stack:
            return self.context.run_stack[-1].run_id
        return None

    def _pop_run(self) -> None:
        """Pop the current run from the stack."""
        if hasattr(self.context, "run_stack") and self.context.run_stack:
            self.context.run_stack.pop()

    def start_step(self, name: str, metadata: Optional[Dict[str, Any]] = None) -> Step:
        """Start a new step (automatically nested under current step)."""
        parent = self._get_current_step()
        run_id = self._get_current_run_id()

        step = Step(name, sdk=self, parent=parent, metadata=metadata)

        if not hasattr(self.context, "step_stack"):
            self.context.step_stack = []
        self.context.step_stack.append(step)

        return step

    def _get_current_step(self) -> Optional[Step]:
        """Get the current step from context."""
        if hasattr(self.context, "step_stack") and self.context.step_stack:
            return self.context.step_stack[-1]
        return None

    def _pop_step(self) -> None:
        """Remove current step from context stack."""
        if hasattr(self.context, "step_stack") and self.context.step_stack:
            self.context.step_stack.pop()

    def _enqueue(self, item: Dict[str, Any]) -> None:
        """Add item to buffer (non-blocking)."""
        if not self.enabled:
            return

        try:
            self.buffer.put_nowait(item)
        except queue.Full:
            print("[XRAY] Buffer full, dropping item")

    def flush(self) -> None:
        """Flush any buffered items immediately."""
        try:
            self.buffer.put({"_flush": True}, block=False)
        except queue.Full:
            pass

    def shutdown(self) -> None:
        """Shutdown the SDK and flush remaining data."""
        # Give a small delay to ensure all context managers have exited
        # and enqueued their final payloads
        time.sleep(0.1)

        # Trigger immediate flush
        self.flush()

        # Wait a moment for flush to be processed
        time.sleep(0.1)

        # Signal worker to stop
        self._stop_event.set()

        # Wait for worker to finish
        self.worker.join(timeout=10)

        if self.worker.is_alive():
            print("[XRAY] Warning: Worker thread did not finish cleanly")
"""
Example X-Ray SDK Usage

This demonstrates how to integrate the X-Ray SDK into a multi-step
algorithmic pipeline (competitor selection scenario).
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import xray
import time
import random


# Mock data structures
class Product:
    def __init__(self, id, title, price, rating, reviews, category):
        self.id = id
        self.title = title
        self.price = price
        self.rating = rating
        self.reviews = reviews
        self.category = category

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "price": self.price,
            "rating": self.rating,
            "reviews": self.reviews,
            "category": self.category,
        }


# Sample products database
PRODUCTS_DB = [
    Product("p001", "Laptop Stand Aluminum", 29.99, 4.5, 1200, "Electronics"),
    Product("p002", "Phone Case iPhone 14", 15.99, 4.2, 8500, "Electronics"),
    Product("p003", "Laptop Stand Adjustable", 45.99, 4.7, 2300, "Electronics"),
    Product("p004", "Wireless Phone Charger", 24.99, 4.3, 5600, "Electronics"),
    Product("p005", "Laptop Cooling Pad", 35.99, 4.4, 1800, "Electronics"),
    Product("p006", "Phone Screen Protector", 9.99, 4.1, 12000, "Electronics"),
    Product("p007", "Premium Laptop Stand Wood", 59.99, 4.8, 900, "Electronics"),
    Product("p008", "Phone Mount Car", 19.99, 4.0, 3400, "Electronics"),
]


# ============================================================================
# Example 1: Basic usage with context managers
# ============================================================================

def example_basic_usage():
    """Basic X-Ray SDK usage with explicit logging."""
    print("\n" + "=" * 60)
    print("Example 1: Basic Usage with Context Managers")
    print("=" * 60)

    # Initialize SDK
    xray.init(api_url="http://localhost:8000/api")

    # Start a run with custom run_id (useful for tracking with external systems)
    # If run_id is not provided, a UUID will be auto-generated
    custom_run_id = f"req_{int(time.time())}"
    run = xray.start_run("competitor_selection", run_id=custom_run_id)
    run.set_metadata({
        "product_id": "seller_001",
        "environment": "demo",
    })

    print(f"Started run with ID: {run.run_id}")

    # Step 1: Generate keywords
    with xray.step("generate_keywords") as step:
        product_title = "Laptop Stand Ergonomic"
        keywords = ["laptop", "stand", "ergonomic", "desk", "computer"]

        step.log_input({"title": product_title})
        step.log_output({"keywords": keywords})

    # Step 2: Search products
    with xray.step("search_products") as step:
        step.log_input({"keywords": keywords})

        candidates = PRODUCTS_DB.copy()
        step.log_output({"candidate_count": len(candidates)})

    # Step 3: Filter candidates
    with xray.step("filter_candidates") as step:
        step.log_input({"candidates": [c.to_dict() for c in candidates]})

        filtered = []
        for c in candidates:
            # Simulate filtering logic
            if c.price > 10 and c.rating >= 4.0:
                filtered.append(c)
                step.accept(c.id, f"Price ${c.price} and rating {c.rating}", score=c.rating)
            else:
                step.reject(c.id, f"Price ${c.price} too low or rating {c.rating}", score=c.rating)

        step.log_output({"filtered_count": len(filtered)})
        step.log_summary({
            "input_count": len(candidates),
            "output_count": len(filtered),
            "rejection_rate": round((len(candidates) - len(filtered)) / len(candidates), 2),
        })

    # Step 4: Rank and select
    with xray.step("rank_and_select") as step:
        step.log_input({"candidates": [c.to_dict() for c in filtered]})

        # Sort by rating (descending)
        ranked = sorted(filtered, key=lambda x: x.rating, reverse=True)
        selected = ranked[0] if ranked else None

        step.log_output({
            "selected": selected.to_dict() if selected else None,
            "selection_reason": f"Highest rating: {selected.rating}" if selected else None,
        })

    # End the run
    run.end()

    print(f"Run completed. Run ID: {run.run_id}")
    print(f"Selected competitor: {selected.title if selected else 'None'}")


# ============================================================================
# Example 2: Using decorators
# ============================================================================

@xray.trace(capture_io=True)
def generate_keywords_llm(product_title: str) -> list:
    """Generate keywords using LLM (simulated)."""
    # Simulate LLM call
    time.sleep(0.1)
    return product_title.lower().split()


@xray.trace(capture_io=True)
def search_catalog(keywords: list) -> list:
    """Search product catalog."""
    # Simulate search
    time.sleep(0.05)
    return PRODUCTS_DB.copy()


def example_decorator_usage():
    """Using @xray.trace decorator for automatic tracing."""
    print("\n" + "=" * 60)
    print("Example 2: Using @xray.trace Decorator")
    print("=" * 60)

    # Initialize SDK
    xray.init(api_url="http://localhost:8000/api")

    # Start a run
    with xray.start_run("competitor_selection_decorated") as run:
        run.set_metadata({"variant": "decorator"})

        # Use decorated functions
        keywords = generate_keywords_llm("Wireless Mouse Bluetooth")
        candidates = search_catalog(keywords)

        # Manual step for filtering
        with xray.step("filter_candidates") as step:
            filtered = [c for c in candidates if c.rating >= 4.0]
            for c in candidates:
                if c in filtered:
                    step.accept(c.id, "Rating meets threshold", score=c.rating)
                else:
                    step.reject(c.id, "Rating below threshold", score=c.rating)

            step.log_summary({
                "input_count": len(candidates),
                "output_count": len(filtered),
            })

    print(f"Run completed. Run ID: {run.run_id}")


# ============================================================================
# Example 3: Large dataset handling (truncation)
# ============================================================================

def example_large_dataset():
    """Demonstrate truncation of large datasets."""
    print("\n" + "=" * 60)
    print("Example 3: Large Dataset Handling (Truncation)")
    print("=" * 60)

    # Initialize SDK with lower threshold for demo
    xray.init(api_url="http://localhost:8000/api", truncate_threshold=500)

    with xray.start_run("large_dataset_example") as run:
        # Generate a large dataset
        large_candidates = [{"id": f"item_{i}", "value": i} for i in range(5000)]

        with xray.step("process_large_dataset") as step:
            # This will be truncated automatically
            step.log_input(large_candidates)

            # Process
            filtered = [c for c in large_candidates if c["value"] % 10 == 0]

            # This will also be truncated
            step.log_output(filtered)

            step.log_summary({
                "input_size": len(large_candidates),
                "output_size": len(filtered),
            })

    print(f"Run completed. Large data was truncated automatically.")


# ============================================================================
# Example 4: Nested steps
# ============================================================================

@xray.trace()
def filter_by_price(candidates, min_price, max_price):
    """Filter candidates by price range."""
    step = xray.current_step()
    assert step is not None  # Step exists because of @xray.trace decorator
    step.log_input({"min_price": min_price, "max_price": max_price})

    filtered = []
    for c in candidates:
        if min_price <= c.price <= max_price:
            filtered.append(c)
            step.accept(c.id, f"Price ${c.price} in range", score=c.price)
        else:
            step.reject(c.id, f"Price ${c.price} out of range", score=c.price)

    step.log_output({"count": len(filtered)})
    return filtered


@xray.trace()
def filter_by_rating(candidates, min_rating):
    """Filter candidates by minimum rating."""
    step = xray.current_step()
    assert step is not None  # Step exists because of @xray.trace decorator
    step.log_input({"min_rating": min_rating})

    filtered = []
    for c in candidates:
        if c.rating >= min_rating:
            filtered.append(c)
            step.accept(c.id, f"Rating {c.rating} meets threshold", score=c.rating)
        else:
            step.reject(c.id, f"Rating {c.rating} below threshold", score=c.rating)

    step.log_output({"count": len(filtered)})
    return filtered


def example_nested_steps():
    """Demonstrate nested step hierarchy."""
    print("\n" + "=" * 60)
    print("Example 4: Nested Steps")
    print("=" * 60)

    xray.init(api_url="http://localhost:8000/api")

    with xray.start_run("nested_steps_example") as run:
        candidates = PRODUCTS_DB.copy()

        # This creates a parent step
        with xray.step("apply_filters") as parent_step:
            parent_step.log_input({"initial_count": len(candidates)})

            # These become nested child steps
            price_filtered = filter_by_price(candidates, 10, 50)
            rating_filtered = filter_by_rating(price_filtered, 4.0)

            parent_step.log_output({"final_count": len(rating_filtered)})

    print(f"Run completed. Steps are nested hierarchically.")


# ============================================================================
# Example 5: Cross-pipeline query scenario
# ============================================================================

def example_multiple_pipelines():
    """Run multiple different pipelines to demonstrate cross-pipeline queries."""
    print("\n" + "=" * 60)
    print("Example 5: Multiple Pipelines")
    print("=" * 60)

    xray.init(api_url="http://localhost:8000/api")

    # Pipeline 1: Competitor selection
    with xray.start_run("competitor_selection") as run:
        with xray.step("filter_candidates") as step:
            filtered = [c for c in PRODUCTS_DB if c.rating >= 4.0]
            for c in PRODUCTS_DB:
                if c in filtered:
                    step.accept(c.id, "Good rating", score=c.rating)
                else:
                    step.reject(c.id, "Low rating", score=c.rating)

    # Pipeline 2: Product categorization
    with xray.start_run("product_categorization") as run:
        with xray.step("classify_product") as step:
            step.log_input({"product": "Laptop Stand"})
            step.log_output({"category": "Electronics", "confidence": 0.95})

    # Pipeline 3: Listing optimization
    with xray.start_run("listing_optimization") as run:
        with xray.step("optimize_title") as step:
            step.log_input({"original": "Stand for Laptop"})
            step.log_output({"optimized": "Ergonomic Aluminum Laptop Stand - Adjustable Height"})

    print("Multiple pipelines completed. Use query API to analyze across pipelines.")


# ============================================================================
# Main entry point
# ============================================================================

def main():
    """Run all examples."""
    print("\n" + "=" * 60)
    print("X-Ray SDK Examples")
    print("=" * 60)
    print("\nMake sure the API server is running:")
    print("  python example/server.py")
    print("\nPress Ctrl+C to stop examples.")

    try:
        # Run examples with delays
        example_basic_usage()
        time.sleep(1)

        example_decorator_usage()
        time.sleep(1)

        example_large_dataset()
        time.sleep(1)

        example_nested_steps()
        time.sleep(1)

        example_multiple_pipelines()

        print("\n" + "=" * 60)
        print("All examples completed!")
        print("=" * 60)
        print("\nView the data at:")
        print("  http://localhost:8000/api/runs")
        print("  http://localhost:8000/api/stats")

    except KeyboardInterrupt:
        print("\n\nExamples stopped by user.")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import xray
import time
import random

# API URL from environment variable or default to localhost
API_URL = os.getenv("XRAY_API_URL", "http://192.168.0.111:8000/api")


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
    xray.init(api_url=API_URL)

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

    # Shutdown SDK to flush any remaining data
    xray.shutdown()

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
    return [p.to_dict() for p in PRODUCTS_DB]


def example_decorator_usage():
    """Using @xray.trace decorator for automatic tracing."""
    print("\n" + "=" * 60)
    print("Example 2: Using @xray.trace Decorator")
    print("=" * 60)

    # Initialize SDK
    xray.init(api_url=API_URL)

    # Start a run
    with xray.start_run("competitor_selection_decorated") as run:
        run.set_metadata({"variant": "decorator"})

        # Use decorated functions
        keywords = generate_keywords_llm("Wireless Mouse Bluetooth")
        candidates = search_catalog(keywords)

        # Manual step for filtering
        with xray.step("filter_candidates") as step:
            filtered = [c for c in candidates if c["rating"] >= 4.0]
            for c in candidates:
                if c in filtered:
                    step.accept(c["id"], "Rating meets threshold", score=c["rating"])
                else:
                    step.reject(c["id"], "Rating below threshold", score=c["rating"])

            step.log_summary({
                "input_count": len(candidates),
                "output_count": len(filtered),
            })

    xray.shutdown()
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
    xray.init(api_url=API_URL, truncate_threshold=500)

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

    xray.shutdown()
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

    xray.init(api_url=API_URL)

    with xray.start_run("nested_steps_example") as run:
        candidates = PRODUCTS_DB.copy()

        # This creates a parent step
        with xray.step("apply_filters") as parent_step:
            parent_step.log_input({"initial_count": len(candidates)})

            # These become nested child steps
            price_filtered = filter_by_price(candidates, 10, 50)
            rating_filtered = filter_by_rating(price_filtered, 4.0)

            parent_step.log_output({"final_count": len(rating_filtered)})

    xray.shutdown()
    print(f"Run completed. Steps are nested hierarchically.")


# ============================================================================
# Example 5: Deep nesting (3 levels deep)
# ============================================================================

@xray.trace()
def parse_paragraphs(section_text):
    """Level 3: Parse individual paragraphs from section."""
    step = xray.current_step()
    step.log_input({"section_length": len(section_text)})

    paragraphs = section_text.split("\n\n")
    parsed = []
    for i, p in enumerate(paragraphs):
        if p.strip():
            parsed.append({"id": f"para_{i}", "text": p.strip(), "word_count": len(p.split())})
            step.accept(f"para_{i}", f"Valid paragraph with {len(p.split())} words")

    step.log_output({"paragraph_count": len(parsed)})
    return parsed


@xray.trace()
def extract_sections(document_text):
    """Level 2: Extract sections from document."""
    step = xray.current_step()
    step.log_input({"document_length": len(document_text)})

    # Split by section headers (simplified)
    sections = {
        "Introduction": document_text[:500],
        "Body": document_text[500:1500],
        "Conclusion": document_text[1500:]
    }

    extracted = {}
    for section_name, content in sections.items():
        # Level 3: Parse paragraphs within each section
        paragraphs = parse_paragraphs(content)
        extracted[section_name] = {
            "content": content,
            "paragraphs": paragraphs
        }
        step.accept(section_name, f"Section with {len(paragraphs)} paragraphs")

    step.log_output({"section_count": len(extracted)})
    return extracted


@xray.trace()
def sentiment_analysis(text):
    """Level 3: Analyze sentiment of text."""
    step = xray.current_step()
    step.log_input({"text_length": len(text)})

    # Simulate sentiment analysis
    positive_words = ["good", "great", "excellent", "amazing", "wonderful"]
    negative_words = ["bad", "poor", "terrible", "awful", "horrible"]

    words = text.lower().split()
    score = sum(1 for w in words if w in positive_words) - sum(1 for w in words if w in negative_words)

    sentiment = "positive" if score > 0 else "negative" if score < 0 else "neutral"
    step.log_output({"sentiment": sentiment, "score": score})
    return {"sentiment": sentiment, "score": score}


@xray.trace()
def analyze_content(sections):
    """Level 2: Analyze content of extracted sections."""
    step = xray.current_step()
    step.log_input({"section_count": len(sections)})

    analysis = {}
    for section_name, data in sections.items():
        # Level 3: Perform sentiment analysis on each section
        sentiment = sentiment_analysis(data["content"])
        analysis[section_name] = {
            "paragraph_count": len(data["paragraphs"]),
            "sentiment": sentiment
        }
        step.accept(section_name, f"Analyzed: {sentiment['sentiment']} sentiment")

    step.log_output({"analysis": analysis})
    return analysis


def example_deep_nesting():
    """Demonstrate 3-level deep step hierarchy."""
    print("\n" + "=" * 60)
    print("Example 5: Deep Nesting (3 Levels Deep)")
    print("=" * 60)

    xray.init(api_url=API_URL)

    with xray.start_run("deep_nesting_example") as run:
        # Sample document text
        document = """
        This is a great introduction to the topic. The amazing content covers all aspects.
        Excellent examples are provided throughout.

        The body contains wonderful details about the subject. Good explanations help understanding.
        Amazing insights are shared in this section.

        The conclusion summarizes everything wonderfully. Great job wrapping up the content.
        Excellent final thoughts on the matter.
        """

        # Level 1: Parent step
        with xray.step("process_document") as parent_step:
            parent_step.log_input({"document_length": len(document)})

            # Level 2: Extract sections (creates Level 3 steps internally)
            sections = extract_sections(document)

            # Level 2: Analyze content (creates Level 3 steps internally)
            analysis = analyze_content(sections)

            parent_step.log_output({
                "sections_extracted": len(sections),
                "analysis_complete": True
            })

    xray.shutdown()
    print(f"Run completed. Steps are nested 3 levels deep:")
    print("  Level 1: process_document")
    print("    Level 2: extract_sections")
    print("      Level 3: parse_paragraphs")
    print("    Level 2: analyze_content")
    print("      Level 3: sentiment_analysis")


# ============================================================================
# Example 6: Complex Business Logic with Deep Nesting and Branching
# ============================================================================

# Mock data for order processing
class Customer:
    def __init__(self, id, name, email, tier, credit_score):
        self.id = id
        self.name = name
        self.email = email
        self.tier = tier  # bronze, silver, gold, platinum
        self.credit_score = credit_score


class OrderItem:
    def __init__(self, product_id, quantity, unit_price, weight):
        self.product_id = product_id
        self.quantity = quantity
        self.unit_price = unit_price
        self.weight = weight


class InventoryRecord:
    def __init__(self, product_id, stock, reserved, warehouse):
        self.product_id = product_id
        self.stock = stock
        self.reserved = reserved
        self.warehouse = warehouse


# Mock databases
CUSTOMERS_DB = {
    "cust_001": Customer("cust_001", "John Doe", "john@example.com", "gold", 750),
    "cust_002": Customer("cust_002", "Jane Smith", "jane@example.com", "platinum", 820),
    "cust_003": Customer("cust_003", "Bob Wilson", "bob@example.com", "silver", 680),
}

INVENTORY_DB = {
    "prod_001": InventoryRecord("prod_001", 100, 10, "warehouse_east"),
    "prod_002": InventoryRecord("prod_002", 50, 5, "warehouse_west"),
    "prod_003": InventoryRecord("prod_003", 200, 20, "warehouse_east"),
    "prod_004": InventoryRecord("prod_004", 75, 8, "warehouse_central"),
}


# Level 5 functions (deepest level)
@xray.trace()
def calculate_shipping_cost(weight, distance, tier):
    """Level 5: Calculate shipping cost based on weight, distance, and customer tier."""
    step = xray.current_step()
    step.log_input({"weight_kg": weight, "distance_km": distance, "tier": tier})

    # Base rate per kg per km
    base_rate = 0.5
    cost = weight * distance * base_rate

    # Apply tier discounts
    discounts = {"bronze": 0, "silver": 0.1, "gold": 0.15, "platinum": 0.25}
    discount = discounts.get(tier, 0)
    final_cost = cost * (1 - discount)

    step.log_output({
        "base_cost": round(cost, 2),
        "discount_percent": discount,
        "final_cost": round(final_cost, 2)
    })
    return final_cost


@xray.trace()
def estimate_delivery_time(distance, tier):
    """Level 5: Estimate delivery time based on distance and customer tier."""
    step = xray.current_step()
    step.log_input({"distance_km": distance, "tier": tier})

    # Base days per 100km
    base_days = max(1, distance // 100)

    # Priority tiers get faster delivery
    priority_bonus = {"bronze": 0, "silver": -1, "gold": -2, "platinum": -3}
    bonus = priority_bonus.get(tier, 0)
    estimated_days = max(1, base_days + bonus)

    step.log_output({
        "base_days": base_days,
        "priority_bonus_days": bonus,
        "estimated_delivery_days": estimated_days
    })
    return estimated_days


@xray.trace()
def calculate_tax(amount, region, tier):
    """Level 5: Calculate tax based on amount, region, and customer tier."""
    step = xray.current_step()
    step.log_input({"amount": amount, "region": region, "tier": tier})

    # Regional tax rates
    tax_rates = {
        "US_EAST": 0.08,
        "US_WEST": 0.09,
        "US_CENTRAL": 0.07,
        "EU": 0.20,
        "ASIA": 0.10
    }

    rate = tax_rates.get(region, 0.08)
    tax_amount = amount * rate

    # Platinum customers get tax exemption on orders over $1000
    if tier == "platinum" and amount > 1000:
        tax_amount = 0
        step.log_metadata({"tax_exemption_applied": True})

    step.log_output({
        "tax_rate": rate,
        "tax_amount": round(tax_amount, 2),
        "total_with_tax": round(amount + tax_amount, 2)
    })
    return tax_amount


# Level 4 functions
@xray.trace()
def determine_shipping_method(items, customer_tier):
    """Level 4: Determine best shipping method for order."""
    step = xray.current_step()

    total_weight = sum(item.weight * item.quantity for item in items)
    step.log_input({
        "item_count": len(items),
        "total_weight_kg": total_weight,
        "customer_tier": customer_tier
    })

    # Determine shipping method based on weight and tier
    if total_weight < 5:
        method = "express"
        distance = 500  # km
    elif total_weight < 20:
        method = "standard"
        distance = 800
    else:
        method = "freight"
        distance = 1200

    # Calculate cost and delivery time
    shipping_cost = calculate_shipping_cost(total_weight, distance, customer_tier)
    delivery_days = estimate_delivery_time(distance, customer_tier)

    result = {
        "method": method,
        "cost": round(shipping_cost, 2),
        "estimated_days": delivery_days
    }

    step.log_output(result)
    return result


@xray.trace()
def apply_promotions(subtotal, customer):
    """Level 4: Apply applicable promotions to order."""
    step = xray.current_step()
    step.log_input({
        "subtotal": subtotal,
        "customer_id": customer.id,
        "customer_tier": customer.tier
    })

    discount = 0
    applied_promos = []

    # Tier-based discounts
    tier_discounts = {"bronze": 0, "silver": 0.05, "gold": 0.10, "platinum": 0.15}
    tier_discount = subtotal * tier_discounts.get(customer.tier, 0)
    if tier_discount > 0:
        discount += tier_discount
        applied_promos.append(f"{customer.tier}_tier_discount")

    # High-value order discount
    if subtotal > 500:
        bulk_discount = subtotal * 0.05
        discount += bulk_discount
        applied_promos.append("bulk_order_discount")

    result = {
        "original_subtotal": round(subtotal, 2),
        "discount_amount": round(discount, 2),
        "applied_promotions": applied_promos,
        "discounted_subtotal": round(subtotal - discount, 2)
    }

    step.log_output(result)
    return result


@xray.trace()
def validate_payment_method(customer, amount):
    """Level 4: Validate payment method for transaction."""
    step = xray.current_step()
    step.log_input({
        "customer_id": customer.id,
        "amount": amount,
        "credit_score": customer.credit_score
    })

    # Payment validation rules
    is_valid = True
    reason = ""

    if customer.credit_score < 600 and amount > 100:
        is_valid = False
        reason = "Credit score too low for this amount"
    elif customer.credit_score < 500:
        is_valid = False
        reason = "Credit score below minimum threshold"

    step.log_output({
        "is_valid": is_valid,
        "reason": reason if not is_valid else "Payment method valid"
    })

    if not is_valid:
        step.reject(customer.id, reason, score=customer.credit_score)
    else:
        step.accept(customer.id, "Payment method validated", score=customer.credit_score)

    return {"valid": is_valid, "reason": reason}


@xray.trace()
def reserve_inventory(items):
    """Level 4: Reserve inventory for order items."""
    step = xray.current_step()

    # Log input as summary of all items, not each item individually
    item_summaries = [
        {"product_id": i.product_id, "quantity": i.quantity}
        for i in items
    ]
    step.log_input({"items_to_reserve": item_summaries})

    reservations = []
    rejected_items = []

    # Process all items in one go, logging once at the end
    for item in items:
        record = INVENTORY_DB.get(item.product_id)
        available = record.stock - record.reserved if record else 0

        if available >= item.quantity:
            reservations.append({
                "product_id": item.product_id,
                "quantity": item.quantity,
                "warehouse": record.warehouse if record else "unknown"
            })
        else:
            rejected_items.append({
                "product_id": item.product_id,
                "requested": item.quantity,
                "available": available
            })

    # Accept/reject as summary, not per-item
    if reservations:
        step.accept(
            f"{len(reservations)}_items",
            f"Successfully reserved {len(reservations)} items",
            score=len(reservations)
        )
    if rejected_items:
        step.reject(
            f"{len(rejected_items)}_items",
            f"Could not reserve {len(rejected_items)} items due to insufficient stock",
            score=len(reservations)
        )

    step.log_output({
        "reserved_count": len(reservations),
        "rejected_count": len(rejected_items),
        "reservations": reservations
    })

    return {"reservations": reservations, "rejected": rejected_items}


# Level 3 functions
@xray.trace()
def validate_customer(customer_id):
    """Level 3: Validate customer account status."""
    step = xray.current_step()
    step.log_input({"customer_id": customer_id})

    customer = CUSTOMERS_DB.get(customer_id)

    if not customer:
        step.reject(customer_id, "Customer not found")
        return {"valid": False, "reason": "Customer not found"}

    # Check account status
    issues = []
    if customer.credit_score < 300:
        issues.append("Credit score critically low")

    if issues:
        step.reject(customer_id, "; ".join(issues))
        return {"valid": False, "reason": "; ".join(issues)}

    step.accept(customer_id, f"Valid {customer.tier} customer", score=customer.credit_score)
    step.log_output({
        "valid": True,
        "customer_tier": customer.tier,
        "credit_score": customer.credit_score
    })
    return {"valid": True, "customer": customer}


@xray.trace()
def check_inventory_availability(items):
    """Level 3: Check if all items are available in inventory."""
    step = xray.current_step()

    # Log summary input
    item_summaries = [
        {"product_id": i.product_id, "quantity": i.quantity}
        for i in items
    ]
    step.log_input({"items_to_check": item_summaries})

    availability_status = []

    # Check all items, log once at end
    for item in items:
        record = INVENTORY_DB.get(item.product_id)
        available = record.stock - record.reserved if record else 0
        status = "available" if available >= item.quantity else "insufficient"

        availability_status.append({
            "product_id": item.product_id,
            "requested": item.quantity,
            "available": available,
            "status": status
        })

    all_available = all(s["status"] == "available" for s in availability_status)

    if all_available:
        step.accept("all_items", f"All {len(items)} items available")
    else:
        unavailable_count = sum(1 for s in availability_status if s["status"] != "available")
        step.reject(f"{unavailable_count}_items", f"{unavailable_count} items unavailable")

    step.log_output({
        "all_available": all_available,
        "availability_details": availability_status
    })

    return {"all_available": all_available, "details": availability_status}


@xray.trace()
def calculate_total_pricing(items, customer):
    """Level 3: Calculate total pricing including discounts and tax."""
    step = xray.current_step()

    # Calculate subtotal
    subtotal = sum(item.quantity * item.unit_price for item in items)
    step.log_input({
        "item_count": len(items),
        "subtotal": round(subtotal, 2),
        "customer_tier": customer.tier
    })

    # Apply promotions
    promo_result = apply_promotions(subtotal, customer)
    discounted_subtotal = promo_result["discounted_subtotal"]

    # Calculate shipping
    shipping_info = determine_shipping_method(items, customer.tier)

    # Calculate tax
    tax_amount = calculate_tax(discounted_subtotal, "US_EAST", customer.tier)

    total = discounted_subtotal + shipping_info["cost"] + tax_amount

    step.log_output({
        "original_subtotal": round(subtotal, 2),
        "discount_amount": promo_result["discount_amount"],
        "shipping_cost": shipping_info["cost"],
        "tax_amount": round(tax_amount, 2),
        "total_amount": round(total, 2),
        "promotions_applied": promo_result["applied_promotions"]
    })

    return {
        "subtotal": subtotal,
        "discount": promo_result["discount_amount"],
        "shipping": shipping_info["cost"],
        "tax": tax_amount,
        "total": total
    }


@xray.trace()
def process_payment(customer, amount, payment_method):
    """Level 3: Process payment transaction."""
    step = xray.current_step()
    step.log_input({
        "customer_id": customer.id,
        "amount": amount,
        "payment_method": payment_method
    })

    # Validate payment method
    validation = validate_payment_method(customer, amount)

    if not validation["valid"]:
        step.reject(payment_method, validation["reason"])
        return {"success": False, "reason": validation["reason"]}

    # Simulate payment processing
    transaction_id = f"txn_{int(time.time() * 1000)}"

    step.accept(transaction_id, "Payment processed successfully")
    step.log_output({
        "transaction_id": transaction_id,
        "amount": round(amount, 2),
        "status": "success"
    })

    return {"success": True, "transaction_id": transaction_id}


# Level 2 functions
@xray.trace()
def validate_order_request(customer_id, items):
    """Level 2: Validate the entire order request."""
    step = xray.current_step()
    step.log_input({
        "customer_id": customer_id,
        "item_count": len(items)
    })

    # Validate customer
    customer_validation = validate_customer(customer_id)
    if not customer_validation["valid"]:
        step.log_output({"valid": False, "stage": "customer_validation"})
        return {"valid": False, "stage": "customer_validation", "customer": None}

    # Check inventory
    inventory_check = check_inventory_availability(items)
    if not inventory_check["all_available"]:
        step.log_output({"valid": False, "stage": "inventory_check"})
        return {"valid": False, "stage": "inventory_check", "customer": customer_validation["customer"]}

    step.accept("order_request", "Order request fully validated")
    step.log_output({
        "valid": True,
        "customer": customer_validation["customer"].to_dict() if hasattr(customer_validation["customer"], "to_dict") else str(customer_validation["customer"])
    })

    return {"valid": True, "customer": customer_validation["customer"]}


@xray.trace()
def finalize_order_pricing(items, customer):
    """Level 2: Finalize all pricing calculations."""
    step = xray.current_step()
    step.log_input({
        "customer_id": customer.id,
        "item_count": len(items)
    })

    pricing = calculate_total_pricing(items, customer)

    step.accept("pricing_calculation", f"Total calculated: ${round(pricing['total'], 2)}")
    step.log_output(pricing)

    return pricing


@xray.trace()
def execute_transaction(customer, pricing, items):
    """Level 2: Execute the payment and inventory reservation."""
    step = xray.current_step()
    step.log_input({
        "customer_id": customer.id,
        "total_amount": round(pricing["total"], 2),
        "item_count": len(items)
    })

    # Reserve inventory
    reservation = reserve_inventory(items)
    if reservation["rejected"]:
        step.log_output({
            "success": False,
            "stage": "inventory_reservation",
            "rejected_items": reservation["rejected"]
        })
        return {"success": False, "stage": "inventory_reservation"}

    # Process payment
    payment = process_payment(customer, pricing["total"], "credit_card")

    if not payment["success"]:
        step.log_output({
            "success": False,
            "stage": "payment_processing",
            "reason": payment["reason"]
        })
        return {"success": False, "stage": "payment_processing"}

    step.accept("transaction", "Order transaction completed successfully")
    step.log_output({
        "success": True,
        "transaction_id": payment["transaction_id"],
        "items_reserved": len(reservation["reservations"])
    })

    return {"success": True, "transaction_id": payment["transaction_id"]}


# Level 1 function (entry point)
def example_complex_business_logic():
    """
    Demonstrate complex business logic with 5-level deep nesting and extensive branching.

    Hierarchy:
    Level 1: process_order
      Level 2: validate_order_request
        Level 3: validate_customer
        Level 3: check_inventory_availability
      Level 2: finalize_order_pricing
        Level 3: calculate_total_pricing
          Level 4: apply_promotions
          Level 4: determine_shipping_method
            Level 5: calculate_shipping_cost
            Level 5: estimate_delivery_time
          Level 4: calculate_tax
      Level 2: execute_transaction
        Level 3: reserve_inventory (Level 4)
        Level 3: process_payment
          Level 4: validate_payment_method

    Key principle: Loops log input/output once, not per iteration.
    """
    print("\n" + "=" * 60)
    print("Example 6: Complex Business Logic (5 Levels Deep)")
    print("=" * 60)

    xray.init(api_url=API_URL)

    # Sample order
    customer_id = "cust_002"
    items = [
        OrderItem("prod_001", 2, 29.99, 1.5),
        OrderItem("prod_002", 3, 15.99, 0.8),
        OrderItem("prod_003", 1, 45.99, 2.2),
    ]

    with xray.start_run("complex_order_processing") as run:
        run.set_metadata({
            "order_type": "standard",
            "processing_version": "v2"
        })

        # Level 1: Main order processing step
        with xray.step("process_order") as order_step:
            order_step.log_input({
                "customer_id": customer_id,
                "items": [
                    {"product_id": i.product_id, "quantity": i.quantity, "price": i.unit_price}
                    for i in items
                ]
            })

            # Level 2: Validate order request (creates Level 3 children)
            validation = validate_order_request(customer_id, items)

            if not validation["valid"]:
                order_step.log_output({"status": "failed", "stage": validation["stage"]})
                return

            customer = validation["customer"]

            # Level 2: Finalize pricing (creates Level 3 -> Level 4 -> Level 5 children)
            pricing = finalize_order_pricing(items, customer)

            # Level 2: Execute transaction (creates Level 3 -> Level 4 children)
            transaction = execute_transaction(customer, pricing, items)

            order_step.log_output({
                "status": "completed" if transaction["success"] else "failed",
                "total_amount": round(pricing["total"], 2),
                "transaction_id": transaction.get("transaction_id")
            })

    xray.shutdown()
    print(f"Run completed. Steps demonstrate:")
    print("  - 5 levels of nesting")
    print("  - Multiple sibling branches at each level")
    print("  - Proper logging: input/output of loops, not iterations")


# ============================================================================
# Example 7: Cross-pipeline query scenario
# ============================================================================

def example_multiple_pipelines():
    """Run multiple different pipelines to demonstrate cross-pipeline queries."""
    print("\n" + "=" * 60)
    print("Example 6: Multiple Pipelines")
    print("=" * 60)

    xray.init(api_url=API_URL)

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

    xray.shutdown()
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
        example_large_dataset()
        time.sleep(1)

        example_nested_steps()
        time.sleep(1)

        example_deep_nesting()
        time.sleep(1)

        example_complex_business_logic()
        time.sleep(1)

        print("\n" + "=" * 60)
        print("All examples completed!")
        print("=" * 60)
        print("\nView the data at:")
        print("  API_URL/runs")
        print("  API_URL/stats")

    except KeyboardInterrupt:
        print("\n\nExamples stopped by user.")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
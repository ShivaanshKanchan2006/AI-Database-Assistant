"""Explicitly non-AI demo prompts; all SQL still runs through the normal validator."""
class DemoPromptError(ValueError):
    pass

QUERIES = {
    "show customers": "SELECT * FROM customers ORDER BY id",
    "show orders": "SELECT * FROM orders ORDER BY id",
    "show products": "SELECT * FROM products ORDER BY id",
    "show me products low on inventory": "SELECT name, inventory FROM products WHERE inventory < 10 ORDER BY inventory",
    "which customers had the highest order value in the last 30 days": "SELECT c.name, SUM(o.amount) AS total FROM customers c JOIN orders o ON c.id=o.customer_id WHERE o.order_date >= CURRENT_DATE - INTERVAL '30 days' GROUP BY c.name ORDER BY total DESC",
    "total sales": "SELECT SUM(amount) AS total_sales FROM orders",
    "count customers": "SELECT COUNT(*) AS customer_count FROM customers",
}
def generate(prompt):
    key = prompt.strip().lower().rstrip("?.!")
    if key not in QUERIES:
        raise DemoPromptError("Preset demo only. Try: " + "; ".join(QUERIES))
    return QUERIES[key]

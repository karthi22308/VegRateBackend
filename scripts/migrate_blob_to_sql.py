"""Safe read-only import of existing iFresh JSON data into Azure SQL Database.

This utility does not delete source Blob data or overwrite existing SQL rows.
Run with --dry-run first and require explicit --confirm-overwrite for migrations.
"""
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import create_engine, text


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--database-url")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-rerun", action="store_true")
    args = parser.parse_args()

    catalog = load_json(args.source / "generated-prices.json")
    rules = load_json(args.source / "order-rules.json")
    products = catalog.get("products", [])
    active_orders_path = args.source / "active-orders.json"
    active_orders = load_json(active_orders_path) if active_orders_path.exists() else None
    order_count = len(active_orders.get("orders", [])) if active_orders else 0
    report = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "source": str(args.source),
        "dry_run": args.dry_run,
        "categories": len(catalog.get("categories", [])),
        "products": len(products),
        "orders": order_count,
        "store_minimum_order_kg": rules.get("minimumOrderWeightKg"),
        "inserted": 0,
        "duplicates": 0,
        "errors": [],
    }

    if args.dry_run:
        print(json.dumps(report, indent=2))
        return 0
    if not args.database_url:
        raise SystemExit("--database-url is required unless --dry-run is used")
    if not args.confirm_rerun:
        raise SystemExit("Refusing migration without --confirm-rerun")

    engine = create_engine(args.database_url)
    with engine.begin() as connection:
        for category_name in catalog.get("categories", []):
            connection.execute(text("""
                IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = :name)
                INSERT dbo.Categories(CategoryName, IsActive, DisplayOrder, CreatedAt, UpdatedAt)
                VALUES (:name, 1, :position, SYSUTCDATETIME(), SYSUTCDATETIME())
            """), {"name": category_name, "position": catalog.get("categories", []).index(category_name)})

        for product in products:
            category_name = product.get("category")
            existing = connection.execute(
                text("SELECT 1 FROM dbo.Products WHERE ProductId = :id"),
                {"id": product["id"]},
            ).first()
            if existing:
                report["duplicates"] += 1
                continue
            result = connection.execute(text("""
                INSERT dbo.Products (
                    ProductId, ProductName, TamilProductName, CategoryId, Description,
                    Unit, Price, MinPrice, MaxPrice, ImageUrl, IsAvailable, IsVisible,
                    IsDeleted, DisplayOrder, CreatedAt, UpdatedAt
                )
                SELECT
                    :id, :name, NULL,
                    (SELECT TOP 1 CategoryId FROM dbo.Categories WHERE CategoryName = :category),
                    :notes, :unit, :price, :min_price, :max_price, NULL,
                    :available, 1, 0, :display_order, SYSUTCDATETIME(), SYSUTCDATETIME()
            """), {
                "id": product["id"],
                "name": product["name"],
                "category": category_name,
                "notes": product.get("notes"),
                "unit": product["unit"],
                "price": product["price"],
                "min_price": product.get("minPrice"),
                "max_price": product.get("maxPrice"),
                "available": 1 if product.get("availability") == "Available" else 0,
                "display_order": products.index(product),
            })
            report["inserted"] += result.rowcount

    report["completed_at"] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

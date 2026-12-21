import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import Category, Product, ProductPriceHistory


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the database from a sample catalog JSON file.")
    parser.add_argument(
        "--seed-file",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "src" / "data" / "generated-prices.json",
        help="Path to generated-prices.json (defaults to <backend-root>/src/data/generated-prices.json)",
    )
    args = parser.parse_args()

    settings = get_settings()
    # if settings.app_env != "development":
    #     raise RuntimeError("Sample catalog seeding is permitted only with APP_ENV=development")

    seed_path = args.seed_file
    if not seed_path.is_file():
        raise FileNotFoundError(
            f"Sample catalog not found at {seed_path}. "
            "Place generated-prices.json under <backend-root>/src/data or pass --seed-file."
        )
    document = json.loads(seed_path.read_text(encoding="utf-8"))
    if document.get("isSampleData") is not True:
        raise ValueError(f"{seed_path} is not marked as sample data")

    inserted_products = 0
    skipped_products = 0
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        categories: dict[str, Category] = {}
        for order, name in enumerate(document["categories"]):
            category = db.scalar(select(Category).where(Category.CategoryName == name))
            if not category:
                category = Category(
                    CategoryName=name,
                    IsActive=True,
                    DisplayOrder=order,
                    CreatedAt=now,
                    UpdatedAt=now,
                )
                db.add(category)
                db.flush()
            categories[name] = category

        for order, seed in enumerate(document["products"]):
            if db.get(Product, seed["id"]):
                skipped_products += 1
                continue
            category = categories.get(seed["category"])
            if category is None:
                raise ValueError(f"Unknown category {seed['category']!r} in sample catalog")
            price = seed["price"]
            product = Product(
                ProductId=seed["id"],
                ProductName=seed["name"],
                TamilProductName=seed.get("tamilName"),
                CategoryId=category.CategoryId,
                Description=seed.get("notes") or seed.get("description"),
                Unit=seed["unit"],
                Price=price,
                MinPrice=seed.get("minPrice"),
                MaxPrice=seed.get("maxPrice"),
                ImageUrl=seed.get("imageUrl"),
                IsAvailable=seed.get("availability") == "Available",
                IsVisible=seed.get("isVisible", True),
                IsDeleted=False,
                DisplayOrder=seed.get("displayOrder", order),
                CreatedAt=now,
                UpdatedAt=now,
            )
            db.add(product)
            db.flush()
            db.add(ProductPriceHistory(
                ProductId=product.ProductId,
                PreviousPrice=None,
                NewPrice=price,
                ChangedAt=now,
            ))
            inserted_products += 1
        db.commit()
        total_products = db.scalar(
            select(func.count()).select_from(Product).where(Product.IsDeleted == False)
        )
        print(
            f"Sample catalog complete: inserted={inserted_products}, "
            f"skipped_existing={skipped_products}, total_products={total_products}"
        )


if __name__ == "__main__":
    main()

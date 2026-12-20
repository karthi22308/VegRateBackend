from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models import Category, Product, ProductPriceHistory, User

router = APIRouter(tags=["catalog"])


class ProductCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str | None = None
    name: str = Field(min_length=2, max_length=200)
    tamil_name: str | None = Field(default=None, alias="tamilName", max_length=200)
    category: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal = Field(gt=0)
    unit: str = Field(default="kg", max_length=30)
    min_price: Decimal | None = Field(default=None, alias="minPrice", ge=0)
    max_price: Decimal | None = Field(default=None, alias="maxPrice", ge=0)
    availability: str = "Available"
    is_visible: bool = Field(default=True, alias="isVisible")
    display_order: int = Field(default=0, alias="displayOrder", ge=0)
    image_url: str | None = Field(default=None, alias="imageUrl", max_length=2048)


class ProductUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = Field(default=None, min_length=2, max_length=200)
    tamil_name: str | None = Field(default=None, alias="tamilName", max_length=200)
    category: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    price: Decimal | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=30)
    min_price: Decimal | None = Field(default=None, alias="minPrice", ge=0)
    max_price: Decimal | None = Field(default=None, alias="maxPrice", ge=0)
    availability: str | None = None
    is_visible: bool | None = Field(default=None, alias="isVisible")
    display_order: int | None = Field(default=None, alias="displayOrder", ge=0)
    image_url: str | None = Field(default=None, alias="imageUrl", max_length=2048)


def _iso(value: datetime | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _serialize_product(db: Session, product: Product) -> dict:
    category = db.get(Category, product.CategoryId)
    return {
        "id": product.ProductId,
        "name": product.ProductName,
        "tamilName": product.TamilProductName,
        "category": category.CategoryName if category else "",
        "description": product.Description or "",
        "price": float(product.Price),
        "unit": product.Unit,
        "availability": "Available" if product.IsAvailable else "Unavailable",
        "imageUrl": product.ImageUrl or "",
        "displayOrder": product.DisplayOrder,
        "isVisible": product.IsVisible,
        "updatedAt": _iso(product.UpdatedAt),
        "minPrice": float(product.MinPrice) if product.MinPrice is not None else None,
        "maxPrice": float(product.MaxPrice) if product.MaxPrice is not None else None,
        "notes": product.Description,
    }


def _catalog_document(db: Session, include_hidden: bool) -> dict:
    query = select(Product).where(Product.IsDeleted == False)
    if not include_hidden:
        query = query.where(Product.IsVisible == True)
    products = list(db.scalars(query.order_by(Product.DisplayOrder, Product.ProductName)))
    categories = list(db.scalars(
        select(Category.CategoryName)
        .where(Category.IsActive == True)
        .order_by(Category.DisplayOrder, Category.CategoryName)
    ))
    serialized = [_serialize_product(db, product) for product in products]
    latest = max((product.UpdatedAt for product in products if product.UpdatedAt), default=None)
    return {
        "schemaVersion": 2,
        "source": "sql-server",
        "lastUpdated": _iso(latest),
        "totalProducts": len(serialized),
        "availableCount": sum(product["availability"] == "Available" for product in serialized),
        "categories": categories,
        "isSampleData": any(
            "sample demonstration data" in (product["description"] or "").lower()
            for product in serialized
        ),
        "products": serialized,
    }


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Category)
        .where(Category.IsActive == True)
        .order_by(Category.DisplayOrder, Category.CategoryName)
    )
    return [
        {
            "category_id": row.CategoryId,
            "category_name": row.CategoryName,
            "tamil_category_name": row.TamilCategoryName,
        }
        for row in rows
    ]


@router.get("/products")
def products(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=500, ge=1, le=500),
    db: Session = Depends(get_db),
):
    document = _catalog_document(db, include_hidden=False)
    start = (page - 1) * page_size
    document["products"] = document["products"][start : start + page_size]
    document["page"] = page
    document["pageSize"] = page_size
    return document


@router.get("/products/{product_id}")
def product(product_id: str, db: Session = Depends(get_db)):
    row = db.get(Product, product_id)
    if not row or row.IsDeleted or not row.IsVisible:
        raise HTTPException(status_code=404, detail="Product not found")
    return _serialize_product(db, row)


@router.get("/admin/products")
def admin_products(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    return _catalog_document(db, include_hidden=True)


def _get_or_create_category(db: Session, name: str) -> Category:
    category = db.scalar(select(Category).where(Category.CategoryName == name))
    if category:
        return category
    now = datetime.now(timezone.utc)
    category = Category(
        CategoryName=name,
        IsActive=True,
        DisplayOrder=0,
        CreatedAt=now,
        UpdatedAt=now,
    )
    db.add(category)
    db.flush()
    return category


def _next_product_id(db: Session) -> str:
    ids = db.scalars(select(Product.ProductId)).all()
    numbers = []
    for product_id in ids:
        if product_id.startswith("VR-") and product_id[3:].isdigit():
            numbers.append(int(product_id[3:]))
    return f"VR-{max(numbers, default=0) + 1:03d}"


@router.post("/admin/products", status_code=201)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    now = datetime.now(timezone.utc)
    product_id = payload.id.strip().upper() if payload.id else _next_product_id(db)
    if db.get(Product, product_id):
        raise HTTPException(status_code=409, detail="Product ID already exists")
    category = _get_or_create_category(db, payload.category.strip())
    row = Product(
        ProductId=product_id,
        ProductName=payload.name.strip(),
        TamilProductName=payload.tamil_name,
        CategoryId=category.CategoryId,
        Description=payload.description,
        Unit=payload.unit.strip().lower(),
        Price=payload.price,
        MinPrice=payload.min_price,
        MaxPrice=payload.max_price,
        ImageUrl=payload.image_url,
        IsAvailable=payload.availability == "Available",
        IsVisible=payload.is_visible,
        IsDeleted=False,
        DisplayOrder=payload.display_order,
        CreatedAt=now,
        UpdatedAt=now,
        UpdatedBy=admin.UserId,
    )
    db.add(row)
    db.flush()
    db.add(ProductPriceHistory(
        ProductId=product_id,
        PreviousPrice=None,
        NewPrice=payload.price,
        ChangedBy=admin.UserId,
        ChangedAt=now,
    ))
    db.commit()
    return {"product": _serialize_product(db, row), "catalog": _catalog_document(db, True)}


@router.patch("/admin/products/{product_id}")
@router.put("/admin/products/{product_id}")
def update_product(
    product_id: str,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    row = db.get(Product, product_id)
    if not row or row.IsDeleted:
        raise HTTPException(status_code=404, detail="Product not found")
    values = payload.model_dump(exclude_unset=True)
    if values.get("category") is not None:
        row.CategoryId = _get_or_create_category(db, values.pop("category").strip()).CategoryId
    previous_price = row.Price
    if "name" in values:
        row.ProductName = values.pop("name").strip()
    if "tamil_name" in values:
        row.TamilProductName = values.pop("tamil_name")
    if "description" in values:
        row.Description = values.pop("description")
    if "unit" in values:
        row.Unit = values.pop("unit").strip().lower()
    if "availability" in values:
        row.IsAvailable = values.pop("availability") == "Available"
    if "is_visible" in values:
        row.IsVisible = values.pop("is_visible")
    for key in ("price", "min_price", "max_price", "display_order", "image_url"):
        if key in values:
            target = {
                "min_price": "MinPrice",
                "max_price": "MaxPrice",
                "display_order": "DisplayOrder",
                "image_url": "ImageUrl",
            }.get(key, key.title())
            setattr(row, target, values.pop(key))
    now = datetime.now(timezone.utc)
    row.UpdatedAt = now
    row.UpdatedBy = admin.UserId
    if row.Price != previous_price:
        db.add(ProductPriceHistory(
            ProductId=row.ProductId,
            PreviousPrice=previous_price,
            NewPrice=row.Price,
            ChangedBy=admin.UserId,
            ChangedAt=now,
        ))
    db.commit()
    return {"product": _serialize_product(db, row), "catalog": _catalog_document(db, True)}


@router.delete("/admin/products/{product_id}")
def delete_product(
    product_id: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    row = db.get(Product, product_id)
    if not row or row.IsDeleted:
        raise HTTPException(status_code=404, detail="Product not found")
    row.IsDeleted = True
    row.IsVisible = False
    row.UpdatedAt = datetime.now(timezone.utc)
    row.UpdatedBy = admin.UserId
    db.commit()
    return {"deleted": True, "catalog": _catalog_document(db, True)}


@router.patch("/admin/products/{product_id}/availability")
def update_availability(
    product_id: str,
    payload: dict,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    row = db.get(Product, product_id)
    if not row or row.IsDeleted:
        raise HTTPException(status_code=404, detail="Product not found")
    if "is_available" in payload:
        row.IsAvailable = bool(payload["is_available"])
    if "availability" in payload:
        row.IsAvailable = payload["availability"] == "Available"
    if "is_visible" in payload or "isVisible" in payload:
        row.IsVisible = bool(payload.get("is_visible", payload.get("isVisible")))
    row.UpdatedAt = datetime.now(timezone.utc)
    row.UpdatedBy = admin.UserId
    db.commit()
    return {"product": _serialize_product(db, row), "catalog": _catalog_document(db, True)}

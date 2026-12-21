from datetime import datetime
from decimal import Decimal
from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class Role(Base):
    __tablename__ = "Roles"
    RoleId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    RoleName: Mapped[str] = mapped_column(String(50), unique=True)
    Description: Mapped[str | None] = mapped_column(String(250))
    CreatedAt: Mapped[datetime]


class User(Base):
    __tablename__ = "Users"
    UserId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    FullName: Mapped[str] = mapped_column(String(150))
    Email: Mapped[str | None] = mapped_column(String(320), unique=True)
    PhoneNumber: Mapped[str | None] = mapped_column(String(20), unique=True)
    ProfileImageUrl: Mapped[str | None] = mapped_column(String(2048))
    PasswordHash: Mapped[str | None] = mapped_column(String(255))
    IsEmailVerified: Mapped[bool] = mapped_column(Boolean, default=False)
    IsPhoneVerified: Mapped[bool] = mapped_column(Boolean, default=False)
    IsActive: Mapped[bool] = mapped_column(Boolean, default=True)
    CreatedAt: Mapped[datetime]
    UpdatedAt: Mapped[datetime]
    LastLoginAt: Mapped[datetime | None]


class UserRole(Base):
    __tablename__ = "UserRoles"
    UserRoleId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    UserId: Mapped[int] = mapped_column(ForeignKey("Users.UserId"))
    RoleId: Mapped[int] = mapped_column(ForeignKey("Roles.RoleId"))
    AssignedAt: Mapped[datetime]
    AssignedBy: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))
    __table_args__ = (UniqueConstraint("UserId", "RoleId"),)


class ExternalLogin(Base):
    __tablename__ = "ExternalLogins"
    ExternalLoginId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    UserId: Mapped[int] = mapped_column(ForeignKey("Users.UserId"))
    Provider: Mapped[str] = mapped_column(String(50))
    ProviderSubject: Mapped[str] = mapped_column(String(255))
    ProviderEmail: Mapped[str | None] = mapped_column(String(320))
    CreatedAt: Mapped[datetime]
    LastLoginAt: Mapped[datetime | None]
    __table_args__ = (UniqueConstraint("Provider", "ProviderSubject"),)


class UserSession(Base):
    __tablename__ = "UserSessions"
    SessionId: Mapped[str] = mapped_column(String(36), primary_key=True)
    UserId: Mapped[int] = mapped_column(ForeignKey("Users.UserId"))
    TokenHash: Mapped[str] = mapped_column(String(64), unique=True)
    ExpiresAt: Mapped[datetime]
    CreatedAt: Mapped[datetime]
    RevokedAt: Mapped[datetime | None]
    LastUsedAt: Mapped[datetime | None]


class Category(Base):
    __tablename__ = "Categories"
    CategoryId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    CategoryName: Mapped[str] = mapped_column(String(150), unique=True)
    TamilCategoryName: Mapped[str | None] = mapped_column(String(150))
    Description: Mapped[str | None] = mapped_column(String(500))
    IsActive: Mapped[bool] = mapped_column(Boolean, default=True)
    DisplayOrder: Mapped[int] = mapped_column(default=0)
    CreatedAt: Mapped[datetime]
    UpdatedAt: Mapped[datetime]


class Product(Base):
    __tablename__ = "Products"
    ProductId: Mapped[str] = mapped_column(String(64), primary_key=True)
    ProductName: Mapped[str] = mapped_column(String(200))
    TamilProductName: Mapped[str | None] = mapped_column(String(200))
    CategoryId: Mapped[int] = mapped_column(ForeignKey("Categories.CategoryId"))
    Description: Mapped[str | None] = mapped_column(String(1000))
    Unit: Mapped[str] = mapped_column(String(30))
    Price: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    MinPrice: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    MaxPrice: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    ImageUrl: Mapped[str | None] = mapped_column(String(2048))
    IsAvailable: Mapped[bool] = mapped_column(Boolean, default=True)
    IsVisible: Mapped[bool] = mapped_column(Boolean, default=True)
    IsDeleted: Mapped[bool] = mapped_column(Boolean, default=False)
    DisplayOrder: Mapped[int] = mapped_column(default=0)
    CreatedAt: Mapped[datetime]
    UpdatedAt: Mapped[datetime]
    UpdatedBy: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))


class StoreSetting(Base):
    __tablename__ = "StoreSettings"
    SettingId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    BusinessName: Mapped[str] = mapped_column(String(150))
    BusinessEmail: Mapped[str] = mapped_column(String(320))
    BusinessPhone: Mapped[str] = mapped_column(String(20))
    BusinessAddress: Mapped[str | None] = mapped_column(String(500))
    MinimumOrderQuantityKg: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    MinimumAdvancePercentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    AllowCashOnDelivery: Mapped[bool] = mapped_column(Boolean)
    AllowRazorpay: Mapped[bool] = mapped_column(Boolean)
    Currency: Mapped[str] = mapped_column(String(10))
    StoreOpen: Mapped[bool] = mapped_column(Boolean)
    IsActive: Mapped[bool] = mapped_column(Boolean, default=True)
    UpdatedAt: Mapped[datetime]
    UpdatedBy: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))


class ProductPriceHistory(Base):
    __tablename__ = "ProductPriceHistory"
    PriceHistoryId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ProductId: Mapped[str] = mapped_column(ForeignKey("Products.ProductId"))
    PreviousPrice: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    NewPrice: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    ChangedBy: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))
    ChangedAt: Mapped[datetime]


class Order(Base):
    __tablename__ = "Orders"
    OrderId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    InvoiceNumber: Mapped[str] = mapped_column(String(40), unique=True)
    IdempotencyKey: Mapped[str | None] = mapped_column(String(128), unique=True)
    UserId: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))
    CustomerNameSnapshot: Mapped[str] = mapped_column(String(150))
    BusinessNameSnapshot: Mapped[str] = mapped_column(String(150))
    EmailSnapshot: Mapped[str] = mapped_column(String(320))
    PhoneSnapshot: Mapped[str] = mapped_column(String(20))
    DeliveryAddress: Mapped[str] = mapped_column(String(300))
    City: Mapped[str] = mapped_column(String(80))
    District: Mapped[str] = mapped_column(String(80))
    Pincode: Mapped[str] = mapped_column(String(10))
    OrderStatus: Mapped[str] = mapped_column(String(50))
    PaymentStatus: Mapped[str] = mapped_column(String(50))
    PaymentMethod: Mapped[str] = mapped_column(String(20))
    TotalQuantityKg: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    Subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    OrderTotal: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    AdvancePercentageSnapshot: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    MinimumAdvanceAmount: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    AmountPaid: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal("0"))
    RemainingBalance: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    CustomerNotes: Mapped[str | None] = mapped_column(String(1000))
    CreatedAt: Mapped[datetime]
    UpdatedAt: Mapped[datetime]


class OrderItem(Base):
    __tablename__ = "OrderItems"
    OrderItemId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    OrderId: Mapped[int] = mapped_column(ForeignKey("Orders.OrderId"))
    ProductId: Mapped[str | None] = mapped_column(ForeignKey("Products.ProductId"))
    ProductNameSnapshot: Mapped[str] = mapped_column(String(200))
    TamilProductNameSnapshot: Mapped[str | None] = mapped_column(String(200))
    Quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    Unit: Mapped[str] = mapped_column(String(30))
    UnitPriceSnapshot: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    LineTotal: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    CreatedAt: Mapped[datetime]


class OrderStatusHistory(Base):
    __tablename__ = "OrderStatusHistory"
    StatusHistoryId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    OrderId: Mapped[int] = mapped_column(ForeignKey("Orders.OrderId"))
    PreviousStatus: Mapped[str | None] = mapped_column(String(50))
    NewStatus: Mapped[str] = mapped_column(String(50))
    Notes: Mapped[str | None] = mapped_column(String(1000))
    ChangedBy: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))
    ChangedAt: Mapped[datetime]


class Payment(Base):
    __tablename__ = "Payments"
    PaymentId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    OrderId: Mapped[int] = mapped_column(ForeignKey("Orders.OrderId"))
    PaymentProvider: Mapped[str] = mapped_column(String(50))
    RazorpayOrderId: Mapped[str | None] = mapped_column(String(100), unique=True)
    PaymentMethod: Mapped[str] = mapped_column(String(20))
    Amount: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    PaymentStatus: Mapped[str] = mapped_column(String(50))
    CreatedAt: Mapped[datetime]
    UpdatedAt: Mapped[datetime]


class PaymentTransaction(Base):
    __tablename__ = "PaymentTransactions"
    PaymentTransactionId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    PaymentId: Mapped[int] = mapped_column(ForeignKey("Payments.PaymentId"))
    ProviderPaymentId: Mapped[str | None] = mapped_column(String(100), unique=True)
    TransactionType: Mapped[str] = mapped_column(String(50))
    Amount: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    Status: Mapped[str] = mapped_column(String(50))
    TransactionReference: Mapped[str | None] = mapped_column(String(255))
    CreatedAt: Mapped[datetime]


class PaymentWebhookEvent(Base):
    __tablename__ = "PaymentWebhookEvents"
    WebhookEventId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    Provider: Mapped[str] = mapped_column(String(50))
    EventId: Mapped[str] = mapped_column(String(255))
    EventType: Mapped[str] = mapped_column(String(100))
    ProcessingStatus: Mapped[str] = mapped_column(String(30))
    ReceivedAt: Mapped[datetime]
    ProcessedAt: Mapped[datetime | None]
    __table_args__ = (UniqueConstraint("Provider", "EventId"),)


class AuditLog(Base):
    __tablename__ = "AuditLogs"
    AuditLogId: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    UserId: Mapped[int | None] = mapped_column(ForeignKey("Users.UserId"))
    Action: Mapped[str] = mapped_column(String(100))
    EntityType: Mapped[str] = mapped_column(String(100))
    EntityId: Mapped[str | None] = mapped_column(String(100))
    Details: Mapped[str | None]
    CreatedAt: Mapped[datetime]

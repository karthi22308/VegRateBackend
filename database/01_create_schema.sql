/*
 iFresh Azure SQL Database schema.
 Execute only against a newly provisioned database before application cutover.
*/

SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;

CREATE TABLE dbo.Roles (
    RoleId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Roles PRIMARY KEY,
    RoleName NVARCHAR(50) NOT NULL CONSTRAINT UQ_Roles_RoleName UNIQUE,
    Description NVARCHAR(250) NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_Roles_CreatedAt DEFAULT SYSUTCDATETIME()
);

CREATE TABLE dbo.Users (
    UserId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Users PRIMARY KEY,
    FullName NVARCHAR(150) NOT NULL,
    Email NVARCHAR(320) NULL,
    PhoneNumber NVARCHAR(20) NULL,
    ProfileImageUrl NVARCHAR(2048) NULL,
    PasswordHash NVARCHAR(255) NULL,
    IsEmailVerified BIT NOT NULL CONSTRAINT DF_Users_IsEmailVerified DEFAULT (0),
    IsPhoneVerified BIT NOT NULL CONSTRAINT DF_Users_IsPhoneVerified DEFAULT (0),
    IsActive BIT NOT NULL CONSTRAINT DF_Users_IsActive DEFAULT (1),
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_Users_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2 NOT NULL CONSTRAINT DF_Users_UpdatedAt DEFAULT SYSUTCDATETIME(),
    LastLoginAt DATETIME2 NULL
);
CREATE UNIQUE INDEX UX_Users_Email ON dbo.Users(Email) WHERE Email IS NOT NULL;
CREATE UNIQUE INDEX UX_Users_Phone ON dbo.Users(PhoneNumber) WHERE PhoneNumber IS NOT NULL;

CREATE TABLE dbo.UserRoles (
    UserRoleId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_UserRoles PRIMARY KEY,
    UserId BIGINT NOT NULL,
    RoleId BIGINT NOT NULL,
    AssignedAt DATETIME2 NOT NULL CONSTRAINT DF_UserRoles_AssignedAt DEFAULT SYSUTCDATETIME(),
    AssignedBy BIGINT NULL,
    CONSTRAINT FK_UserRoles_Users FOREIGN KEY (UserId) REFERENCES dbo.Users(UserId),
    CONSTRAINT FK_UserRoles_Roles FOREIGN KEY (RoleId) REFERENCES dbo.Roles(RoleId),
    CONSTRAINT FK_UserRoles_AssignedBy FOREIGN KEY (AssignedBy) REFERENCES dbo.Users(UserId),
    CONSTRAINT UQ_UserRoles_UserRole UNIQUE (UserId, RoleId)
);

CREATE TABLE dbo.ExternalLogins (
    ExternalLoginId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ExternalLogins PRIMARY KEY,
    UserId BIGINT NOT NULL,
    Provider NVARCHAR(50) NOT NULL,
    ProviderSubject NVARCHAR(255) NOT NULL,
    ProviderEmail NVARCHAR(320) NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_ExternalLogins_CreatedAt DEFAULT SYSUTCDATETIME(),
    LastLoginAt DATETIME2 NULL,
    CONSTRAINT FK_ExternalLogins_Users FOREIGN KEY (UserId) REFERENCES dbo.Users(UserId),
    CONSTRAINT UQ_ExternalLogins_ProviderSubject UNIQUE (Provider, ProviderSubject)
);

CREATE TABLE dbo.UserSessions (
    SessionId UNIQUEIDENTIFIER NOT NULL CONSTRAINT DF_UserSessions_SessionId DEFAULT NEWSEQUENTIALID() CONSTRAINT PK_UserSessions PRIMARY KEY,
    UserId BIGINT NOT NULL,
    TokenHash NVARCHAR(64) NOT NULL,
    ExpiresAt DATETIME2 NOT NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_UserSessions_CreatedAt DEFAULT SYSUTCDATETIME(),
    RevokedAt DATETIME2 NULL,
    LastUsedAt DATETIME2 NULL,
    CONSTRAINT FK_UserSessions_Users FOREIGN KEY (UserId) REFERENCES dbo.Users(UserId),
    CONSTRAINT UQ_UserSessions_TokenHash UNIQUE (TokenHash)
);

CREATE TABLE dbo.Categories (
    CategoryId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Categories PRIMARY KEY,
    CategoryName NVARCHAR(150) NOT NULL,
    TamilCategoryName NVARCHAR(150) NULL,
    Description NVARCHAR(500) NULL,
    IsActive BIT NOT NULL CONSTRAINT DF_Categories_IsActive DEFAULT (1),
    DisplayOrder INT NOT NULL CONSTRAINT DF_Categories_DisplayOrder DEFAULT (0),
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_Categories_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2 NOT NULL CONSTRAINT DF_Categories_UpdatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT UQ_Categories_CategoryName UNIQUE (CategoryName)
);

CREATE TABLE dbo.Products (
    ProductId NVARCHAR(64) NOT NULL CONSTRAINT PK_Products PRIMARY KEY,
    ProductName NVARCHAR(200) NOT NULL,
    TamilProductName NVARCHAR(200) NULL,
    CategoryId BIGINT NOT NULL,
    Description NVARCHAR(1000) NULL,
    Unit NVARCHAR(30) NOT NULL,
    Price DECIMAL(18,4) NOT NULL,
    MinPrice DECIMAL(18,4) NULL,
    MaxPrice DECIMAL(18,4) NULL,
    ImageUrl NVARCHAR(2048) NULL,
    IsAvailable BIT NOT NULL CONSTRAINT DF_Products_IsAvailable DEFAULT (1),
    IsVisible BIT NOT NULL CONSTRAINT DF_Products_IsVisible DEFAULT (1),
    IsDeleted BIT NOT NULL CONSTRAINT DF_Products_IsDeleted DEFAULT (0),
    DisplayOrder INT NOT NULL CONSTRAINT DF_Products_DisplayOrder DEFAULT (0),
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_Products_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2 NOT NULL CONSTRAINT DF_Products_UpdatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedBy BIGINT NULL,
    CONSTRAINT FK_Products_Categories FOREIGN KEY (CategoryId) REFERENCES dbo.Categories(CategoryId),
    CONSTRAINT FK_Products_UpdatedBy FOREIGN KEY (UpdatedBy) REFERENCES dbo.Users(UserId),
    CONSTRAINT CK_Products_Price CHECK (Price >= 0),
    CONSTRAINT CK_Products_MinPrice CHECK (MinPrice IS NULL OR MinPrice >= 0),
    CONSTRAINT CK_Products_MaxPrice CHECK (MaxPrice IS NULL OR MaxPrice >= 0)
);

CREATE TABLE dbo.ProductPriceHistory (
    PriceHistoryId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ProductPriceHistory PRIMARY KEY,
    ProductId NVARCHAR(64) NOT NULL,
    PreviousPrice DECIMAL(18,4) NULL,
    NewPrice DECIMAL(18,4) NOT NULL,
    ChangedBy BIGINT NULL,
    ChangedAt DATETIME2 NOT NULL CONSTRAINT DF_ProductPriceHistory_ChangedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_ProductPriceHistory_Products FOREIGN KEY (ProductId) REFERENCES dbo.Products(ProductId),
    CONSTRAINT FK_ProductPriceHistory_Users FOREIGN KEY (ChangedBy) REFERENCES dbo.Users(UserId),
    CONSTRAINT CK_ProductPriceHistory_NewPrice CHECK (NewPrice >= 0)
);

CREATE TABLE dbo.StoreSettings (
    SettingId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_StoreSettings PRIMARY KEY,
    BusinessName NVARCHAR(150) NOT NULL,
    BusinessEmail NVARCHAR(320) NOT NULL,
    BusinessPhone NVARCHAR(20) NOT NULL,
    BusinessAddress NVARCHAR(500) NULL,
    MinimumOrderQuantityKg DECIMAL(18,4) NOT NULL,
    MinimumAdvancePercentage DECIMAL(5,2) NOT NULL,
    AllowCashOnDelivery BIT NOT NULL,
    AllowRazorpay BIT NOT NULL,
    Currency NVARCHAR(10) NOT NULL,
    StoreOpen BIT NOT NULL,
    IsActive BIT NOT NULL CONSTRAINT DF_StoreSettings_IsActive DEFAULT (1),
    UpdatedAt DATETIME2 NOT NULL CONSTRAINT DF_StoreSettings_UpdatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedBy BIGINT NULL,
    CONSTRAINT FK_StoreSettings_UpdatedBy FOREIGN KEY (UpdatedBy) REFERENCES dbo.Users(UserId),
    CONSTRAINT CK_StoreSettings_MinimumQty CHECK (MinimumOrderQuantityKg > 0),
    CONSTRAINT CK_StoreSettings_MinAdvance CHECK (MinimumAdvancePercentage BETWEEN 0 AND 100)
);

CREATE TABLE dbo.Orders (
    OrderId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Orders PRIMARY KEY,
    InvoiceNumber NVARCHAR(40) NOT NULL CONSTRAINT UQ_Orders_InvoiceNumber UNIQUE,
    IdempotencyKey NVARCHAR(128) NULL,
    UserId BIGINT NULL,
    CustomerNameSnapshot NVARCHAR(150) NOT NULL,
    BusinessNameSnapshot NVARCHAR(150) NOT NULL,
    EmailSnapshot NVARCHAR(320) NOT NULL,
    PhoneSnapshot NVARCHAR(20) NOT NULL,
    DeliveryAddress NVARCHAR(300) NOT NULL,
    City NVARCHAR(80) NOT NULL,
    District NVARCHAR(80) NOT NULL,
    Pincode NVARCHAR(10) NOT NULL,
    OrderStatus NVARCHAR(50) NOT NULL,
    PaymentStatus NVARCHAR(50) NOT NULL,
    PaymentMethod NVARCHAR(20) NOT NULL,
    TotalQuantityKg DECIMAL(18,4) NOT NULL,
    Subtotal DECIMAL(18,4) NOT NULL,
    OrderTotal DECIMAL(18,4) NOT NULL,
    AdvancePercentageSnapshot DECIMAL(5,2) NOT NULL,
    MinimumAdvanceAmount DECIMAL(18,4) NOT NULL,
    AmountPaid DECIMAL(18,4) NOT NULL CONSTRAINT DF_Orders_AmountPaid DEFAULT (0),
    RemainingBalance DECIMAL(18,4) NOT NULL,
    CustomerNotes NVARCHAR(1000) NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_Orders_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2 NOT NULL CONSTRAINT DF_Orders_UpdatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Orders_Users FOREIGN KEY (UserId) REFERENCES dbo.Users(UserId),
    CONSTRAINT CK_Orders_TotalQuantity CHECK (TotalQuantityKg >= 0),
    CONSTRAINT CK_Orders_Money CHECK (Subtotal >= 0 AND OrderTotal >= 0 AND AmountPaid >= 0 AND RemainingBalance >= 0)
);
CREATE UNIQUE INDEX UX_Orders_IdempotencyKey ON dbo.Orders(IdempotencyKey) WHERE IdempotencyKey IS NOT NULL;

CREATE TABLE dbo.OrderItems (
    OrderItemId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_OrderItems PRIMARY KEY,
    OrderId BIGINT NOT NULL,
    ProductId NVARCHAR(64) NULL,
    ProductNameSnapshot NVARCHAR(200) NOT NULL,
    TamilProductNameSnapshot NVARCHAR(200) NULL,
    Quantity DECIMAL(18,4) NOT NULL,
    Unit NVARCHAR(30) NOT NULL,
    UnitPriceSnapshot DECIMAL(18,4) NOT NULL,
    LineTotal DECIMAL(18,4) NOT NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_OrderItems_CreatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_OrderItems_Orders FOREIGN KEY (OrderId) REFERENCES dbo.Orders(OrderId),
    CONSTRAINT FK_OrderItems_Products FOREIGN KEY (ProductId) REFERENCES dbo.Products(ProductId),
    CONSTRAINT CK_OrderItems_Quantity CHECK (Quantity > 0),
    CONSTRAINT CK_OrderItems_Money CHECK (UnitPriceSnapshot >= 0 AND LineTotal >= 0)
);

CREATE TABLE dbo.OrderStatusHistory (
    StatusHistoryId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_OrderStatusHistory PRIMARY KEY,
    OrderId BIGINT NOT NULL,
    PreviousStatus NVARCHAR(50) NULL,
    NewStatus NVARCHAR(50) NOT NULL,
    Notes NVARCHAR(1000) NULL,
    ChangedBy BIGINT NULL,
    ChangedAt DATETIME2 NOT NULL CONSTRAINT DF_OrderStatusHistory_ChangedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_OrderStatusHistory_Orders FOREIGN KEY (OrderId) REFERENCES dbo.Orders(OrderId),
    CONSTRAINT FK_OrderStatusHistory_Users FOREIGN KEY (ChangedBy) REFERENCES dbo.Users(UserId)
);

CREATE TABLE dbo.Payments (
    PaymentId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_Payments PRIMARY KEY,
    OrderId BIGINT NOT NULL,
    PaymentProvider NVARCHAR(50) NOT NULL,
    RazorpayOrderId NVARCHAR(100) NULL,
    PaymentMethod NVARCHAR(20) NOT NULL,
    Amount DECIMAL(18,4) NOT NULL,
    PaymentStatus NVARCHAR(50) NOT NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_Payments_CreatedAt DEFAULT SYSUTCDATETIME(),
    UpdatedAt DATETIME2 NOT NULL CONSTRAINT DF_Payments_UpdatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_Payments_Orders FOREIGN KEY (OrderId) REFERENCES dbo.Orders(OrderId),
    CONSTRAINT CK_Payments_Amount CHECK (Amount >= 0)
);
CREATE UNIQUE INDEX UX_Payments_RazorpayOrderId ON dbo.Payments(RazorpayOrderId) WHERE RazorpayOrderId IS NOT NULL;

CREATE TABLE dbo.PaymentTransactions (
    PaymentTransactionId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_PaymentTransactions PRIMARY KEY,
    PaymentId BIGINT NOT NULL,
    ProviderPaymentId NVARCHAR(100) NULL,
    TransactionType NVARCHAR(50) NOT NULL,
    Amount DECIMAL(18,4) NOT NULL,
    Status NVARCHAR(50) NOT NULL,
    TransactionReference NVARCHAR(255) NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_PaymentTransactions_CreatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_PaymentTransactions_Payments FOREIGN KEY (PaymentId) REFERENCES dbo.Payments(PaymentId),
    CONSTRAINT CK_PaymentTransactions_Amount CHECK (Amount >= 0)
);
CREATE UNIQUE INDEX UX_PaymentTransactions_ProviderPayment ON dbo.PaymentTransactions(ProviderPaymentId)
    WHERE ProviderPaymentId IS NOT NULL;

CREATE TABLE dbo.PaymentWebhookEvents (
    WebhookEventId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_PaymentWebhookEvents PRIMARY KEY,
    Provider NVARCHAR(50) NOT NULL,
    EventId NVARCHAR(255) NOT NULL,
    EventType NVARCHAR(100) NOT NULL,
    ProcessingStatus NVARCHAR(30) NOT NULL,
    ReceivedAt DATETIME2 NOT NULL CONSTRAINT DF_PaymentWebhookEvents_ReceivedAt DEFAULT SYSUTCDATETIME(),
    ProcessedAt DATETIME2 NULL,
    CONSTRAINT UQ_PaymentWebhookEvents_ProviderEvent UNIQUE (Provider, EventId)
);

CREATE TABLE dbo.AuditLogs (
    AuditLogId BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_AuditLogs PRIMARY KEY,
    UserId BIGINT NULL,
    Action NVARCHAR(100) NOT NULL,
    EntityType NVARCHAR(100) NOT NULL,
    EntityId NVARCHAR(100) NULL,
    Details NVARCHAR(MAX) NULL,
    CreatedAt DATETIME2 NOT NULL CONSTRAINT DF_AuditLogs_CreatedAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_AuditLogs_Users FOREIGN KEY (UserId) REFERENCES dbo.Users(UserId)
);

SET NOCOUNT ON;
IF NOT EXISTS (SELECT 1 FROM dbo.StoreSettings WHERE IsActive = 1)
BEGIN
    INSERT dbo.StoreSettings (
        BusinessName, BusinessEmail, BusinessPhone, BusinessAddress,
        MinimumOrderQuantityKg, MinimumAdvancePercentage,
        AllowCashOnDelivery, AllowRazorpay, Currency, StoreOpen, IsActive
    )
    VALUES (
        N'iFresh', N'ifreshroots@gmail.com', N'9380754575', NULL,
        CAST(100 AS DECIMAL(18,4)), CAST(0 AS DECIMAL(5,2)),
        1, 1, N'INR', 1, 1
    );
END;

/* Optional demonstration-only catalogue seed. Run only after data migration approval. */
SET NOCOUNT ON;

IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = N'Daily Vegetables')
    INSERT dbo.Categories(CategoryName, DisplayOrder) VALUES (N'Daily Vegetables', 1);
IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = N'Root Vegetables')
    INSERT dbo.Categories(CategoryName, DisplayOrder) VALUES (N'Root Vegetables', 2);
IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = N'Leafy Vegetables')
    INSERT dbo.Categories(CategoryName, DisplayOrder) VALUES (N'Leafy Vegetables', 3);
IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = N'Gourds')
    INSERT dbo.Categories(CategoryName, DisplayOrder) VALUES (N'Gourds', 4);
IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = N'Beans')
    INSERT dbo.Categories(CategoryName, DisplayOrder) VALUES (N'Beans', 5);
IF NOT EXISTS (SELECT 1 FROM dbo.Categories WHERE CategoryName = N'Fruits')
    INSERT dbo.Categories(CategoryName, DisplayOrder) VALUES (N'Fruits', 6);

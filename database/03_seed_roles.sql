SET NOCOUNT ON;
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE RoleName = 'admin')
    INSERT dbo.Roles(RoleName, Description) VALUES ('admin', 'Full iFresh administrative access');
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE RoleName = 'user')
    INSERT dbo.Roles(RoleName, Description) VALUES ('user', 'Default customer account');
IF NOT EXISTS (SELECT 1 FROM dbo.Roles WHERE RoleName = 'farmer')
    INSERT dbo.Roles(RoleName, Description) VALUES ('farmer', 'Reserved for future farmer functionality');

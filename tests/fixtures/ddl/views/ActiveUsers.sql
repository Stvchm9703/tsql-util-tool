CREATE VIEW dbo.ActiveUsers AS
SELECT Id, Email FROM dbo.Users WHERE Email IS NOT NULL;

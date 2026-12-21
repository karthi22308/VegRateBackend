# Azure SQL Database Setup

## Create the database

1. Create an Azure SQL logical server in the Azure Portal.
2. Create a database and choose a supported SQL Server authentication or
   Microsoft Entra-only authentication model.
3. Configure the server's networking. For local execution, allow the current
   client IP only. For App Service, configure the backend outbound network,
   VNet integration or a supported private endpoint instead of broadly opening
   public access.
4. Use Microsoft Entra authentication where possible. Create a contained
   database user or Entra service principal and grant only the permissions
   required for application use and migrations.

## Execute scripts

Run in this order against the target database:

1. `01_create_schema.sql`
2. `02_create_indexes.sql`
3. `03_seed_roles.sql`
4. `04_seed_store_settings.sql`
5. `05_optional_sample_products.sql` only when sample data is intentionally required

The scripts are Azure SQL Database compatible and use UTC timestamps.
Do not run the optional sample script during a data cutover unless sample
data has been explicitly approved.

### Azure Portal Query Editor

Open the database, use Query editor, authenticate and run each script in
separate batches. Confirm the database selected in the editor is correct.

### SQL Server Management Studio

Connect using Microsoft Entra or SQL authentication, select the target database
and run each file with `Execute`.

### Visual Studio Code

Install the SQL Server extension, create a connection profile to the database,
open a script and execute it against the verified target database.

## Alembic

From `C:\GitHubRepos\vegratebackend`:

```powershell
alembic upgrade head
```

The initial Alembic migrations execute the same schema and seed scripts. Future
schema changes must update both the SQL scripts and Alembic migrations when
they represent the baseline database.

The optional `Users.ProfileImageUrl` column is part of the current baseline.
Revision `20261221_0003` adds it to databases created from the earlier baseline;
the nullable field is retained when downgrading to avoid discarding profile
data.

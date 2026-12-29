# SiteGuard – Azure Deployment Documentation

## 1. Introduction

This document describes the deployment of the SiteGuard website monitoring and self-healing platform using Microsoft Azure.

The application was developed using Python and FastAPI and deployed to Azure App Service. Additional Azure services were integrated to support database management, monitoring history, background processing, identity management, secret management, observability and notifications.

## 2. Azure Resource Group

The Azure resources used by SiteGuard were organised under a dedicated resource group.

| Configuration | Value |
|---|---|
| Resource Group | SiteGuard-RG |
| Region | South India |
| Cloud Platform | Microsoft Azure |

The resource group provides a central location for managing the project's Azure infrastructure.

## 3. Azure App Service Deployment

The SiteGuard FastAPI application was deployed using Azure App Service.

| Configuration | Value |
|---|---|
| App Service | siteguard-app-2026 |
| Operating System | Linux |
| Runtime | Python 3.13 |
| Hosting Plan | B1 |
| Environment | Production |
| Application Server | Uvicorn |

### Startup Command

The following startup command was configured for the application:

```bash
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
```

### Production Configuration

The application uses production-specific environment settings.

```text
SITEGUARD_ENV=production
```

The production environment enables the scheduled monitoring process and Azure Queue worker.

The application also uses environment-based configuration for sensitive settings and Azure integrations.

## 4. Azure SQL Database

Azure SQL Database was configured as the primary relational database for SiteGuard.

| Configuration | Value |
|---|---|
| Database | siteguarddb |
| SQL Server | siteguard-free-sql-2026 |
| Resource Group | SiteGuard-RG |
| Region | South India |
| Service Tier | General Purpose |
| Compute Model | Serverless |
| vCore Configuration | 0.5 minimum / 2 maximum |

The database stores application information, including website registrations, owner information and incident records.

### Free-Tier Limitation

During December 2026, the database reached its monthly Azure SQL free-tier allowance and was automatically paused until the next monthly renewal.

This temporarily affected database-dependent application functionality.

The database was configured to pause when the free-tier allowance was reached, rather than continue with additional paid usage.

## 5. Azure Storage Account

An Azure Storage Account was created to support monitoring job processing and monitoring history storage.

| Configuration | Value |
|---|---|
| Storage Account | siteguardstorage2026 |
| Resource Group | SiteGuard-RG |

### Queue Storage

Queue name:

```text
siteguard-monitoring
```

Azure Queue Storage supports monitoring job processing.

### Table Storage

Table name:

```text
siteguardmonitoringhistory
```

Azure Table Storage stores website monitoring history and related response information.

## 6. Azure Managed Identity and RBAC

System-assigned Managed Identity was enabled for the SiteGuard App Service.

This allows the application to authenticate to supported Azure services without embedding Azure credentials in application code.

The following RBAC roles were configured:

| Role | Scope / Resource |
|---|---|
| Storage Queue Data Contributor | SiteGuard Storage Account |
| Storage Table Data Contributor | SiteGuard Storage Account |
| Website Contributor | Supported recovery target App Service |
| Key Vault Secrets User | SiteGuard Key Vault |

These permissions support storage operations, approved recovery actions and secure secret access.

## 7. Azure Key Vault

Azure Key Vault was configured to manage sensitive application configuration.

| Configuration | Value |
|---|---|
| Key Vault | siteguard-kv-2026 |
| Resource Group | SiteGuard-RG |
| Region | South India |
| Pricing Tier | Standard |
| Permission Model | Azure RBAC |
| Soft Delete Retention | 90 days |

### Stored Secret References

The following secret names were configured:

- `SITEGUARD-SECRET-KEY`
- `SITEGUARD-LOGIC-APP-URL`

The application accesses the configured secret references through App Service settings.

Sensitive values are not stored directly in the source code or published in this repository.

## 8. Application Insights Integration

Application Insights was integrated with the SiteGuard App Service to collect application request telemetry.

The application uses the following environment configuration:

```text
APPLICATIONINSIGHTS_CONNECTION_STRING
```

The integration provides visibility into application requests, response status codes, request duration and application activity.

Successful health endpoint requests were observed in Application Insights.

## 9. Azure Monitor Configuration

An Azure Monitor metric alert was configured to monitor HTTP 5xx errors from the SiteGuard App Service.

| Configuration | Value |
|---|---|
| Alert Rule | SiteGuard-HTTP-5xx-Alert |
| Signal | Http5xx |
| Condition | Greater than 0 |
| Aggregation | Total |
| Evaluation Frequency | 1 minute |
| Lookback Period | 5 minutes |
| Severity | 2 – Warning |
| Action Group | siteguard-alert-actions |

The associated Action Group was configured for email notification.

This provides infrastructure-level visibility into server-side application errors.

## 10. Azure Logic Apps Integration

An Azure Logic App was configured to handle SiteGuard email notifications.

| Configuration | Value |
|---|---|
| Logic App | siteguard-email-workflow |
| Workflow Type | Stateful |
| Trigger | When an HTTP request is received |
| Email Action | Send Email (V3) |
| Email Protocol | SMTP |

The application sends notification events to the Logic App HTTP endpoint.

The workflow processes events and sends email notifications through the configured SMTP connection.

Supported events include:

- Website down
- Website recovered
- Recovery failed

Successful workflow executions and email actions were observed during testing.

## 11. Website Recovery Targets

SiteGuard was configured with supported website monitoring and recovery targets.

The Azure recovery integration was configured for an approved Azure App Service recovery target.

Recovery operations use Managed Identity and an allowlist to restrict the resources that can be restarted.

The application verifies website health after a recovery attempt.

## 12. GitHub Actions Deployment

GitHub Actions was used to automate deployment of the SiteGuard application to Azure App Service.

Repository:

https://github.com/Shamee-tech/SiteGuard

The deployment workflow connects repository changes with the Azure-hosted application.

Successful deployment workflow executions were recorded in GitHub Actions.

## 13. Deployment Validation

The following deployment checks were performed:

| Validation | Result |
|---|---|
| Azure App Service deployment | Successful |
| HTTPS application endpoint | Verified |
| `/health` endpoint | HTTP 200 |
| Managed Identity configuration | Configured |
| Azure Storage integration | Tested |
| Key Vault integration | Configured |
| Application Insights telemetry | Observed |
| Azure Monitor alert | Configured |
| Logic Apps workflow | Successfully tested |
| Automated recovery | Successfully tested |

## 14. Deployment Challenges

Several practical deployment challenges were addressed during implementation:

- Configuring Python application hosting on Azure App Service.
- Setting the correct Uvicorn startup command.
- Configuring Azure Managed Identity and RBAC permissions.
- Integrating Azure Queue and Table Storage.
- Resolving Azure Table Storage update-mode issues.
- Configuring Key Vault secret references.
- Integrating Logic Apps with SMTP email notifications.
- Managing Azure SQL Database free-tier limitations.

## 15. Conclusion

The SiteGuard deployment demonstrates the practical integration of multiple Microsoft Azure services into a cloud-based monitoring and self-healing application.

The project provided hands-on experience with Azure App Service, Azure SQL Database, Azure Storage, Managed Identity, RBAC, Key Vault, Application Insights, Azure Monitor, Logic Apps and GitHub Actions.

The deployment also provided practical experience in cloud troubleshooting, service integration, monitoring and infrastructure management.

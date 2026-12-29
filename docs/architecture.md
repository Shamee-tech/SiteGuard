# SiteGuard – System Architecture

## 1. Architecture Overview

SiteGuard is a cloud-based website monitoring and self-healing platform deployed on Microsoft Azure.

The architecture combines application hosting, database management, background processing, cloud identity, monitoring, automated recovery and email notifications.

The system is designed to detect website availability issues, record monitoring results, manage incidents and attempt automated recovery for supported Azure App Services.

## 2. High-Level Architecture

The main components of SiteGuard are:

- **Application Layer:** FastAPI application hosted on Azure App Service.
- **Monitoring Layer:** Scheduled monitoring jobs that perform website health checks.
- **Processing Layer:** Azure Queue Storage for monitoring job processing.
- **Data Layer:** Azure SQL Database and Azure Table Storage.
- **Recovery Layer:** Azure App Service management operations authenticated through Managed Identity.
- **Security Layer:** Azure Key Vault and Azure RBAC.
- **Observability Layer:** Application Insights and Azure Monitor.
- **Notification Layer:** Azure Logic Apps and SMTP email delivery.

## 3. Azure Architecture Diagram

```mermaid
flowchart TB
    U[Users / Website Owners]
    W[Registered Websites]
    A[Azure App Service<br/>SiteGuard FastAPI]
    S[Scheduled Monitoring<br/>APScheduler]
    Q[Azure Queue Storage]
    T[Azure Table Storage<br/>Monitoring History]
    DB[Azure SQL Database]
    MI[Azure Managed Identity]
    KV[Azure Key Vault]
    R[Azure App Service<br/>Recovery Target]
    L[Azure Logic Apps]
    E[SMTP Email Notifications]
    AI[Application Insights]
    AM[Azure Monitor]
    AG[Azure Monitor Action Group]

    U --> A
    A --> DB
    S --> W
    S --> Q
    Q --> S
    S --> T
    S --> DB
    S --> MI
    MI --> R
    MI --> Q
    MI --> T
    MI --> KV
    A --> L
    L --> E
    A --> AI
    A --> AM
    AM --> AG
    AG --> E
```

## 4. Application Hosting

The SiteGuard application is hosted using Azure App Service.

The application uses Python and FastAPI and is served through Uvicorn.

The App Service hosts the application endpoints, dashboard functionality and production monitoring scheduler.

## 5. Monitoring Workflow

SiteGuard uses scheduled monitoring jobs to check the availability of registered websites.

The monitoring process:

1. Retrieves registered website information.
2. Performs HTTP health checks.
3. Evaluates the website response.
4. Identifies repeated failures.
5. Records monitoring results.
6. Creates incidents when failure conditions are met.

The monitoring scheduler uses APScheduler within the production application.

## 6. Queue and Storage Architecture

### Azure Queue Storage

The `siteguard-monitoring` queue supports monitoring job processing.

### Azure Table Storage

The `siteguardmonitoringhistory` table stores monitoring history records, including website monitoring results and response information.

### Azure SQL Database

Azure SQL Database stores the main application data, including website registrations, owner information and incident records.

## 7. Automated Recovery Architecture

When a supported website is identified as unavailable, SiteGuard can initiate an automated recovery process.

The recovery workflow:

1. Identifies the affected website.
2. Checks recovery eligibility and configured owner preferences.
3. Validates the recovery target against the configured allowlist.
4. Uses Azure Managed Identity to authenticate to Azure.
5. Initiates an Azure App Service restart for supported recovery targets.
6. Performs a health check after the restart.
7. Records the recovery outcome.
8. Updates the incident status.

Recovery is restricted to configured and approved targets.

## 8. Identity and Security Architecture

SiteGuard uses Azure Managed Identity to access supported Azure resources without embedding Azure credentials in application code.

Azure RBAC controls resource permissions.

Azure Key Vault stores sensitive application configuration, including the session signing secret and Logic Apps endpoint reference.

The application also implements URL validation and protections against requests to private, loopback, link-local and cloud metadata addresses.

## 9. Notification Architecture

SiteGuard integrates with Azure Logic Apps to send email notifications.

The application sends HTTP POST events to the Logic Apps HTTP trigger.

Supported notification events include:

- `WEBSITE_DOWN`
- `WEBSITE_RECOVERED`
- `RECOVERY_FAILED`

Azure Logic Apps processes the request and sends email through its configured SMTP connection.

## 10. Monitoring and Observability

### Application Insights

Collects application request telemetry and provides visibility into application activity.

### Azure Monitor

The `SiteGuard-HTTP-5xx-Alert` monitors HTTP 5xx metrics from the SiteGuard App Service.

The configured alert uses an Action Group for email notification.

## 11. CI/CD Architecture

GitHub Actions is used to automate application deployment to Azure App Service through the repository's deployment workflow.

The deployment pipeline connects source code changes with the cloud-hosted application.

## 12. Architecture Limitations

- Automated recovery is restricted to explicitly configured Azure App Service targets.
- Monitoring and recovery depend on application and Azure resource availability.
- SQL Database free-tier limits can temporarily affect database-dependent application functionality.
- Application telemetry and historical logs depend on configured collection and retention settings.

## 13. Conclusion

The SiteGuard architecture demonstrates the integration of cloud application hosting, monitoring, storage, identity management, automated recovery, alerting and notification services.

It provides practical experience in designing and implementing a cloud-based monitoring and self-healing solution using Microsoft Azure.

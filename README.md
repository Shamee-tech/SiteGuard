# SiteGuard – Cloud-Based Website Monitoring and Self-Healing Platform

**An automated website monitoring platform built with Python and Microsoft Azure, featuring failure detection, automated recovery, incident tracking and email notifications.**

## Project Overview

SiteGuard is a cloud-based website monitoring and self-healing platform designed to monitor website availability, detect service failures and automatically recover supported websites.

The platform continuously checks registered websites, identifies failures through repeated health checks, records monitoring history and manages incidents. When a supported website becomes unavailable, SiteGuard can initiate an automated recovery process and verify whether the website has been restored.

The project integrates Microsoft Azure services for cloud hosting, storage, identity management, monitoring, security and notifications.

## Key Features

- **Automated Website Monitoring:** Periodic health checks to monitor website availability and HTTP responses.
- **Failure Detection:** Identifies website downtime after consecutive unsuccessful health checks.
- **Incident Management:** Creates and tracks incidents, including their recovery status.
- **Self-Healing and Recovery:** Automatically attempts to restart supported Azure App Services when failures are detected.
- **Recovery Verification:** Performs health verification after recovery attempts.
- **Monitoring History:** Stores monitoring records using Azure Table Storage.
- **Queue-Based Processing:** Uses Azure Queue Storage to support monitoring job processing.
- **Email Notifications:** Sends website-down, website-recovered and recovery-failed notifications through Azure Logic Apps.
- **Application Observability:** Integrates Application Insights to collect application request telemetry.
- **Infrastructure Alerting:** Uses Azure Monitor metric alerts to identify HTTP 5xx errors.
- **Secure Configuration:** Uses Azure Key Vault and Managed Identity for secure access to supported Azure resources.

## Technology Stack

| Category | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, JavaScript |
| Application Server | Uvicorn |
| Database | Azure SQL Database |
| Cloud Platform | Microsoft Azure |
| Cloud Hosting | Azure App Service |
| Queue Processing | Azure Queue Storage |
| Monitoring History | Azure Table Storage |
| Identity and Access | Azure Managed Identity, RBAC |
| Secret Management | Azure Key Vault |
| Application Telemetry | Application Insights |
| Infrastructure Monitoring | Azure Monitor |
| Notifications | Azure Logic Apps, SMTP |
| CI/CD | GitHub Actions |
| Version Control | Git, GitHub |

## Azure Architecture

SiteGuard uses multiple Azure services to provide a cloud-based monitoring and recovery solution.

### Azure Services

**1. Azure App Service**
- Hosts the SiteGuard FastAPI application.
- Runs the application and scheduled monitoring process.
- Provides the application endpoint.

**2. Azure SQL Database**
- Stores application data, registered websites, owners and incident information.
- Supports application authentication and dashboard functionality.

**3. Azure Storage Account**
- Azure Queue Storage supports monitoring job processing.
- Azure Table Storage stores monitoring history records.

**4. Azure Managed Identity**
- Enables the App Service to authenticate to supported Azure resources without storing credentials in application code.
- Uses Azure RBAC permissions for resource access.

**5. Azure Key Vault**
- Stores application secrets and sensitive configuration.
- Provides secret access through Managed Identity.

**6. Application Insights**
- Collects application request telemetry and supports application observability.

**7. Azure Monitor**
- Monitors HTTP 5xx metrics through a configured alert rule.
- Uses an Action Group for email notification.

**8. Azure Logic Apps**
- Receives HTTP notification events from SiteGuard.
- Sends email notifications using an SMTP connection.

## How SiteGuard Works

1. The application monitors registered websites through scheduled health checks.
2. Monitoring results are evaluated to identify unavailable websites.
3. When a website fails consecutive checks, an incident is created.
4. SiteGuard sends a website-down notification through Azure Logic Apps.
5. For supported and allowlisted Azure App Services, the recovery process can initiate an application restart.
6. SiteGuard performs another health check to verify recovery.
7. The incident is updated with its recovery result.
8. A recovery-success or recovery-failure notification is sent.

## Security Implementation

Security was considered throughout the project.

- Managed Identity for Azure resource authentication.
- Azure RBAC for controlled resource permissions.
- Azure Key Vault for sensitive configuration.
- HTTPS for secure application communication.
- URL validation and protection against requests to private, loopback and cloud metadata addresses.
- Allowlisted recovery targets to restrict automated restart operations.
- Owner recovery preferences checked before recovery execution.

## Deployment and CI/CD

The application was deployed to Azure App Service.

GitHub Actions was configured to automate the deployment workflow when changes are pushed to the repository.

This project demonstrates source control, automated deployment and cloud application hosting.

## Testing and Validation

The following functionality was implemented and tested during development:

- Website availability checks.
- Consecutive failure detection.
- Incident creation and status tracking.
- Azure App Service restart through Managed Identity.
- Post-recovery health verification.
- Azure Table Storage monitoring history.
- Azure Logic Apps email notifications.
- Application Insights request telemetry.
- Azure Monitor HTTP 5xx alert configuration.

The automatic recovery workflow was successfully tested with a simulated failure of a supported Azure App Service.

## Challenges and Limitations

During development, several practical cloud engineering challenges were encountered:

- Configuring Azure Managed Identity and RBAC permissions.
- Integrating Azure Queue and Table Storage.
- Handling Azure Table Storage update operations.
- Configuring secure secret references through Key Vault.
- Integrating Logic Apps with SMTP email notifications.
- Working within Azure SQL Database free-tier limits.

**Current limitation:** The Azure SQL Database reached its monthly free-tier allowance in December 2026 and was automatically paused until the next monthly renewal. Consequently, some live application functionality was temporarily unavailable during final evidence collection.

## Future Improvements

- Expand automated recovery support to additional cloud resources.
- Improve structured logging and centralized log retention.
- Add more comprehensive automated tests.
- Improve dashboard analytics and historical reporting.
- Introduce more advanced alerting and recovery policies.
- Explore multi-cloud monitoring capabilities.

## Skills Demonstrated

- Python backend development
- Microsoft Azure cloud deployment
- Azure App Service administration
- Azure SQL Database integration
- Azure Storage services
- Cloud identity and access management
- Managed Identity and RBAC
- Azure Key Vault
- Application monitoring and observability
- Incident management and automated recovery
- CI/CD using GitHub Actions
- Cloud troubleshooting and debugging

## Project Repository

GitHub: https://github.com/Shamee-tech/SiteGuard

**Project Type:** Cloud Engineering / DevOps / Automation

**Status:** Implemented and deployed, with final documentation and portfolio evidence in progress.

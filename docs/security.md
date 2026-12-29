# SiteGuard – Security Implementation

## 1. Introduction

Security is an important part of the SiteGuard cloud-based website monitoring and self-healing platform.

The application integrates Microsoft Azure security services and application-level security controls to protect sensitive configuration, manage access to cloud resources and restrict automated recovery operations.

This document describes the security mechanisms implemented during the development and Azure deployment of SiteGuard.

## 2. Azure Managed Identity

SiteGuard uses a system-assigned Managed Identity enabled on its Azure App Service.

Managed Identity allows the application to authenticate to supported Azure resources without storing Azure credentials directly in the application code.

### Implementation

The App Service Managed Identity was configured to access the required Azure resources through Azure Role-Based Access Control (RBAC).

Benefits include:

- Eliminates the need to embed Azure credentials in application code.
- Supports secure authentication to Azure services.
- Reduces credential management overhead.
- Provides an identity that can be assigned specific resource permissions.

## 3. Azure Role-Based Access Control (RBAC)

Azure RBAC was configured to grant the SiteGuard Managed Identity the permissions required for its operations.

### Configured Permissions

| RBAC Role | Resource / Scope | Purpose |
|---|---|---|
| Storage Queue Data Contributor | SiteGuard Storage Account | Access monitoring queue data |
| Storage Table Data Contributor | SiteGuard Storage Account | Manage monitoring history records |
| Website Contributor | Approved recovery target App Service | Support automated App Service recovery |
| Key Vault Secrets User | SiteGuard Key Vault | Read application secrets |

These permissions follow a resource-access approach in which the application receives the roles required for its functionality.

## 4. Azure Key Vault – Secret Management

Azure Key Vault was integrated to store sensitive application configuration.

The following secret names were configured:

- `SITEGUARD-SECRET-KEY`
- `SITEGUARD-LOGIC-APP-URL`

### Integration

The SiteGuard App Service uses Key Vault references in its application settings.

This allows the application to access sensitive configuration without publishing secret values in the source code.

### Security Benefits

- Centralised secret management.
- Reduced exposure of sensitive configuration.
- Integration with Azure Managed Identity.
- Separation of application code and secret values.

Secret values, access tokens, connection strings and credentials are intentionally excluded from this repository.

## 5. HTTPS Communication

The Azure-hosted SiteGuard application uses HTTPS for secure communication.

An HTTP request to the application endpoint was verified to redirect to HTTPS.

This helps protect application traffic during communication between clients and the hosted application.

## 6. URL Validation and SSRF Protection

SiteGuard implements application-level URL validation to reduce the risk of Server-Side Request Forgery (SSRF).

The URL validation implementation checks:

- Supported HTTP and HTTPS schemes.
- Valid hostname information.
- URL length restrictions.
- Invalid control characters.
- Embedded username and password information.
- Private and loopback IP addresses.
- Link-local addresses.
- Cloud metadata addresses.
- DNS resolution results.

In production, the validation logic checks resolved IP addresses to prevent requests from reaching non-public destinations.

## 7. Safe HTTP Request Handling

SiteGuard uses additional protections when performing HTTP requests to monitored websites.

The safe HTTP implementation:

- Resolves and validates destination addresses.
- Pins connections to validated IP addresses.
- Revalidates redirect destinations.
- Rejects HTTPS-to-HTTP redirects.

These controls help reduce the risk of unsafe network requests and redirect-based SSRF attacks.

**Implementation consideration:** The current safe HTTP implementation uses internal `httpcore` interfaces, which may be version-sensitive. Future improvements should replace these with stable supported interfaces where possible.

## 8. Automated Recovery Security

Automated recovery operations are restricted through configured allowlists.

SiteGuard uses separate recovery target configurations for local development and approved Azure recovery resources.

### Recovery Controls

- Recovery targets must match configured allowlists.
- Azure recovery operations validate the configured resource identity.
- Owner recovery preferences are checked before recovery execution.
- Recovery operations use Azure Managed Identity.
- Atomic recovery claims help prevent duplicate recovery execution.

These controls help prevent arbitrary resources from being targeted by automated restart operations.

## 9. Secure Application Configuration

SiteGuard uses environment variables and Azure Key Vault references to manage sensitive application configuration.

The application reads the session signing secret from:

```text
SITEGUARD_SECRET_KEY
```

In production, the application requires this secret to be configured.

A temporary development key is used only for local development.

The Logic Apps notification endpoint is configured through:

```text
SITEGUARD_LOGIC_APP_URL
```

Its sensitive endpoint value is not stored directly in the published source documentation.

## 10. Identity and Security Architecture

The security architecture combines several layers:

1. Managed Identity provides application authentication.
2. Azure RBAC controls access to Azure resources.
3. Key Vault manages sensitive configuration.
4. HTTPS protects application communication.
5. URL validation helps prevent unsafe outbound requests.
6. Recovery allowlists restrict automated recovery targets.
7. Owner preferences provide an additional recovery control.

## 11. Security Validation

The following security checks were performed during development:

| Security Check | Result |
|---|---|
| Managed Identity enabled | Verified |
| Azure RBAC assignments | Configured |
| Key Vault integration | Configured |
| HTTPS redirection | Verified |
| Localhost URL rejection | Tested |
| Private IP rejection | Tested |
| Link-local IP rejection | Tested |
| Cloud metadata address rejection | Tested |
| Public HTTPS URL acceptance | Tested |
| Recovery allowlist implementation | Reviewed |
| Owner recovery preference check | Reviewed |
| Production session secret requirement | Reviewed |

These checks represent implementation validation and targeted security testing. They do not constitute a formal penetration test or independent security audit.

## 12. Security Limitations and Future Improvements

Potential future security improvements include:

- Replacing internal HTTP client interfaces with stable public APIs.
- Introducing comprehensive automated security regression tests.
- Reviewing network access restrictions and private connectivity options.
- Implementing additional structured security audit logging.
- Conducting formal security testing.
- Reviewing and refining Azure RBAC permissions periodically.

## 13. Conclusion

SiteGuard demonstrates the practical application of cloud security principles through Managed Identity, Azure RBAC, Key Vault, HTTPS, URL validation and restricted automated recovery.

The project provided hands-on experience with Azure identity management, access control, secret management and application-level security protections.

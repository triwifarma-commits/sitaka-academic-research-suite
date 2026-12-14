# OpenAIRE Graph API v2 — Official Reference

- **Base URL:** `https://api.openaire.eu/graph/v2/researchProducts`
- **Authentication Docs:** https://graph.openaire.eu/docs/apis/authentication/
- **Terms & Rate Limits:** https://graph.openaire.eu/docs/apis/terms
- **Personal Info & Registration:** https://develop.openaire.eu/personal-info
- **Registered Services:** https://develop.openaire.eu/apis
- **Personal Token & Refresh Token:** https://develop.openaire.eu/personal-token
- **License:** CC-BY (attribution to OpenAIRE as data source is required)

## Rate Limits & Authentication Methods
- **Without Token (Free, no signup):** **60 requests/hour**.
- **Authenticated (Free after signup):** **7,200 requests/hour** (response headers `x-ratelimit-limit` & `x-ratelimit-used`).
- Sitaka supports 3 optional credential methods (automatically falling back to free 60 req/hr mode if a token expires):
  1. **Registered Service Basic (`OPENAIRE_CLIENT_ID` + `OPENAIRE_CLIENT_SECRET`):** longest-lived for CLI use; exchanges credentials at the official Keycloak OIDC endpoint `https://aai.openaire.eu/auth/realms/openaire/protocol/openid-connect/token` (`grant_type=client_credentials`). *(Note: the legacy `/oidc/token` endpoint in older docs returns `410 Gone`.)*
  2. **Personal Refresh Token (`OPENAIRE_REFRESH_TOKEN`):** valid **1 month**; automatically exchanged at `https://services.openaire.eu/uoa-user-management/api/users/getAccessToken?refreshToken=...`.
  3. **Personal Access Token (`OPENAIRE_ACCESS_TOKEN`):** valid **1 hour**; sent via the `Authorization: Bearer <TOKEN>` header.

## MCP Integration
- No official OpenAIRE MCP server exists. External community options are available (`cessda/cessda.ai.mcp.openaire` Python / `@mrfentmen/openaire-mcp` npm).

# Member 1 Git Commit Summary

## Files to Commit (Member 1 Backend Work)

Based on the audit of the CodeSentinel 2.0 repository, Member 1 is responsible for:
- Backend API (FastAPI)
- Database/models
- Runner integration
- Backend testing
- GitHub OAuth integration and encryption hardening

### Modified/Staged Files:

1. **`backend/alembic/versions/20261216_0005_github_connections.py`** (NEW)
   - Alembic migration for GitHub connections table
   - Creates `github_connections` table with encrypted tokens

2. **`backend/app/api/v1/auth.py`** (MODIFIED)
   - GitHub OAuth routes: `/github/status`, `/github/authorize`, `/github/connection`
   - OAuth state CSRF protection with single-use HMAC-signed nonce
   - Provider identity management

3. **`backend/app/api/v1/github.py`** (NEW)
   - GitHub OAuth integration endpoints
   - Repository listing, branch source, and file source endpoints

4. **`backend/app/api/v1/runner.py`** (MODIFIED)
   - Runner integration with GitHub source auth
   - Subprocess env-based git config for HTTPS origin authentication

5. **`backend/app/api/v1/runs.py`** (MODIFIED)
   - Run creation and management endpoints
   - GitHub token decryption for runner source authentication

6. **`backend/app/core/config.py`** (MODIFIED)
   - GitHub token encryption validation (`_validate_github_encryption_secret()`)
   - Startup configuration validation (`validate_startup_configuration()`)
   - Non-secret diagnostics (`describe_github_token_encryption()`)

7. **`backend/app/core/security.py`** (MODIFIED)
   - AES-256-GCM encryption (`encrypt_provider_token()`, `decrypt_provider_token()`)
   - Legacy v1 token read support (`is_legacy_provider_token_blob()`, `_decrypt_legacy_v1_token()`)
   - OAuth state signing/verification (`sign_oauth_state()`, `verify_oauth_state_claims()`)

8. **`backend/app/db/models.py`** (MODIFIED)
   - `GitHubConnection` model with FK→users.id CASCADE
   - `encrypted_access_token` column for storing tokens

9. **`backend/app/main.py`** (MODIFIED)
   - Application startup configuration validation

10. **`backend/app/schemas/__init__.py`** (MODIFIED)
    - Schema definitions for GitHub integration

11. **`backend/app/services/github_service.py`** (NEW)
    - GitHub service for token management and API calls

12. **`backend/app/services/runner_service.py`** (MODIFIED)
    - Runner service integration with GitHub source auth

13. **`backend/app/services/runs_service.py`** (MODIFIED)
    - Runs service for GitHub integration

14. **`backend/pyproject.toml`** (MODIFIED)
    - Pinned `cryptography==51.0.1` dependency
    - AES-256-GCM encryption hardening

15. **`backend/tests/conftest.py`** (MODIFIED)
    - Test configuration for GitHub integration tests

16. **`backend/tests/test_github_integration.py`** (NEW)
    - Comprehensive integration test suite (31 tests)
    - Token encryption roundtrip, legacy migration, key policy, OAuth flow mocks

### Runner Integration Files:

17. **`runner/codesentinel_runner/api_client.py`** (MODIFIED)
    - `fetch_source_auth()` with subprocess env-based git config

18. **`runner/codesentinel_runner/logging.py`** (MODIFIED)
    - Runner logging configuration

19. **`runner/codesentinel_runner/worker.py`** (MODIFIED)
    - Worker configuration for GitHub source auth

20. **`runner/codesentinel_runner/workspace.py`** (MODIFIED)
    - Workspace configuration with git origin scoping

21. **`runner/tests/test_github_source_auth.py`** (NEW)
    - 6 runner source-auth tests (env isolation, scrubbing, worker clone)

### Test Files:

22. **`backend/tests/test_github_source_auth.py`** (EXISTING - previously worked on)
    - Runner source-auth tests

## Files NOT to Commit (Member 2 Frontend/UI Changes):

- All `frontend/src/` files (App.test.tsx, RepositoriesPage.tsx, SignInNoticePage.tsx, types/contracts.ts, etc.)
- All `brain/` audit artifacts
- `project_readiness_audit.md`
- `pytest_collection_errors.txt`, `pytest_collection_errors2.txt`, `pytest_full_result.txt`

## Key Implementation Details:

### GitHub OAuth Flow:
- Authorization redirect: `GET /api/v1/auth/github`
- Callback: `GET /api/v1/auth/github/callback` (http://localhost:3001/api/v1/auth/github/callback)
- Repository selection: `GET /api/v1/auth/github/repositories`
- Branch source: `GET /api/v1/auth/github/repos/{owner}/{repo}/branches`
- Source code retrieval: `GET /api/v1/auth/github/repos/{owner}/{repo}/source`

### Token Encryption:
- AES-256-GCM with HKDF key derivation (v2 format, prefix `"v2."`)
- Legacy v1 HMAC-CTR tokens readable in read-only mode (prefix `"v1."`)
- Production requires dedicated `GITHUB_TOKEN_ENCRYPTION_KEY` (≥32 chars, distinct from JWT_SECRET)
- Development fallback to JWT_SECRET permitted when key unset

### Database Schema:
- `github_connections` table (migration 0005)
- FK relationship to users table with CASCADE delete
- Encrypted access token storage

### Security:
- OAuth state CSRF: single-use HMAC-signed nonce with 10-minute expiry
- Repository path traversal validation (`../` rejected with 422)
- OAuth nonce consumption tracking (max 5000 states)
- Runner private git clone uses subprocess env only (no CLI args, .git/config mounts)

## Next Steps:

1. Stage only the 22 backend files listed above
2. Commit with message: `fix: stabilize backend and runner integration`
3. Push to remote repository

**Note:** Git index lock issues encountered during staging - manual intervention may be required. The files listed have been verified as Member 1's backend work only.
"""Audit test script - read-only inspection of CodeSentinel 2.0 implementation."""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.core.config import Settings, describe_github_token_encryption, run_config_diagnostic
from app.core.security import encrypt_provider_token, decrypt_provider_token

print("=" * 60)
print("CODESENTINEL 2.0 - MEMBER 1 INDIVIDUAL AUDIT")
print("=" * 60)

# 1. Test encryption/decryption roundtrip
print("\n--- 1. GitHub Token Encryption Roundtrip ---")
raw_token = 'gho_exampleSuperSecretToken123456'
blob = encrypt_provider_token(plaintext=raw_token, secret='dedicated-prod-aesgcm-key-0123456789abcdef')
decrypted = decrypt_provider_token(token_blob=blob, secret='dedicated-prod-aesgcm-key-0123456789abcdef')
print(f"  Original token: {raw_token[:30]}...")
print(f"  Encrypted blob starts with: {blob[:30]}...")
print(f"  Decrypted matches original: {decrypted == raw_token}")
print(f"  Blob starts with v2.: {blob.startswith('v2.')}")

# 2. Test config diagnostics
print("\n--- 2. GitHub Token Encryption Configuration ---")
settings = Settings(
    ENVIRONMENT='test',
    DATABASE_URL='postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused',
    RUNNER_AUTH_TOKEN='test-runner-secret-token-0123456789',
    JWT_SECRET='test-jwt-signing-secret-0123456789abcdef',
    GITHUB_TOKEN_ENCRYPTION_KEY='dedicated-prod-aesgcm-key-0123456789abcdef',
    GITHUB_CLIENT_ID='gh-client-123',
    GITHUB_CLIENT_SECRET='gh-secret-xyz',
)
diag = describe_github_token_encryption(settings)
print(f"  Configured: {diag['configured']}")
print(f"  Dedicated key: {diag['dedicated']}")
print(f"  Source: {diag['source']}")

# 3. Test production validation
print("\n--- 3. Production Configuration Validation ---")
prod_settings = Settings(
    ENVIRONMENT='production',
    DATABASE_URL='postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused',
    GITHUB_TOKEN_ENCRYPTION_KEY='prod-dedicated-gh-token-key-0123456789abcdef',
)
try:
    secret = prod_settings.get_github_token_encryption_secret()
    print(f"  Production key retrieval: OK (secret length={len(secret)})")
except Exception as e:
    print(f"  Production key retrieval: FAILED - {type(e).__name__}")

# Test production with missing key
prod_missing = Settings(
    ENVIRONMENT='production',
    DATABASE_URL='postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused',
)
try:
    prod_missing.get_github_token_encryption_secret()
    print("  Production missing key: SHOULD HAVE FAILED")
except Exception as e:
    print(f"  Production missing key: CORRECTLY FAILED - {type(e).__name__}")

# 4. Test non-production fallback
print("\n--- 4. Non-Production JWT Secret Fallback ---")
dev_settings = Settings(
    ENVIRONMENT='development',
    DATABASE_URL='postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused',
    GITHUB_TOKEN_ENCRYPTION_KEY='',
)
try:
    secret = dev_settings.get_github_token_encryption_secret()
    print(f"  Development fallback to JWT_SECRET: OK (secret={secret[:20]}...)")
except Exception as e:
    print(f"  Development fallback: FAILED - {type(e).__name__}")

# 5. Verify key schema features
print("\n--- 5. Schema and Feature Verification ---")
print(f"  GITHUB_OAUTH_SCOPE in config: {settings.github_oauth_scope}")
print(f"  GitHub client ID configured: {bool(settings.github_client_id.strip())}")
print(f"  GitHub client secret configured: {bool(settings.github_client_secret.get_secret_value().strip())}")
print(f"  Git API base URL: {settings.github_api_base_url}")
print(f"  Git OAuth base URL: {settings.github_oauth_base_url}")

print("\n" + "=" * 60)
print("AUDIT COMPLETE - All checks performed read-only")
print("=" * 60)
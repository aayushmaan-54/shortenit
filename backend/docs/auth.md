# Auth Design
- JWT-based authentication with stateless access tokens and stateful refresh tokens.
- Support multi-device login, token rotation, reuse detection and session revocation.

## Configuration
| Configuration | Value |
|---|---|
| Access token lifetime | 15 minutes |
| Refresh token lifetime | 7 days (sliding) |
| Absolute session lifetime | 30 days |
| Rotation grace period | 5 seconds |
| Clock skew leeway | 30 seconds |
| OTP lifetime | 5 minutes |
| OTP resend cooldown | 60 seconds |
| OTP verification attempts | 5 per challenge |
| OTP send limit | 3 per hour per browser, 10 per hour per email |
| Aggregate OTP failures | 20 per 15 minutes |
| Trusted device lifetime | 90 days |

## Tokens
- Use cryptographically secure signing keys.
- Never trust the token's `alg` header; use a fixed server-side algorithm.
- Use `kid` to select the signing key. Reject unknown keys.
- Support key rotation; retain old keys until their tokens expire. Retire compromised keys immediately.
- Validate signature, required claims, claim values and fingerprint.
- Reject tokens whose `typ` does not match the expected token type.
- Use separate audiences and validation rules for AT and RT.
- Apply clock skew leeway when validating `exp`, `nbf` and `iat`.
- `jti` changes with every newly issued token; `sid` remains unchanged throughout the session.
- Neither token may expire beyond the absolute session lifetime.

### Headers
- `alg` — Algorithm
- `typ` — Type (`at+jwt` or `rt+jwt`)
- `kid` — Key ID

### Claims
- `iss` — Issuer
- `sub` — Subject (User ID)
- `aud` — Audience
- `jti` — JWT ID
- `sid` — Session ID
- `exp` — Expiration Time
- `nbf` — Not Before
- `iat` — Issued At
- `fgp` — Fingerprint

### Access Token (AT)
- Stored in client memory, not `localStorage` or `sessionStorage`.
- Sent through the `Authorization: Bearer <AT>` header.
- Validated without a session lookup for ordinary requests.

### Refresh Token (RT)
- Stored in an HttpOnly cookie.
- Rotated on every successful refresh, except grace-period retries.
- Requires an active server-side session.

## Cookies
All cookies use `HttpOnly: true`, `Secure: true`, `SameSite: Strict` and no `Domain` attribute.
| Cookie | Value | Path | Max-Age |
|---|---|---|---|
| `__Secure-RT` | Refresh token | `/api/v1/auth` | Remaining RT lifetime |
| `__Host-Fgp` | Fingerprint | `/` | Remaining absolute session lifetime |
| `__Host-Device` | Trusted-device credential | `/` | Trusted device lifetime |
| `__Secure-Otp` | OTP browser binding | `/api/v1/auth` | OTP lifetime |

- `__Host-Device` is retained after normal logout; see [rate_limit.md](./rate_limit.md#trusted-device).

- Clear cookies on logout or invalid session using the same path and domain configuration.

## Fingerprint
- Prevent stolen tokens from being used without the corresponding fingerprint cookie.
- Generate a cryptographically secure random fingerprint on login.
- Store the raw fingerprint in the cookie and its hash in both tokens.
- Validate using constant-time comparison; reject missing or mismatched fingerprints.
- Keep the fingerprint unchanged throughout the session.
- Does not protect against theft of both credentials or active XSS.

## Session Management
- Each login creates a new session in MongoDB.
- Allow users to view active devices and revoke individual or all sessions.

### Session Collection
| Field | Purpose |
|---|---|
| `sid` | Unique session ID |
| `sub` | User ID |
| `current_jti` | Current RT ID |
| `previous_jti` | Previous RT ID |
| `grace_tokens` | Encrypted AT and RT for grace-period retries |
| `rotated_at` | Last rotation time |
| `created_at` | Session creation time |
| `expires_at` | Sliding expiration |
| `absolute_expires_at` | Absolute expiration |
| `revoked_at` | Revocation time |
| `revocation_reason` | Reason for revocation |
| `ip_address` | IP address at login |
| `user_agent` | User agent at login |
| `device_info` | Browser, OS and device type |

## Refresh Token Rotation
- Validate the RT, fingerprint, session ownership and session status.
- If the RT is current, issue a new AT and RT, extending the sliding expiration within the absolute lifetime.
- Perform rotation atomically to prevent concurrent requests from rotating the same token twice.
- If the session state changes concurrently, reload it and evaluate grace-period or reuse conditions.

### Grace Period
- Accept the immediately previous RT within the grace period to handle concurrent requests and lost responses.
- Return the same previously issued token pair without rotating again or extending any expiration.
- Securely encrypt and store the token pair, binding it to the session and rotation.
- Validate grace-period eligibility atomically.
- Accept the trade-off that stolen credentials can also be replayed within this window.

### Reuse Detection
- Detect reuse when a valid RT belongs to an active session but is neither the current RT nor an eligible previous RT.
- Atomically revoke the compromised session, remove grace tokens and require a fresh login.
- Invalid, expired or fingerprint-mismatched tokens must not trigger reuse-based revocation.

## Client-Side Authentication
- Restore authentication through refresh on application load.

### Single Tab
- Use an Axios interceptor with a shared refresh promise.
- Queue requests requiring refresh and retry each request at most once.
- Refresh only for appropriate authentication errors; never recursively refresh.

### Multiple Tabs
- Use Web Locks API to coordinate login, refresh and logout across tabs.
- Use `BroadcastChannel` to share new ATs and logout events.
- Check whether another tab has already refreshed before issuing another refresh request.
- Use the server-side grace period as a fallback.
- Apply timeouts to locks and requests.

### Failure Handling
- Lost responses can be recovered within the grace period. Delayed or out-of-order responses may require reauthentication.
- Coordinate authentication operations to prevent stale responses from overwriting newer credentials or restoring logged-out sessions.
- Clear AT and user-specific state across tabs on logout.
- Temporary network or server failures must not automatically log the user out.

## Token Revocation
| Event | Sessions to revoke |
|---|---|
| Logout | Current session |
| Remote logout | Selected session |
| Logout everywhere | All sessions |
| RT reuse | Compromised session |
| Password change | All other sessions |
| Password reset | All sessions |
| Account suspension | All sessions |

- Validate credentials, fingerprint and session ownership before allowing revocation.
- Remove grace tokens when revoking a session.
- Revoked sessions cannot refresh, but existing ATs remain valid until expiration.
- Sensitive operations must additionally check session and account status.
- Renew the retained session's credentials after password change.
- Coordinate password changes, account suspension and revocation with concurrent login and refresh to prevent outdated credentials from issuing new tokens.

## Forgot & Reset Password
- Return a generic response regardless of whether the email exists.
- Send an OTP to the registered email.
- After OTP verification, issue a short-lived, single-use reset credential bound to the user and current `credential_version`.
- Store `credential_version` on the user; increment it on every password change and reset.
- Reject reset credentials whose version no longer matches the user's.
- Ensure credential consumption and password changes cannot be replayed, even during partial failures.
- Revoke all sessions after password reset and require a fresh login.
- Notify users of password changes and resets.

## Redis
- Never store raw emails, OTPs or reset credentials.
- Use keyed hashing for emails and OTPs to prevent offline enumeration.
- Store an encrypted copy of the OTP alongside its hash, only to resend the same OTP.
- Bind OTP hashes to the email, purpose and `__Secure-Otp` cookie.
- Generate OTPs and reset credentials using cryptographically secure randomness.

### Keys
Prefix all keys with `shortenit:auth:`.
| Key | Value | TTL | Purpose |
|---|---|---|---|
| `otp:{purpose}:{email_hash}:{cookie_hash}` | OTP hash, encrypted OTP and failed attempts | OTP lifetime | OTP verification and resend |
| `otp_cooldown:{purpose}:{email_hash}:{cookie_hash}` | `1` | 60 sec | Resend cooldown |
| `password_reset:{token_hash}` | User ID and credential version | 5 min | Authorize password reset |

- Send limits and aggregate failure counters live under `shortenit:ratelimit:`; see [rate_limit.md](./rate_limit.md#otp-rate-limiting).

### OTP Management
- Allow one active challenge per email, purpose and browser, so one browser's challenge cannot block another's.
- Identify the browser by the hash of a random `__Secure-Otp` cookie; reuse the cookie if present.
- Require the OTP and a matching `__Secure-Otp` cookie during verification; reject a mismatched cookie before counting any attempt.
- While a challenge is valid, resend the same OTP; resending must not reset failed attempts or extend expiration.
- Create a new challenge only after the previous one expires, is consumed or reaches its attempt limit.
- Track failed attempts in the challenge, plus aggregate failures per email and purpose.
- Perform verification, attempt tracking and consumption atomically.
- Invalidate the challenge after successful verification or maximum failed attempts.
- Verification attempts must not extend expiration.

## Google Login
- Planned; not yet designed. Its rate limit is reserved in [rate_limit.md](./rate_limit.md#authentication-rate-limits).

## Cons
- Revoked sessions and suspended accounts keep valid ATs for up to the AT lifetime.
- A stolen RT and fingerprint can be replayed within the grace period.
- Responses delayed beyond the grace period look like reuse and revoke a legitimate session.
- Fingerprint does not protect against active XSS or theft of both cookies.
- ATs live in memory, so every page load and new tab needs a refresh request.
- Multi-tab coordination adds client complexity and depends on Web Locks and `BroadcastChannel`.
- `SameSite: Strict` and `__Host-` cookies require the frontend and API to be served from the same site.

# Rate Limiting Design
- Use Redis for distributed rate limiting with the `limits` library.
- Support IP, user ID, email, trusted device and session-based rate limiting.
- Keep all limits configurable.

## Strategy
- Use `MovingWindowRateLimiter` for authentication routes, where accurate limits are important.
- Use `SlidingWindowCounterRateLimiter` for general API routes to reduce memory consumption.
- Use asynchronous implementations and atomic operations.

## General Rate Limits
| Route | Identifier | Limit |
|---|---|---|
| `/` | None | Unlimited |
| `/health`, `/health/*` | None | Unlimited |
| Public API | IP | 100/min |
| Authenticated API | User ID | 120/min |
| Authenticated API | IP | 300/min |

- Authentication routes use dedicated limits instead of general API limits.
- Apply IP and user-based limits independently.

## Authentication Rate Limits
| Route | IP Limit | Additional Limit |
|---|---|---|
| Login | 20/min | 5 failed attempts/15 min per email or trusted device |
| Signup | 5/hour | Shared email verification OTP limits |
| Confirm user | 30/min | OTP verification limits |
| Resend confirm OTP | 10/hour | OTP sending limits |
| Forgot password | 10/hour | OTP sending limits |
| Reset password | 10/min | Single-use reset credential |
| Refresh | 60/min | 10/min per session |
| Google login (planned) | 20/min | — |

## Login Rate Limiting
- Count all login requests against the IP limit.
- Count only failed password attempts against the email or trusted-device limit.
- Avoid unconditional email-based lockouts, as attackers can deliberately exhaust another user's quota.

### Trusted Device
- Generate a secure trusted-device credential after successful login and store it in an HttpOnly cookie (`__Host-Device`).
- Bind the credential to the user and retain it after normal logout.
- Trusted devices use an independent failure limit instead of the shared email limit.
- Untrusted devices use the email-based limit.
- Reset the applicable failure counter after successful login.
- Trusted devices must still provide valid credentials.
- When the email limit is exhausted on an untrusted device, allow login after email OTP verification (purpose `login`), subject to OTP rate limits.
- Support trusted-device expiration and revocation.

## OTP Rate Limiting
| Operation | Identifier | Limit |
|---|---|---|
| OTP sending | Email + purpose + browser | 3/hour |
| OTP sending | Email + purpose | 10/hour |
| OTP resend | Email + purpose + browser | 1/min |
| OTP verification | Challenge | 5 failed attempts |
| OTP verification | IP | 30/min |
| Aggregate OTP failures | Email + purpose | 20/15 min |

- Require a matching `__Secure-Otp` cookie alongside the OTP during verification; see [auth.md](./auth.md#otp-management).
- Track failed attempts against the challenge instead of directly invalidating OTPs through email-based requests.
- Bind challenges to the requesting browser, email and purpose.
- Resend the existing OTP while valid instead of generating a new one.
- Store the OTP securely in encrypted form for resending.
- Resending must not reset failed attempts or extend expiration.
- Perform verification, attempt tracking and consumption atomically.
- Use aggregate failure limits to prevent bypassing attempt limits through new challenges or browsers.
- Keep per-email limits looser than per-browser limits, so an attacker must exhaust them before affecting the genuine user.
- Require additional verification or a temporary cooldown when aggregate limits are exceeded.
- Share OTP sending limits across endpoints serving the same purpose.
- Avoid strict daily email lockouts and never block normal login due to OTP failures.

## Enforcement
| Identifier | Layer |
|---|---|
| IP | Rate-limiting middleware |
| User ID | After authentication middleware |
| Email | Auth service |
| Trusted device | Login service |
| Session ID | Refresh service after RT validation |
| OTP cookie | OTP service |

- Use trusted user IDs extracted by authentication middleware, preferably through `request.state`.
- Never trust client-supplied user ID headers.
- Extract client IP only from trusted proxy information.

## Redis Keys
Prefix all rate-limiting identifiers with `shortenit:ratelimit:`.
| Key Identifier | Purpose |
|---|---|
| `ip:{route}:{ip}` | Route-specific IP limit |
| `user:{user_id}` | Authenticated API limit |
| `login_failed:{email_hash}` | Untrusted login failures |
| `login_failed:{email_hash}:{device_id}` | Trusted-device login failures |
| `session:{sid}` | Refresh limit |
| `otp_send:{purpose}:{email_hash}:{cookie_hash}` | Per-browser OTP sending limit |
| `otp_send:{purpose}:{email_hash}` | Per-email OTP sending limit |
| `otp_failed:{purpose}:{email_hash}` | Aggregate OTP failures |

- Normalize and securely hash emails before using them in keys.
- Let the library manage internal storage and expiration.
- Use route patterns instead of raw URL paths to prevent bypasses.

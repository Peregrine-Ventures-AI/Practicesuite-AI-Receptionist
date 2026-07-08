# Auth Testing Guide (Practice Suite)

Mechanism: **JWT Bearer tokens** (NOT httpOnly cookies). Access token TTL 24h, no refresh flow.

## Self-authenticate in tests

```bash
API_URL=$(grep REACT_APP_BACKEND_URL /app/frontend/.env | cut -d '=' -f2)

# 1. Login (any demo account, password Demo1234!)
TOKEN=$(curl -s -X POST "$API_URL/api/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"email":"manager@kvtax.com.au","password":"Demo1234!"}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")

# 2. Use token on any protected endpoint
curl -s "$API_URL/api/auth/me" -H "Authorization: Bearer $TOKEN"
curl -s "$API_URL/api/contacts" -H "Authorization: Bearer $TOKEN"
```

## Demo accounts (all password Demo1234!)
- superadmin@practicesuite.com (super_admin — all practices)
- admin@kvtax.com.au (practice_admin)
- manager@kvtax.com.au (reception_manager)
- karthik@kvtax.com.au (accountant — sees only calls assigned to them)
- priya@kvtax.com.au (staff — sees only items assigned to them; contacts read-only)

## Expected RBAC results
- No Authorization header on protected endpoint -> 401
- staff/accountant PUT /api/practices/current -> 403
- staff/accountant POST /api/users -> 403
- staff/accountant POST /api/simulate/call -> 403
- staff/accountant POST/PUT/DELETE /api/contacts -> 403 (read allowed)
- Wrong password -> 401; 5 failures for one email -> 429 lockout for 15 min
  (WARNING: lockout is per-email; avoid burning 5 bad attempts on an account you need.
   Clear with: mongosh -> db.login_attempts.deleteMany({}))
- GET /api/openapi.json -> 200 without auth (intentionally public)

## Frontend auth
- Login page at /login (demo accounts listed, click to prefill)
- Token stored in localStorage key `ps_token`; axios interceptor adds Bearer header
- 401 response -> auto-logout + redirect to /login

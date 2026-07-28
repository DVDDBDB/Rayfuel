# Auth Testing Playbook

## MongoDB Verification
```
mongosh
use test_database
db.users.find({role: "admin"}).pretty()
db.users.findOne({role: "admin"}, {password_hash: 1})
```
Verify:
- bcrypt hash starts with `$2b$`
- Indexes on users.email (unique), login_attempts.identifier, password_reset_tokens.expires_at (TTL)

## API Testing
```
API=$(grep REACT_APP_BACKEND_URL /app/frontend/.env | cut -d '=' -f2)
curl -X POST "$API/api/auth/login" -H "Content-Type: application/json" -d '{"email":"admin@fueltrack.app","password":"admin123"}'
```
Login returns `{ token, user }`. Use `Authorization: Bearer <token>` for subsequent requests.

```
curl "$API/api/auth/me" -H "Authorization: Bearer <token>"
```

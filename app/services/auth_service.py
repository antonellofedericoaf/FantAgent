import base64
import hashlib
import hmac
import os
import secrets

from sqlalchemy import text
from datetime import datetime, timedelta, timezone

from app.database.connection import engine
from app.services.entitlement_service import EntitlementService


class AuthService:
    COOKIE_NAME = "fantagent_session"
    SESSION_DAYS = 30

    def __init__(self):
        secret = os.getenv("AUTH_SECRET")
        if not secret:
            raise RuntimeError("AUTH_SECRET must be configured")
        self.secret = secret.encode()

    @staticmethod
    def provider():
        return os.getenv("AUTH_PROVIDER", "local")

    @classmethod
    def require_local(cls):
        if cls.provider() != "local":
            from fastapi import HTTPException
            raise HTTPException(410, "Usa il nuovo accesso dalla pagina iniziale.")

    def user_from_request(self, request):
        if self.provider() == "clerk":
            from app.services.clerk_auth_service import ClerkAuthService
            return ClerkAuthService().user_from_request(request)
        if self.provider() != "local":
            from fastapi import HTTPException
            raise HTTPException(503, "Sistema di accesso non configurato.")
        return self.user_from_token(request.cookies.get(self.COOKIE_NAME))

    @staticmethod
    def _public_user(row):
        user = dict(row)
        user["created_at"] = row["created_at"].isoformat()
        user["is_superuser"] = bool(user.get("is_superuser", False))
        user["platform_role"] = "SuperUser" if user["is_superuser"] else "Admin" if user.get("role")=="admin" else "Utente"
        user["stored_plan"] = user["plan"]
        user["premium_source"] = EntitlementService.premium_source(user)
        user["plan"] = "basic" if user["premium_source"] == "basic" else "premium"
        return user

    @staticmethod
    def _hash_password(password: str, salt: bytes | None = None) -> str:
        salt = salt or secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 210_000)
        return base64.urlsafe_b64encode(salt + digest).decode()

    @staticmethod
    def _verify_password(password: str, encoded: str) -> bool:
        try:
            raw = base64.urlsafe_b64decode(encoded.encode())
            return hmac.compare_digest(
                AuthService._hash_password(password, raw[:16]),
                encoded,
            )
        except (ValueError, TypeError):
            return False

    def _token(self, user_id: int) -> str:
        expires = int((datetime.now(timezone.utc) + timedelta(days=self.SESSION_DAYS)).timestamp())
        payload = f"{user_id}.{expires}".encode()
        signature = hmac.new(self.secret, payload, hashlib.sha256).hexdigest()
        return base64.urlsafe_b64encode(payload).decode().rstrip("=") + "." + signature

    def user_from_token(self, token: str | None):
        if not token or "." not in token:
            return None
        encoded, signature = token.rsplit(".", 1)
        try:
            payload = base64.urlsafe_b64decode(encoded + "===")
            expected = hmac.new(self.secret, payload, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected):
                return None
            user_id, expires = payload.decode().split(".", 1)
            if int(expires) < int(datetime.now(timezone.utc).timestamp()):
                return None
        except (ValueError, TypeError):
            return None
        with engine.begin() as connection:
            row = connection.execute(
                text("SELECT id, email, display_name, plan, role, is_superuser, status, workspace_name, favorite_team, created_at FROM saas_users WHERE id = :id"),
                {"id": int(user_id)},
            ).mappings().first()
        if row and row["status"] != "active":
            from fastapi import HTTPException
            raise HTTPException(403, "Account sospeso.")
        return self._public_user(row) if row else None

    def register(self, email: str, password: str, display_name: str):
        email = email.strip().lower()
        display_name = display_name.strip()
        if "@" not in email or len(email) > 320:
            raise ValueError("Inserisci un indirizzo email valido.")
        if len(password) < 8:
            raise ValueError("La password deve contenere almeno 8 caratteri.")
        if not display_name:
            raise ValueError("Inserisci il tuo nome.")
        with engine.begin() as connection:
            exists = connection.execute(text("SELECT 1 FROM saas_users WHERE email = :email"), {"email": email}).first()
            if exists:
                raise ValueError("Esiste gia un account con questa email.")
            row = connection.execute(
                text("INSERT INTO saas_users (email, display_name, password_hash) VALUES (:email, :name, :password) RETURNING id, email, display_name, plan, role, is_superuser, workspace_name, favorite_team, created_at"),
                {"email": email, "name": display_name, "password": self._hash_password(password)},
            ).mappings().one()
        return self._public_user(row)

    def issue_token(self, user_id: int, kind: str, hours: int):
        raw = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        expires = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=hours)
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO auth_tokens (user_id, token_hash, kind, expires_at) VALUES (:user_id, :token_hash, :kind, :expires_at)"),
                {"user_id": user_id, "token_hash": token_hash, "kind": kind, "expires_at": expires},
            )
        return raw

    def consume_token(self, raw: str, kind: str):
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        with engine.begin() as connection:
            row = connection.execute(
                text("""
                    SELECT id, user_id FROM auth_tokens
                    WHERE token_hash = :token_hash AND kind = :kind
                      AND used_at IS NULL AND expires_at > CURRENT_TIMESTAMP
                """),
                {"token_hash": token_hash, "kind": kind},
            ).mappings().first()
            if not row:
                return None
            connection.execute(text("UPDATE auth_tokens SET used_at = CURRENT_TIMESTAMP WHERE id = :id"), {"id": row["id"]})
        return row["user_id"]

    def mark_verified(self, user_id: int):
        with engine.begin() as connection:
            connection.execute(text("UPDATE saas_users SET email_verified_at = CURRENT_TIMESTAMP WHERE id = :id"), {"id": user_id})

    def reset_password(self, user_id: int, password: str):
        if len(password) < 8:
            raise ValueError("La password deve contenere almeno 8 caratteri.")
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE saas_users SET password_hash = :password WHERE id = :id"),
                {"password": self._hash_password(password), "id": user_id},
            )

    def login(self, email: str, password: str):
        with engine.begin() as connection:
            row = connection.execute(text("SELECT * FROM saas_users WHERE email = :email"), {"email": email.strip().lower()}).mappings().first()
            if not row or row["status"] != "active" or not self._verify_password(password, row["password_hash"]):
                raise ValueError("Email o password non validi.")
            if not row["email_verified_at"]:
                raise ValueError("Verifica prima il tuo indirizzo email.")
            connection.execute(text("UPDATE saas_users SET last_login_at = CURRENT_TIMESTAMP WHERE id = :id"), {"id": row["id"]})
        return self._public_user({key: row[key] for key in ("id", "email", "display_name", "plan", "role", "is_superuser", "status", "workspace_name", "favorite_team", "created_at")}), self._token(row["id"])

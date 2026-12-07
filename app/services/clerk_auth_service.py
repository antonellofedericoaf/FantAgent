"""Clerk authenticates identity; local rows remain authoritative for access and ownership."""
import base64
from functools import lru_cache
import os
import re
import time
from urllib.parse import urlparse

from clerk_backend_api import Clerk
from clerk_backend_api.security.types import AuthenticateRequestOptions
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.connection import engine

USER_COLUMNS = 'u.id,u.email,u.display_name,u.plan,u.role,u.is_superuser,u.status,u.workspace_name,u.favorite_team,u.created_at'


@lru_cache(maxsize=2)
def clerk_client(secret):
    return Clerk(bearer_auth=secret, timeout_ms=10000)


class ClerkAuthService:
    def __init__(self):
        self.publishable_key = os.getenv('CLERK_PUBLISHABLE_KEY', '')
        self.secret_key = os.getenv('CLERK_SECRET_KEY', '')
        self.jwt_key = os.getenv('CLERK_JWT_KEY') or None
        self.frontend_api = ''
        try:
            encoded = self.publishable_key.split('_', 2)[2]
            domain = base64.b64decode(encoded + '=' * (-len(encoded) % 4), validate=True).decode().removesuffix('$')
            if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?', domain) or '.' not in domain:
                raise ValueError()
            self.frontend_api = domain.lower()
        except (IndexError, ValueError, UnicodeError):
            pass
        self.issuer = 'https://' + self.frontend_api
        origin = os.getenv('AUTH_PUBLIC_URL') or os.getenv('BILLING_PUBLIC_URL', '')
        self.authorized_parties = [v.strip().rstrip('/') for v in os.getenv('CLERK_AUTHORIZED_PARTIES', origin).split(',') if v.strip()]
        valid_parties = bool(self.authorized_parties)
        for party in self.authorized_parties:
            parsed = urlparse(party)
            local = parsed.scheme == 'http' and parsed.hostname in {'localhost', '127.0.0.1', '::1'}
            valid_parties = valid_parties and bool(parsed.netloc and not parsed.path and not parsed.query and not parsed.fragment and not parsed.username and not parsed.password and (parsed.scheme == 'https' or local))
        key_pair = any(self.publishable_key.startswith('pk_' + mode + '_') and self.secret_key.startswith('sk_' + mode + '_') for mode in ('test', 'live'))
        self.configured = bool(self.frontend_api and key_pair and valid_parties)

    def public_config(self):
        return {'provider': 'clerk', 'configured': self.configured,
                'publishable_key': self.publishable_key if self.configured else None,
                'frontend_api': self.frontend_api if self.configured else None}

    def principal(self, request):
        if not self.configured:
            raise HTTPException(503, 'Accesso Clerk non ancora configurato.')
        try:
            state = clerk_client(self.secret_key).authenticate_request(request, AuthenticateRequestOptions(
                authorized_parties=self.authorized_parties, jwt_key=self.jwt_key, accepts_token=['session_token']))
        except (ValueError, TypeError):
            return None
        except Exception:
            raise HTTPException(503, 'Servizio di accesso temporaneamente non disponibile.') from None
        if not state.is_signed_in:
            return None
        claims = state.payload or {}
        if (claims.get('iss') != self.issuer or not isinstance(claims.get('sub'), str)
                or not claims['sub'].startswith('user_') or not isinstance(claims.get('sid'), str)
                or not claims['sid'].startswith('sess_') or claims.get('sts') not in {None, 'active'}
                or type(claims.get('iat')) is not int or type(claims.get('nbf')) is not int
                or type(claims.get('exp')) is not int or claims['exp'] <= time.time()):
            return None
        return claims['sub']

    def profile(self, subject):
        try:
            user = clerk_client(self.secret_key).users.get(user_id=subject)
            primary = next((email for email in user.email_addresses if email.id == user.primary_email_address_id), None)
            if user.banned or user.locked:
                raise HTTPException(401, 'Autenticazione richiesta.')
            if not primary or not primary.verification or primary.verification.status != 'verified':
                raise HTTPException(403, {'code': 'email_verification_required', 'message': 'Verifica la tua email per continuare.'})
            email = primary.email_address.strip().lower()
            if '@' not in email or len(email) > 320:
                raise HTTPException(403, 'Indirizzo email non valido.')
            name = ' '.join(value for value in (user.first_name, user.last_name) if value).strip()
            return {'email': email, 'display_name': (name or email.split('@')[0])[:120]}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, 'Servizio di accesso temporaneamente non disponibile.') from None

    @staticmethod
    def link_required():
        return HTTPException(409, {'code': 'account_link_required',
            'message': 'Esiste gia un account Tattica 90 con questa email. Conferma la password precedente per collegarlo.',
            'link_url': '/?link=1'})

    def mapped_user(self, connection, subject):
        return connection.execute(text('SELECT ' + USER_COLUMNS + ''' FROM user_auth_identities i
            JOIN saas_users u ON u.id=i.user_id
            WHERE i.provider='clerk' AND i.issuer=:issuer AND i.subject=:subject'''),
            {'issuer': self.issuer, 'subject': subject}).mappings().first()

    @staticmethod
    def public_user(row):
        from app.services.auth_service import AuthService
        if row and row['status'] != 'active':
            raise HTTPException(403, 'Account sospeso.')
        return AuthService._public_user(row) if row else None

    def user_from_request(self, request):
        subject = self.principal(request)
        if not subject:
            return None
        with engine.connect() as connection:
            row = self.mapped_user(connection, subject)
        if row:
            return self.public_user(row)
        profile = self.profile(subject)
        try:
            with engine.begin() as connection:
                connection.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:identity,0))'),
                    {'identity': self.issuer + ':' + subject})
                row = self.mapped_user(connection, subject)
                if row is None:
                    found = connection.execute(text('SELECT id FROM saas_users WHERE lower(email)=:email'), profile).first()
                    if found:
                        raise self.link_required()
                    row = connection.execute(text('''INSERT INTO saas_users
                        (email,display_name,password_hash,plan,role,status,email_verified_at,last_login_at)
                        VALUES(:email,:display_name,NULL,'basic','user','active',NOW(),NOW())
                        RETURNING ''' + USER_COLUMNS.replace('u.', '')), profile).mappings().one()
                    connection.execute(text('''INSERT INTO user_auth_identities(provider,issuer,subject,user_id)
                        VALUES('clerk',:issuer,:subject,:user_id)'''),
                        {'issuer': self.issuer, 'subject': subject, 'user_id': row['id']})
        except IntegrityError:
            raise self.link_required() from None
        return self.public_user(row)

    def consume_link_attempt(self, subject):
        with engine.begin() as connection:
            attempts = connection.execute(text('''INSERT INTO auth_link_attempts(issuer,subject)
                VALUES(:issuer,:subject) ON CONFLICT(issuer,subject) DO UPDATE SET
                attempts=CASE WHEN auth_link_attempts.window_started_at<NOW()-INTERVAL '15 minutes'
                    THEN 1 ELSE auth_link_attempts.attempts+1 END,
                window_started_at=CASE WHEN auth_link_attempts.window_started_at<NOW()-INTERVAL '15 minutes'
                    THEN NOW() ELSE auth_link_attempts.window_started_at END
                WHERE auth_link_attempts.attempts<5 OR auth_link_attempts.window_started_at<NOW()-INTERVAL '15 minutes'
                RETURNING attempts'''), {'issuer': self.issuer, 'subject': subject}).scalar()
            connection.execute(text("DELETE FROM auth_link_attempts WHERE window_started_at<NOW()-INTERVAL '7 days'"))
        if attempts is None:
            raise HTTPException(429, 'Troppi tentativi. Riprova fra 15 minuti.')

    def link_existing_account(self, request, password):
        from app.services.auth_service import AuthService
        subject = self.principal(request)
        if not subject:
            raise HTTPException(401, 'Accedi prima con Clerk.')
        profile = self.profile(subject)
        self.consume_link_attempt(subject)
        try:
            with engine.begin() as connection:
                row = connection.execute(text('SELECT ' + USER_COLUMNS + ''',u.password_hash,u.email_verified_at
                    FROM saas_users u WHERE lower(u.email)=:email FOR UPDATE'''), profile).mappings().first()
                if (not row or row['status'] != 'active' or not row['email_verified_at']
                        or not AuthService._verify_password(password, row['password_hash'])):
                    raise HTTPException(401, 'Collegamento non riuscito. Verifica la password del precedente account.')
                existing = self.mapped_user(connection, subject)
                if existing and existing['id'] != row['id']:
                    raise HTTPException(409, 'Questa identita e gia collegata a un altro account.')
                connection.execute(text('''INSERT INTO user_auth_identities(provider,issuer,subject,user_id)
                    VALUES('clerk',:issuer,:subject,:user_id) ON CONFLICT(provider,issuer,subject) DO NOTHING'''),
                    {'issuer': self.issuer, 'subject': subject, 'user_id': row['id']})
                connection.execute(text('UPDATE saas_users SET last_login_at=NOW() WHERE id=:id'), {'id': row['id']})
                connection.execute(text('DELETE FROM auth_link_attempts WHERE issuer=:issuer AND subject=:subject'),
                    {'issuer': self.issuer, 'subject': subject})
        except IntegrityError:
            raise HTTPException(409, 'Account gia collegato. Usa il metodo di accesso associato.') from None
        return self.public_user({key: row[key] for key in USER_COLUMNS.replace('u.', '').split(',')})

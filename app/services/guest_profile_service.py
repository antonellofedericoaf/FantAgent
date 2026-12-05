"""Signed per-browser visitor quota; no IP address or raw visitor token in the DB."""
import hashlib
import hmac
import os
import re
import secrets
import time
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine
from app.services.player_identity_service import resolve_player_id
from app.services.site_access_service import SiteAccessService


class GuestProfileService:
    COOKIE = "fantagent_guest"
    MAX_AGE = 180 * 86400

    @staticmethod
    def _signature(value):
        secret = os.environ.get("AUTH_SECRET")
        if not secret:
            raise HTTPException(503, "Configurazione accesso ospiti non disponibile.")
        return hmac.new(secret.encode(), ("guest:" + value).encode(), hashlib.sha256).hexdigest()

    @classmethod
    def visitor(cls, request):
        cached = getattr(request.state, "guest_visitor", None)
        if cached:
            return cached
        token = request.cookies.get(cls.COOKIE, "")
        try:
            nonce, expiry, signature = token.split(".")
            value = nonce + "." + expiry
            valid = (len(nonce) == 32 and int(expiry) > time.time()
                     and int(expiry) <= time.time() + cls.MAX_AGE + 60
                     and hmac.compare_digest(signature, cls._signature(value)))
        except (ValueError, TypeError):
            valid = False
        if not valid:
            expiry = str(int(time.time()) + cls.MAX_AGE)
            value = secrets.token_hex(16) + "." + expiry
            token = value + "." + cls._signature(value)
            request.state.new_guest_cookie = token
        result = (hashlib.sha256(token.encode()).hexdigest(), int(expiry))
        request.state.guest_visitor = result
        return result

    @staticmethod
    def player_key(c, player_id=None, external_id=None):
        if player_id is not None:
            canonical = resolve_player_id(c, player_id)
            exists = c.execute(text("SELECT 1 FROM players WHERE id=:id"), {"id": canonical}).scalar()
            if not exists:
                raise HTTPException(404, "Calciatore non trovato.")
            return "local:" + str(canonical)
        local = c.execute(text("""SELECT player_id FROM player_external_identities
            WHERE source='api_football' AND external_id=:id"""), {"id": str(external_id)}).scalar()
        if local:
            return "local:" + str(resolve_player_id(c, local))
        exists = c.execute(text("SELECT 1 FROM api_football_datasets WHERE external_player_id=:id LIMIT 1"),
                           {"id": external_id}).scalar()
        if not exists:
            raise HTTPException(404, "Calciatore non trovato.")
        return "api:" + str(external_id)

    @classmethod
    def status(cls, request, config):
        visitor, _ = cls.visitor(request)
        with engine.connect() as c:
            used = c.execute(text("""SELECT COUNT(*) FROM guest_profile_views v
                JOIN guest_profile_sessions s USING(visitor_hash)
                WHERE visitor_hash=:visitor AND s.expires_at>CURRENT_TIMESTAMP"""),
                {"visitor": visitor}).scalar()
        return {"used": used, "limit": config["guest_profile_limit"],
                "remaining": max(0, config["guest_profile_limit"] - used), "period": "browser"}

    @classmethod
    def authorize_profile(cls, request, config, player_id=None, external_id=None, consume=False):
        visitor, expiry = cls.visitor(request)
        with engine.begin() as c:
            key = cls.player_key(c, player_id, external_id)
            if consume:
                c.execute(text("""INSERT INTO guest_profile_sessions(visitor_hash,expires_at)
                    VALUES (:visitor,to_timestamp(:expiry)) ON CONFLICT DO NOTHING"""),
                    {"visitor": visitor, "expiry": expiry})
            c.execute(text("SELECT visitor_hash FROM guest_profile_sessions WHERE visitor_hash=:visitor FOR UPDATE"),
                      {"visitor": visitor})
            already = c.execute(text("SELECT 1 FROM guest_profile_views WHERE visitor_hash=:visitor AND player_key=:key"),
                                {"visitor": visitor, "key": key}).scalar()
            if already:
                return
            used = c.execute(text("SELECT COUNT(*) FROM guest_profile_views WHERE visitor_hash=:visitor"),
                             {"visitor": visitor}).scalar()
            if not consume or used >= config["guest_profile_limit"]:
                detail = SiteAccessService.blocked(None, "player-profile").detail
                detail.update({"code": "guest_profile_limit" if consume else "registration_required",
                               "message": "Hai esplorato i profili gratuiti. Registrati per vedere altri calciatori." if consume else "Apri prima la scheda del calciatore.",
                               "limit": config["guest_profile_limit"], "used": used})
                raise HTTPException(401, detail)
            c.execute(text("INSERT INTO guest_profile_views(visitor_hash,player_key) VALUES (:visitor,:key) ON CONFLICT DO NOTHING"),
                      {"visitor": visitor, "key": key})
            c.execute(text("""DELETE FROM guest_profile_sessions WHERE visitor_hash IN
                (SELECT visitor_hash FROM guest_profile_sessions WHERE expires_at<CURRENT_TIMESTAMP
                 LIMIT 50 FOR UPDATE SKIP LOCKED)"""))

    @classmethod
    def authorize_request(cls, request, config):
        path = request.url.path
        match = re.fullmatch(r"/api/football/players/(\d+)/profile", path)
        if match:
            cls.authorize_profile(request, config, external_id=int(match[1]), consume=True)
            return
        match = re.fullmatch(r"/api/players/(\d+)(?:/(profile|external-history))?", path)
        if match:
            cls.authorize_profile(request, config, player_id=int(match[1]),
                                  consume=match[2] in {None, "profile"})
            return
        match = re.fullmatch(r"/api/(?:football/advanced/players|vt90/players)/(\d+)(?:/matches/\d+)?", path)
        if match:
            cls.authorize_profile(request, config, player_id=int(match[1]))
        elif path == "/api/football/advanced/availability":
            raw = request.query_params.get("player_ids", "")
            if not raw or len(raw) > 2000 or any(not x.isdigit() for x in raw.split(",")):
                raise HTTPException(422, "Specifica i profili già consultati.")
            for value in set(raw.split(",")):
                cls.authorize_profile(request, config, player_id=int(value))

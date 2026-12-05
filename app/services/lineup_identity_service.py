"""Resolve archived lineup labels by provider ID, preserving the raw archive."""
from app.database.models import Player, PlayerExternalIdentity, PlayerMerge


class LineupIdentityService:
    def __init__(self, db):
        self.aliases = dict(db.query(PlayerMerge.source_player_id, PlayerMerge.target_player_id).all())
        self.names = dict(db.query(Player.id, Player.name).all())
        self.identities = {(source, str(external)): self.canonical(pid)
                           for source, external, pid in db.query(
                               PlayerExternalIdentity.source, PlayerExternalIdentity.external_id,
                               PlayerExternalIdentity.player_id).all()}

    def canonical(self, pid):
        seen = set()
        while pid in self.aliases and pid not in seen:
            seen.add(pid)
            pid = self.aliases[pid]
        return pid

    def player(self, source, raw):
        pid = self.identities.get((source, str(raw.get("id"))))
        return {"player_id": pid, "name": self.names.get(pid) or raw.get("name")}

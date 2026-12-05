"""Avatar lookups never fetch or return external photos and cannot traverse paths."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from app.services.player_avatar_service import PlayerAvatarService


class PlayerAvatarTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.catalogue=self.root/"catalogue.json"
        self.catalogue.write_text(json.dumps({"players":[
            {"api_id":"10","reference_status":"available"},
            {"api_id":"11","reference_status":"placeholder"}]}))
        self.enterContext(patch("app.services.player_avatar_service.ASSET_DIR",self.root))
        self.enterContext(patch("app.services.player_avatar_service.CATALOGUE",self.catalogue))
        self.enterContext(patch.object(PlayerAvatarService,"_stamp",None))
        self.enterContext(patch.object(PlayerAvatarService,"_references",{}))

    def test_ready_avatar_uses_only_local_asset(self):
        (self.root/"10.png").write_bytes(b"fixture")
        result=PlayerAvatarService.for_player(10)
        self.assertEqual(result["status"],"ready")
        self.assertEqual(result["kind"],"original_illustration")
        self.assertTrue(result["url"].startswith("/static/player_avatars/10.png"))

    def test_cartoon_style_takes_precedence_without_overwriting_first_version(self):
        (self.root/"10.png").write_bytes(b"first version")
        (self.root/"cartoon-v2").mkdir()
        (self.root/"cartoon-v2"/"10.png").write_bytes(b"cartoon")
        result=PlayerAvatarService.for_player(10)
        self.assertEqual(result["style"],"cartoon-v2")
        self.assertIn("/cartoon-v2/10.png",result["url"])
        self.assertEqual((self.root/"10.png").read_bytes(),b"first version")

    def test_missing_reference_is_neutral_without_invented_traits(self):
        result=PlayerAvatarService.for_player(11)
        self.assertEqual(result["status"],"reference_unavailable")
        self.assertEqual(result["kind"],"neutral_illustration")
        self.assertIn("/neutral.png",result["url"])

    def test_pending_avatar_does_not_fall_back_to_provider_photo(self):
        result=PlayerAvatarService.for_player(10)
        self.assertEqual(result["status"],"pending")
        self.assertTrue(result["url"].startswith("/static/"))
        self.assertNotIn("https:",result["url"])

    def test_invalid_ids_cannot_address_other_files(self):
        for value in (None,"../10","10/../10","https://example.test/a","١٠","10"*50):
            with self.subTest(value=value):
                self.assertIn("/neutral.png",PlayerAvatarService.for_player(value)["url"])

    def test_reference_status_refreshes_after_catalogue_update(self):
        self.assertEqual(PlayerAvatarService.for_player(10)["status"],"pending")
        self.catalogue.write_text(json.dumps({"players":[{"api_id":"10","reference_status":"missing"}],"revision":2}))
        self.assertEqual(PlayerAvatarService.for_player(10)["status"],"reference_unavailable")


if __name__=="__main__":
    unittest.main()

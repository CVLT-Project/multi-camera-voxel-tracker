"""SetupIdentity: one setup revision on every node, calibration files bound to it (F-VLT-24, F-VLT-44)."""

import dataclasses
import json
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path

from common.config import NODES, Config
from common.messages import CameraCalibration, MessageCodec
from common.setup_identity import SetupError, SetupIdentity
from tests.common import fixtures as fx

DATA = Path(__file__).parent / "data"


class SetupIdentityTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        for f in ("config_valid.toml", "marker_map_400mm.json", "camera_profile.json"):
            shutil.copy(DATA / f, self.dir / f)
        self.ident = self.identity("control")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def identity(self, node: str, config: Config | None = None) -> SetupIdentity:
        config = config or Config.load(self.dir / "config_valid.toml", node)
        return SetupIdentity(config, self.dir / "marker_map_400mm.json", self.dir / "camera_profile.json")

    def calibration(self, **changes) -> CameraCalibration:
        cal = MessageCodec().decode(fx.raw(fx.CAMERA_CALIBRATION), CameraCalibration)
        return dataclasses.replace(cal, setup_revision=self.ident.revision, **changes)

    def test_revision_same_on_every_node(self) -> None:
        revisions = {self.identity(n).revision for n in NODES}
        self.assertEqual(len(revisions), 1)
        self.assertRegex(self.ident.revision, re.compile(r"^[0-9a-f]{64}$"))

    def test_revision_changes_with_the_setup(self) -> None:
        base = self.ident.revision
        data = tomllib.loads((self.dir / "config_valid.toml").read_text())
        data["galvo"]["trace_pin"] = 5                                     # per-node key
        data["monitor_host"] = "10.0.0.9:6000"                             # operational key
        self.assertEqual(self.identity("control", Config.parse(data, "control")).revision, base)
        data["ball_radius_mm"] = 21.0                                      # shared key
        self.assertNotEqual(self.identity("control", Config.parse(data, "control")).revision, base)
        marker_map = json.loads((self.dir / "marker_map_400mm.json").read_text())
        marker_map["markers"][0]["corners_mm"][0][0] += 1.0
        (self.dir / "marker_map_400mm.json").write_text(json.dumps(marker_map))
        self.assertNotEqual(self.identity("control").revision, base)

    def test_store_and_load_calibration(self) -> None:
        path = self.dir / "cal" / "camera1.json"
        cal_id = self.ident.store(path, self.calibration())
        self.assertEqual(cal_id, SetupIdentity.calibration_id(self.calibration()))
        self.assertNotEqual(cal_id, fx.CAL_ID)                              # computed, not copied
        loaded = self.ident.load_camera_calibration(path, 1)
        self.assertEqual(loaded, self.calibration(calibration_id=cal_id))
        self.assertEqual(list(path.parent.iterdir()), [path])               # no temporary file left
        other_session = self.calibration(session_id="f" * 32)
        self.assertEqual(SetupIdentity.calibration_id(other_session), cal_id)   # content, not session

    def test_store_and_load_galvo_calibration(self) -> None:
        """v8: the galvo model, control node only (§10 galvo_calibration)."""
        from common.galvo_model import GalvoModel
        path = self.dir / "galvo_calibration.json"
        self.assertIsNone(self.ident.load_galvo_calibration(path))                # missing → None
        m = GalvoModel.nominal((400.0, 400.0, 400.0))
        cal_id = self.ident.store(path, m, points=56, residual_mm=0.23, created_ns=5)
        self.assertRegex(cal_id, re.compile(r"^[0-9a-f]{64}$"))
        loaded = self.ident.load_galvo_calibration(path)
        self.assertEqual(loaded.command((100.0, 300.0, 0.0)), m.command((100.0, 300.0, 0.0)))
        obj = json.loads(path.read_text())
        self.assertEqual((obj["points"], obj["residual_mm"]), (56, 0.23))
        obj["model"]["offset_rad"][0] += 0.01                                   # altered
        path.write_text(json.dumps(obj))
        with self.assertRaises(SetupError):
            self.ident.load_galvo_calibration(path)
        data = tomllib.loads((self.dir / "config_valid.toml").read_text())
        data["ball_radius_mm"] = 21.0                                           # another setup
        other = self.identity("control", Config.parse(data, "control"))
        other.store(path, m)
        with self.assertRaises(SetupError):
            self.ident.load_galvo_calibration(path)
        path.write_text("{")
        with self.assertRaises(SetupError):
            self.ident.load_galvo_calibration(path)

    def test_load_rejects(self) -> None:
        path = self.dir / "camera1.json"
        good = self.calibration()

        def stored(text: bytes) -> Path:
            path.write_bytes(text)
            return path

        def reason(p: Path, camera_id: int = 1) -> str:
            with self.assertRaises(SetupError) as cm:
                self.ident.load_camera_calibration(p, camera_id)
            self.assertEqual(cm.exception.file, str(p))
            return cm.exception.reason

        self.assertIn("missing", reason(self.dir / "absent.json"))
        self.assertIn("invalid", reason(stored(b"{not json")))
        self.ident.store(path, good)
        self.assertIn("camera_id", reason(path, camera_id=2))
        self.ident.store(path, dataclasses.replace(good, setup_revision="0" * 64))
        self.assertIn("setup_revision", reason(path))
        wire = json.loads(path.read_text())
        wire.update(setup_revision=self.ident.revision, t_mm=[1.0, 2.0, 3.0])   # edited after storing
        self.assertIn("calibration_id", reason(stored(json.dumps(wire).encode())))
        wire = json.loads(MessageCodec().encode(good))
        wire["K"][0] = float("nan")
        self.assertIn("invalid", reason(stored(json.dumps(wire).encode())))

    def test_profile_mismatch(self) -> None:
        path = self.dir / "camera1.json"
        self.ident.store(path, self.calibration())
        profile = json.loads((self.dir / "camera_profile.json").read_text())
        profile["profile_id"] = "VLT-CAM-2"
        (self.dir / "camera_profile.json").write_text(json.dumps(profile))
        other = self.identity("control")
        with self.assertRaises(SetupError):                                # other setup and other mode
            other.load_camera_calibration(path, 1)

    def test_bad_setup_files(self) -> None:
        (self.dir / "marker_map_400mm.json").write_text("[]")
        with self.assertRaises(SetupError):
            self.identity("control")
        (self.dir / "marker_map_400mm.json").unlink()
        with self.assertRaises(SetupError):
            self.identity("control")


if __name__ == "__main__":
    unittest.main()

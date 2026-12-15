"""deploy/: PTP grandmaster on the control node (NF-VLT-5, NF-VLT-24, ADR-VLT-002).

Checks the files only; the offsets on the hardware are CTL-I-04.
"""

from __future__ import annotations

import contextlib
import io
import shlex
import subprocess
import unittest
from pathlib import Path

from control import control_node

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"
SHARED_KEYS = ("time_stamping", "delay_mechanism", "network_transport", "domainNumber", "uds_address")


def ptp_conf(name: str) -> dict[str, str]:
    out = {}
    for line in (DEPLOY / name).read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line and not line.startswith("["):
            key, value = line.split(None, 1)
            out[key] = value.strip()
    return out


def exec_start(unit: str) -> list[str]:
    for line in (DEPLOY / unit).read_text().splitlines():
        if line.startswith("ExecStart="):
            return shlex.split(line.removeprefix("ExecStart="))
    raise AssertionError(f"no ExecStart in {unit}")


class PtpMasterConfig(unittest.TestCase):
    def test_master_only_and_slave_only(self) -> None:
        self.assertEqual(ptp_conf("ptp4l-master.conf")["masterOnly"], "1")
        self.assertEqual(ptp_conf("ptp4l-slave.conf")["slaveOnly"], "1")
        self.assertNotIn("slaveOnly", ptp_conf("ptp4l-master.conf"))

    def test_master_and_slaves_speak_the_same_ptp(self) -> None:
        master, slave = ptp_conf("ptp4l-master.conf"), ptp_conf("ptp4l-slave.conf")
        for key in SHARED_KEYS:
            self.assertEqual(master[key], slave[key], key)
        self.assertEqual(master["time_stamping"], "software")      # Pi 3 B+: no hardware timestamps

    def test_master_sync_interval_250_ms(self) -> None:
        self.assertEqual(int(ptp_conf("ptp4l-master.conf")["logSyncInterval"]), -2)   # 2^-2 s, control plan M4


class ControlService(unittest.TestCase):
    def test_runs_the_control_node_after_ptp4l(self) -> None:
        text = (DEPLOY / "vlt-control.service").read_text()
        self.assertIn("After=ptp4l.service", text)
        self.assertIn("LimitRTPRIO=99", text)                    # RtLoop sets SCHED_FIFO itself
        argv = exec_start("vlt-control.service")
        self.assertEqual(argv[1:3], ["-m", "control.control_node"])

    def test_every_flag_is_accepted_by_the_control_node(self) -> None:
        argv = exec_start("vlt-control.service")[3:]
        help_text = io.StringIO()
        with contextlib.redirect_stdout(help_text), self.assertRaises(SystemExit):
            control_node.main(["--help"])
        for flag in (a for a in argv if a.startswith("--")):
            self.assertIn(flag, help_text.getvalue(), flag)

    def test_config_files_exist_in_the_repo(self) -> None:
        src = DEPLOY.parent / "src"
        for arg in exec_start("vlt-control.service"):
            if "/src/config/" in arg:
                self.assertTrue((src / "config" / Path(arg).name).is_file(), arg)


class ServiceDirectories(unittest.TestCase):
    def test_systemd_creates_the_directories_the_node_writes(self) -> None:
        # The services run as user vlt, which cannot create directories under /var itself.
        wanted = {"/var/log/vlt": "LogsDirectory=vlt", "/var/lib/vlt": "StateDirectory=vlt"}
        for unit in ("vlt-control.service", "vlt-camera@.service"):
            text = (DEPLOY / unit).read_text()
            for arg in exec_start(unit):
                for prefix, line in wanted.items():
                    if arg.startswith(prefix):
                        with self.subTest(unit=unit, arg=arg):
                            self.assertIn(line, text.splitlines())
            with self.subTest(unit=unit, dir="/run/vlt"):
                # ClockStatus binds pmc's socket in $RUNTIME_DIRECTORY (pmc's default is root-only)
                self.assertIn("RuntimeDirectory=vlt", text.splitlines())
            with self.subTest(unit=unit, env="LG_WD"):
                # lgpio writes its notify pipes to LG_WD; the working directory belongs to root
                self.assertIn("Environment=LG_WD=/run/vlt", text.splitlines())


class SetupScript(unittest.TestCase):
    def test_syntax_and_control_role(self) -> None:
        script = DEPLOY / "setup_pi.sh"
        subprocess.run(["bash", "-n", str(script)], check=True)
        subprocess.run(["bash", "-n", str(DEPLOY / "update_node.sh")], check=True)
        text = script.read_text()
        for name in ("ptp4l-master.conf", "ptp4l-slave.conf", "vlt-control.service", "vlt-camera@.service"):
            self.assertIn(name, text)
            self.assertTrue((DEPLOY / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()

"""Generate and relocate an external project. Set METER_WINDOWS=1 to run both X11 hosts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1]/"bloodsport"


class Starter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = os.environ.copy()
        self.env.pop("PYTHONPATH",None)

    def call(self, *cmd, status=0):
        result = subprocess.run(cmd,cwd=self.root,env=self.env,capture_output=True,timeout=120)
        self.assertEqual(result.returncode,status,result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def test_discovery(self):
        metadata = self.call(CLI,"describe")["recorder"]
        guide = self.call(CLI,"api","--guide","--package","bs_clock","--symbol","bs_clock.advance")
        self.assertEqual(guide["recorder"], metadata)
        self.assertEqual(guide["packages"][0]["symbols"][0]["name"],"bs_clock.advance")
        self.assertEqual(metadata["permissions"]["recording"],"inactive")
        self.assertFalse(metadata["local_probe"])
        # The metadata file repeats the constants of the recorder.
        sys.path.insert(0,str(CLI.parent))
        try:
            from recording import actions, observations, timelines
        finally:
            sys.path.pop(0)
        self.assertEqual((metadata["format"],metadata["observations"]["format"]),(actions.FORMAT,observations.FORMAT))
        self.assertEqual(metadata["observations"]["timeline"],timelines.FORMAT)
        self.assertEqual(metadata["observations"]["max_window"],timelines.MAX_ROWS)

    def difference(self, before, first, after, second, last):
        return self.call(CLI,"inspect",before,"--timeline","--receipt",first["timeline_sha256"],
                         "--against",after,"--against-receipt",second["timeline_sha256"],
                         "--select","level","--ticks",f"0:{last}","--compare-frames")

    def test_recovery(self):
        subprocess.run([CLI,"kit","partial","--with-extras"],cwd=self.root,check=True)
        self.call(CLI,"--diagnostics","err","new","source","--kit","partial","--recorder",status=1)
        self.assertFalse((self.root/"source").exists())
        failure = json.loads((self.root/"err").read_bytes())
        self.assertEqual(failure["code"],"invalid_kit")
        pack,create = failure["recovery"]
        self.assertEqual((Path(pack[0]),pack[1]),(CLI,"kit"))
        self.assertEqual(Path(create[0]),CLI)
        subprocess.run(pack,cwd=self.root,check=True)
        result = self.call(*create)
        self.assertEqual(result["recorder"]["schema"],"meter.1")
        self.root = (self.root/"source").rename(self.root/"relocated")
        subprocess.run([CLI,"test","--project",self.root,"--isolated"],check=True,cwd=self.root)
        run = (sys.executable,"-IS","controls.py")
        self.env.pop("DISPLAY",None)
        status = self.call(*run,"--status")
        self.assertEqual(status["focus"],"unchecked")
        self.assertIn("x11",status["prerequisites"]["native"]["missing"])
        self.assertEqual(self.call(*run,"--host","native","--save","no",status=1)["error"],
                         "missing_prerequisites")
        self.assertFalse((self.root/"no").exists())
        sample = self.call(*run,"--sample","--save","input")
        self.assertEqual(sample["levels"][-1],20)
        self.assertEqual(sample,self.call(*run,"--replay","input"))
        self.assertEqual(self.call(*run,"--sample","--save","input",status=1)["error"],"occupied")
        tape = self.root/"input"
        self.assertEqual(tape.stat().st_mode & 0o077,0)
        walkthrough = status["walkthrough"]
        self.assertEqual(walkthrough["replay_host"],"offline_native")
        (self.root/"take.json").write_bytes((self.root/"input").read_bytes())
        baseline = self.call(*run,"--replay","input","--evidence","baseline")
        receipt = json.loads((self.root/"baseline/frames.json").read_bytes())
        self.assertEqual((receipt["source"],len(receipt["frames"])),("offline-native-rgb",40))
        self.assertEqual(self.call(*run,"--replay","input","--verify","baseline"),baseline)
        self.assertEqual(self.call(*run,"--replay","input","--evidence","baseline",status=1)["error"],
                         "occupied")
        main = self.root/"app/main.blood"
        main.write_text(main.read_text().replace("batch.ticks * 3","batch.ticks * 4"))
        changed = self.call(*run,"--replay","input")
        self.assertEqual(changed["levels"][-1],24)
        self.assertEqual(changed["actions_sha256"],sample["actions_sha256"])
        candidate = self.call(sys.executable,*walkthrough["replay"][1:])
        diff = self.difference("baseline",baseline,"rebuilt",candidate,31)
        self.assertEqual(diff["status"],"different")
        self.assertEqual(diff["first_field"],dict(tick=6,field="level",before=7,after=8))
        self.assertEqual(diff["first_frame_tick"],6)
        self.assertNotEqual(diff["baseline"]["sources_sha256"],diff["candidate"]["sources_sha256"])
        tape.write_bytes(tape.read_bytes().replace(b"meter.1",b"meter.2"))
        self.assertEqual(self.call(*run,"--replay","input",status=1)["error"],"invalid_input")

    @unittest.skipUnless(os.environ.get("METER_WINDOWS")=="1","requires Xvfb, SDL2, Chromium")
    def test_windows(self):
        from window_test import exercise
        subprocess.run([CLI,"kit","kit","--with-hosts","--with-extras"],cwd=self.root,check=True)
        self.call(CLI,"new","app","--kit","kit","--recorder")
        for host in ("native","browser"):
            dest = self.root/host
            script = self.root/"app/controls.py"
            frames = self.root/(host+"-frames")
            command = [sys.executable,"-I",script,"--host",host,"--save",dest,"--evidence",frames]
            args = (self,command,dest,"Meter","Space to charge",[(0x20,.35),(0xff52,.23)])
            exercise(*args,lose_focus=True)
            self.assertFalse(frames.exists())
            with tempfile.TemporaryFile() as stream:
                exercise(*args,stdout=stream)
                stream.seek(0)
                first = json.load(stream)
            events = json.loads(dest.read_bytes())["events"]
            self.assertEqual([e["action"] for e in events],["charge","charge","boost","boost"])
            for event in events:
                self.assertEqual(set(event),{"tick","action","held"})
            check = (sys.executable,"-IS",script,"--replay",dest,"--verify",frames)
            replay = self.call(*check)
            self.assertEqual(first,replay)
            levels = replay["levels"]
            self.assertEqual(levels[-1],events[1]["tick"]-events[0]["tick"])
            receipt = json.loads((frames/"frames.json").read_bytes())
            self.assertEqual(receipt["source"],"app-rgb")
            self.assertEqual(receipt["actions_sha256"],first["actions_sha256"])
            observations = receipt["frames"]
            self.assertTrue(3 <= len(observations) <= 40)
            self.assertEqual([o["level"] for o in observations],levels[:len(observations)])
            self.assertGreater(observations[-1]["level"],0)
            self.assertEqual(len(set(o["rgb_sha256"] for o in observations)),len(observations))
            rebuilt = self.root/(host+"-rebuilt")
            second = self.call(sys.executable,"-IS",script,"--replay",dest,"--evidence",rebuilt)
            diff = self.difference(frames,first,rebuilt,second,min(31,len(observations)-1))
            self.assertEqual(diff["status"],"match")
            self.assertEqual((diff["baseline"]["host"],diff["candidate"]["host"]),(host,"native"))
            self.assertEqual(diff["candidate"]["total"],40)
            image = frames/"2.ppm"
            rgb = image.read_bytes()
            image.write_bytes(rgb[:-1]+bytes([rgb[-1]^1]))
            error = self.call(*check,status=1)
            self.assertEqual((error["error"],error["tick"]),("diverged",2))
            image.write_bytes(rgb)
            self.assertEqual(self.call(*check),first)


if __name__ == "__main__":
    unittest.main()

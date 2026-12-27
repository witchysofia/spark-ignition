import os, subprocess, sys, tempfile, unittest
from pathlib import Path
TOOL=Path(__file__).parent.parent/"tools/state-inject/state_inject.py"
class T(unittest.TestCase):
    def run_tool(self,*a,inp=""):
        env={**os.environ,"STATE_INJECT_FILE":str(self.f)}
        return subprocess.run([sys.executable,str(TOOL),*a],input=inp,capture_output=True,text=True,env=env)
    def setUp(self):
        self.d=tempfile.TemporaryDirectory(); self.f=Path(self.d.name)/"TOOLS.md"; self.f.write_text("# tools\nkeep me\n")
    def test_slice_lifecycle(self):
        self.run_tool("set","active-mode",inp="on: true\nroom: example-room")
        self.run_tool("set","clocks",inp="next: soon")
        self.run_tool("clear","active-mode")
        s=self.f.read_text(); self.assertIn("keep me",s); self.assertIn("next: soon",s); self.assertNotIn("room: example-room",s)
    def test_expire(self):
        self.run_tool("set","old",inp="expires: 2000-01-01T00:00:00-03:00\nx: y")
        self.run_tool("expire"); self.assertNotIn("x: y",self.f.read_text())
if __name__=="__main__": unittest.main()

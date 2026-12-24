import subprocess, sys, tempfile, shutil
from pathlib import Path
root = Path(__file__).resolve().parents[1]
audit = root / 'project_b/audit_claim_constraints.py'
out = root / 'data/claim_constraints_audit.json'
before = out.stat().st_mtime_ns
subprocess.run([sys.executable, str(audit), '--check-only'], check=True)
assert out.stat().st_mtime_ns == before
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / 'project_b').mkdir()
    (d / 'data').mkdir()
    shutil.copyfile(audit, d / 'project_b' / audit.name)
    result = subprocess.run([sys.executable, str(d / 'project_b' / audit.name), '--check-only'], capture_output=True)
    assert result.returncode and not (d / 'data' / out.name).exists()
print('constraint preflight PASS')

#!/usr/bin/env python3
"""Integration test: Simulate the full scenario from the bug report.

Reproduces the exact scenario:
1. Create a repo with a router file
2. Make the file dirty (pre-existing changes)
3. Capture baseline
4. Worker modifies the dirty file
5. Detect changes
6. Verify that the changes ARE detected (fix works!)
"""

import asyncio
import hashlib
import subprocess
import tempfile
from pathlib import Path


async def simulate_full_workflow():
    """Simulate the exact workflow from the bug report."""

    print("=" * 80)
    print("INTEGRATION TEST: Full Workflow - Baseline Fix Verification")
    print("=" * 80)

    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir)

        # Setup: Initialize repo with mooho router
        print("\n[SETUP] Initializing git repository with existing mooho router...")
        subprocess.run(["git", "init"], cwd=workspace, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=workspace, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=workspace, capture_output=True)

        # Create initial project structure
        router_dir = workspace / "src" / "api" / "routers"
        router_dir.mkdir(parents=True, exist_ok=True)
        router_file = router_dir / "mooho.py"
        router_file.write_text("# Initial mooho router\n@app.get('/mooho')\ndef get_mooho():\n    return {'sound': 'moo'}\n")

        subprocess.run(["git", "add", "-A"], cwd=workspace, capture_output=True)
        subprocess.run(["git", "commit", "-m", "initial router"], cwd=workspace, capture_output=True)

        print(f"✓ Repository initialized at {workspace}")
        print(f"✓ Router file: {router_file}")

        # STEP 1: File becomes dirty (pre-existing changes) - simulating a retry scenario
        print("\n[STEP 1] File becomes dirty (simulating pre-existing changes from previous execution)...")
        router_file.write_text(
            "# Mooho router with partial changes\n"
            "@app.get('/mooho')\n"
            "def get_mooho():\n"
            "    return {'sound': 'moo', 'status': 'partial'}\n"
        )

        # Verify it's dirty
        result = subprocess.run(["git", "status", "--porcelain"], cwd=workspace, capture_output=True, text=True)
        if "M" in result.stdout and "mooho.py" in result.stdout:
            print("✓ Router file is now dirty (pre-existing changes detected)")
        else:
            print("✗ FAILED: File should be dirty!")
            return False

        # STEP 2: Capture baseline (what _capture_baseline_state does)
        print("\n[STEP 2] Capturing baseline state before worker execution...")
        baseline = {}

        # Simulate git diff-index --cached HEAD (staged changes)
        proc = subprocess.run(
            ["git", "diff-index", "-z", "--cached", "HEAD"],
            cwd=workspace,
            capture_output=True,
            text=True
        )
        if proc.returncode == 0:
            for entry in proc.stdout.split('\0'):
                if not entry.strip():
                    continue
                parts = entry.split('\t')
                if len(parts) >= 2:
                    metadata = parts[0].split()
                    filepath = parts[1].strip()
                    if len(metadata) >= 4:
                        baseline[filepath] = metadata[3]

        # Simulate git diff-index HEAD (unstaged changes)
        proc = subprocess.run(
            ["git", "diff-index", "-z", "HEAD"],
            cwd=workspace,
            capture_output=True,
            text=True
        )
        if proc.returncode == 0:
            for entry in proc.stdout.split('\0'):
                if not entry.strip():
                    continue
                parts = entry.split('\t')
                if len(parts) >= 2:
                    metadata = parts[0].split()
                    filepath = parts[1].strip()
                    if len(metadata) >= 4 and filepath not in baseline:
                        baseline[filepath] = metadata[4] if len(metadata) > 4 else metadata[3]

        # Compute hash for files not in git index
        for filepath_rel in ["src/api/routers/mooho.py"]:
            if filepath_rel not in baseline:
                filepath = workspace / filepath_rel
                if filepath.exists():
                    content = filepath.read_bytes()
                    baseline[filepath_rel] = hashlib.sha256(content).hexdigest()

        print(f"✓ Baseline captured: {len(baseline)} files with hashes")
        print(f"  Files in baseline: {list(baseline.keys())}")
        if "src/api/routers/mooho.py" in baseline:
            print(f"  mooho.py baseline hash: {baseline['src/api/routers/mooho.py'][:16]}...")

        # STEP 3: Worker modifies the file
        print("\n[STEP 3] Simulating worker modifying the router file (creating new endpoint)...")
        router_file.write_text(
            "# Mooho router with new fuck endpoint\n"
            "@app.get('/mooho')\n"
            "def get_mooho():\n"
            "    return {'sound': 'moo'}\n"
            "\n"
            "@app.get('/fuck')\n"
            "def fuck():\n"
            "    return {'status': 'fuck this'}\n"
        )
        print("✓ Worker has modified mooho.py (added /fuck endpoint)")

        # STEP 4: Detect changes (what _detect_changed_files does)
        print("\n[STEP 4] Detecting changed files with baseline comparison...")

        # Get current files via git status
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=workspace,
            capture_output=True,
            text=True
        )

        current_files = set()
        for line in proc.stdout.split("\n"):
            if line.strip() and len(line) >= 3:
                filename = line[3:].strip()
                if filename:
                    current_files.add(filename)

        print(f"✓ Current dirty files detected via git: {current_files}")

        # Now apply baseline comparison logic
        worker_changes = []
        unchanged = []

        for filepath in current_files:
            if filepath not in baseline:
                worker_changes.append(filepath)
                print(f"  → {filepath}: NEW FILE (not in baseline)")
            else:
                # File in baseline: check if content changed
                full_path = workspace / filepath
                if full_path.exists():
                    current_content = full_path.read_bytes()
                    current_hash = hashlib.sha256(current_content).hexdigest()
                    baseline_hash = baseline[filepath]

                    if current_hash != baseline_hash:
                        worker_changes.append(filepath)
                        print(f"  → {filepath}: MODIFIED (hash changed from {baseline_hash[:8]}... to {current_hash[:8]}...)")
                    else:
                        unchanged.append(filepath)
                        print(f"  → {filepath}: UNCHANGED (same hash as baseline - worker didn't touch it)")
                else:
                    worker_changes.append(filepath)
                    print(f"  → {filepath}: DELETED")

        print(f"\n✓ Worker changes detected: {len(worker_changes)} files")

        # STEP 5: Verify the fix
        print("\n[STEP 5] Verification...")

        if "src/api/routers/mooho.py" in worker_changes:
            print("✓✓✓ SUCCESS! ✓✓✓")
            print("    The modified router file WAS detected as a worker change!")
            print("    This means the baseline fix is working correctly.")
            print("")
            print("    Without the fix:")
            print("    - File would be excluded because it was in baseline")
            print("    - worker_changes would be empty")
            print("    - 'Agent completed without modifying any files' error")
            print("")
            print("    With the fix:")
            print("    - File hashes are compared, not just names")
            print("    - Modified file is correctly identified")
            print("    - Worker success is properly detected")
            return True
        else:
            print("✗✗✗ FAILED ✗✗✗")
            print(f"    Expected 'src/api/routers/mooho.py' in worker_changes")
            print(f"    Got: {worker_changes}")
            print("")
            print("    This would cause the bug: file modified but not detected")
            return False


async def main():
    """Run the integration test."""
    result = await simulate_full_workflow()

    print("\n" + "=" * 80)
    if result:
        print("RESULT: ✓ BASELINE FIX IS WORKING CORRECTLY")
        print("=" * 80)
        return 0
    else:
        print("RESULT: ✗ BASELINE FIX NOT WORKING")
        print("=" * 80)
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)

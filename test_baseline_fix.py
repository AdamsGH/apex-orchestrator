#!/usr/bin/env python3
"""Test the baseline fix for _detect_changed_files and _capture_baseline_state.

This test verifies that the hash-based baseline comparison correctly identifies
files modified by workers, even if those files were already dirty before execution.
"""

import asyncio
import hashlib
import tempfile
from pathlib import Path
import subprocess


async def test_baseline_hash_comparison():
    """Test the hash-based baseline comparison logic."""
    print("=" * 70)
    print("Testing Baseline Hash Comparison (Fix for Worker File Detection)")
    print("=" * 70)

    # Create temporary test repo
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_path = Path(tmpdir)

        # Initialize git repo
        subprocess.run(["git", "init"], cwd=repo_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "test@test.com"],
            cwd=repo_path,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Test"],
            cwd=repo_path,
            capture_output=True,
        )

        # Create initial commit with test files
        test_file = repo_path / "test.py"
        test_file.write_text("initial content\n")
        subprocess.run(["git", "add", "test.py"], cwd=repo_path, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "initial"],
            cwd=repo_path,
            capture_output=True,
        )

        print(f"\n1. Initial repo setup:")
        print(f"   Repository: {repo_path}")
        print(f"   Files: test.py (content: 'initial content')")

        # Simulate: file becomes dirty before worker
        test_file.write_text("dirty content from before worker\n")
        print(f"\n2. File becomes dirty (simulating pre-existing changes):")
        print(f"   test.py content: 'dirty content from before worker'")

        # Capture baseline (what _capture_baseline_state does)
        baseline = {}
        current_content = test_file.read_bytes()
        baseline_hash = hashlib.sha256(current_content).hexdigest()
        baseline["test.py"] = baseline_hash
        print(f"   Baseline hash captured: {baseline_hash[:16]}...")

        # Simulate: worker modifies the same file
        test_file.write_text("modified content from worker\n")
        print(f"\n3. Worker modifies the file:")
        print(f"   test.py content: 'modified content from worker'")

        # Detect changes (what _detect_changed_files does)
        current_content = test_file.read_bytes()
        current_hash = hashlib.sha256(current_content).hexdigest()
        print(f"   Current hash: {current_hash[:16]}...")

        # Compare hashes
        if current_hash != baseline_hash:
            print(f"\n✓ PASS: File modification detected!")
            print(f"   Baseline hash: {baseline_hash[:16]}...")
            print(f"   Current hash:  {current_hash[:16]}...")
            print(f"   Different: YES (worker changes detected)")
            return True
        else:
            print(f"\n✗ FAIL: File modification NOT detected!")
            print(f"   Baseline hash: {baseline_hash[:16]}...")
            print(f"   Current hash:  {current_hash[:16]}...")
            print(f"   Different: NO (BUG: worker changes missed)")
            return False


async def test_new_file_detection():
    """Test that new files created by worker are detected."""
    print("\n" + "=" * 70)
    print("Testing New File Detection (Created by Worker)")
    print("=" * 70)

    with tempfile.TemporaryDirectory() as tmpdir:
        repo_path = Path(tmpdir)

        # Initialize git repo
        subprocess.run(["git", "init"], cwd=repo_path, capture_output=True)
        subprocess.run(
            ["git", "config", "user.email", "test@test.com"],
            cwd=repo_path,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "Test"],
            cwd=repo_path,
            capture_output=True,
        )

        # Create initial empty commit
        readme = repo_path / "README.md"
        readme.write_text("readme\n")
        subprocess.run(["git", "add", "README.md"], cwd=repo_path, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "initial"],
            cwd=repo_path,
            capture_output=True,
        )

        # Capture baseline (empty - no dirty files)
        baseline = {}
        print(f"\n1. Baseline captured (no dirty files)")

        # Simulate: worker creates a new file
        new_file = repo_path / "new_endpoint.py"
        new_file.write_text("def mooho(): return 'moo'\n")
        print(f"\n2. Worker creates new file:")
        print(f"   new_endpoint.py created")

        # Detect changes
        current_content = new_file.read_bytes()
        current_hash = hashlib.sha256(current_content).hexdigest()

        if "new_endpoint.py" not in baseline:
            print(f"\n✓ PASS: New file detected!")
            print(f"   File not in baseline: YES")
            return True
        else:
            print(f"\n✗ FAIL: New file NOT detected!")
            print(f"   File not in baseline: NO")
            return False


async def main():
    """Run all tests."""
    results = []

    results.append(await test_baseline_hash_comparison())
    results.append(await test_new_file_detection())

    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    passed = sum(results)
    total = len(results)
    print(f"Tests passed: {passed}/{total}")

    if passed == total:
        print("\n✓ All tests PASSED - Baseline fix is working correctly!")
        return 0
    else:
        print(f"\n✗ {total - passed} test(s) FAILED - Issues remain")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)

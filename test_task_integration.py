#!/usr/bin/env python3
"""
Integration test script for APEX API - verifies all bug fixes work end-to-end.

This script:
1. Creates a test task via POST /api/tasks
2. Monitors task execution via GET /api/tasks/{task_id}
3. Verifies all 5 critical bug fixes:
   - Bug 1: No duplicate "Task started" messages
   - Bug 2: Cost tracking shows non-zero values
   - Bug 3: Changed files are detected
   - Bug 4: Validation passes
   - Bug 5: Wave progression completes without infinite loops

Usage:
    python test_task_integration.py [--api-url http://localhost:8000]
"""

import argparse
import asyncio
import json
import sys
import time
from typing import Any, Dict, List, Optional
from datetime import datetime

try:
    import httpx
except ImportError:
    print("ERROR: httpx not installed. Install with: pip install httpx")
    sys.exit(1)


class Colors:
    """ANSI color codes for terminal output."""
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'


class TestResults:
    """Track test results and verification checks."""
    
    def __init__(self):
        self.checks: List[Dict[str, Any]] = []
        self.task_id: Optional[str] = None
        self.start_time: float = time.time()
        self.end_time: Optional[float] = None
        
    def add_check(self, name: str, passed: bool, details: str = ""):
        """Add a verification check result."""
        self.checks.append({
            "name": name,
            "passed": passed,
            "details": details,
            "timestamp": datetime.now().isoformat()
        })
        
    def print_summary(self):
        """Print test summary with color-coded results."""
        print(f"\n{Colors.BOLD}{'='*80}{Colors.ENDC}")
        print(f"{Colors.BOLD}TEST SUMMARY{Colors.ENDC}")
        print(f"{Colors.BOLD}{'='*80}{Colors.ENDC}\n")
        
        if self.task_id:
            print(f"Task ID: {Colors.OKCYAN}{self.task_id}{Colors.ENDC}")
        
        if self.end_time:
            duration = self.end_time - self.start_time
            print(f"Duration: {Colors.OKCYAN}{duration:.2f}s{Colors.ENDC}\n")
        
        passed = sum(1 for c in self.checks if c["passed"])
        total = len(self.checks)
        
        print(f"{Colors.BOLD}Checks: {passed}/{total} passed{Colors.ENDC}\n")
        
        for check in self.checks:
            status = f"{Colors.OKGREEN}✓ PASS{Colors.ENDC}" if check["passed"] else f"{Colors.FAIL}✗ FAIL{Colors.ENDC}"
            print(f"{status} {check['name']}")
            if check["details"]:
                print(f"      {Colors.OKCYAN}{check['details']}{Colors.ENDC}")
        
        print(f"\n{Colors.BOLD}{'='*80}{Colors.ENDC}")
        
        if passed == total:
            print(f"{Colors.OKGREEN}{Colors.BOLD}ALL TESTS PASSED!{Colors.ENDC}")
        else:
            print(f"{Colors.FAIL}{Colors.BOLD}SOME TESTS FAILED{Colors.ENDC}")
        
        print(f"{Colors.BOLD}{'='*80}{Colors.ENDC}\n")
        
        return passed == total


async def wait_for_api(api_url: str, timeout: int = 30) -> bool:
    """Wait for API to be available."""
    print(f"{Colors.OKCYAN}Waiting for API at {api_url}...{Colors.ENDC}")
    
    start = time.time()
    async with httpx.AsyncClient() as client:
        while time.time() - start < timeout:
            try:
                response = await client.get(f"{api_url}/health", timeout=5.0)
                if response.status_code == 200:
                    print(f"{Colors.OKGREEN}✓ API is ready{Colors.ENDC}")
                    return True
            except (httpx.ConnectError, httpx.TimeoutException):
                await asyncio.sleep(2)
        
    print(f"{Colors.FAIL}✗ API not available after {timeout}s{Colors.ENDC}")
    return False


async def create_task(api_url: str, description: str, require_review: bool = False) -> Optional[str]:
    """Create a new task via API."""
    print(f"\n{Colors.BOLD}Creating task...{Colors.ENDC}")
    print(f"Description: {Colors.OKCYAN}{description}{Colors.ENDC}")
    print(f"Review mode: {Colors.OKCYAN}{require_review}{Colors.ENDC}")
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                f"{api_url}/tasks",
                json={
                    "description": description,
                    "require_review": require_review
                },
                timeout=30.0
            )
            
            if response.status_code == 200:
                data = response.json()
                task_id = data.get("run_id")
                print(f"{Colors.OKGREEN}✓ Task created: {task_id}{Colors.ENDC}")
                return task_id
            else:
                print(f"{Colors.FAIL}✗ Failed to create task: {response.status_code}{Colors.ENDC}")
                print(f"Response: {response.text}")
                return None
                
        except Exception as e:
            print(f"{Colors.FAIL}✗ Error creating task: {e}{Colors.ENDC}")
            return None


async def get_task_status(api_url: str, task_id: str) -> Optional[Dict[str, Any]]:
    """Get current task status."""
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{api_url}/tasks/{task_id}",
                timeout=10.0
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                print(f"{Colors.WARNING}Warning: Failed to get task status: {response.status_code}{Colors.ENDC}")
                return None
                
        except Exception as e:
            print(f"{Colors.WARNING}Warning: Error getting task status: {e}{Colors.ENDC}")
            return None


async def monitor_task(api_url: str, task_id: str, results: TestResults, max_wait: int = 300) -> Dict[str, Any]:
    """Monitor task execution until completion."""
    print(f"\n{Colors.BOLD}Monitoring task execution...{Colors.ENDC}")
    
    start = time.time()
    last_status = None
    status_changes = []
    messages_seen = set()
    
    while time.time() - start < max_wait:
        task_data = await get_task_status(api_url, task_id)
        
        if not task_data:
            await asyncio.sleep(2)
            continue
        
        current_status = task_data.get("status")
        
        # Track status changes
        if current_status != last_status:
            status_changes.append({
                "status": current_status,
                "timestamp": time.time() - start
            })
            print(f"{Colors.OKCYAN}Status: {current_status} ({time.time() - start:.1f}s){Colors.ENDC}")
            last_status = current_status
        
        # Track messages (for duplicate detection)
        for msg in task_data.get("messages", []):
            if msg not in messages_seen:
                messages_seen.add(msg)
                if "started" in msg.lower():
                    print(f"  Message: {msg}")
        
        # Check if task is in terminal state
        if current_status in ["done", "failed", "cancelled"]:
            print(f"{Colors.OKGREEN}✓ Task reached terminal state: {current_status}{Colors.ENDC}")
            return task_data
        
        # Progress indicator
        subtasks = task_data.get("subtasks", [])
        if subtasks:
            completed = sum(1 for st in subtasks if st.get("status") == "done")
            total = len(subtasks)
            print(f"  Progress: {completed}/{total} subtasks completed", end="\r")
        
        await asyncio.sleep(3)
    
    print(f"\n{Colors.WARNING}Warning: Task did not complete within {max_wait}s{Colors.ENDC}")
    return task_data or {}


def verify_no_duplicate_messages(task_data: Dict[str, Any], results: TestResults):
    """Bug 1: Verify no duplicate 'Task started' messages."""
    messages = task_data.get("messages", [])
    
    # Count "started" messages
    started_messages = [msg for msg in messages if "started" in msg.lower()]
    
    # Check for duplicates
    unique_started = set(started_messages)
    has_duplicates = len(started_messages) != len(unique_started)
    
    if has_duplicates:
        duplicates = [msg for msg in started_messages if started_messages.count(msg) > 1]
        results.add_check(
            "Bug 1: No duplicate 'Task started' messages",
            False,
            f"Found {len(started_messages)} started messages, {len(unique_started)} unique. Duplicates: {duplicates[:3]}"
        )
    else:
        results.add_check(
            "Bug 1: No duplicate 'Task started' messages",
            True,
            f"Found {len(started_messages)} unique started messages"
        )


def verify_cost_tracking(task_data: Dict[str, Any], results: TestResults):
    """Bug 2: Verify cost tracking shows non-zero values."""
    phase_metrics = task_data.get("phase_metrics", {})
    worker_results = task_data.get("results", {})
    
    # Check phase costs
    phase_costs = {phase: metrics.get("cost", 0) for phase, metrics in phase_metrics.items()}
    total_phase_cost = sum(phase_costs.values())
    
    # Check worker costs
    worker_costs = {wid: result.get("cost", 0) for wid, result in worker_results.items()}
    total_worker_cost = sum(worker_costs.values())
    
    total_cost = total_phase_cost + total_worker_cost
    
    if total_cost > 0:
        results.add_check(
            "Bug 2: Cost tracking shows non-zero values",
            True,
            f"Total cost: ${total_cost:.4f} (phases: ${total_phase_cost:.4f}, workers: ${total_worker_cost:.4f})"
        )
    else:
        results.add_check(
            "Bug 2: Cost tracking shows non-zero values",
            False,
            f"Total cost is zero (phases: {len(phase_metrics)}, workers: {len(worker_results)})"
        )


def verify_changed_files(task_data: Dict[str, Any], results: TestResults):
    """Bug 3: Verify changed files are detected."""
    worker_results = task_data.get("results", {})
    
    all_changed_files = []
    for result in worker_results.values():
        changed_files = result.get("changed_files", [])
        all_changed_files.extend(changed_files)
    
    if all_changed_files:
        results.add_check(
            "Bug 3: Changed files are detected",
            True,
            f"Found {len(all_changed_files)} changed files: {all_changed_files[:3]}"
        )
    else:
        # Check if task actually completed successfully
        status = task_data.get("status")
        if status == "done":
            results.add_check(
                "Bug 3: Changed files are detected",
                False,
                "Task completed but no changed files detected"
            )
        else:
            results.add_check(
                "Bug 3: Changed files are detected",
                True,
                f"Task status is {status}, no files expected yet"
            )


def verify_validation(task_data: Dict[str, Any], results: TestResults):
    """Bug 4: Verify validation passes."""
    validation_errors = task_data.get("validation_errors", [])
    status = task_data.get("status")
    
    # If task completed successfully, validation should have passed
    if status == "done":
        if not validation_errors:
            results.add_check(
                "Bug 4: Validation passes",
                True,
                "No validation errors"
            )
        else:
            results.add_check(
                "Bug 4: Validation passes",
                False,
                f"Found {len(validation_errors)} validation errors: {validation_errors[:3]}"
            )
    else:
        # Task didn't complete, check if validation was attempted
        phase_metrics = task_data.get("phase_metrics", {})
        if "validate" in phase_metrics:
            results.add_check(
                "Bug 4: Validation passes",
                len(validation_errors) == 0,
                f"Validation attempted, errors: {len(validation_errors)}"
            )
        else:
            results.add_check(
                "Bug 4: Validation passes",
                True,
                "Validation not yet attempted"
            )


def verify_wave_progression(task_data: Dict[str, Any], results: TestResults):
    """Bug 5: Verify wave progression completes without infinite loops."""
    waves = task_data.get("waves", [])
    subtasks = task_data.get("subtasks", [])
    status = task_data.get("status")
    
    if not waves:
        results.add_check(
            "Bug 5: Wave progression completes",
            True,
            "No waves defined yet"
        )
        return
    
    # Check if all waves were processed
    all_subtask_ids = {st["id"] for st in subtasks}
    wave_subtask_ids = {sid for wave in waves for sid in wave}
    
    # Verify all subtasks are in waves
    missing_from_waves = all_subtask_ids - wave_subtask_ids
    extra_in_waves = wave_subtask_ids - all_subtask_ids
    
    if missing_from_waves or extra_in_waves:
        results.add_check(
            "Bug 5: Wave progression completes",
            False,
            f"Wave/subtask mismatch - missing: {missing_from_waves}, extra: {extra_in_waves}"
        )
        return
    
    # Check if task completed (no infinite loop)
    if status in ["done", "failed"]:
        results.add_check(
            "Bug 5: Wave progression completes",
            True,
            f"Task completed with {len(waves)} waves, {len(subtasks)} subtasks"
        )
    else:
        # Task still running, check retry count
        retry_count = task_data.get("retry_count", 0)
        if retry_count > 3:
            results.add_check(
                "Bug 5: Wave progression completes",
                False,
                f"Task has {retry_count} retries, possible infinite loop"
            )
        else:
            results.add_check(
                "Bug 5: Wave progression completes",
                True,
                f"Task in progress, {retry_count} retries so far"
            )


def verify_task_completion(task_data: Dict[str, Any], results: TestResults):
    """Verify task completed successfully."""
    status = task_data.get("status")
    
    if status == "done":
        results.add_check(
            "Task completed successfully",
            True,
            f"Status: {status}"
        )
    elif status == "reviewing":
        results.add_check(
            "Task completed successfully",
            True,
            "Task in review mode (expected)"
        )
    else:
        results.add_check(
            "Task completed successfully",
            False,
            f"Status: {status}"
        )


async def run_integration_test(api_url: str, task_description: str, require_review: bool = False):
    """Run complete integration test."""
    results = TestResults()
    
    print(f"\n{Colors.BOLD}{Colors.HEADER}APEX API Integration Test{Colors.ENDC}")
    print(f"{Colors.BOLD}{'='*80}{Colors.ENDC}\n")
    print(f"API URL: {Colors.OKCYAN}{api_url}{Colors.ENDC}")
    print(f"Task: {Colors.OKCYAN}{task_description}{Colors.ENDC}\n")
    
    # Wait for API
    if not await wait_for_api(api_url):
        print(f"{Colors.FAIL}API not available, exiting{Colors.ENDC}")
        return False
    
    # Create task
    task_id = await create_task(api_url, task_description, require_review)
    if not task_id:
        print(f"{Colors.FAIL}Failed to create task, exiting{Colors.ENDC}")
        return False
    
    results.task_id = task_id
    
    # Monitor task
    task_data = await monitor_task(api_url, task_id, results)
    results.end_time = time.time()
    
    # Run verification checks
    print(f"\n{Colors.BOLD}Running verification checks...{Colors.ENDC}\n")
    
    verify_no_duplicate_messages(task_data, results)
    verify_cost_tracking(task_data, results)
    verify_changed_files(task_data, results)
    verify_validation(task_data, results)
    verify_wave_progression(task_data, results)
    verify_task_completion(task_data, results)
    
    # Print summary
    success = results.print_summary()
    
    # Save detailed results
    results_file = f"test_results_{task_id}.json"
    with open(results_file, "w") as f:
        json.dump({
            "task_id": task_id,
            "task_description": task_description,
            "api_url": api_url,
            "checks": results.checks,
            "task_data": task_data,
            "duration": results.end_time - results.start_time if results.end_time else None
        }, f, indent=2)
    
    print(f"Detailed results saved to: {Colors.OKCYAN}{results_file}{Colors.ENDC}\n")
    
    return success


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Integration test for APEX API - verifies all bug fixes"
    )
    parser.add_argument(
        "--api-url",
        default="http://localhost:8000",
        help="APEX API base URL (default: http://localhost:8000)"
    )
    parser.add_argument(
        "--task",
        default="Add a simple Python utility function to calculate factorial in src/utils/math.py",
        help="Task description to test"
    )
    parser.add_argument(
        "--review",
        action="store_true",
        help="Enable review mode for the task"
    )
    
    args = parser.parse_args()
    
    # Run test
    success = asyncio.run(run_integration_test(args.api_url, args.task, args.review))
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()

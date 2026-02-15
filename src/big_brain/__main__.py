"""CLI entry point for Orchestrator.

Usage:
    python -m apex.src.big_brain "Добавь поле description к модели Tag"
    python -m apex.src.big_brain "Add CRUD for Playlist" --dry-run
    python -m apex.src.big_brain "Update auth" --verbose
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import subprocess
import sys
import time
from uuid import uuid4

from big_brain.config import config
from big_brain.graph.builder import build_graph
from big_brain.graph.state import create_initial_state, TaskStatus

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def _check_git_branch() -> None:
    """Check that we're not running on master/main branch.

    APEX should never run on protected branches to prevent accidental commits.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=config.workspace_root,
            capture_output=True,
            text=True,
            timeout=5,
        )

        if result.returncode == 0:
            current_branch = result.stdout.strip()

            if current_branch in ["master", "main"]:
                logger.error("="*70)
                logger.error("❌ ERROR: APEX is running on protected branch '%s'", current_branch)
                logger.error("")
                logger.error("APEX should NEVER run on master/main branches!")
                logger.error("All work should be done on apex/* branches.")
                logger.error("")
                logger.error("Please switch to a feature branch:")
                logger.error("  git checkout -b apex/your-feature-name")
                logger.error("="*70)
                raise RuntimeError(f"Cannot run APEX on protected branch: {current_branch}")

            logger.debug(f"Git branch check passed: {current_branch}")
    except subprocess.TimeoutExpired:
        logger.warning("Git branch check timed out (ignoring)")
    except FileNotFoundError:
        logger.warning("Git command not found (ignoring branch check)")
    except Exception as e:
        logger.warning(f"Git branch check failed: {e} (ignoring)")


async def main() -> int:
    """Main CLI entry point.
    
    Returns:
        Exit code (0 for success, 1 for failure)
    """
    parser = argparse.ArgumentParser(
        description="APEX Orchestrator — autonomous parallel execution system",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m apex.src.big_brain "Добавь поле description к модели Tag"
  python -m apex.src.big_brain "Add CRUD for Playlist" --dry-run
  python -m apex.src.big_brain "Update auth" --verbose
        """
    )
    
    parser.add_argument(
        "task",
        type=str,
        help="Task description in natural language"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only run analyze and decompose, don't execute workers"
    )
    
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose logging (DEBUG level)"
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.debug("Verbose logging enabled")

    # Check git branch (protect master/main)
    _check_git_branch()

    logger.info("Starting APEX Orchestrator")
    logger.info(f"Task: {args.task}")
    
    if args.dry_run:
        logger.info("DRY-RUN mode: will only analyze and decompose")
    
    try:
        # Build graph
        graph = build_graph(dry_run=args.dry_run)

        # Create initial state
        initial_state = create_initial_state(args.task)
        logger.debug(f"Initial state full structure: {json.dumps(initial_state, indent=2)}")
        
        # Create config with unique thread ID
        thread_id = str(uuid4())
        config = {"configurable": {"thread_id": thread_id}}
        logger.debug(f"Config created with thread_id: {thread_id}")
        
        # Start timer
        start_time = time.time()
        logger.debug(f"Execution started at: {start_time}")
        
        if args.dry_run:
            # Run only analyze and decompose
            logger.info("Running ANALYZE phase...")
            logger.debug(f"Invoking graph with initial state: {json.dumps(initial_state, indent=2)}")
            state = await graph.ainvoke(initial_state, config)
            logger.debug(f"State after ANALYZE: {json.dumps(state, indent=2)}")
            
            # Check if we reached decompose
            if state["status"] == TaskStatus.DECOMPOSING or state["status"] == TaskStatus.REVIEWING:
                logger.info("✅ ANALYZE phase completed")
                
                # Display decomposition results
                print("\n" + "="*60)
                print("DECOMPOSITION RESULTS")
                print("="*60)
                
                subtasks = state.get("subtasks", [])
                waves = state.get("waves", [])
                
                print(f"\nTotal subtasks: {len(subtasks)}")
                print(f"Execution waves: {len(waves)}\n")
                
                for subtask in subtasks:
                    print(f"[Subtask {subtask['id']}] {subtask['description']}")
                    print(f"  Files: {', '.join(subtask['files']) or 'none'}")
                    print(f"  Read: {', '.join(subtask['read_files']) or 'none'}")
                    if subtask['depends_on']:
                        print(f"  Depends on: {subtask['depends_on']}")
                    print(f"  Model: {subtask['model']}")
                    print()
                
                print("Execution waves:")
                for wave_idx, wave in enumerate(waves, 1):
                    print(f"  Wave {wave_idx}: {wave}")
                
                print("\n" + "="*60)
                logger.info("Dry-run completed successfully")
                return 0
            else:
                logger.error(f"Unexpected status after analyze: {state['status']}")
                if state.get("messages"):
                    for msg in state["messages"]:
                        logger.error(f"  {msg}")
                return 1
        
        else:
            # Full execution
            logger.info("Running full orchestration...")
            logger.debug(f"Invoking graph with initial state: {json.dumps(initial_state, indent=2)}")
            logger.debug(f"Using config: {config}")
            state = await graph.ainvoke(initial_state, config)
            logger.debug(f"State after full execution: {json.dumps(state, indent=2)}")
            logger.debug(f"State transitions: {state.get('transitions', [])}")
            
            duration = time.time() - start_time
            logger.debug(f"Execution completed in {duration:.2f} seconds")
            
            # Display results
            print("\n" + "="*60)
            print("ORCHESTRATION RESULTS")
            print("="*60)
            
            print(f"\nStatus: {state['status'].value}")
            print(f"Duration: {duration:.1f}s")
            
            # Collect changed files
            changed_files = []
            for result in state.get("results", {}).values():
                changed_files.extend(result.get("changed_files", []))
            changed_files = list(set(changed_files))
            
            if changed_files:
                print(f"\nChanged files ({len(changed_files)}):")
                for file_path in sorted(changed_files):
                    print(f"  • {file_path}")
            
            # Calculate total cost
            total_cost = 0.0
            total_tokens = 0
            for result in state.get("results", {}).values():
                total_cost += result.get("cost", 0.0)
                total_tokens += result.get("tokens_used", 0)
            
            print(f"\nTokens used: {total_tokens}")
            print(f"Total cost: ${total_cost:.4f}")
            
            # Display messages
            if state.get("messages"):
                print("\nExecution log:")
                for msg in state["messages"][-10:]:  # Last 10 messages
                    print(f"  {msg}")
            
            print("\n" + "="*60)
            
            # Determine exit code
            if state["status"] == TaskStatus.DONE:
                logger.info("✅ Orchestration completed successfully")
                return 0
            else:
                logger.error(f"❌ Orchestration failed with status: {state['status']}")
                if state.get("validation_errors"):
                    logger.error("Validation errors:")
                    for error in state["validation_errors"]:
                        logger.error(f"  - {error}")
                return 1
    
    except KeyboardInterrupt:
        logger.warning("Interrupted by user")
        return 130
    
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

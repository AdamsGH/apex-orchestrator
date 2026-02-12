"""
CLI entry point for Context Engine indexing.
Usage: python -m orchestrator.context
"""

import asyncio
import logging
import sys
from pathlib import Path

from .config import ContextConfig
from .engine import ContextEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def main():
    """Run codebase indexing."""
    try:
        config = ContextConfig()
        engine = ContextEngine(config)
        
        logger.info("Initializing Context Engine...")
        await engine.initialize()
        
        logger.info("Starting codebase indexing...")
        stats = await engine.index_codebase()
        
        logger.info(f"Indexing complete: {stats}")
        print(f"\n✅ Indexing successful!")
        print(f"   Python files: {stats.get('python_files', 0)}")
        print(f"   TypeScript files: {stats.get('typescript_files', 0)}")
        print(f"   Markdown files: {stats.get('markdown_files', 0)}")
        print(f"   Total chunks: {stats.get('total_chunks', 0)}")
        
        await engine.close()
        return 0
        
    except Exception as e:
        logger.error(f"Indexing failed: {e}", exc_info=True)
        print(f"\n❌ Indexing failed: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

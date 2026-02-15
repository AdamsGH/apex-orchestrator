"""Codebase indexer for Context Engine — with FastEmbed embeddings."""

import ast
import hashlib
import logging
import re
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding

from .rag import QdrantRAG

logger = logging.getLogger(__name__)


class CodebaseIndexer:
    """Indexes codebase files into vector database.
    
    Handles indexing of Python, TypeScript, and documentation files.
    """
    
    def __init__(
        self,
        workspace_root: str,
        rag: QdrantRAG,
        chunk_size: int = 1000,
        overlap: int = 200,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    ) -> None:
        """Initialize codebase indexer.

        Args:
            workspace_root: Root directory of the workspace
            rag: QdrantRAG client for vector operations
            chunk_size: Size of text chunks in characters
            overlap: Overlap between chunks in characters
            embedding_model: FastEmbed model name for embeddings
        """
        self.workspace_root = Path(workspace_root)
        self.rag = rag
        self.chunk_size = chunk_size
        self.overlap = overlap
        self._embedder = TextEmbedding(model_name=embedding_model)
        logger.info("Loaded embedding model: %s", embedding_model)
        
        # Directories to exclude from indexing
        self.exclude_dirs = {
            '__pycache__',
            '.venv',
            'venv',
            'node_modules',
            'dist',
            'build',
            '.git',
            '.pytest_cache',
            '.mypy_cache',
            'htmlcov',
            '.tox',
            'egg-info',
            '.trash',
            '.kilocode',
            '.goose',
            '.claude',
            '.aider',
            '.history',  # VSCode history extension
            'todo',
            'apex',  # Orchestrator code should not edit itself
        }
    
    def _embed(self, text: str) -> list[float]:
        """Compute embedding vector for a text string."""
        # FastEmbed returns a generator, convert to list and get first result
        return list(next(self._embedder.embed([text])))

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Batch-encode a list of texts into embedding vectors."""
        if not texts:
            return []
        # FastEmbed returns a generator of numpy arrays, convert to list of lists
        return [list(embedding) for embedding in self._embedder.embed(texts)]

    async def index_python_files(self) -> int:
        """Index Python source files with batch embedding."""
        logger.info("Starting Python files indexing")
        indexed_count = 0
        # Collect texts and metadata first, embed in one batch
        texts: list[str] = []
        meta: list[dict] = []

        for py_file in self._find_files('**/*.py'):
            try:
                content = py_file.read_text(encoding='utf-8')
                symbols = self._extract_python_symbols(content)
                chunks = self._chunk_text(content, self.chunk_size, self.overlap)
                rel_path = str(py_file.relative_to(self.workspace_root))
                for idx, chunk in enumerate(chunks):
                    texts.append(chunk)
                    meta.append({
                        'id': self._generate_id(str(py_file), idx),
                        'payload': {
                            'type': 'python', 'file': rel_path,
                            'chunk_index': idx, 'text': chunk,
                            'symbols': symbols, 'language': 'python',
                        },
                    })
                indexed_count += 1
            except Exception as e:
                logger.error("Error reading Python file %s: %s", py_file, e)

        if texts:
            logger.info("Embedding %d Python chunks...", len(texts))
            vectors = self._embed_batch(texts)
            points = [
                {'id': m['id'], 'vector': v, 'payload': m['payload']}
                for m, v in zip(meta, vectors)
            ]
            await self.rag.upsert('code', points)
            logger.info("Indexed %d Python files (%d chunks)", indexed_count, len(points))

        return indexed_count

    async def index_typescript_files(self) -> int:
        """Index TypeScript source files with batch embedding."""
        logger.info("Starting TypeScript files indexing")
        indexed_count = 0
        texts: list[str] = []
        meta: list[dict] = []

        for ts_file in self._find_files('**/*.ts', '**/*.tsx'):
            try:
                content = ts_file.read_text(encoding='utf-8')
                symbols = self._extract_typescript_symbols(content)
                chunks = self._chunk_text(content, self.chunk_size, self.overlap)
                rel_path = str(ts_file.relative_to(self.workspace_root))
                for idx, chunk in enumerate(chunks):
                    texts.append(chunk)
                    meta.append({
                        'id': self._generate_id(str(ts_file), idx),
                        'payload': {
                            'type': 'typescript', 'file': rel_path,
                            'chunk_index': idx, 'text': chunk,
                            'symbols': symbols, 'language': 'typescript',
                        },
                    })
                indexed_count += 1
            except Exception as e:
                logger.error("Error reading TypeScript file %s: %s", ts_file, e)

        if texts:
            logger.info("Embedding %d TypeScript chunks...", len(texts))
            vectors = self._embed_batch(texts)
            points = [
                {'id': m['id'], 'vector': v, 'payload': m['payload']}
                for m, v in zip(meta, vectors)
            ]
            await self.rag.upsert('code', points)
            logger.info("Indexed %d TypeScript files (%d chunks)", indexed_count, len(points))

        return indexed_count

    async def index_docs(self) -> int:
        """Index documentation files with batch embedding."""
        logger.info("Starting documentation files indexing")
        indexed_count = 0
        texts: list[str] = []
        meta: list[dict] = []

        for md_file in self._find_files('**/*.md'):
            try:
                content = md_file.read_text(encoding='utf-8')
                sections = self._extract_markdown_sections(content)
                for idx, (section_title, section_text) in enumerate(sections):
                    texts.append(section_text)
                    meta.append({
                        'id': self._generate_id(str(md_file), idx),
                        'payload': {
                            'type': 'markdown',
                            'file': str(md_file.relative_to(self.workspace_root)),
                            'section': section_title,
                            'text': section_text,
                            'language': 'markdown',
                        },
                    })
                indexed_count += 1
            except Exception as e:
                logger.error("Error reading Markdown file %s: %s", md_file, e)

        if texts:
            logger.info("Embedding %d Markdown sections...", len(texts))
            vectors = self._embed_batch(texts)
            points = [
                {'id': m['id'], 'vector': v, 'payload': m['payload']}
                for m, v in zip(meta, vectors)
            ]
            await self.rag.upsert('docs', points)
            logger.info("Indexed %d Markdown files (%d sections)", indexed_count, len(points))

        return indexed_count
    
    async def index_all(self) -> dict[str, int]:
        """Index all supported file types.
        
        Runs all indexers and returns statistics.
        
        Returns:
            Dictionary with indexing statistics:
            - python: Number of Python files indexed
            - typescript: Number of TypeScript files indexed
            - docs: Number of documentation files indexed
            - total: Total number of files indexed
        """
        logger.info("Starting full codebase indexing")
        
        python_count = await self.index_python_files()
        typescript_count = await self.index_typescript_files()
        docs_count = await self.index_docs()
        
        stats = {
            'python': python_count,
            'typescript': typescript_count,
            'docs': docs_count,
            'total': python_count + typescript_count + docs_count,
        }
        
        logger.info(f"Indexing complete: {stats}")
        return stats
    
    def _find_files(self, *patterns: str) -> list[Path]:
        """Find files matching patterns, excluding ignored directories.
        
        Args:
            *patterns: Glob patterns to match files
            
        Returns:
            List of matching file paths
        """
        files = []
        for pattern in patterns:
            for file_path in self.workspace_root.glob(pattern):
                # Skip if file is in excluded directory
                if any(excluded in file_path.parts for excluded in self.exclude_dirs):
                    continue
                if file_path.is_file():
                    files.append(file_path)
        return files
    
    def _generate_id(self, file_path: str, chunk_index: int) -> str:
        """Generate unique ID for a chunk.

        Args:
            file_path: Path to the file
            chunk_index: Index of the chunk

        Returns:
            Deterministic UUID-5 string (Qdrant accepts UUIDs as point IDs).
        """
        import uuid
        content = f"{file_path}:{chunk_index}"
        return str(uuid.uuid5(uuid.NAMESPACE_URL, content))
    
    def _chunk_text(self, text: str, chunk_size: int, overlap: int) -> list[str]:
        """Split text into overlapping chunks.
        
        Args:
            text: Text to chunk
            chunk_size: Size of each chunk in characters
            overlap: Overlap between chunks in characters
            
        Returns:
            List of text chunks
        """
        if not text:
            return []
        
        chunks = []
        start = 0
        text_length = len(text)
        
        while start < text_length:
            end = start + chunk_size
            chunk = text[start:end]
            
            # Try to break at newline if possible
            if end < text_length:
                last_newline = chunk.rfind('\n')
                if last_newline > chunk_size // 2:  # Only if newline is in second half
                    chunk = chunk[:last_newline]
                    end = start + last_newline
            
            chunks.append(chunk.strip())
            start = end - overlap
            
            # Prevent infinite loop
            if start <= 0 and len(chunks) > 0:
                break
        
        return [c for c in chunks if c]  # Filter empty chunks
    
    def _extract_python_symbols(self, code: str) -> list[str]:
        """Extract symbols from Python code using AST.
        
        Args:
            code: Python source code
            
        Returns:
            List of symbol names (classes, functions, imports)
        """
        symbols = []
        
        try:
            tree = ast.parse(code)
            
            for node in ast.walk(tree):
                # Extract class names
                if isinstance(node, ast.ClassDef):
                    symbols.append(node.name)
                
                # Extract function names
                elif isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
                    symbols.append(node.name)
                
                # Extract imported names
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        symbols.append(alias.name)
                
                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        symbols.append(node.module)
                    for alias in node.names:
                        symbols.append(alias.name)
        
        except SyntaxError as e:
            logger.warning(f"Syntax error parsing Python code: {e}")
        except Exception as e:
            logger.warning(f"Error extracting Python symbols: {e}")
        
        return list(set(symbols))  # Remove duplicates
    
    def _extract_typescript_symbols(self, code: str) -> list[str]:
        """Extract symbols from TypeScript code using regex.
        
        Args:
            code: TypeScript source code
            
        Returns:
            List of symbol names (components, types, functions)
        """
        symbols = []
        
        try:
            # Extract exported components/functions/classes
            # Matches: export const/function/class Name
            export_pattern = r'export\s+(?:const|function|class)\s+([A-Z][a-zA-Z0-9_]*)'
            symbols.extend(re.findall(export_pattern, code))
            
            # Extract type/interface definitions
            # Matches: export type/interface Name
            type_pattern = r'export\s+(?:type|interface)\s+([A-Z][a-zA-Z0-9_]*)'
            symbols.extend(re.findall(type_pattern, code))
            
            # Extract default exports
            # Matches: export default Name
            default_pattern = r'export\s+default\s+([A-Z][a-zA-Z0-9_]*)'
            symbols.extend(re.findall(default_pattern, code))
            
            # Extract React components (function components)
            # Matches: const Name = () => or const Name: React.FC
            component_pattern = r'const\s+([A-Z][a-zA-Z0-9_]*)\s*[=:].*(?:=>|\bReact\.FC)'
            symbols.extend(re.findall(component_pattern, code))
            
            # Extract imports
            # Matches: import { Name } from or import Name from
            import_pattern = r'import\s+(?:\{([^}]+)\}|([A-Z][a-zA-Z0-9_]*))\s+from'
            for match in re.finditer(import_pattern, code):
                if match.group(1):  # Named imports
                    names = [n.strip() for n in match.group(1).split(',')]
                    symbols.extend(names)
                elif match.group(2):  # Default import
                    symbols.append(match.group(2))
        
        except Exception as e:
            logger.warning(f"Error extracting TypeScript symbols: {e}")
        
        return list(set(symbols))  # Remove duplicates
    
    def _extract_markdown_sections(self, text: str) -> list[tuple[str, str]]:
        """Extract sections from Markdown by headers.
        
        Args:
            text: Markdown content
            
        Returns:
            List of tuples (section_title, section_text)
        """
        sections = []
        
        try:
            # Split by headers (## and ###)
            lines = text.split('\n')
            current_section = None
            current_content = []
            
            for line in lines:
                # Check if line is a header
                if line.startswith('## ') or line.startswith('### '):
                    # Save previous section if exists
                    if current_section:
                        section_text = '\n'.join(current_content).strip()
                        if section_text:
                            sections.append((current_section, section_text))
                    
                    # Start new section
                    current_section = line.strip()
                    current_content = []
                else:
                    current_content.append(line)
            
            # Save last section
            if current_section:
                section_text = '\n'.join(current_content).strip()
                if section_text:
                    sections.append((current_section, section_text))
            
            # If no sections found, treat entire document as one section
            if not sections and text.strip():
                sections.append(('Document', text.strip()))
        
        except Exception as e:
            logger.warning(f"Error extracting Markdown sections: {e}")
        
        return sections


if __name__ == "__main__":
    import asyncio

    from big_brain.config import config as apex_config

    from .rag import QdrantRAG

    async def main():
        rag = QdrantRAG(apex_config.qdrant_url)
        await rag.ensure_collections()
        indexer = CodebaseIndexer(
            workspace_root=apex_config.workspace_root,
            rag=rag,
            embedding_model=apex_config.embedding_model,
        )
        stats = await indexer.index_all()
        print(f"Indexing complete: {stats}")
        await rag.close()

    asyncio.run(main())

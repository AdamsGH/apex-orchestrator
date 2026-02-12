"""Context Engine - main orchestrator for RAG-based context retrieval."""

import logging
import re
from typing import Any

from .config import ContextConfig
from .indexer import CodebaseIndexer
from .mcp_client import MCPClient
from .rag import QdrantRAG


logger = logging.getLogger(__name__)


class ContextEngine:
    """Main Context Engine for APEX.
    
    Orchestrates codebase indexing, vector search, and context retrieval
    for autonomous task execution.
    """
    
    def __init__(self, config: ContextConfig) -> None:
        """Initialize Context Engine.
        
        Args:
            config: Context Engine configuration
        """
        self.config = config
        self.rag = QdrantRAG(
            url=config.qdrant_url,
            api_key=config.qdrant_api_key
        )
        self.mcp_client = MCPClient(url=config.mcp_server_url)
        self.indexer = CodebaseIndexer(
            workspace_root=config.workspace_root,
            rag=self.rag,
            chunk_size=config.chunk_size,
            overlap=config.overlap
        )
        self._initialized = False
        self._search_cache: dict[str, list[dict]] = {}
        logger.info(f"ContextEngine initialized with workspace: {config.workspace_root}")
    
    async def initialize(self) -> None:
        """Initialize RAG and MCP client.
        
        Ensures Qdrant collections exist and MCP server is reachable.
        
        Raises:
            ConnectionError: If RAG or MCP initialization fails
        """
        if self._initialized:
            logger.debug("ContextEngine already initialized")
            return
        
        logger.info("Initializing ContextEngine...")
        
        try:
            # Ensure Qdrant collections exist
            await self.rag.ensure_collections()
            logger.info("RAG collections initialized")
            
            # Test MCP connection by listing tools
            tools = await self.mcp_client.list_tools()
            logger.info(f"MCP client initialized with {len(tools)} tools")
            
            self._initialized = True
            logger.info("ContextEngine initialization complete")
            
        except Exception as e:
            logger.error(f"Failed to initialize ContextEngine: {e}")
            raise ConnectionError(f"ContextEngine initialization failed: {e}") from e
    
    async def search(self, query: str, limit: int = 5) -> list[dict]:
        """Search for relevant code/docs in vector database.
        
        Args:
            query: Search query text
            limit: Maximum number of results to return
            
        Returns:
            List of relevant code chunks with metadata.
            Each result contains:
            - file: Relative file path
            - type: File type (python, typescript, markdown)
            - symbols: List of symbols found in chunk
            - text: Chunk text content
            - score: Relevance score (0-1)
            
        Example:
            >>> engine = ContextEngine(config)
            >>> await engine.initialize()
            >>> results = await engine.search("Meme model", limit=3)
            >>> print(results[0]["file"])
            src/database/models.py
        """
        if not self._initialized:
            logger.warning("ContextEngine not initialized, initializing now...")
            await self.initialize()
        
        # Check cache
        cache_key = f"{query}:{limit}"
        if cache_key in self._search_cache:
            logger.debug(f"Returning cached results for query: {query}")
            return self._search_cache[cache_key]
        
        logger.info(f"Searching for: {query} (limit={limit})")
        
        try:
            # Search in code collection using text query (embeds internally)
            raw_results = await self.rag.search_text(
                query=query,
                collection="code",
                embed_fn=self.indexer._embed,
                limit=limit,
            )

            # Results already contain payload fields merged at top level
            results = []
            for result in raw_results:
                results.append({
                    "file": result.get("file", ""),
                    "type": result.get("type", ""),
                    "symbols": result.get("symbols", []),
                    "text": result.get("text", ""),
                    "score": result.get("score", 0.0),
                })
            
            # Cache results
            self._search_cache[cache_key] = results
            
            logger.info(f"Found {len(results)} results for query: {query}")
            return results
            
        except Exception as e:
            logger.error(f"Search failed for query '{query}': {e}")
            # Graceful degradation: return empty results
            return []
    
    async def get_context_for_task(self, task: str) -> dict[str, Any]:
        """Gather relevant context for a task.
        
        Combines vector search, MCP tool calls, and heuristics to build
        comprehensive context for task execution.
        
        Args:
            task: Task description (e.g., "добавь поле description к модели Tag")
            
        Returns:
            Dictionary with context data:
            - task: Original task description
            - rag_results: List of RAG search results
            - db_model: Database model info (if applicable)
            - pydantic_model: Pydantic schema info (if applicable)
            - ts_type: TypeScript type info (if applicable)
            - related_files: List of related file paths
            - mcp_available: Whether MCP tools are available
            
        Example:
            >>> engine = ContextEngine(config)
            >>> await engine.initialize()
            >>> context = await engine.get_context_for_task("добавь поле description к модели Tag")
            >>> print(context["db_model"]["name"])
            Tag
        """
        if not self._initialized:
            logger.warning("ContextEngine not initialized, initializing now...")
            await self.initialize()
        
        logger.info(f"Gathering context for task: {task}")
        
        context: dict[str, Any] = {
            "task": task,
            "rag_results": [],
            "db_model": None,
            "pydantic_model": None,
            "ts_type": None,
            "related_files": [],
            "mcp_available": True
        }
        
        try:
            # 1. Perform RAG search
            rag_results = await self.search(task, limit=5)
            context["rag_results"] = rag_results
            
            # Extract related files from RAG results
            related_files = list(set(r["file"] for r in rag_results if r.get("file")))
            context["related_files"] = related_files
            
            # 2. Analyze task to identify entities (models, types, etc.)
            entities = self._extract_entities_from_task(task)
            logger.debug(f"Extracted entities: {entities}")
            
            # 3. Call MCP tools for precise context
            if entities.get("model"):
                model_name = entities["model"]
                
                # Get DB model
                try:
                    db_model = await self.mcp_client.call_tool("get_db_model", model=model_name)
                    if db_model:
                        context["db_model"] = db_model
                        logger.debug(f"Retrieved DB model: {model_name}")
                except Exception as e:
                    logger.warning(f"Failed to get DB model {model_name}: {e}")
                
                # Get Pydantic model (try common patterns)
                for suffix in ["Response", "Create", "Update", ""]:
                    pydantic_name = f"{model_name}{suffix}"
                    try:
                        pydantic_model = await self.mcp_client.call_tool(
                            "get_pydantic_model",
                            model=pydantic_name
                        )
                        if pydantic_model:
                            context["pydantic_model"] = pydantic_model
                            logger.debug(f"Retrieved Pydantic model: {pydantic_name}")
                            break
                    except Exception as e:
                        logger.debug(f"Pydantic model {pydantic_name} not found: {e}")
                
                # Get TypeScript type
                try:
                    ts_type = await self.mcp_client.call_tool("get_ts_type", name=model_name)
                    if ts_type:
                        context["ts_type"] = ts_type
                        logger.debug(f"Retrieved TS type: {model_name}")
                except Exception as e:
                    logger.warning(f"Failed to get TS type {model_name}: {e}")
            
            # 4. Check if MCP is available
            if not context["db_model"] and not context["pydantic_model"] and not context["ts_type"]:
                # Try to list tools to verify MCP availability
                tools = await self.mcp_client.list_tools()
                context["mcp_available"] = len(tools) > 0
            
            logger.info(f"Context gathered: {len(rag_results)} RAG results, "
                       f"DB model: {bool(context['db_model'])}, "
                       f"Pydantic: {bool(context['pydantic_model'])}, "
                       f"TS type: {bool(context['ts_type'])}")
            
        except Exception as e:
            logger.error(f"Error gathering context for task: {e}")
            context["error"] = str(e)
        
        return context
    
    async def index_codebase(self) -> dict[str, Any]:
        """Index entire codebase into vector database.
        
        Runs indexers for Python, TypeScript, and documentation files.
        
        Returns:
            Dictionary with indexing statistics:
            - python_files: Number of Python files indexed
            - typescript_files: Number of TypeScript files indexed
            - markdown_files: Number of Markdown files indexed
            - total_chunks: Total number of chunks created
            - status: "success" or "error"
            - error: Error message (if status is "error")
            
        Example:
            >>> engine = ContextEngine(config)
            >>> await engine.initialize()
            >>> stats = await engine.index_codebase()
            >>> print(f"Indexed {stats['total_chunks']} chunks")
        """
        if not self._initialized:
            logger.warning("ContextEngine not initialized, initializing now...")
            await self.initialize()
        
        logger.info("Starting codebase indexing...")
        
        try:
            # Run indexer
            stats = await self.indexer.index_all()
            
            # Transform stats to expected format
            result = {
                "python_files": stats.get("python", 0),
                "typescript_files": stats.get("typescript", 0),
                "markdown_files": stats.get("docs", 0),
                "total_chunks": stats.get("total", 0),
                "status": "success"
            }
            
            logger.info(f"Indexing complete: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Indexing failed: {e}")
            return {
                "python_files": 0,
                "typescript_files": 0,
                "markdown_files": 0,
                "total_chunks": 0,
                "status": "error",
                "error": str(e)
            }
    
    async def close(self) -> None:
        """Close connections to RAG and MCP.

        Performs cleanup and releases resources.
        """
        logger.info("Closing ContextEngine connections...")

        try:
            # Clear cache
            self._search_cache.clear()

            # Close MCP session
            await self.mcp_client.close()

            # Close RAG client
            await self.rag.close()

            self._initialized = False
            logger.info("ContextEngine closed successfully")

        except Exception as e:
            logger.error(f"Error closing ContextEngine: {e}")
    
    def _extract_entities_from_task(self, task: str) -> dict[str, str]:
        """Extract entities (models, types) from task description.
        
        Uses regex patterns to identify common entities in task text.
        
        Args:
            task: Task description
            
        Returns:
            Dictionary with extracted entities:
            - model: Model name (if found)
            - field: Field name (if found)
            - action: Action type (add, update, delete, etc.)
        """
        entities: dict[str, str] = {}
        
        # Pattern: "модели Tag" or "model Tag"
        model_pattern = r'(?:модел[ьи]|model)\s+([A-Z][a-zA-Z0-9_]*)'
        model_match = re.search(model_pattern, task)
        if model_match:
            entities["model"] = model_match.group(1)
        
        # Pattern: "поле description" or "field description"
        field_pattern = r'(?:пол[еяь]|field)\s+([a-z_][a-zA-Z0-9_]*)'
        field_match = re.search(field_pattern, task)
        if field_match:
            entities["field"] = field_match.group(1)
        
        # Pattern: action verbs
        if re.search(r'добав|add|create', task, re.IGNORECASE):
            entities["action"] = "add"
        elif re.search(r'удал|delete|remove', task, re.IGNORECASE):
            entities["action"] = "delete"
        elif re.search(r'обнов|update|modify|change', task, re.IGNORECASE):
            entities["action"] = "update"
        
        return entities

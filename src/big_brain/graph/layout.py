"""Graph layout calculations using NetworkX algorithms."""

from dataclasses import dataclass
from typing import List, Dict
import logging

logger = logging.getLogger(__name__)

try:
    import networkx as nx
    NETWORKX_AVAILABLE = True
except ImportError:
    NETWORKX_AVAILABLE = False
    logger.warning("networkx not available, using fallback layout")


@dataclass
class Position:
    """Node position."""
    x: float
    y: float


@dataclass
class LayoutNode:
    """Node for layout calculation."""
    id: str
    width: int = 120
    height: int = 80


@dataclass
class LayoutEdge:
    """Edge for layout calculation."""
    source: str
    target: str


def calculate_layout(
    nodes: List[LayoutNode],
    edges: List[LayoutEdge],
    direction: str = "LR"
) -> Dict[str, Position]:
    """
    Calculate node positions using NetworkX hierarchical layout.

    Args:
        nodes: List of nodes with id, width, height
        edges: List of edges with source, target
        direction: Layout direction (LR=left-right, TB=top-bottom)

    Returns:
        Dict mapping node id to Position(x, y)
    """
    if not NETWORKX_AVAILABLE:
        logger.warning("Using fallback layout - networkx not available")
        return _fallback_layout(nodes)

    try:
        # Create directed graph
        G = nx.DiGraph()

        # Add nodes
        for node in nodes:
            G.add_node(node.id, width=node.width, height=node.height)

        # Add edges
        for edge in edges:
            G.add_edge(edge.source, edge.target)

        # Calculate hierarchical positions
        # First, try to get topological generations for layering
        try:
            # Get layers based on topological sorting
            layers = list(nx.topological_generations(G))

            # Assign positions based on layers
            positions = {}
            layer_spacing = 250  # Horizontal spacing between layers
            node_spacing = 100   # Vertical spacing within layer

            for layer_idx, layer_nodes in enumerate(layers):
                layer_nodes = list(layer_nodes)
                layer_height = len(layer_nodes) * node_spacing
                start_y = -layer_height / 2

                for node_idx, node_id in enumerate(layer_nodes):
                    if direction == "LR":
                        # Left to right: X increases with layers, Y varies within layer
                        x = layer_idx * layer_spacing
                        y = start_y + (node_idx * node_spacing)
                    else:  # TB (top to bottom)
                        # Top to bottom: Y increases with layers, X varies within layer
                        x = start_y + (node_idx * node_spacing)
                        y = layer_idx * layer_spacing

                    positions[node_id] = Position(x=float(x), y=float(y))

            return positions

        except nx.NetworkXError:
            # Graph has cycles or other issues, use spring layout
            logger.warning("Cannot use hierarchical layout (graph may have cycles), using spring layout")
            pos = nx.spring_layout(G, k=2, iterations=50, scale=500)

            positions = {}
            for node_id, (x, y) in pos.items():
                positions[node_id] = Position(x=float(x), y=float(y))

            return positions

    except Exception as e:
        logger.error(f"Layout calculation failed: {e}")
        return _fallback_layout(nodes)


def _fallback_layout(nodes: List[LayoutNode]) -> Dict[str, Position]:
    """
    Fallback layout: simple grid arrangement.
    Used when NetworkX is not available.
    """
    positions = {}
    cols = 3
    for idx, node in enumerate(nodes):
        col = idx % cols
        row = idx // cols
        positions[node.id] = Position(
            x=col * 250,
            y=row * 150
        )
    return positions

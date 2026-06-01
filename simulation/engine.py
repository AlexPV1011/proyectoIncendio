"""
engine.py — Lógica pura del modelo de incendios forestales de Drossel–Schwabl.

Este módulo es completamente independiente de Django y puede usarse y testearse
de forma aislada. El modelo opera sobre una cuadrícula NxN con tres estados:
  0 — Vacía
  1 — Árbol
  2 — En llamas
"""

import numpy as np
from collections import defaultdict


# Estados de las celdas
EMPTY = 0
TREE = 1
FIRE = 2


def create_grid(size: int, density: float = 0.5) -> np.ndarray:
    """
    Crea una cuadrícula inicial de tamaño size×size.

    Args:
        size: Número de filas y columnas (entre 20 y 200).
        density: Fracción inicial de celdas con árbol (0.0–1.0).

    Returns:
        np.ndarray de shape (size, size) con dtype uint8.
    """
    rng = np.random.default_rng()
    grid = np.zeros((size, size), dtype=np.uint8)
    mask = rng.random((size, size)) < density
    grid[mask] = TREE
    return grid


def _find_fire_clusters(fire_mask: np.ndarray) -> dict[int, int]:
    """
    Etiqueta clústeres conectados de celdas en llamas y devuelve su distribución
    de tamaños.  Conectividad de 4 vecinos (Von Neumann).

    Args:
        fire_mask: Array booleano donde True indica celda en llamas.

    Returns:
        Diccionario {tamaño_del_incendio: número_de_incendios_de_ese_tamaño}.
    """
    visited = np.zeros_like(fire_mask, dtype=bool)
    rows, cols = fire_mask.shape
    size_counts: dict[int, int] = defaultdict(int)

    def bfs(start_r: int, start_c: int) -> int:
        queue = [(start_r, start_c)]
        visited[start_r, start_c] = True
        count = 0
        while queue:
            r, c = queue.pop()
            count += 1
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if 0 <= nr < rows and 0 <= nc < cols and fire_mask[nr, nc] and not visited[nr, nc]:
                    visited[nr, nc] = True
                    queue.append((nr, nc))
        return count

    for r in range(rows):
        for c in range(cols):
            if fire_mask[r, c] and not visited[r, c]:
                cluster_size = bfs(r, c)
                size_counts[cluster_size] += 1

    return dict(size_counts)


def step(grid: np.ndarray, p: float, f: float) -> tuple[np.ndarray, dict[int, int]]:
    """
    Aplica un paso de la simulación Drossel–Schwabl.

    Reglas aplicadas simultáneamente:
      1. Celda vacía  → árbol con probabilidad p.
      2. Árbol con vecino en llamas → se incendia.
      3. Árbol sin vecino en llamas → se incendia por rayo con probabilidad f.
      4. Celda en llamas → celda vacía.

    Args:
        grid: Cuadrícula actual (uint8, valores 0/1/2).
        p:    Probabilidad de crecimiento de árbol (0.0–1.0).
        f:    Probabilidad de ignición por rayo (0.0–1.0).

    Returns:
        Tupla (nueva_cuadrícula, histograma_incendios) donde el histograma es
        un dict {tamaño: cantidad} de los clústeres de fuego que nacen en este paso.
    """
    rng = np.random.default_rng()
    size = grid.shape[0]

    empty_mask = grid == EMPTY
    tree_mask = grid == TREE
    fire_mask = grid == FIRE

    # Calcular vecinos en llamas con desplazamientos (sin scipy para independencia)
    neighbor_fire = np.zeros((size, size), dtype=bool)
    neighbor_fire[:-1, :] |= fire_mask[1:, :]   # vecino de abajo
    neighbor_fire[1:, :]  |= fire_mask[:-1, :]  # vecino de arriba
    neighbor_fire[:, :-1] |= fire_mask[:, 1:]   # vecino derecha
    neighbor_fire[:, 1:]  |= fire_mask[:, :-1]  # vecino izquierda

    new_grid = np.zeros((size, size), dtype=np.uint8)

    # Regla 1: vacía → árbol con prob p
    grow_mask = empty_mask & (rng.random((size, size)) < p)
    new_grid[grow_mask] = TREE

    # Regla 2 y 3: árbol → fuego
    catches_fire = tree_mask & (neighbor_fire | (rng.random((size, size)) < f))
    new_grid[catches_fire] = FIRE

    # Árboles que no se incendian permanecen como árbol
    stays_tree = tree_mask & ~catches_fire
    new_grid[stays_tree] = TREE

    # Regla 4: fuego → vacío (new_grid ya es 0 por defecto)

    # Histograma de incendios nuevos
    fire_histogram = _find_fire_clusters(catches_fire)

    return new_grid, fire_histogram


def grid_stats(grid: np.ndarray) -> dict:
    """
    Calcula estadísticas básicas de la cuadrícula.

    Args:
        grid: Cuadrícula actual.

    Returns:
        Diccionario con 'tree_density' (fracción de celdas con árbol),
        'fire_count' (número de celdas en llamas) y 'empty_count'.
    """
    total = grid.size
    tree_count = int(np.sum(grid == TREE))
    fire_count = int(np.sum(grid == FIRE))
    empty_count = int(np.sum(grid == EMPTY))
    return {
        'tree_density': tree_count / total,
        'fire_count': fire_count,
        'empty_count': empty_count,
        'tree_count': tree_count,
    }


def serialize_grid(grid: np.ndarray) -> list[list[int]]:
    """
    Convierte la cuadrícula numpy en una lista de listas de enteros
    serializable a JSON.

    Args:
        grid: Cuadrícula numpy.

    Returns:
        Lista de listas de enteros (0, 1 o 2).
    """
    return grid.tolist()


def deserialize_grid(data: list[list[int]]) -> np.ndarray:
    """
    Reconstruye la cuadrícula numpy desde una lista de listas.

    Args:
        data: Lista de listas de enteros.

    Returns:
        np.ndarray con dtype uint8.
    """
    return np.array(data, dtype=np.uint8)


def merge_histograms(hist_a: dict, hist_b: dict) -> dict:
    """
    Combina dos histogramas de tamaños de incendio sumando sus frecuencias.

    Args:
        hist_a: Primer histograma {tamaño: cantidad}.
        hist_b: Segundo histograma {tamaño: cantidad}.

    Returns:
        Histograma combinado.
    """
    result = dict(hist_a)
    for size, count in hist_b.items():
        result[size] = result.get(size, 0) + count
    return result

"""
tests/test_engine.py — Tests unitarios del motor de simulación (engine.py).

Estos tests son completamente independientes de Django porque engine.py
no importa ningún módulo de Django.
"""

import numpy as np
import pytest
from simulation.engine import (
    EMPTY, TREE, FIRE,
    create_grid,
    step,
    grid_stats,
    serialize_grid,
    deserialize_grid,
    merge_histograms,
)


# ============================================================
# create_grid
# ============================================================

def test_create_grid_shape():
    grid = create_grid(50)
    assert grid.shape == (50, 50)


def test_create_grid_dtype():
    grid = create_grid(30)
    assert grid.dtype == np.uint8


def test_create_grid_values():
    """Los únicos valores posibles son 0 y 1 (nunca 2 en el inicio)."""
    grid = create_grid(100)
    unique = set(np.unique(grid).tolist())
    assert unique.issubset({EMPTY, TREE})


def test_create_grid_density():
    """Con density=1.0 todos los árboles, con density=0.0 ninguno."""
    g_full = create_grid(50, density=1.0)
    assert np.all(g_full == TREE)

    g_empty = create_grid(50, density=0.0)
    assert np.all(g_empty == EMPTY)


# ============================================================
# step
# ============================================================

def test_step_fire_becomes_empty():
    """Una celda en llamas siempre se convierte en vacía."""
    grid = np.full((10, 10), FIRE, dtype=np.uint8)
    new_grid, _ = step(grid, p=0.0, f=0.0)
    assert np.all(new_grid == EMPTY)


def test_step_fire_spreads_to_neighbor():
    """Un árbol con vecino en llamas debe incendiarse (con p=f=0 no hay ruido)."""
    grid = np.full((5, 5), EMPTY, dtype=np.uint8)
    grid[2, 2] = FIRE
    grid[2, 3] = TREE  # vecino derecho en llamas

    new_grid, _ = step(grid, p=0.0, f=0.0)
    # (2,3) debería estar en llamas
    assert new_grid[2, 3] == FIRE
    # (2,2) debería haberse apagado
    assert new_grid[2, 2] == EMPTY


def test_step_empty_grows_with_p1():
    """Con p=1 todas las celdas vacías se convierten en árbol."""
    grid = np.zeros((10, 10), dtype=np.uint8)
    new_grid, _ = step(grid, p=1.0, f=0.0)
    assert np.all(new_grid == TREE)


def test_step_histogram_nonempty_when_fire():
    """El histograma tiene al menos una entrada cuando hay ignición."""
    grid = np.full((10, 10), TREE, dtype=np.uint8)
    _, hist = step(grid, p=0.0, f=1.0)  # todos se incendian por rayo
    assert len(hist) > 0
    assert sum(hist.values()) > 0


def test_step_no_fire_no_histogram():
    """Con f=0 y sin vecinos en llamas, árboles aislados no se incendian."""
    grid = np.zeros((5, 5), dtype=np.uint8)
    grid[2, 2] = TREE
    new_grid, hist = step(grid, p=0.0, f=0.0)
    assert new_grid[2, 2] == TREE
    assert sum(hist.values()) == 0


# ============================================================
# grid_stats
# ============================================================

def test_grid_stats_density():
    grid = np.zeros((10, 10), dtype=np.uint8)
    grid[:5, :] = TREE  # 50 árboles de 100
    stats = grid_stats(grid)
    assert pytest.approx(stats['tree_density'], abs=1e-6) == 0.5


def test_grid_stats_fire_count():
    grid = np.zeros((10, 10), dtype=np.uint8)
    grid[0, :3] = FIRE
    stats = grid_stats(grid)
    assert stats['fire_count'] == 3


# ============================================================
# serialize / deserialize
# ============================================================

def test_serialize_roundtrip():
    original = create_grid(20)
    serialized = serialize_grid(original)
    restored = deserialize_grid(serialized)
    assert np.array_equal(original, restored)


def test_serialize_is_list_of_lists():
    grid = np.zeros((5, 5), dtype=np.uint8)
    s = serialize_grid(grid)
    assert isinstance(s, list)
    assert isinstance(s[0], list)
    assert isinstance(s[0][0], int)


# ============================================================
# merge_histograms
# ============================================================

def test_merge_histograms_basic():
    a = {1: 3, 5: 2}
    b = {1: 1, 10: 4}
    result = merge_histograms(a, b)
    assert result[1] == 4
    assert result[5] == 2
    assert result[10] == 4


def test_merge_histograms_empty():
    a = {3: 7}
    result = merge_histograms(a, {})
    assert result == {3: 7}

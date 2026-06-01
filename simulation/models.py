"""
models.py — Modelo de datos para la simulación de incendios forestales.

La simulación se persiste en base de datos para que el estado sobreviva
entre peticiones HTTP (arquitectura stateful en servidor).
"""

import uuid
import json
from django.db import models
from simulation import engine


class Simulation(models.Model):
    """
    Representa una simulación activa del modelo Drossel–Schwabl.

    Cada instancia mantiene el estado completo de la cuadrícula, los
    parámetros actuales y las estadísticas acumuladas a lo largo de
    todos los pasos ejecutados.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    size = models.PositiveIntegerField()
    p = models.FloatField()
    f = models.FloatField()

    # La cuadrícula se guarda como JSON (lista de listas de enteros)
    grid_json = models.TextField()

    # Estadísticas acumuladas
    steps_executed = models.PositiveIntegerField(default=0)
    # Histograma acumulado: {tamaño_incendio: número_de_incendios}
    fire_histogram_json = models.TextField(default='{}')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Simulation {self.id} ({self.size}×{self.size}, p={self.p}, f={self.f})"

    # ------------------------------------------------------------------
    # Propiedades de conveniencia para acceder a los datos numpy
    # ------------------------------------------------------------------

    @property
    def grid(self):
        """Devuelve la cuadrícula como np.ndarray."""
        return engine.deserialize_grid(json.loads(self.grid_json))

    @grid.setter
    def grid(self, value):
        """Asigna la cuadrícula desde un np.ndarray."""
        self.grid_json = json.dumps(engine.serialize_grid(value))

    @property
    def fire_histogram(self) -> dict:
        """Devuelve el histograma acumulado como dict {str: int}."""
        raw = json.loads(self.fire_histogram_json)
        # Las claves JSON son siempre strings; las convertimos a int
        return {int(k): v for k, v in raw.items()}

    @fire_histogram.setter
    def fire_histogram(self, value: dict):
        self.fire_histogram_json = json.dumps({str(k): v for k, v in value.items()})

    # ------------------------------------------------------------------
    # Lógica de negocio
    # ------------------------------------------------------------------

    def advance(self, steps: int = 1) -> None:
        """
        Avanza la simulación el número de pasos indicado, actualizando
        el estado de la cuadrícula y acumulando el histograma de incendios.

        Args:
            steps: Número de pasos a ejecutar (≥ 1).
        """
        current_grid = self.grid
        accumulated_histogram = self.fire_histogram

        for _ in range(steps):
            current_grid, step_histogram = engine.step(current_grid, self.p, self.f)
            accumulated_histogram = engine.merge_histograms(accumulated_histogram, step_histogram)

        self.grid = current_grid
        self.fire_histogram = accumulated_histogram
        self.steps_executed += steps
        self.save()

    def get_stats(self) -> dict:
        """
        Devuelve las estadísticas actuales de la simulación.

        Returns:
            Diccionario con tree_density, fire_count, empty_count y tree_count.
        """
        return engine.grid_stats(self.grid)

    @classmethod
    def create_new(cls, size: int, p: float, f: float) -> 'Simulation':
        """
        Factoría: crea y persiste una nueva simulación con cuadrícula inicial.

        Args:
            size: Tamaño de la cuadrícula (20–200).
            p:    Probabilidad de crecimiento.
            f:    Probabilidad de ignición por rayo.

        Returns:
            Instancia guardada en base de datos.
        """
        sim = cls(size=size, p=p, f=f)
        sim.grid = engine.create_grid(size)
        sim.fire_histogram = {}
        sim.save()
        return sim

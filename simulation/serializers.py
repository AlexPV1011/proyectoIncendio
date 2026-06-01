"""
serializers.py — Serializadores DRF para la API de simulación de incendios.

Transforman instancias del modelo Simulation en JSON y validan
los datos de entrada de los endpoints.
"""

from rest_framework import serializers
from simulation.models import Simulation


class SimulationCreateSerializer(serializers.Serializer):
    """
    Serializer para la creación de una nueva simulación (POST /api/simulations/).

    Campos:
        size (int): Tamaño de la cuadrícula. Debe estar entre 20 y 200.
        p (float):  Probabilidad de crecimiento de árbol. Rango (0, 1).
        f (float):  Probabilidad de ignición por rayo. Rango (0, 1).
    """

    size = serializers.IntegerField(min_value=20, max_value=200)
    p = serializers.FloatField(min_value=0.0, max_value=1.0)
    f = serializers.FloatField(min_value=0.0, max_value=1.0)


class SimulationPatchSerializer(serializers.Serializer):
    """
    Serializer para la actualización parcial de parámetros (PATCH /api/simulations/{id}/).

    Ambos campos son opcionales; se aplica solo el que se reciba.

    Campos:
        p (float, opcional): Nueva probabilidad de crecimiento.
        f (float, opcional): Nueva probabilidad de ignición por rayo.
    """

    p = serializers.FloatField(min_value=0.0, max_value=1.0, required=False)
    f = serializers.FloatField(min_value=0.0, max_value=1.0, required=False)


class StepSerializer(serializers.Serializer):
    """
    Serializer para avanzar la simulación (POST /api/simulations/{id}/step/).

    Campos:
        steps (int): Número de pasos a ejecutar. Por defecto 1.
    """

    steps = serializers.IntegerField(min_value=1, max_value=1000, default=1)


class SimulationDetailSerializer(serializers.ModelSerializer):
    """
    Serializer de lectura completa de una simulación.

    Incluye todos los campos necesarios para que el cliente pueda
    renderizar la cuadrícula y mostrar estadísticas.

    Campos de respuesta:
        id (UUID):              Identificador único de la simulación.
        size (int):             Tamaño de la cuadrícula.
        p (float):              Probabilidad de crecimiento actual.
        f (float):              Probabilidad de ignición actual.
        steps_executed (int):   Número de pasos ejecutados hasta ahora.
        tree_density (float):   Fracción de celdas con árbol.
        fire_count (int):       Número de celdas actualmente en llamas.
        fire_histogram (dict):  Histograma acumulado {tamaño: cantidad}.
        grid (list[list[int]]): Cuadrícula serializada (0=vacío,1=árbol,2=fuego).
        created_at (datetime):  Fecha y hora de creación.
    """

    tree_density = serializers.SerializerMethodField()
    fire_count = serializers.SerializerMethodField()
    fire_histogram = serializers.SerializerMethodField()
    grid = serializers.SerializerMethodField()

    class Meta:
        model = Simulation
        fields = [
            'id', 'size', 'p', 'f', 'steps_executed',
            'tree_density', 'fire_count', 'fire_histogram',
            'grid', 'created_at',
        ]

    def get_tree_density(self, obj: Simulation) -> float:
        return obj.get_stats()['tree_density']

    def get_fire_count(self, obj: Simulation) -> int:
        return obj.get_stats()['fire_count']

    def get_fire_histogram(self, obj: Simulation) -> dict:
        # Convertir claves int a str para JSON estándar
        return {str(k): v for k, v in obj.fire_histogram.items()}

    def get_grid(self, obj: Simulation) -> list:
        import json
        return json.loads(obj.grid_json)

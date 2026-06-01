"""
views.py — Vistas de la API REST para la simulación de incendios forestales.

Implementa los cinco endpoints definidos en el enunciado más el cliente web
y el endpoint de datos meteorológicos.
"""

import requests
from django.shortcuts import render
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from simulation.models import Simulation
from simulation.serializers import (
    SimulationCreateSerializer,
    SimulationDetailSerializer,
    SimulationPatchSerializer,
    StepSerializer,
)
from simulation import weather


# ---------------------------------------------------------------------------
# Cliente web
# ---------------------------------------------------------------------------

def index(request):
    """Sirve la página HTML del cliente web."""
    return render(request, 'simulation/index.html')


# ---------------------------------------------------------------------------
# POST /api/simulations/   — Crear simulación
# ---------------------------------------------------------------------------

class SimulationListView(APIView):
    """
    Endpoint para crear nuevas simulaciones.

    POST /api/simulations/
        Body: { "size": int(20-200), "p": float, "f": float }
        Response 201: Estado completo de la simulación recién creada.
        Response 400: Datos de entrada inválidos.
    """

    def post(self, request):
        """
        Crea una nueva simulación con la cuadrícula inicial.

        Args (body JSON):
            size (int): Tamaño de la cuadrícula, entre 20 y 200.
            p (float):  Probabilidad de que una celda vacía se convierta en árbol.
            f (float):  Probabilidad de ignición espontánea por rayo.

        Returns:
            201 Created con el estado completo (grid, estadísticas, UUID…).
            400 Bad Request si algún parámetro es inválido.
        """
        serializer = SimulationCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        sim = Simulation.create_new(
            size=serializer.validated_data['size'],
            p=serializer.validated_data['p'],
            f=serializer.validated_data['f'],
        )
        return Response(
            SimulationDetailSerializer(sim).data,
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# GET, PATCH, DELETE /api/simulations/{id}/
# ---------------------------------------------------------------------------

class SimulationDetailView(APIView):
    """
    Endpoint de detalle, modificación y eliminación de una simulación.

    GET /api/simulations/{id}/
        Response 200: Estado completo actual.
        Response 404: Simulación no encontrada.

    PATCH /api/simulations/{id}/
        Body: { "p": float (opcional), "f": float (opcional) }
        Response 200: Estado actualizado.
        Response 400: Parámetros inválidos.
        Response 404: Simulación no encontrada.

    DELETE /api/simulations/{id}/
        Response 204: Simulación eliminada.
        Response 404: Simulación no encontrada.
    """

    def _get_simulation(self, pk: str):
        try:
            return Simulation.objects.get(pk=pk)
        except (Simulation.DoesNotExist, Exception):
            return None

    def get(self, request, pk):
        """
        Devuelve el estado completo actual de la simulación.

        Args:
            pk (UUID): Identificador de la simulación.

        Returns:
            200 OK con grid serializada, p, f, steps_executed, tree_density,
            fire_count y fire_histogram.
            404 Not Found si el UUID no existe.
        """
        sim = self._get_simulation(pk)
        if sim is None:
            return Response({'error': 'Simulación no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(SimulationDetailSerializer(sim).data)

    def patch(self, request, pk):
        """
        Modifica p y/o f de la simulación en caliente sin reiniciarla.

        Args:
            pk (UUID): Identificador de la simulación.
            Body JSON (parcial):
                p (float, opcional): Nueva probabilidad de crecimiento.
                f (float, opcional): Nueva probabilidad de ignición.

        Returns:
            200 OK con el estado actualizado.
            400 Bad Request si los valores son inválidos.
            404 Not Found si el UUID no existe.
        """
        sim = self._get_simulation(pk)
        if sim is None:
            return Response({'error': 'Simulación no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = SimulationPatchSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        if 'p' in serializer.validated_data:
            sim.p = serializer.validated_data['p']
        if 'f' in serializer.validated_data:
            sim.f = serializer.validated_data['f']
        sim.save()

        return Response(SimulationDetailSerializer(sim).data)

    def delete(self, request, pk):
        """
        Elimina la simulación y todos sus datos del servidor.

        Args:
            pk (UUID): Identificador de la simulación.

        Returns:
            204 No Content si se eliminó correctamente.
            404 Not Found si el UUID no existe.
        """
        sim = self._get_simulation(pk)
        if sim is None:
            return Response({'error': 'Simulación no encontrada.'}, status=status.HTTP_404_NOT_FOUND)
        sim.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# POST /api/simulations/{id}/step/
# ---------------------------------------------------------------------------

class SimulationStepView(APIView):
    """
    Endpoint para avanzar la simulación N pasos.

    POST /api/simulations/{id}/step/
        Body: { "steps": int (por defecto 1) }
        Response 200: Estado completo tras ejecutar los pasos.
        Response 400: Parámetro steps inválido.
        Response 404: Simulación no encontrada.

    Se usa POST porque esta operación modifica el estado del servidor
    (la cuadrícula y las estadísticas cambian). Usar GET violaría la
    propiedad de idempotencia: dos GETs seguidos al mismo recurso
    devolverían estados distintos.
    """

    def post(self, request, pk):
        """
        Avanza la simulación el número de pasos indicado.

        Args:
            pk (UUID): Identificador de la simulación.
            Body JSON:
                steps (int): Pasos a ejecutar, mínimo 1, máximo 1000.
                             Por defecto 1.

        Returns:
            200 OK con el estado completo (grid, estadísticas) tras el avance.
            400 Bad Request si steps no es válido.
            404 Not Found si el UUID no existe.
        """
        try:
            sim = Simulation.objects.get(pk=pk)
        except (Simulation.DoesNotExist, Exception):
            return Response({'error': 'Simulación no encontrada.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = StepSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        sim.advance(steps=serializer.validated_data['steps'])
        return Response(SimulationDetailSerializer(sim).data)


# ---------------------------------------------------------------------------
# GET /api/weather/?city={ciudad}
# ---------------------------------------------------------------------------

class WeatherView(APIView):
    """
    Endpoint de integración meteorológica.

    GET /api/weather/?city={ciudad}
        Consulta Open-Meteo desde el servidor (nunca desde el cliente JS)
        y devuelve p y f sugeridos según las condiciones actuales.

        Params:
            city (str): Nombre de la ciudad.

        Response 200: { "city", "p", "f", "weather", "reasoning" }
        Response 400: Si no se indica ciudad.
        Response 404: Si la ciudad no se encuentra.
        Response 502: Si Open-Meteo no está disponible.
    """

    def get(self, request):
        """
        Devuelve parámetros p y f sugeridos según el tiempo actual en una ciudad.

        Args (query params):
            city (str): Nombre de la ciudad a consultar.

        Returns:
            200 OK con:
                city (str):         Nombre completo de la ciudad.
                latitude (float):   Latitud.
                longitude (float):  Longitud.
                p (float):          Probabilidad de crecimiento sugerida.
                f (float):          Probabilidad de ignición sugerida.
                weather (dict):     Datos meteorológicos crudos.
                reasoning (dict):   Explicación de los ajustes aplicados.
            400 Bad Request si falta el parámetro city.
            404 Not Found si la ciudad no existe en Open-Meteo.
            502 Bad Gateway si Open-Meteo no responde.
        """
        city = request.query_params.get('city', '').strip()
        if not city:
            return Response(
                {'error': 'El parámetro "city" es obligatorio.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = weather.suggest_params(city)
            return Response(result)
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_404_NOT_FOUND)
        except requests.RequestException as e:
            return Response(
                {'error': f'Error al contactar con Open-Meteo: {str(e)}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )

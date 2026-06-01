# 🔥 Forest Fire — Simulación de Incendios Forestales como Servicio Web

Implementación del modelo de Drossel–Schwabl como API REST con Django REST Framework y cliente web con Canvas.

## Requisitos

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (`pip install uv` o `curl -LsSf https://astral.sh/uv/install.sh | sh`)

## Instalación y arranque

```bash
# 1. Instalar dependencias
uv sync

# 2. Crear la base de datos
uv run python manage.py migrate

# 3. Arrancar el servidor
uv run python manage.py runserver
```

Abre `http://127.0.0.1:8000/` en el navegador.

## Dependencias de desarrollo (tests)

```bash
uv sync --extra dev
uv run pytest
```

## Endpoints de la API

| Método | Ruta | Descripción |
|--------|------|-------------|
| POST | `/api/simulations/` | Crear simulación |
| GET | `/api/simulations/{id}/` | Estado actual |
| POST | `/api/simulations/{id}/step/` | Avanzar N pasos |
| PATCH | `/api/simulations/{id}/` | Modificar p y/o f |
| DELETE | `/api/simulations/{id}/` | Eliminar |
| GET | `/api/weather/?city={ciudad}` | p y f sugeridos por el tiempo |

## Ejemplo de uso con curl

```bash
# Crear simulación 80×80
curl -X POST http://localhost:8000/api/simulations/ \
     -H "Content-Type: application/json" \
     -d '{"size": 80, "p": 0.05, "f": 0.001}'

# Avanzar 10 pasos
curl -X POST http://localhost:8000/api/simulations/<UUID>/step/ \
     -H "Content-Type: application/json" \
     -d '{"steps": 10}'

# Parámetros sugeridos para Madrid
curl "http://localhost:8000/api/weather/?city=Madrid"
```

## Estructura del proyecto

```
forest-fire/
├── pyproject.toml          # Dependencias (uv)
├── manage.py
├── PREGUNTAS.md            # Respuestas de reflexión
├── forest_fire/            # Configuración Django
│   ├── settings.py
│   └── urls.py
└── simulation/             # App principal
    ├── engine.py           # Lógica pura Drossel–Schwabl (sin Django)
    ├── weather.py          # Integración Open-Meteo
    ├── models.py           # Modelo Simulation
    ├── serializers.py      # DRF serializers
    ├── views.py            # Vistas API + cliente web
    ├── urls.py             # Rutas
    └── templates/
        └── simulation/
            └── index.html  # Cliente web
```

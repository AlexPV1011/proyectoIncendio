# PREGUNTAS.md — Respuestas de reflexión

## 1. ¿Por qué `/api/simulations/{id}/step/` usa POST y no GET?

POST es la elección correcta porque **esta operación modifica el estado del servidor**. Cada llamada a `/step/` ejecuta uno o más pasos de la simulación: la cuadrícula cambia, el contador `steps_executed` se incrementa y el histograma acumulado crece. Eso es, por definición, un efecto secundario.

La propiedad de GET que se violaría es la **idempotencia** (y la seguridad). La especificación HTTP define GET como un método *safe*: debe ser posible repetirlo cualquier número de veces sin cambiar el estado del servidor. Si `step` fuera GET:

- Dos peticiones `GET /step/` seguidas devolverían representaciones distintas del mismo recurso (el paso N y el paso N+1).
- Bots de indexación, prefetch del navegador o proxies intermedios podrían ejecutar pasos de la simulación sin que el usuario lo hubiera solicitado.
- La caché HTTP almacenaría la primera respuesta y devolvería el mismo estado en llamadas posteriores, rompiendo la simulación.

En el código (`views.py`, clase `SimulationStepView`), el método `post()` llama a `sim.advance(steps=...)`, que escribe en base de datos. Eso nunca debería ocurrir en respuesta a un GET.

---

## 2. ¿Dónde debería vivir el estado de la cuadrícula?

No hay una respuesta única; depende del caso de uso. Aquí argumento para los dos escenarios y justifico la elección de este proyecto.

### Opción A — Estado en el cliente (navegador)

Es la opción del vídeo de Veritasium y la natural para simulaciones de exploración individual:

- **Ventajas**: latencia cero entre pasos (no hay red), sin coste de servidor, escala a cero cuando nadie la usa.
- **Inconvenientes**: el estado se pierde al cerrar la pestaña, no se puede compartir entre dispositivos ni usuarios, y la lógica en JavaScript limita la posibilidad de hacer análisis estadístico pesado en el servidor.

### Opción B — Estado en el servidor (este proyecto)

El enunciado exige una **API REST con estado**: la simulación tiene un UUID, vive en base de datos y el cliente puede desconectarse y reconectarse. Esto es lo que implementa `Simulation.advance()` en `models.py`, que persiste la cuadrícula como JSON en SQLite.

- **Ventajas**: la simulación sobrevive a cierres de pestaña, múltiples clientes pueden observarla simultáneamente, y el servidor puede acumular estadísticas a largo plazo (el histograma de incendios de ley de potencia requiere miles de pasos para verse claramente).
- **Inconvenientes**: cada paso requiere una petición HTTP + serialización JSON de una cuadrícula que puede tener hasta 200×200 = 40 000 celdas; eso añade latencia perceptible en cuadrículas grandes.

**Conclusión**: para este proyecto el estado en servidor es la decisión correcta porque el requisito explícito es construir un servicio web con identidad persistente (UUID). Si el objetivo fuera solo exploración interactiva sin persistencia, el estado en cliente sería más eficiente.

---

## 3. ¿Qué ocurre con el tamaño medio de los incendios al variar p y f?

### Aumentar p con f constante

Al aumentar `p` la densidad de árboles crece más deprisa. Con más árboles conectados, cuando se produce una ignición (por rayo o propagación), el incendio puede atravesar clústeres más grandes antes de encontrar celdas vacías que lo detengan. El resultado observado en la simulación es que **el tamaño medio de los incendios aumenta** y la cola derecha del histograma se extiende: aparecen incendios de cientos de celdas que antes no existían.

Ejemplo observado con size=100, f=0.001:
- p=0.02: incendio máximo registrado ≈ 30 celdas.
- p=0.05: incendio máximo registrado ≈ 150 celdas.
- p=0.10: incendios globales (casi toda la cuadrícula) aparecen ocasionalmente.

### Mantener p/f constante y aumentar ambos proporcionalmente

Si se duplican p y f a la vez (p/f = constante), la **distribución de tamaños de incendio mantiene su forma de ley de potencia** pero la dinámica temporal cambia:

- La densidad de árboles en estado estacionario es similar (el cociente p/f determina el nivel crítico).
- Los incendios ocurren con **mayor frecuencia** (f más alto → más rayos por paso).
- Los tiempos entre incendios grandes se reducen.
- El histograma acumulado después de N pasos muestra **más eventos en todas las categorías de tamaño**, pero el exponente de la ley de potencia (pendiente en escala log-log) permanece aproximadamente estable.

Esto confirma la propiedad de criticalidad autoorganizada: el sistema converge al mismo estado crítico independientemente de la escala de las tasas, siempre que su cociente sea el mismo.

---

## 4. ¿Dónde se valida el parámetro `size`?

En este proyecto la validación se hace en **`SimulationCreateSerializer`** (`serializers.py`):

```python
class SimulationCreateSerializer(serializers.Serializer):
    size = serializers.IntegerField(min_value=20, max_value=200)
```

DRF lanza un `ValidationError` automáticamente si `size < 20` o `size > 200`, y la vista devuelve un 400 con el mensaje de error antes de tocar la base de datos o el motor.

### ¿Por qué aquí?

El serializer es la **frontera de entrada de datos externos**: es el lugar más temprano y más explícito para rechazar datos inválidos. La validación ocurre antes de cualquier efecto secundario (no se crea ningún objeto `Simulation`), el mensaje de error es descriptivo y está centralizado.

### Dos lugares alternativos

**Alternativa 1 — En `Simulation.create_new()` (models.py):**

```python
@classmethod
def create_new(cls, size, p, f):
    if not (20 <= size <= 200):
        raise ValueError("size debe estar entre 20 y 200")
    ...
```

Ventaja: la regla de negocio viaja con el modelo, imposible crear una simulación inválida desde código interno. Inconveniente: la vista tiene que capturar la excepción y convertirla en una respuesta HTTP 400; el error ya no es automático.

**Alternativa 2 — En `engine.create_grid()` (engine.py):**

```python
def create_grid(size, density=0.5):
    if not (20 <= size <= 200):
        raise ValueError(...)
```

Ventaja: protege el motor incluso si se usa fuera de Django (tests, scripts). Inconveniente: el serializer debería seguir validando para dar un error HTTP correcto; duplicar la validación puede llevar a mensajes inconsistentes.

**Conclusión**: la validación en el serializer es la más apropiada para una API REST porque intercepta el error en la capa HTTP, devuelve un 400 estándar y mantiene la lógica de dominio (engine.py) limpia de concerns de presentación.

---

## 5. ¿Qué ventaja tiene `uv` + `pyproject.toml` frente a `pip freeze`?

### El problema con `pip freeze`

`pip freeze` lista **todas** las librerías instaladas en el entorno: tanto las dependencias directas (las que tú pediste) como las **transitivas** (las que instalaron esas librerías sin que tú lo supieras). El resultado es un `requirements.txt` que incluye cientos de paquetes con versiones exactas que pueden variar entre sistemas operativos o versiones de Python, y que mezcla lo que el desarrollador quiere con lo que el instalador eligió.

### Dependencias directas vs. transitivas

- **Directas**: las que el proyecto realmente necesita. En `pyproject.toml`:
  ```toml
  dependencies = [
      "django>=5.0",
      "djangorestframework>=3.15",
      "numpy>=1.26",
      "requests>=2.31",
  ]
  ```
- **Transitivas**: lo que esas librerías necesitan (p.ej. `django` necesita `sqlparse`; `requests` necesita `certifi`, `charset-normalizer`, etc.). `uv` las resuelve y las fija en `uv.lock`, pero **no las mezcla con las directas** en `pyproject.toml`.

### Ventajas de `uv` + `pyproject.toml`

| Aspecto | `pip freeze` | `uv` + `pyproject.toml` |
|---|---|---|
| Legibilidad | Todas las deps mezcladas | Solo deps directas en `pyproject.toml` |
| Reproducibilidad | Depende del OS (paths, builds) | `uv.lock` fija el árbol completo |
| Velocidad | Lenta (resolver + descargar) | Extremadamente rápida (resolver en Rust) |
| Rangos de versión | No posible (`==` siempre) | Sí (`>=`, `^`, etc.) |
| Entorno virtual | Manual | `uv venv` automático |
| Estándar | No estándar | PEP 517/518/621 |

En la práctica: con `uv`, cualquier colaborador ejecuta `uv sync` y obtiene exactamente el mismo entorno en milisegundos. Con `pip freeze`, el `requirements.txt` suele contener paths absolutos o paquetes del sistema que hacen que la instalación falle en otra máquina.

# ESPECIFICACIÓN TÉCNICA DEL PROYECTO
## Dashboard de disponibilidad general de Rappi con chatbot semántico

**Tecnologías principales:** Python, Flask, PostgreSQL, HTML, CSS, JavaScript y una API de inteligencia artificial.

**Plataforma de despliegue:** Render.

**Objetivo:** Construir una aplicación web que permita analizar datos históricos de disponibilidad general de tiendas en Rappi, visualizar patrones y tendencias, realizar análisis estadísticos y consultar los datos mediante un chatbot conversacional.

---

# 1. CONTEXTO Y DESCRIPCIÓN DE LOS DATOS

## 1.1. Archivos de entrada

Se dispone de más de 100 archivos CSV. Todos tienen la misma estructura.

Los dos archivos de muestra analizados tienen:

- 367 columnas.
- 4 columnas de metadatos.
- 363 columnas con mediciones temporales.
- Una fila de datos por archivo.
- Un intervalo de medición de 10 segundos.
- Fechas y horas con zona horaria GMT-05:00, correspondiente a Colombia.

Las cuatro columnas iniciales son:

| Columna original | Descripción |
|---|---|
| Plot name | Nombre de la serie o gráfico |
| metric (sf_metric) | Nombre de la métrica |
| Value Prefix | Prefijo del valor |
| Value Suffix | Sufijo del valor |

En los archivos de muestra aparecen los valores:

- Plot name: `NOW`
- metric: `synthetic_monitoring_visible_stores`
- Value Prefix: vacío.
- Value Suffix: vacío.

Las siguientes 363 columnas contienen fechas y horas como encabezados y valores numéricos en sus respectivas celdas.

## 1.2. Interpretación de los datos

Los CSV contienen información de una métrica general, no el estado individual de cada tienda.

No existen identificadores individuales de tiendas ni registros explícitos de estado online/offline por tienda.

Por tanto:

- No intentar identificar tiendas individuales.
- No calcular porcentajes de disponibilidad sin conocer el denominador y el significado de la métrica.
- No etiquetar una variación de valores como una caída de tiendas sin una regla que lo justifique.

La aplicación debe mostrar inicialmente los datos como una serie temporal de la métrica `synthetic_monitoring_visible_stores`.

Se debe confirmar la unidad y significado exacto de esta métrica antes de asignarle etiquetas de negocio como número de tiendas disponibles o porcentaje de disponibilidad.

---

# 2. ARQUITECTURA GENERAL

Se utilizará una arquitectura de monolito modular con Flask.

No se necesitan microservicios ni separar inicialmente el chatbot, dashboard y procesamiento de datos en aplicaciones independientes.

La misma aplicación Flask administrará las rutas web, API, análisis de datos y servicios del chatbot.

## 2.1. Diagrama de arquitectura

```text
                  USUARIO
                     |
                     v
             FRONTEND WEB
          HTML + CSS + JavaScript
                     |
          +----------+-----------+
          |                      |
          v                      v
       DASHBOARD              CHATBOT
          |                      |
          v                      v
       API FLASK          CHAT ORCHESTRATOR
          |                      |
          v                      v
    ANALYTICS SERVICE       LLM PROVIDER
          |                      |
          v                      v
     DATA REPOSITORY <---- TOOL CALLING
          |
          v
      POSTGRESQL
       (Render)
          ^
          |
     PYTHON ETL
          ^
          |
       MÁS DE
      100 CSV
```

## 2.2. Capas de la aplicación

**Presentación (Frontend)**

Responsable de mostrar el dashboard, gráficos, filtros, tablas y chatbot.

Tecnologías:
- HTML5.
- CSS3.
- JavaScript.
- Bootstrap 5 o CSS propio.
- Apache ECharts para visualizaciones.

**Aplicación (Backend Flask)**

Responsable de recibir solicitudes, validar parámetros, coordinar consultas y entregar resultados al frontend.

Tecnologías:
- Flask.
- Flask Blueprints.
- Flask-SQLAlchemy.
- SQLAlchemy 2.x.
- Psycopg 3.

**Capa de servicios**

Contendrá la lógica de negocio:

- AnalyticsService.
- DataImportService.
- ForecastService.
- AnomalyService.
- ChatbotService.

**Capa de acceso a datos**

Contendrá las consultas a PostgreSQL.

Los servicios no deben implementar SQL directamente en los controladores Flask. Deben utilizar repositorios que centralicen el acceso a los datos.

**Capa de almacenamiento**

PostgreSQL alojado en Render.

---

# 3. ESTRUCTURA DEFINITIVA DE LA BASE DE DATOS

Se utilizará una sola tabla principal de datos.

No crear tablas de tiendas ni tablas de archivos CSV.

## 3.1. Tabla: availability_data

Esta tabla almacenará todas las observaciones extraídas de todos los CSV.

Cada fila representará una medición de una métrica en un instante determinado.

### Columnas

| Campo | Tipo | Obligatorio | Descripción |
|---|---|---|---|
| id | BIGINT IDENTITY | Sí | Identificador único |
| plot_name | TEXT | Sí | Nombre del gráfico |
| metric_name | TEXT | Sí | Nombre de la métrica |
| observed_at | TIMESTAMPTZ | Sí | Fecha y hora de la medición |
| value | NUMERIC(20,6) | Sí | Valor de la medición |
| value_prefix | TEXT | No | Prefijo original |
| value_suffix | TEXT | No | Sufijo original |
| source_file | TEXT | Sí | Nombre del CSV de origen |
| imported_at | TIMESTAMPTZ | Sí | Fecha de importación |

### SQL de creación

```sql
CREATE TABLE IF NOT EXISTS availability_data (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,

    plot_name TEXT NOT NULL,

    metric_name TEXT NOT NULL,

    observed_at TIMESTAMPTZ NOT NULL,

    value NUMERIC(20,6) NOT NULL,

    value_prefix TEXT,

    value_suffix TEXT,

    source_file TEXT NOT NULL,

    imported_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_availability_series_time
        UNIQUE (plot_name, metric_name, observed_at)
);

CREATE INDEX IF NOT EXISTS idx_availability_metric_time
ON availability_data (metric_name, observed_at DESC);

CREATE INDEX IF NOT EXISTS idx_availability_observed_at
ON availability_data (observed_at);
```

### Decisiones importantes

1. `observed_at` debe utilizar `TIMESTAMPTZ` para mantener correctamente la zona horaria.
2. `value` debe ser numérico, nunca texto.
3. `source_file` permite rastrear el CSV del que proviene cada observación sin crear otra tabla.
4. La restricción UNIQUE evita duplicar observaciones de una misma serie en un mismo instante.
5. La columna `imported_at` permite distinguir cuándo se registró el dato en PostgreSQL y cuándo ocurrió realmente la medición.

La restricción UNIQUE requiere una gestión de conflictos: si dos CSV contienen la misma combinación de serie y fecha con valores diferentes, el importador debe reportarlo y no sobrescribir silenciosamente el dato.

Esta tabla será la única tabla de negocio necesaria para el MVP. Las tablas técnicas de migraciones que pueda generar Alembic no representan entidades de datos adicionales.

---

# 4. PIPELINE ETL: MIGRACIÓN AUTOMÁTICA DE LOS CSV

Se debe desarrollar un script Python independiente para leer todos los CSV y migrarlos a PostgreSQL.

Archivo principal:

`scripts/import_csv.py`

## 4.1. Objetivos del script

El script deberá:

1. Detectar automáticamente todos los archivos `.csv` de una carpeta.
2. Leer cada archivo.
3. Validar que tenga la estructura esperada.
4. Identificar las cuatro columnas de metadatos.
5. Interpretar las columnas restantes como fechas y horas.
6. Transformar la estructura horizontal en una estructura vertical.
7. Validar los valores numéricos.
8. Conectarse a la base de datos PostgreSQL de Render.
9. Insertar las observaciones en `availability_data`.
10. Detectar registros repetidos y conflictos.
11. Generar un reporte de importación.

## 4.2. Transformación de los datos

Estructura original:

```text
Plot name | metric | Value Prefix | Value Suffix |
06:59:40 | 06:59:50 | 07:00:00 | ...
NOW      | metric  |             |             |
```

Estructura resultante:

```text
plot_name | metric_name | observed_at | value
NOW       | metric      | 06:59:40   | 18647
NOW       | metric      | 06:59:50   | 18846
NOW       | metric      | 07:00:00   | 18751
```

La transformación se conoce como UNPIVOT o MELT.

Se recomienda utilizar Pandas para facilitar esta transformación.

## 4.3. Tratamiento de fechas

Los encabezados contienen fechas con un formato similar a:

`Sun Feb 08 2026 12:59:40 GMT-0500 (hora estándar de Colombia)`

El script debe:

- Extraer la fecha y hora del encabezado.
- Eliminar el texto descriptivo entre paréntesis sin eliminar el offset.
- Convertir el valor a un objeto datetime con zona horaria.
- Almacenar el resultado en PostgreSQL como `TIMESTAMPTZ`.
- Mostrar las fechas al usuario en la zona `America/Bogota`.

Nunca se deben interpretar las fechas como UTC por defecto ni eliminar su información de zona horaria.

## 4.4. Tratamiento de duplicados

La carga debe ser idempotente: ejecutar el script varias veces no debe duplicar las mediciones.

Reglas:

- Si una observación ya existe con el mismo valor, omitirla.
- Si una observación ya existe con un valor diferente, generar un conflicto.
- No actualizar valores existentes automáticamente.
- No eliminar registros existentes.
- Registrar el nombre del archivo problemático y la fecha de la observación.

Se recomienda utilizar transacciones por archivo y una tabla temporal de staging cuando sea necesario comparar los registros entrantes con los existentes.

No se debe crear una tabla permanente de archivos ni de staging.

## 4.5. Conexión a PostgreSQL de Render

El script utilizará SQLAlchemy y Psycopg 3.

La conexión se configurará mediante una variable de entorno:

`DATABASE_URL`

Ejemplo de configuración:

```python
import os
from sqlalchemy import create_engine

database_url = os.environ["DATABASE_URL"]

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    pool_size=3,
    max_overflow=2,
    pool_recycle=300
)
```

En Render se utilizará la URL interna de PostgreSQL si la aplicación se encuentra en la misma región.

Para ejecutar el script desde un equipo local se utilizará la URL externa de la base de datos.

No almacenar credenciales directamente en el código.

## 4.6. Ejecución del script

Se debe permitir ejecutar:

```bash
python scripts/import_csv.py \
    --input-dir ./data/csv \
    --dry-run
```

Para realizar la importación definitiva:

```bash
python scripts/import_csv.py \
    --input-dir ./data/csv
```

El script debe aceptar como mínimo:

- `--input-dir`: carpeta de entrada.
- `--dry-run`: valida sin insertar.
- `--recursive`: busca archivos en subcarpetas.
- `--report`: define la ubicación del reporte.

## 4.7. Reporte de importación

Generar un archivo `import_report.csv` con:

- Nombre del archivo.
- Filas originales.
- Observaciones generadas.
- Observaciones insertadas.
- Observaciones repetidas omitidas.
- Errores de formato.
- Conflictos.
- Estado de importación.

La importación debe mostrar un resumen final por consola.

## 4.8. Volumen esperado

Si los 100 archivos tuvieran 363 mediciones cada uno:

100 × 363 = 36.300 observaciones.

Es un volumen pequeño para PostgreSQL.

No se requiere inicialmente TimescaleDB, procesamiento distribuido ni infraestructura de Big Data.

---

# 5. DASHBOARD DE VISUALIZACIÓN

El dashboard será la pantalla principal de la aplicación.

Debe presentar una visión histórica y analítica de la métrica disponible.

## 5.1. Librerías de visualización

### Recomendación principal: Apache ECharts

Utilizar Apache ECharts como librería principal de gráficos JavaScript.

Ventajas:

- Gráficos de líneas y áreas.
- Gráficos de barras.
- Histogramas.
- Heatmaps.
- Zoom sobre periodos específicos.
- Tooltips interactivos.
- Selección de rangos.
- Visualización de series temporales.
- Renderizado mediante Canvas.

Es especialmente adecuado para un dashboard que pueda crecer y que incluya distintos tipos de visualizaciones.

### Alternativas

| Librería | Ventajas | Desventajas | Uso recomendado |
|---|---|---|---|
| Apache ECharts | Muchas visualizaciones e interacciones | Más opciones que aprender | Recomendada para este proyecto |
| Chart.js | Sencilla, ligera y fácil de implementar | Menos opciones avanzadas de fábrica | Dashboard básico |
| Plotly.js | Muy buena interacción y exploración científica | Puede resultar más pesada | Análisis exploratorio avanzado |
| D3.js | Personalización completa | Mayor complejidad | Visualizaciones muy específicas |

No utilizar las cuatro simultáneamente. Elegir una librería principal y mantener una implementación consistente.

Para las tablas se puede utilizar Tabulator, que permite ordenar, filtrar, paginar y exportar registros.

## 5.2. Organización de la interfaz

La interfaz tendrá:

**Encabezado**
- Nombre del proyecto.
- Última actualización.
- Indicador de conexión a los datos.

**Barra de filtros**
- Fecha inicial.
- Fecha final.
- Métrica.
- Agrupación temporal.
- Botón para aplicar filtros.
- Botón para restablecer filtros.

**Tarjetas KPI**
- Último valor registrado.
- Promedio del periodo.
- Valor máximo.
- Valor mínimo.
- Variación absoluta.
- Variación porcentual.
- Número de observaciones.

**Zona de gráficos**
- Evolución temporal.
- Comportamiento horario.
- Comparación de periodos.
- Distribución de valores.
- Detección de anomalías.

**Zona de tabla**
- Fecha y hora.
- Métrica.
- Valor.
- Archivo de origen.

## 5.3. Visualizaciones que se deben implementar

### A. Serie temporal principal

Gráfico de línea que muestre la evolución del valor de la métrica.

Características:
- Eje X: fecha y hora.
- Eje Y: valor registrado.
- Tooltips con la fecha exacta.
- Zoom temporal.
- Filtro por periodo.
- Posibilidad de seleccionar intervalos.

Debe ser el gráfico principal del dashboard.

### B. Comportamiento por hora del día

Gráfico de líneas o barras que agrupe los registros según la hora del día.

Ejemplo:

| Hora | Promedio |
|---|---:|
| 06:00 | Resultado calculado |
| 07:00 | Resultado calculado |
| 08:00 | Resultado calculado |
| 09:00 | Resultado calculado |

Permite identificar horarios con valores históricamente altos o bajos.

La consulta debe considerar la zona horaria `America/Bogota`.

### C. Heatmap de comportamiento temporal

Implementar un mapa de calor con:

- Eje X: horas del día.
- Eje Y: fechas.
- Color: promedio de la métrica dentro del intervalo.

Permite detectar patrones diarios, diferencias entre fechas y horarios atípicos.

### D. Comparación diaria

Gráfico de barras con:

- Promedio diario.
- Mínimo diario.
- Máximo diario.

También se puede incorporar una comparación entre días de la semana.

### E. Distribución de valores

Implementar un histograma para analizar:

- Frecuencia de valores.
- Concentración de mediciones.
- Dispersión.
- Valores extremos.

Opcionalmente, añadir boxplots para comparar distribuciones por hora o día.

### F. Tabla histórica

Tabla paginada con las observaciones originales.

Debe incorporar:
- Búsqueda.
- Ordenamiento.
- Filtros.
- Paginación.
- Exportación CSV.

### G. Anomalías

Visualizar puntos que presenten comportamientos significativamente diferentes a los patrones históricos.

Las anomalías deben identificarse estadísticamente y no simplemente por cualquier disminución del valor.

---

# 6. INDICADORES Y ANÁLISIS ESTADÍSTICO

El backend debe implementar un módulo de análisis independiente de la interfaz.

Archivo:

`app/services/analytics_service.py`

Funciones iniciales:

- Obtener último valor.
- Calcular promedio.
- Calcular mediana.
- Calcular mínimo y máximo.
- Calcular desviación estándar.
- Calcular variación absoluta y porcentual.
- Agrupar por hora.
- Agrupar por día.
- Comparar periodos.
- Calcular percentiles.
- Calcular frecuencia de anomalías.
- Analizar valores faltantes.

La variación porcentual debe protegerse contra divisiones por cero.

## 6.1. Indicadores de disponibilidad

No calcular inicialmente:

- Porcentaje de tiendas online.
- Porcentaje de tiendas offline.
- Cantidad de tiendas individuales desconectadas.
- Tiempo offline de una tienda específica.

Estos indicadores requieren datos que actualmente no existen en los CSV.

Los indicadores deben representar fielmente la métrica agregada disponible.

---

# 7. DETECCIÓN DE ANOMALÍAS Y PRONÓSTICOS

Incorporar capacidades estadísticas y predictivas en una segunda etapa.

Archivo:

`app/services/forecast_service.py`

Archivo:

`app/services/anomaly_service.py`

## 7.1. Detección de anomalías

-

## 7.2. Pronóstico de valores futuros

El sistema podrá estimar la evolución futura de la métrica.

Ejemplos:

- Pronóstico para las próximas 24 horas.
- Pronóstico para los próximos 3 días.
- Pronóstico para los próximos 7 días.

Métodos candidatos:

| Método | Aplicación |
|---|---|
| Seasonal Naive | Línea base estacional |
| Exponential Smoothing / ETS | Tendencias y estacionalidad |
| SARIMA / SARIMAX | Dependencia temporal y patrones estacionales |
| Regresión con variables temporales | Patrones de hora y día de semana |

Se recomienda implementar primero un modelo baseline y comparar su rendimiento antes de incorporar métodos más complejos.

Librerías candidatas:
- Statsmodels.
- Scikit-learn para evaluaciones y modelos complementarios.

No introducir Prophet u otros modelos más pesados sin una necesidad demostrada.

## 7.3. Requisitos antes de habilitar pronósticos

Primero se debe analizar la cobertura real de los datos.

No basta con tener más de 100 archivos: se necesita saber cuántos días están representados y qué tan continuas son las mediciones.

Se debe:

1. Unificar las series temporales.
2. Identificar huecos temporales.
3. Identificar periodos superpuestos.
4. Estudiar la frecuencia de observación.
5. Agrupar la señal a una frecuencia adecuada, por ejemplo, 5, 15 o 60 minutos.
6. Identificar patrones diarios y semanales.
7. Evaluar si existe suficiente historia para modelar esos patrones.

Como referencia de diseño, buscar varias semanas de cobertura distribuida y suficiente repetición de los ciclos antes de desarrollar pronósticos semanales.

Los periodos sin datos no deben rellenarse automáticamente con cero.

## 7.4. Probabilidades

Se pueden calcular probabilidades de que el valor futuro supere o caiga por debajo de un umbral definido.

Ejemplos:

- Probabilidad de que el indicador sea inferior a un umbral.
- Probabilidad de que la métrica crezca durante determinadas horas.
- Probabilidad de que se produzca una desviación respecto al patrón habitual.

Para ello se necesitan modelos con distribuciones predictivas o intervalos de predicción calibrados.

No se debe mostrar una probabilidad de que una tienda esté online u offline, porque no existen observaciones individuales de esos estados.

---

# 8. CHATBOT SEMÁNTICO CON IA

El chatbot será una de las funcionalidades principales.

Debe responder preguntas en lenguaje natural utilizando los datos reales almacenados en PostgreSQL.

No debe responder basándose exclusivamente en su conocimiento general ni inventar resultados.

## 8.1. Arquitectura del chatbot

```text
USUARIO
   |
   v
CHATBOT FRONTEND
   |
   v
FLASK CHAT API
   |
   v
CHATBOT SERVICE
   |
   v
LLM / MODELO IA
   |
   | Interpreta la pregunta
   | Selecciona una herramienta
   v
TOOLS / FUNCIONES ANALÍTICAS
   |
   v
ANALYTICS SERVICE
   |
   v
POSTGRESQL
   |
   v
RESULTADO ESTRUCTURADO
   |
   v
LLM GENERA EXPLICACIÓN
   |
   v
RESPUESTA AL USUARIO
```

## 8.2. Estrategia: SQL + Tool Calling

La estrategia recomendada es utilizar llamadas a herramientas del modelo de lenguaje.

El modelo interpreta la pregunta y decide qué función analítica debe ejecutar.

No se recomienda comenzar convirtiendo todos los valores numéricos en embeddings.

Los datos son estructurados y temporales; SQL es más apropiado para calcular promedios, tendencias, valores mínimos, máximos y comparaciones.

## 8.3. Herramientas del chatbot

Crear funciones que el modelo pueda invocar.

**get_data_summary**

Devuelve un resumen estadístico de un periodo.

**get_latest_value**

Obtiene el último valor registrado.

**get_timeseries**

Obtiene la evolución de la métrica en un intervalo.

**compare_periods**

Compara dos periodos.

**get_hourly_patterns**

Analiza el comportamiento por hora del día.

**get_daily_patterns**

Analiza el comportamiento por día.

**detect_anomalies**

Identifica registros anómalos utilizando los métodos disponibles.

**get_forecast**

Obtiene predicciones si el modelo ha sido validado y está disponible.

Estas herramientas deben ser funciones Python implementadas en el backend.

## 8.4. Ejemplos de preguntas

El chatbot debe poder interpretar preguntas como:

- ¿Cuál fue el promedio del indicador durante febrero?
- ¿En qué horario se presentan los valores más bajos?
- ¿Cuál fue el valor máximo registrado?
- ¿Cómo se comportó la métrica durante la última semana disponible?
- ¿Qué diferencias existen entre el comportamiento de lunes y viernes?
- ¿Cuáles fueron los días con mayor variabilidad?
- ¿Se identificaron anomalías?
- ¿Qué comportamiento se pronostica para mañana?

Las respuestas deben incorporar fechas, valores, periodos y unidades cuando estén definidas.

## 8.5. Contexto compartido con el dashboard

El chatbot debe poder utilizar los filtros seleccionados en el dashboard.

Por ejemplo, si el usuario selecciona del 1 al 15 de febrero, puede preguntar:

"¿Cuál fue el comportamiento promedio durante este periodo?"

El chatbot debe recibir ese contexto y utilizarlo cuando el usuario no especifique otra fecha.

También debe poder responder preguntas que requieran ampliar el periodo seleccionado.

## 8.6. Seguridad y confiabilidad del chatbot

No permitir que el LLM ejecute SQL arbitrario directamente.

Las llamadas deben utilizar herramientas controladas y consultas parametrizadas.

Crear un usuario de PostgreSQL de solo lectura para las consultas del chatbot.

El chatbot ÚNICAMENTE debe responder preguntas de los datos.

Establecer:

- Límites de resultados.
- Rangos máximos de consulta.
- Timeout de consultas.
- Validación de parámetros.
- Lista permitida de herramientas.
- Registro de errores.
- Manejo de preguntas sin datos suficientes.

El modelo no debe enviar grandes cantidades de filas a su contexto. Debe recibir resultados agregados y únicamente los registros necesarios para responder.

## 8.7. Uso de embeddings

No implementar embeddings en la primera versión.

Podrían ser útiles posteriormente para buscar documentación, definiciones de métricas o manuales internos.

Si se incorporan documentos, se puede evaluar pgvector en PostgreSQL.

Para las consultas numéricas e históricas se debe mantener SQL como fuente principal de verdad.

## 8.8. Independencia del proveedor de IA

Diseñar una interfaz `LLMProvider` que permita cambiar el proveedor o modelo sin modificar la lógica analítica.

La clave API y modelo se configurarán con variables de entorno.

El proveedor definitivo de IA queda pendiente de selección.

El servicio de IA es independiente de Render y puede tener un costo propio, aunque el backend y la base de datos utilicen planes gratuitos.

---

# 9. API FLASK

Crear endpoints REST para que el frontend obtenga los datos.

## Dashboard

| Endpoint | Función |
|---|---|
| GET /api/summary | Indicadores principales |
| GET /api/timeseries | Serie temporal |
| GET /api/hourly-patterns | Comportamiento horario |
| GET /api/daily-patterns | Comportamiento diario |
| GET /api/distribution | Distribución estadística |
| GET /api/anomalies | Anomalías |
| GET /api/records | Tabla histórica paginada |
| GET /api/forecast | Pronósticos |

## Chatbot

| Endpoint | Función |
|---|---|
| POST /api/chat | Procesar una pregunta |
| GET /api/chat/health | Verificar disponibilidad del servicio |

## Reglas de los endpoints

- Respuestas en JSON.
- Parámetros validados.
- Manejo uniforme de errores.
- Consultas parametrizadas.
- Paginación para tablas.
- Filtros de fechas.
- Zona horaria consistente.
- Límites de resultados.

---

# 10. ESTRUCTURA DE CARPETAS DEL PROYECTO

Se debe utilizar una organización modular.

```text
rappi-availability-dashboard/
│
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── extensions.py
│   │
│   ├── models/
│   │   └── availability.py
│   │
│   ├── repositories/
│   │   └── availability_repository.py
│   │
│   ├── services/
│   │   ├── analytics_service.py
│   │   ├── anomaly_service.py
│   │   ├── forecast_service.py
│   │   ├── chatbot_service.py
│   │   ├── llm_provider.py
│   │   └── data_import_service.py
│   │
│   ├── blueprints/
│   │   ├── dashboard/
│   │   │   └── routes.py
│   │   │
│   │   ├── api/
│   │   │   └── routes.py
│   │   │
│   │   └── chatbot/
│   │       └── routes.py
│   │
│   ├── templates/
│   │   ├── base.html
│   │   ├── dashboard.html
│   │   └── chatbot.html
│   │
│   └── static/
│       ├── css/
│       │   └── style.css
│       │
│       ├── js/
│       │   ├── dashboard.js
│       │   ├── charts.js
│       │   └── chatbot.js
│       │
│       └── assets/
│
├── scripts/
│   └── import_csv.py
│
├── migrations/
│
├── tests/
│   ├── test_import.py
│   ├── test_analytics.py
│   ├── test_api.py
│   └── test_chatbot.py
│
├── data/
│   └── csv/
│
├── .env.example
├── .gitignore
├── requirements.txt
├── render.yaml
├── wsgi.py
└── README.md
```

La carpeta `data/csv` es para desarrollo e importación local. No se debe depender del almacenamiento local de Render para conservar estos archivos.

---

# 11. LIBRERÍAS Y DEPENDENCIAS

## Backend

| Librería | Uso |
|---|---|
| Flask | Framework web |
| Flask-SQLAlchemy | Integración ORM |
| SQLAlchemy | Consultas a PostgreSQL |
| psycopg | Driver PostgreSQL |
| Flask-Migrate | Migraciones de esquema |
| Pandas | Transformación y análisis de CSV |
| python-dateutil | Interpretación de fechas |
| python-dotenv | Variables de entorno local |
| Gunicorn | Servidor de producción |

## Análisis estadístico

| Librería | Uso |
|---|---|
| NumPy | Operaciones numéricas |
| SciPy | Métodos estadísticos |
| Statsmodels | Modelos de series temporales |
| Scikit-learn | Evaluación y modelos complementarios |

No es obligatorio incorporar todas las librerías estadísticas desde el inicio. Se añadirán cuando se implemente cada funcionalidad.

## Frontend

| Librería | Uso |
|---|---|
| Bootstrap 5 | Diseño adaptable |
| Apache ECharts | Gráficos |
| Tabulator | Tablas |
| JavaScript Fetch API | Comunicación con Flask |

## Inteligencia artificial

Seleccionar un SDK oficial del proveedor elegido y encapsularlo detrás de `LLMProvider`.

No acoplar la lógica de consultas SQL a un proveedor específico.

---

# 12. DESPLIEGUE EN RENDER

Se utilizará un único Web Service de Python/Flask y una instancia PostgreSQL de Render.

## 12.1. Base de datos

Crear una base de datos PostgreSQL en Render.

Obtener las credenciales de conexión y configurar `DATABASE_URL`.

Utilizar:

- URL interna desde la aplicación alojada en Render.
- URL externa desde el equipo local para la carga inicial.

La aplicación y PostgreSQL deben ubicarse en la misma región siempre que sea posible.

## 12.2. Web Service

Configurar el proyecto desde un repositorio Git.

Comando de construcción:

```bash
pip install -r requirements.txt
```

Comando de inicio:

```bash
gunicorn wsgi:app --bind 0.0.0.0:$PORT
```

El proyecto debe exponer una aplicación WSGI compatible con Gunicorn.

## 12.3. Variables de entorno

Configurar desde el panel de Render:

```text
DATABASE_URL=
FLASK_SECRET_KEY=
LLM_API_KEY=
LLM_MODEL=
```

No subir el archivo `.env` ni claves secretas al repositorio.

El sistema debe poder funcionar sin el chatbot cuando no esté configurada la API de IA, mostrando un mensaje claro de indisponibilidad del asistente.

## 12.4. Base de datos gratuita

El despliegue gratuito debe considerarse un entorno de prototipo o demostración.

Implementar exportaciones periódicas de seguridad de PostgreSQL mediante `pg_dump` y conservarlas fuera del servicio.

No asumir que Render gratuito ofrece persistencia permanente de la base de datos.

---

# 13. SEGURIDAD Y CALIDAD

La implementación debe incorporar:

- Variables de entorno para credenciales.
- Consultas SQL parametrizadas.
- Validación de entradas.
- Usuario de base de datos de solo lectura para consultas analíticas.
- Manejo de errores.
- Logs de importación y aplicación.
- Límites de consultas.
- Protección de endpoints sensibles.
- Autenticación para el dashboard si se publica información no pública.
- Protección CSRF en formularios cuando corresponda.
- No exponer credenciales ni respuestas internas del proveedor de IA.

No permitir que una solicitud del chatbot modifique, inserte o elimine registros en `availability_data`.

---

# 14. PLAN DE IMPLEMENTACIÓN POR FASES

## Fase 1. Auditoría de los datos

Objetivo: conocer completamente el conjunto de archivos.
Los datos están dentro de la carpeta: C:\Users\johan\Downloads\datos
Son varios csv cada uno registrando los datos de disponibilidad general de tiendas

Tareas:

1. Leer todos los CSV.
2. Verificar que todos tengan la estructura esperada.
3. Identificar nombres de métricas.
4. Identificar fechas iniciales y finales.
5. Detectar huecos temporales.
6. Detectar periodos superpuestos.
7. Revisar duplicados.
8. Analizar valores mínimos, máximos y escalas.
9. Elaborar un reporte de calidad.

Entregable: reporte de auditoría y modelo de datos definitivo.

## Fase 2. PostgreSQL y ETL

Objetivo: centralizar los datos.

Tareas:

1. Crear la base de datos en Render.
2. Crear `availability_data`.
3. Configurar la conexión SQLAlchemy.
4. Desarrollar `import_csv.py`.
5. Implementar validaciones.
6. Implementar transformación UNPIVOT.
7. Implementar control de duplicados.
8. Implementar importación por lotes.
9. Ejecutar la migración completa.
10. Verificar cantidades importadas.

Entregable: base de datos poblada y script ETL reutilizable.

## Fase 3. Backend y consultas analíticas

Objetivo: ofrecer información al frontend.

Tareas:

1. Crear la aplicación Flask.
2. Configurar App Factory y Blueprints.
3. Implementar modelos.
4. Implementar repositorios.
5. Implementar servicios analíticos.
6. Desarrollar endpoints REST.
7. Validar filtros.
8. Añadir manejo de errores.

Entregable: API funcional conectada a PostgreSQL.

## Fase 4. Dashboard

Objetivo: construir la interfaz visual.

Tareas:

1. Diseñar el layout.
2. Implementar tarjetas KPI.
3. Implementar gráfico temporal.
4. Implementar comportamiento horario.
5. Implementar heatmap.
6. Implementar comparación diaria.
7. Implementar distribución de valores.
8. Implementar tabla paginada.
9. Conectar filtros con los endpoints.
10. Validar diseño responsive.

Entregable: dashboard funcional.

## Fase 5. Chatbot IA

Objetivo: permitir consultas conversacionales.

Tareas:

1. Seleccionar proveedor de IA.
2. Crear interfaz LLMProvider.
3. Implementar ChatbotService.
4. Crear las herramientas analíticas.
5. Implementar Tool Calling.
6. Integrar el chatbot con PostgreSQL mediante los repositorios.
7. Compartir filtros del dashboard.
8. Implementar controles de seguridad.
9. Validar preguntas y respuestas.

Entregable: chatbot integrado con los datos reales.

## Fase 6. Anomalías y predicciones

Objetivo: añadir capacidades estadísticas avanzadas.

Tareas:

1. Revisar la cobertura histórica.
2. Agregar la serie a una frecuencia adecuada.
3. Evaluar estacionalidad.
4. Implementar método baseline.
5. Implementar detección de anomalías.
6. Evaluar modelos de pronóstico.
7. Medir precisión mediante validación temporal.
8. Incorporar intervalos de predicción.
9. Mostrar resultados en el dashboard.
10. Integrar herramientas predictivas al chatbot.

Entregable: módulo de analítica avanzada.

## Fase 7. Despliegue y pruebas finales

Objetivo: publicar el proyecto.

Tareas:

1. Configurar Render.
2. Configurar variables de entorno.
3. Desplegar Flask.
4. Conectar PostgreSQL.
5. Ejecutar pruebas de integración.
6. Validar conexión del chatbot.
7. Revisar logs.
8. Implementar exportaciones de respaldo.
9. Documentar el proyecto.

Entregable: aplicación web accesible mediante una URL pública de Render.

---

# 15. CRITERIOS DE ACEPTACIÓN

El proyecto se considerará funcional cuando cumpla los siguientes requisitos.

## Datos

- [ ] Todos los CSV válidos pueden procesarse automáticamente.
- [ ] Las 363 columnas temporales de cada archivo se convierten en observaciones.
- [ ] Los timestamps conservan su zona horaria.
- [ ] Los valores se almacenan como datos numéricos.
- [ ] Los archivos repetidos no generan duplicados.
- [ ] Los conflictos se identifican y reportan.
- [ ] Los datos pueden consultarse desde PostgreSQL.

## Dashboard

- [ ] Se muestran los indicadores principales.
- [ ] Se muestra la serie temporal.
- [ ] Se puede filtrar por fecha.
- [ ] Se pueden visualizar patrones horarios.
- [ ] Se muestra el heatmap.
- [ ] Se pueden comparar periodos.
- [ ] Se muestra la tabla histórica.
- [ ] Los cálculos del frontend coinciden con las consultas del backend.

## Chatbot

- [ ] Responde preguntas sobre los datos reales.
- [ ] Puede calcular promedios, máximos y mínimos.
- [ ] Puede comparar periodos.
- [ ] Puede analizar patrones horarios.
- [ ] Reconoce cuando no existen datos suficientes.
- [ ] No inventa información.
- [ ] No ejecuta SQL arbitrario ni modifica la base de datos.
- [ ] Puede utilizar el contexto de los filtros del dashboard.

## Analítica avanzada

- [ ] Se detectan anomalías con un método definido.
- [ ] Se evalúan los pronósticos con datos históricos no utilizados para entrenar el modelo.
- [ ] Se presentan intervalos de predicción cuando corresponda.
- [ ] Las probabilidades se calculan a partir de un modelo evaluado y de umbrales definidos.
- [ ] No se presentan resultados de disponibilidad individual por tienda.

## Despliegue

- [ ] La aplicación funciona en Render.
- [ ] Flask se conecta a PostgreSQL.
- [ ] Las credenciales están protegidas.
- [ ] Los endpoints tienen manejo de errores.
- [ ] Existe un procedimiento para exportar los datos.
- [ ] La aplicación informa cuando la API de IA no está disponible.

---

# 16. DECISIONES TÉCNICAS QUE NO SE DEBEN CAMBIAR SIN JUSTIFICACIÓN

1. Utilizar Flask y Python como backend.
2. Utilizar PostgreSQL como almacenamiento central.
3. Mantener una sola tabla de negocio: `availability_data`.
4. No crear entidades de tiendas.
5. No crear una tabla permanente de archivos CSV.
6. Transformar los CSV de formato horizontal a vertical.
7. Conservar la zona horaria de los timestamps.
8. Utilizar Apache ECharts como librería principal de gráficos.
9. Utilizar SQL para los cálculos sobre los datos numéricos.
10. Utilizar Tool Calling para integrar el chatbot con las consultas analíticas.
11. Mantener la lógica analítica independiente del proveedor de IA.
12. No habilitar pronósticos hasta validar la cobertura y calidad histórica.
13. No confundir la métrica agregada con estados individuales online/offline.
14. Priorizar un monolito modular, sencillo de desplegar y mantener.

**Resultado final esperado:** una aplicación Flask desplegada en Render, con PostgreSQL como fuente única de datos, un dashboard interactivo para analizar el comportamiento histórico de la métrica de disponibilidad general y un chatbot de IA capaz de consultar, analizar y explicar los datos almacenados.
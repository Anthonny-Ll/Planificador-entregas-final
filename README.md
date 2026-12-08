# Planificador de entregas académicas

Proyecto de **Ingeniería Web (UDLA)** hecho con **FastAPI + React + SQLite**.

> Una agenda te dice cuándo vence algo. Esta aplicación te dice **qué hacer hoy**, **si vas a llegar a tiempo** y **cómo repartir tu esfuerzo para sacar la nota que quieres**.

El estudiante inscribe sus materias del período, carga las entregas del sílabo (con su peso dentro de cada progreso, sus horas estimadas y qué entrega necesita de otra), su horario de clases, las horas que puede estudiar y la **nota final que quiere sacar** en cada materia. Las fechas límite reales llegan **desde Brightspace** cuando el profesor activa cada tarea. Con todo eso, el sistema arma un **plan de estudio día por día** que da más importancia a las materias donde la meta está más en juego. Si el tiempo no alcanza para todo, protege lo que más pesa y avisa con anticipación qué queda **en riesgo** y cómo afecta eso a cada meta.

El administrador mantiene el catálogo académico: carreras, asignaturas con los pesos de sus 3 progresos, períodos y usuarios.

**Demo en línea:** https://planificador-core.onrender.com

| Rol | Correo | Contraseña |
|---|---|---|
| Administrador | `admin@udla.edu.ec` | la que se define en `ADMIN_PASSWORD` (en local: `Admin123*`) |
| Estudiante de prueba | `estudiante@udla.edu.ec` | `Estudiante123` |

El estudiante de prueba ya tiene 3 materias con su sílabo, notas del Progreso 1, requisitos entre entregas, horario y disponibilidad. Las fechas se calculan **a partir del día de hoy**, así que la demo siempre tiene entregas próximas. También se puede crear una cuenta nueva desde **Regístrate**.

---

## El core en 5 pasos

| # | Qué hace | Dónde está |
|---|---|---|
| 1 | **Notas y meta.** Cuánto vale cada entrega en la nota final, la nota acumulada, la máxima posible y cuánto necesitas en lo que falta para llegar a tu meta. | `services/notas.py` |
| 2 | **Importancia.** El mismo taller pesa más en el plan si es de una materia con más créditos o donde tu meta está más en juego. | `services/importancia.py` |
| 3 | **Dependencias.** "El video requiere el despliegue". Se rechazan los ciclos (DFS) y se calcula la ruta crítica (Kahn). Una entrega con requisitos pendientes está bloqueada. | `services/grafo.py` |
| 4 | **Huecos libres.** Disponibilidad menos clases, día por día. | `services/intervalos.py` |
| 5 | **Plan.** Reparte las horas en bloques de 30 min, primero lo que vence antes; si no alcanza, posterga lo que menos aporta por hora y avisa. | `services/planificador.py` |
| + | **Brightspace.** Lee el calendario `.ics`, vincula cada tarea con la del sílabo y reemplaza la fecha estimada por la real. | `services/brightspace.py` |

Todo lo de `services/` son **funciones puras**: no usan la base de datos ni FastAPI, reciben datos y devuelven resultados. Por eso se prueban directamente con pytest. El plan y las notas **no se guardan**: se calculan cada vez que se piden.

### 1. Notas y meta (`services/notas.py`)

`peso_final` de una entrega (lo que vale en la nota final) = `peso × peso del progreso / 100`. Ejemplo: 60 % del Progreso 2, que vale 35 % → **21 %** de la nota final.

| Cálculo | Fórmula |
|---|---|
| Nota acumulada | `Σ nota × peso_final / 100` de las entregas con nota |
| Por calificar | `100 − Σ peso_final` de las entregas con nota (incluye lo que aún no se cargó del sílabo) |
| Máxima posible | `acumulada + escala × por_calificar / 100` |
| Nota necesaria | `(meta − acumulada) / (por_calificar / 100)` |

Estado de la meta: **asegurada**, **alcanzable** o **inalcanzable**. Si ya no queda nada por calificar, no se divide entre cero.

### 2. Importancia (`services/importancia.py`)

```
exigencia(materia)   = nota_necesaria / escala            (entre 0 y 1)
factor_meta(materia) = 0,5 + exigencia                    (entre 0,5 y 1,5)
peso_efectivo(e)     = peso_final(e) × créditos × factor_meta
```

Meta asegurada → 0,5 · meta exigente → hasta 1,5 · inalcanzable → 1,5 · sin meta → 1.

### 3. Dependencias (`services/grafo.py`)

- **Evitar ciclos:** antes de grabar "X requiere Y" se hace un **DFS** desde Y. Si se llega a X, se rechaza con `409` (X → Y → … → X: ninguna se podría empezar).
- **Orden topológico (Kahn):** primero lo que no tiene requisitos; al terminar una, se libera a quienes la esperan.
- **Ruta crítica:** `fin_temprano(e) = max(fin_temprano de sus requisitos) + horas(e)`; la cadena que más horas suma se marca como **crítica**.
- **Bloqueo:** una entrega con requisitos sin entregar no puede pasar a `en_progreso` ni a `entregada`, ni recibir nota (`409`).

### 4. Huecos libres (`services/intervalos.py`)

Intervalos en minutos desde la medianoche. `libres(día) = disponibilidad(día) − clases(día)`. Ejemplo: disponible 16:00–23:00, clase 18:50–21:50 → libre 16:00–18:50 y 21:50–23:00.

### 5. Planificador (`services/planificador.py`)

1. **Fecha que se usa:** la fecha límite real si ya llegó de Brightspace; si no, la estimada del sílabo, y la entrega se marca como **provisional** (borde punteado en el plan). Un requisito hereda la fecha más temprana de lo que depende de él.
2. **Orden base:** Kahn con cola de prioridad (`heapq`): entre las que ya se pueden empezar, primero la que vence antes (*earliest deadline first*); si empatan, la de mayor peso efectivo.
3. **Asignación voraz:** cada entrega toma los primeros bloques de 30 min libres después de que terminan sus requisitos.
4. **Sobrecarga:** si una entrega terminaría después de su fecha, entre las ya planificadas que vencen hasta ese día se **posterga el grupo de menor valor por hora** (`Σ peso_efectivo / Σ horas`; el grupo es la entrega más todas las que dependen de ella) y se vuelve a planificar.
5. **En riesgo:** las postergadas usan el tiempo que sobra y se muestran con las **horas que les faltan** y el **motivo**.
6. **Impacto en la meta:** para cada materia, la nota máxima posible si se pierden las entregas en riesgo (`máxima − escala × Σ peso_final en riesgo / 100`) y si con eso la meta queda en peligro.

Es una heurística en la línea del algoritmo de Moore-Hodgson. Con pesos, el problema de minimizar el peso de lo atrasado es NP-difícil, así que el sistema da una buena respuesta, no siempre la óptima.

Decisiones fijadas: el día de la fecha límite cuenta como día de trabajo · unidad mínima de 30 min · horizonte de 60 días · `hoy` se puede pasar como parámetro (`?hoy=AAAA-MM-DD`) · las entregas con peso 0 se postergan primero · la fecha de hoy se calcula en hora de Quito (el servidor de Render está en UTC).

### Brightspace (`services/brightspace.py`)

El estudiante pega su enlace de **Calendario → Suscribirse**. El backend lo descarga con `httpx` y lo lee con `icalendar`:

| Dato del `.ics` | Cómo se usa |
|---|---|
| `UID` | Clave para no duplicar y para detectar cambios de fecha |
| URL en `DESCRIPTION` (`/calendar/871193/event/` o `?ou=871193`) | Código del curso → materia (la primera vez el estudiante elige a qué materia corresponde) |
| Sufijo del `SUMMARY` | **Vencimiento** → fecha límite · **Disponible** → la tarea se activó · **La disponibilidad finaliza** → se ignora |
| `DTSTART` en UTC | Se convierte a Quito: `20261020T045959Z` es el **19** de octubre a las 23:59 |
| "valorada en el 20% del Progreso 1" | Peso sugerido (el estudiante lo confirma) |

Cada tarea se compara con las entregas **no activadas** de esa materia (`difflib`). Si hay una coincidencia clara se vincula sola; si no, queda **por vincular** para que el estudiante elija la entrega, cree una nueva o la ignore. Solo se procesan las tareas desde el inicio del semestre (el archivo trae todo el historial desde 2019).

**El enlace funciona como contraseña:** se valida que sea de `*.brightspace.com` (`400` si no), se guarda en la BD, la API solo lo devuelve enmascarado (`…token=••••ab12`) y no aparece en ningún mensaje de error ni log. Para probar sin enlace hay **Importar un archivo .ics** (`POST /api/sincronizar/archivo`).

---

## Requisitos de la materia y dónde se cumplen

### 1. Validación en el backend de un dato sensible del core

**Dato sensible: los pesos de los 3 progresos de cada asignatura.** Con ellos se calcula cuánto vale cada entrega en la nota final, la nota que le falta al estudiante para llegar a su meta y la prioridad de cada tarea en el plan. Si se grabaran pesos que no suman 100, los cálculos de **todos** los estudiantes inscritos en esa asignatura saldrían mal.

Por eso la regla no se confía al JavaScript: el formulario solo muestra la suma como ayuda (no bloquea el envío) y quien decide es el backend, **antes de grabar**:

| Regla (al crear **y** al editar una asignatura) | Respuesta si falla |
|---|---|
| Hay exactamente 3 progresos; cada peso es > 0 y ≤ 100 | `422` |
| **Los 3 pesos suman exactamente 100** | `422` con la suma recibida |
| Código con formato `AAAA9999` (ej. `ISWZ3101`) | `422` |
| Código no repetido | `409` |
| Créditos entre 1 y 10; escala > 0 | `422` |
| La carrera elegida existe | `422` |
| Quien guarda tiene rol **admin** | `403` (sin sesión: `401`) |

- Reglas: [`backend/app/services/validaciones.py`](backend/app/services/validaciones.py) → `validar_pesos_progresos()` y `validar_asignatura()` (funciones puras).
- Dónde se aplican antes del `commit`: [`backend/app/controllers/admin_controller.py`](backend/app/controllers/admin_controller.py) → `_guardar_asignatura()`.
- Control de rol: [`backend/app/core/security.py`](backend/app/core/security.py) → `solo_admin()`.

Otras validaciones del core en el backend: la suma de los pesos de las entregas de un progreso no pasa de 100 (`422`); una dependencia que forma un ciclo (`409`); una entrega bloqueada no avanza (`409`); clases o ventanas de estudio que se cruzan u horas mal escritas (`422`); el enlace de Brightspace (`400`).

**Cómo comprobarlo sin el formulario** (saltándose el JavaScript):

1. Abrir `/docs` (Swagger), ejecutar `POST /api/auth/login` con el admin y copiar el `token`.
2. Botón **Authorize** → pegar el token.
3. `POST /api/admin/asignaturas` con:
   ```json
   { "carrera_id": 1, "codigo": "ISWZ4100", "nombre": "Proyecto Integrador",
     "creditos": 3, "escala": 10, "pesos": [30, 40, 40] }
   ```
4. Respuesta `422` y no se grabó nada:
   ```json
   { "detail": { "mensaje": "No se guardó la asignatura.",
                 "errores": ["Los pesos de los progresos deben sumar 100. Suma actual: 110."] } }
   ```

### 2. Referencias a otras tablas con dropdowns (en cascada)

Ningún formulario pide escribir una clave foránea:

| Formulario | Cascada / dropdown | Endpoint que llena la lista |
|---|---|---|
| **Inscribir materia** | Período → **Carrera → Asignatura** | `GET /api/catalogo/carreras/{carrera_id}/asignaturas` |
| **Nueva entrega** | **Materia inscrita → Progreso** (con cuánto peso ya está cargado) | `GET /api/inscripciones/{id}/progresos` |
| **Requisitos de una entrega** | Lista de mis otras entregas | `GET /api/entregas` |
| **Nueva clase** (Horario) | Materia inscrita | `GET /api/inscripciones` |
| **Asociar curso de Brightspace** | Materia inscrita | `GET /api/inscripciones` |
| **Vincular tarea de Brightspace** | Entregas no activadas de esa materia, o **Progreso** de esa materia para crear una nueva | `GET /api/sincronizar/pendientes` |
| **Nueva asignatura** (admin) | Carrera | `GET /api/admin/carreras` |

El backend también comprueba que lo recibido sea coherente (que el progreso sea de esa materia, que la entrega sea del estudiante, que la tarea de Brightspace sea del curso de esa materia), así que no se puede engañar enviando ids a mano.

### 3. Versionado en Git y despliegue

Repositorio con `.gitignore` (sin base de datos, `node_modules`, `dist` ni secretos) y despliegue en Render con [`render.yaml`](render.yaml).

---

## Modelo de datos (SQLite)

```
carreras (id, codigo U, nombre)
   └─< asignaturas (id, carrera_id FK, codigo U, nombre, creditos, escala)
          └─< progresos (id, asignatura_id FK, numero 1..3, peso)      ← suman 100
periodos (id, nombre U, fecha_inicio, fecha_fin, activo)
usuarios (id, nombre, correo U, password_hash, rol, activo, creado_en)

inscripciones (id, usuario_id FK, asignatura_id FK, periodo_id FK, color, nota_meta)
   └─< entregas (id, inscripcion_id FK, progreso_id FK, titulo, tipo, peso, horas_estimadas,
                 fecha_estimada, estado, fecha_limite, fecha_disponible, activada,
                 uid_brightspace, nota, horas_reales)
dependencias (entrega_id FK, requiere_id FK)                 PK compuesta — "X requiere Y"
bloques_clase (id, usuario_id FK, dia_semana, hora_inicio, hora_fin, inscripcion_id FK?)
disponibilidad (id, usuario_id FK, dia_semana, hora_inicio, hora_fin)

calendario_config (usuario_id PK/FK, calendario_url [secreto], inicio_semestre,
                   ultima_sincronizacion, ultimo_resumen)
cursos_brightspace (usuario_id, ou) PK, inscripcion_id FK?   ← sin materia = ignorado
eventos_sin_vincular (id, usuario_id FK, uid, curso_ou, titulo, fecha_limite,
                      fecha_disponible, descripcion, peso_sugerido, ignorado)
```

Las tablas nuevas las crea `create_all()` al arrancar; si tu `planificador.db` local es de una versión anterior, no se pierde nada.

## API

| Método y ruta | Rol | Qué hace |
|---|---|---|
| `POST /api/auth/login` · `POST /api/auth/registro` · `GET /api/auth/yo` | — | Sesión (el registro siempre crea estudiantes) |
| `GET/POST /api/admin/carreras`, `PUT/DELETE /api/admin/carreras/{id}` | admin | CRUD; `409` al borrar con asignaturas |
| `GET/POST /api/admin/asignaturas`, `PUT/DELETE /api/admin/asignaturas/{id}` | admin | CRUD con validación de pesos; `409` al borrar con inscritos |
| `GET/POST /api/admin/periodos`, `PUT/DELETE /api/admin/periodos/{id}` | admin | CRUD; un solo período activo |
| `GET /api/admin/usuarios`, `PATCH /api/admin/usuarios/{id}` | admin | Activar o desactivar cuentas |
| `GET /api/catalogo/periodos`, `/carreras`, `/carreras/{id}/asignaturas` | con sesión | Fuentes de los dropdowns |
| `GET/POST /api/inscripciones`, `DELETE /api/inscripciones/{id}` | estudiante | Inscribir materias |
| `GET /api/inscripciones/{id}/progresos` | estudiante | Progresos de la materia con peso cargado |
| `GET/POST /api/entregas`, `DELETE /api/entregas/{id}` | estudiante | Entregas con `peso_final`, `peso_efectivo`, `requisitos`, `bloqueada`, `critica` |
| `PATCH /api/entregas/{id}/estado` · `PATCH /api/entregas/{id}/nota` | estudiante | Estado y nota; `409` si está bloqueada |
| `POST /api/entregas/{id}/requisitos` · `DELETE /api/entregas/{id}/requisitos/{requiere_id}` | estudiante | Dependencias; `409` si forma un ciclo |
| `PUT /api/inscripciones/{id}/meta` · `GET /api/inscripciones/{id}/notas` · `GET /api/notas` | estudiante | Meta y resumen de notas |
| `GET/POST /api/horario`, `DELETE /api/horario/{id}` | estudiante | Clases; `422` si se cruzan o `fin <= inicio` |
| `GET/PUT /api/disponibilidad` | estudiante | Ventanas de estudio y huecos libres por día |
| `GET /api/planificador?hoy=AAAA-MM-DD&dias=60` | estudiante | **El plan**: bloques por día, en riesgo, provisionales, ruta crítica e impacto en metas |
| `GET/PUT /api/configuracion/calendario` | estudiante | Enlace de Brightspace (siempre enmascarado) e inicio del semestre |
| `POST /api/sincronizar` · `POST /api/sincronizar/archivo` | estudiante | Sincronizar desde el enlace (`502` si Brightspace no responde) o desde un `.ics` |
| `GET /api/sincronizar/pendientes` | estudiante | Cursos nuevos y tareas por vincular |
| `POST /api/sincronizar/cursos` · `POST /api/sincronizar/vincular` | estudiante | Asociar/ignorar un curso; vincular, crear o ignorar una tarea |

Documentación interactiva en `/docs`.

## Pantallas

1. **Plan** (inicio del estudiante): la semana con bloques de estudio por día, coloreados por materia; las provisionales con borde punteado y las en riesgo en rojo. Arriba, avisos y **metas en peligro**; abajo, el orden de trabajo con el motivo de cada riesgo. Se puede cambiar "Hoy" para simular otra fecha.
2. **Entregas:** carga del sílabo con insignias *no activada / Brightspace*, *bloqueada* y *crítica*, y el panel de **requisitos** de cada una.
3. **Notas:** por materia, los 3 progresos, la acumulada, la meta y la nota que necesitas.
4. **Materias:** inscripción con dropdowns en cascada.
5. **Horario:** clases y disponibilidad, con las horas libres que quedan cada día.
6. **Brightspace:** enlace, sincronizar o importar `.ics`, cursos nuevos y tareas por vincular.

## Tecnologías

- **Backend:** FastAPI, SQLAlchemy 2, SQLite en local y PostgreSQL (Neon) en Render, PyJWT, httpx, icalendar. Contraseñas con PBKDF2-SHA256 (con sal). Organizado en MVC: `models`, `controllers`, `schemas` y `services`.
- **Frontend:** React 18 + Vite + React Router. CSS con nombres BEM, Grid/Flexbox y media queries (funciona en celular).
- **Pruebas:** pytest — validaciones, notas, importancia, intervalos, grafo, planificador, Brightspace (con un `.ics` de datos inventados) y la API completa con una BD temporal.

## Estructura

```
backend/
  app/
    main.py                     arranque, CORS, rutas y servir el build de React
    core/                       config, database, security, migraciones
    models/                     catalogo, usuario, estudiante, planificacion, sincronizacion
    schemas.py                  forma del JSON (tipos)
    services/                   ← funciones puras
      validaciones.py           reglas de negocio
      notas.py                  acumulada, máxima posible, nota necesaria, impacto en la meta
      importancia.py            factor meta, peso efectivo, valor por hora
      intervalos.py             unir, restar y partir intervalos de tiempo
      grafo.py                  ciclos (DFS), orden topológico (Kahn), ruta crítica
      planificador.py           el plan de estudio
      brightspace.py            descarga y lectura del .ics, emparejar con el sílabo
    controllers/                auth, admin, estudiante, plan, sincronizacion (+ consultas compartidas)
    seed.py                     admin, catálogo y estudiante de prueba con un sílabo real
  tests/                        test_*.py y fixtures/feed_ejemplo.ics (datos inventados)
frontend/
  src/
    api.js · sesion.jsx · App.jsx
    pages/estudiante/           Plan, Entregas, Notas, Materias, Horario, Sincronizar
    pages/admin/                Asignaturas, Carreras, Periodos, Usuarios
    components/                 Layout, Campo, ErrorServidor
    estilos.css · planificador.css
render.yaml                     despliegue en Render
```

## Ejecutar en local

Necesitas Python 3.11 o superior y Node 18 o superior.

**Terminal 1 — backend**

```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows  (en Mac/Linux: source venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

La primera vez crea `backend/planificador.db` con el administrador, el catálogo, 2 períodos y el estudiante de prueba **con sus datos de demostración**. Para empezar de cero, borra ese archivo. Para no cargar los datos de demostración: `DEMO_DATOS=0`.

**Terminal 2 — frontend**

```bash
cd frontend
npm install
npm run dev
```

Abrir http://localhost:5173 (las llamadas a `/api` se reenvían al puerto 8000).

**Pruebas**

```bash
cd backend
pytest -v
```

## Despliegue en Render

1. Subir el repositorio a GitHub.
2. En Render: **New → Blueprint** y elegir el repositorio. Render lee `render.yaml`.
3. Cuando lo pida, escribir el valor de `ADMIN_PASSWORD`. `SECRET_KEY` la genera Render.
4. Esperar el build (compila React y luego instala el backend). Un solo servicio sirve la página y la API.

### Base de datos persistente con Neon (PostgreSQL gratuito)

En el plan gratuito de Render el disco no es permanente: con SQLite, la base se vuelve a crear con los datos iniciales cada vez que el servicio se reinicia o se apaga por inactividad. Para que los datos se guarden se usa una base PostgreSQL gratuita de [Neon](https://neon.tech):

1. En Neon: crear un proyecto (región **AWS US West 2 (Oregon)**, la misma zona donde Render crea el servicio por defecto) y copiar la **connection string** (`postgresql://usuario:clave@...neon.tech/neondb?sslmode=require`).
2. En Render: servicio → **Environment** → `DATABASE_URL` = esa connection string → **Save, rebuild and deploy**.
3. Al arrancar, la app crea las tablas en Neon y carga el catálogo y la demo **una sola vez**. Desde ahí, todo lo que se registre queda guardado.

`core/database.py` usa SQLite si `DATABASE_URL` está vacía y PostgreSQL (driver `psycopg`) si tiene una URL de Neon. La connection string es un secreto: va solo en el panel de Render, nunca en el repositorio.

**Reiniciar la demo:** con una base persistente, las fechas de la demo quedan fijas desde el día en que se crearon. Antes de presentar, el administrador puede regenerarlas con `POST /api/admin/demo/reiniciar` (desde `/docs`). Solo toca al estudiante de prueba; las demás cuentas no cambian.

Para correr las pruebas contra PostgreSQL: `TEST_DATABASE_URL=postgresql://... pytest`.

## Seguridad

- Las contraseñas se guardan con hash PBKDF2-SHA256 y sal aleatoria, nunca en texto plano.
- El rol se comprueba en **cada** ruta del backend; ocultar menús en React es solo comodidad visual.
- El registro público no permite elegir el rol: siempre crea estudiantes.
- Un estudiante solo ve y modifica sus propias materias, entregas, horario y calendario (lo de otros responde `404`).
- El enlace de Brightspace nunca se devuelve completo, no aparece en errores ni logs, y nunca va en el código, en `seed.py` ni en las pruebas (el `.ics` de pruebas tiene datos inventados).
- `SECRET_KEY` y `ADMIN_PASSWORD` vienen de variables de entorno, no del código.

## Autor

Anthonny Llanos · Ingeniería de Software, UDLA · [github.com/Anthonny-Ll](https://github.com/Anthonny-Ll)

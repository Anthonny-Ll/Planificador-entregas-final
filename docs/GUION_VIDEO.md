# Guion del video: Planificador de entregas académicas

Duración sugerida: **8 a 10 minutos**. Graba en la app desplegada en Render (o en local con `npm run dev`).
Antes de grabar: abre la app una vez para que Render "despierte" (el plan gratuito tarda ~1 minuto la primera vez).

---

## 1. Presentación del problema (40 s)

> "En la UDLA cada materia tiene 3 progresos que pesan distinto, y los profesores van activando las tareas en Brightspace a medida que pasa el semestre. Una agenda me dice cuándo vence algo, pero no me dice **qué hacer hoy**, **si voy a llegar a tiempo** ni **en qué materia me conviene esforzarme más para sacar la nota que quiero**. Eso es lo que resuelve esta aplicación."

## 2. Arquitectura en una imagen (40 s)

Muestra la estructura de carpetas (o el README):

> "Backend en FastAPI con SQLAlchemy y SQLite, organizado en MVC: modelos, controladores, schemas y **services**. Todo el core está en `services/` como **funciones puras**: reciben datos y devuelven resultados, sin base de datos, y por eso tienen sus pruebas con pytest. El frontend es React con Vite. Un solo servicio en Render sirve la página y la API."

Corre `pytest -v` y muestra que todo pasa.

## 3. Requisito: Administrador con validación en el backend (1 min)

1. Entra como **admin** → Asignaturas → nueva asignatura con pesos **30, 40, 40**.
2. Muestra el `422`: *"Los pesos de los progresos deben sumar 100. Suma actual: 110."*
3. Abre `/docs`, autoriza con el token y manda el mismo JSON por Swagger: **también `422`**.

> "Los pesos de los progresos son el dato sensible del core: de ellos depende la nota y la prioridad de cada tarea de todos los estudiantes. El JavaScript solo ayuda; quien decide es el backend, antes del commit."

## 4. Requisito: dropdowns en cascada (40 s)

Entra como **estudiante** → Materias → Inscribir: Período → **Carrera → Asignatura** (la lista cambia con la carrera).
Entregas → Nueva entrega: **Materia → Progreso** (muestra "60/100 cargado").

## 5. El core: Notas y meta (1 min)

Pantalla **Notas**: muestra Ingeniería Web.

> "Cada entrega vale un % de su progreso y cada progreso un % de la nota final. Con las notas del P1 el sistema calcula la nota acumulada, la máxima posible y **cuánto necesito en lo que falta para llegar a mi meta de 9**."

Sube la meta a 9,8 y muestra cómo cambia la nota necesaria (o pasa a *inalcanzable*).

## 6. El core: Dependencias (1 min)

Pantalla **Entregas** → "Video explicativo" → Requisitos: requiere "Despliegue en Render", que requiere "Prototipo en React".

1. Intenta que **Prototipo** requiera **Video** → **409**: *"se formaría un ciclo"*.
   > "Antes de grabar hago un DFS desde el requisito; si llego a la entrega de partida, hay un ciclo."
2. Intenta pasar "Video explicativo" a *En progreso* → **409 bloqueada**.
3. Muestra la insignia **crítica**: la cadena de requisitos con más horas (ruta crítica con orden topológico de Kahn).

## 7. El core: el Plan (2 min) ← lo más importante

Pantalla **Plan**:

> "Con las horas libres (disponibilidad menos clases) el sistema reparte cada entrega en bloques de 30 minutos. Primero va lo que vence antes, respetando los requisitos. Las de **borde punteado** tienen todavía la fecha estimada del sílabo porque el profesor no las ha activado."

**Demo de sobrecarga:**
1. Ve a **Horario** y reduce la disponibilidad (por ejemplo, de lunes a viernes solo de 21:50 a 23:00). Guarda.
2. Vuelve al **Plan**: aparecen entregas **en riesgo** con las horas que les faltan y el motivo, y arriba **Metas en peligro**: *"si no alcanzas a hacer las entregas en riesgo, lo máximo posible baja a 4,72"*.

> "Cuando el tiempo no alcanza, el sistema no posterga cualquier cosa: posterga el grupo que **menos aporta a mis metas por cada hora**. El peso efectivo de cada entrega combina su peso en la nota, los créditos de la materia y qué tan en juego está mi meta. Y si posterga un requisito, también se atrasa lo que depende de él."

3. Cambia **Hoy** a una fecha más adelante para mostrar cómo se recalcula todo.
4. Restaura la disponibilidad.

## 8. El core: Brightspace (1 min 30 s)

Pantalla **Brightspace**:

1. Explica: *"En Brightspace, Calendario → Suscribirse da un enlace .ics. La app lo guarda como si fuera una contraseña: nunca lo vuelve a mostrar completo."* (No muestres tu enlace real en el video.)
2. Para la demo usa **Importar un archivo .ics** con `backend/tests/fixtures/feed_ejemplo.ics` (datos inventados).
3. Aparecen **Cursos nuevos** (el archivo no trae el nombre del curso, solo su código): asocia el `871193` con Ingeniería Web.
4. Muestra el resumen: tareas vinculadas solas por parecido de título, y una **por vincular** que creas como entrega nueva (con el peso sugerido que el profesor escribió en la descripción).
5. Vuelve al **Plan**: esas entregas ya no son provisionales.

> "Las fechas vienen en UTC: el `04:59` del 20 de octubre son las 23:59 del 19 en Quito. Si no se convierte, todas las fechas quedan corridas un día."

## 9. Cierre (30 s)

> "En resumen: notas y meta, importancia, dependencias sin ciclos, huecos libres y un planificador que protege lo que más pesa y avisa con anticipación. Todo el core son funciones puras probadas con pytest, y está desplegado en Render."

---

### Preguntas que te pueden hacer (y respuesta corta)

| Pregunta | Respuesta |
|---|---|
| ¿Por qué no guardas el plan en la BD? | Porque depende de todo (notas, metas, horario, fechas). Si se guardara habría que mantenerlo sincronizado; calcularlo cada vez es más simple y siempre está al día. |
| ¿El plan es el óptimo? | No siempre. Con pesos, el problema es NP-difícil. Uso una heurística tipo Moore-Hodgson: EDF y, si algo llega tarde, posterga lo de menor valor por hora. |
| ¿Por qué bloques de 30 minutos? | Es una unidad realista de estudio y simplifica el reparto: los huecos se parten en bloques y cada entrega toma los que necesita. |
| ¿Qué pasa si el enlace de Brightspace expira? | Se mantiene lo último sincronizado y se muestra el aviso (`502`); el enlace nunca aparece en el error. |
| ¿Cómo sabes a qué materia pertenece una tarea? | Por el código del curso (`ou`) que viene en la URL de la descripción; la primera vez el estudiante elige la materia. |
| ¿Cómo evitas ciclos? | DFS desde el requisito antes de grabar la dependencia; si llego a la entrega de partida, `409`. |
| ¿Por qué el requisito "hereda" la fecha? | Si el video vence el 10 y necesita el prototipo, el prototipo también tiene que estar listo el 10 aunque su fecha propia sea después. |

import { useEffect, useState } from 'react'
import { api } from '../../api'
import Campo from '../../components/Campo'
import ErrorServidor from '../../components/ErrorServidor'

const corta = (t) => (t ? new Date(t + 'T00:00').toLocaleDateString('es-EC', { day: '2-digit', month: 'short' }) : 'sin fecha')

// Una tarea de Brightspace sin pareja: vincularla con una entrega del sílabo, crear una nueva o ignorarla.
function TareaPorVincular({ tarea, alTerminar }) {
  const [entregaId, setEntregaId] = useState(tarea.candidatas[0]?.id ? String(tarea.candidatas[0].id) : '')
  const [crear, setCrear] = useState(tarea.candidatas.length === 0)
  const [nueva, setNueva] = useState({
    progreso_id: String(tarea.progresos[0]?.id ?? ''), tipo: 'tarea',
    peso: tarea.peso_sugerido ?? '', horas_estimadas: 2,
  })
  const [error, setError] = useState(null)

  const enviar = async (cuerpo) => {
    setError(null)
    try { await api.post('/api/sincronizar/vincular', { uid: tarea.uid, ...cuerpo }); alTerminar() } catch (err) { setError(err) }
  }

  return (
    <li className="por-vincular">
      <div className="por-vincular__datos">
        <b>{tarea.titulo}</b>
        <span>{tarea.materia} · vence {corta(tarea.fecha_limite)}
          {tarea.peso_sugerido != null && <> · <span className="insignia">peso sugerido {tarea.peso_sugerido} %</span></>}
        </span>
        {tarea.descripcion && <small>{tarea.descripcion}</small>}
      </div>
      <ErrorServidor error={error} />
      {!crear ? (
        <div className="fila-meta">
          <label>Es esta entrega del sílabo
            <select value={entregaId} onChange={(e) => setEntregaId(e.target.value)}>
              {tarea.candidatas.map((c) => (
                <option key={c.id} value={c.id}>P{c.progreso} · {c.titulo} ({Math.round(c.similitud * 100)} % parecido)</option>
              ))}
            </select>
          </label>
          <button className="btn btn--primario btn--mini" disabled={!entregaId} onClick={() => enviar({ entrega_id: Number(entregaId) })}>Vincular</button>
          <button className="btn btn--suave btn--mini" onClick={() => setCrear(true)}>No está: crear nueva</button>
          <button className="btn btn--peligro btn--mini" onClick={() => enviar({ ignorar: true })}>Ignorar</button>
        </div>
      ) : (
        <div className="fila-meta">
          <label>Progreso
            <select value={nueva.progreso_id} onChange={(e) => setNueva({ ...nueva, progreso_id: e.target.value })}>
              {tarea.progresos.map((p) => <option key={p.id} value={p.id}>Progreso {p.numero} ({p.peso} %)</option>)}
            </select>
          </label>
          <label>Tipo
            <select value={nueva.tipo} onChange={(e) => setNueva({ ...nueva, tipo: e.target.value })}>
              <option value="tarea">Tarea</option><option value="proyecto">Proyecto</option><option value="examen">Examen</option>
            </select>
          </label>
          <label>Peso en el progreso (%)<input type="number" step="any" value={nueva.peso} onChange={(e) => setNueva({ ...nueva, peso: e.target.value })} /></label>
          <label>Horas<input type="number" step="0.5" value={nueva.horas_estimadas} onChange={(e) => setNueva({ ...nueva, horas_estimadas: e.target.value })} /></label>
          <button className="btn btn--primario btn--mini" onClick={() => enviar({
            crear: { progreso_id: Number(nueva.progreso_id), tipo: nueva.tipo, peso: Number(nueva.peso), horas_estimadas: Number(nueva.horas_estimadas) },
          })}>Crear entrega</button>
          {tarea.candidatas.length > 0 && <button className="btn btn--suave btn--mini" onClick={() => setCrear(false)}>Volver</button>}
          <button className="btn btn--peligro btn--mini" onClick={() => enviar({ ignorar: true })}>Ignorar</button>
        </div>
      )}
    </li>
  )
}

export default function Sincronizar() {
  const [config, setConfig] = useState(null)
  const [pend, setPend] = useState(null)
  const [materias, setMaterias] = useState([])
  const [enlace, setEnlace] = useState('')
  const [inicio, setInicio] = useState('')
  const [elegidas, setElegidas] = useState({})   // ou → inscripcion_id elegida
  const [resumen, setResumen] = useState('')
  const [error, setError] = useState(null)
  const [cargando, setCargando] = useState(false)

  const cargar = () => {
    api.get('/api/configuracion/calendario').then((c) => { setConfig(c); setInicio(c.inicio_semestre ?? '') })
    api.get('/api/sincronizar/pendientes').then(setPend)
  }
  useEffect(() => { cargar(); api.get('/api/inscripciones').then(setMaterias) }, [])

  const ejecutar = async (promesa) => {
    setError(null); setResumen(''); setCargando(true)
    try { const r = await promesa; setResumen(r.mensaje); cargar() } catch (err) { setError(err) } finally { setCargando(false) }
  }

  const guardarEnlace = (e) => {
    e.preventDefault()
    ejecutar(api.put('/api/configuracion/calendario', {
      calendario_url: enlace || null, inicio_semestre: inicio || null,
    }).then(() => { setEnlace(''); return { mensaje: 'Configuración guardada.' } }))
  }
  const importarArchivo = async (e) => {
    const archivo = e.target.files[0]
    if (!archivo) return
    const contenido = await archivo.text()
    e.target.value = ''
    ejecutar(api.post('/api/sincronizar/archivo', { contenido }))
  }
  const asociar = (ou, inscripcion_id) => ejecutar(api.post('/api/sincronizar/cursos', { ou, inscripcion_id }))

  const asociadas = new Set((pend?.cursos ?? []).map((c) => c.inscripcion_id).filter(Boolean))

  return (
    <>
      <h1>Sincronizar con Brightspace</h1>
      <p className="sub">Cuando un profesor activa una tarea, su fecha límite reemplaza a la fecha estimada del sílabo.</p>

      <ErrorServidor error={error} />
      {resumen && <div className="aviso aviso--ok">{resumen}</div>}

      <div className="dos-columnas">
        <form className="tarjeta" onSubmit={guardarEnlace}>
          <h2>Tu calendario</h2>
          <p className="sub sub--chica">
            En Brightspace: <b>Calendario → Suscribirse</b> y copia el enlace. Funciona como una contraseña: la app nunca lo vuelve a mostrar completo.
          </p>
          <Campo etiqueta="Enlace guardado"><input value={config?.configurado ? config.enlace : 'Sin configurar'} disabled /></Campo>
          <Campo etiqueta={config?.configurado ? 'Reemplazar enlace' : 'Pegar enlace'}>
            <input type="password" autoComplete="off" value={enlace} onChange={(e) => setEnlace(e.target.value)}
              placeholder="https://udla.brightspace.com/d2l/le/calendar/feed/user/feed.ics?token=…" />
          </Campo>
          <Campo etiqueta="Inicio del semestre" ayuda="Solo se procesan las tareas desde esta fecha (si no, el inicio del período activo).">
            <input type="date" value={inicio} onChange={(e) => setInicio(e.target.value)} />
          </Campo>
          <div className="acciones"><button className="btn btn--suave">Guardar</button></div>
        </form>

        <div className="tarjeta">
          <h2>Sincronizar</h2>
          <p className="sub sub--chica">
            {config?.ultima_sincronizacion
              ? <>Última sincronización: {config.ultima_sincronizacion.replace('T', ' ')}<br />{config.ultimo_resumen?.mensaje}</>
              : 'Todavía no has sincronizado.'}
          </p>
          <button className="btn btn--primario btn--ancho" disabled={!config?.configurado || cargando}
            onClick={() => ejecutar(api.post('/api/sincronizar'))}>
            {cargando ? 'Sincronizando…' : 'Traer tareas de Brightspace'}
          </button>
          <label className="btn btn--suave btn--ancho subir-archivo">
            Importar un archivo .ics
            <input type="file" accept=".ics,text/calendar" onChange={importarArchivo} hidden />
          </label>
          <p className="tenue">Sirve para probar sin enlace: el mismo archivo que descarga Brightspace.</p>
        </div>
      </div>

      {pend?.cursos_nuevos.length > 0 && (
        <div className="tarjeta">
          <h2>Cursos nuevos</h2>
          <p className="sub sub--chica">El archivo de Brightspace no trae el nombre del curso: dime a qué materia corresponde cada uno (se hace una sola vez).</p>
          <ul className="lista-materias">
            {pend.cursos_nuevos.map((c) => (
              <li key={c.ou}>
                <div>
                  <b>Curso {c.ou}</b> · {c.tareas} tarea(s)
                  <span>Ej.: {c.ejemplos.map((x) => x.titulo).join(' · ')}</span>
                </div>
                <div className="celda-acciones">
                  <select className="select--mini" value={elegidas[c.ou] ?? ''} onChange={(e) => setElegidas({ ...elegidas, [c.ou]: e.target.value })}>
                    <option value="">Elegir materia…</option>
                    {materias.filter((m) => !asociadas.has(m.id)).map((m) => <option key={m.id} value={m.id}>{m.asignatura.nombre}</option>)}
                  </select>
                  <button className="btn btn--primario btn--mini" disabled={!elegidas[c.ou]} onClick={() => asociar(c.ou, Number(elegidas[c.ou]))}>Asociar</button>
                  <button className="btn btn--peligro btn--mini" onClick={() => asociar(c.ou, null)}>Ignorar</button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="tarjeta">
        <h2>Tareas por vincular</h2>
        <p className="sub sub--chica">Tareas activadas por el profesor que no se parecen claramente a ninguna entrega de tu sílabo.</p>
        <ul className="lista-vincular">
          {pend?.por_vincular.map((t) => <TareaPorVincular key={t.uid} tarea={t} alTerminar={cargar} />)}
          {pend && pend.por_vincular.length === 0 && <li className="vacio">Nada por vincular.</li>}
        </ul>
      </div>

      {pend?.cursos.length > 0 && (
        <div className="tarjeta">
          <h2>Cursos asociados</h2>
          <ul className="lista-materias">
            {pend.cursos.map((c) => (
              <li key={c.ou}>
                <div><b>Curso {c.ou}</b><span>{c.materia ?? 'Ignorado'}</span></div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

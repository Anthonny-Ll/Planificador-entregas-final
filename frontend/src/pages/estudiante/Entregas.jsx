import { Fragment, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api'
import Campo from '../../components/Campo'
import ErrorServidor from '../../components/ErrorServidor'

const VACIA = { titulo: '', tipo: 'tarea', peso: '', horas_estimadas: '', fecha_estimada: '' }
const corta = (t) => (t ? new Date(t + 'T00:00').toLocaleDateString('es-EC') : null)

// Requisitos de una entrega: "esta entrega requiere…". El backend rechaza los ciclos (409).
function Requisitos({ entrega, todas, alCambiar }) {
  const [nuevo, setNuevo] = useState('')
  const [error, setError] = useState(null)
  const [aviso, setAviso] = useState('')
  const porId = Object.fromEntries(todas.map((e) => [e.id, e]))
  const opciones = todas.filter((e) => e.id !== entrega.id && !entrega.requisitos.includes(e.id))

  const agregar = async () => {
    setError(null); setAviso('')
    try {
      const r = await api.post(`/api/entregas/${entrega.id}/requisitos`, { requiere_id: Number(nuevo) })
      if (r.advertencia) setAviso(r.advertencia)
      setNuevo(''); alCambiar()
    } catch (err) { setError(err) }
  }
  const quitar = async (id) => { await api.del(`/api/entregas/${entrega.id}/requisitos/${id}`); alCambiar() }

  return (
    <div className="requisitos">
      <ErrorServidor error={error} />
      {aviso && <div className="aviso aviso--alerta">{aviso}</div>}
      <span className="tenue">Requiere:</span>
      {entrega.requisitos.length === 0 && <span className="tenue"> nada</span>}
      {entrega.requisitos.map((id) => (
        <span key={id} className={'chip' + (porId[id]?.estado === 'entregada' ? ' chip--ok' : '')}>
          {porId[id]?.titulo ?? `#${id}`}
          <button type="button" className="chip__quitar" title="Quitar requisito" onClick={() => quitar(id)}>×</button>
        </span>
      ))}
      <div className="fila-meta">
        <select className="select--mini" value={nuevo} onChange={(e) => setNuevo(e.target.value)}>
          <option value="">Agregar requisito…</option>
          {opciones.map((e) => <option key={e.id} value={e.id}>{e.titulo}</option>)}
        </select>
        <button type="button" className="btn btn--suave btn--mini" disabled={!nuevo} onClick={agregar}>Agregar</button>
      </div>
    </div>
  )
}

export default function Entregas() {
  const [params] = useSearchParams()
  const [materias, setMaterias] = useState([])
  const [progresos, setProgresos] = useState([])   // dependen de la materia elegida
  const [entregas, setEntregas] = useState([])
  const [todas, setTodas] = useState([])           // para elegir requisitos de cualquier materia
  const [materiaId, setMateriaId] = useState(params.get('materia') || '')
  const [progresoId, setProgresoId] = useState('')
  const [form, setForm] = useState(VACIA)
  const [error, setError] = useState(null)
  const [ok, setOk] = useState('')
  const [abierta, setAbierta] = useState(null)     // entrega con el panel de requisitos abierto

  const cargarProgresos = (id) => api.get(`/api/inscripciones/${id}/progresos`).then(setProgresos)
  const cargarEntregas = () => {
    api.get('/api/entregas').then((lista) => {
      setTodas(lista)
      setEntregas(materiaId ? lista.filter((e) => String(e.inscripcion_id) === String(materiaId)) : lista)
    })
  }

  useEffect(() => { api.get('/api/inscripciones').then(setMaterias) }, [])

  // CASCADA: al cambiar la materia se cargan SOLO los progresos de su asignatura.
  useEffect(() => {
    setProgresoId(''); setProgresos([])
    if (materiaId) cargarProgresos(materiaId)
    cargarEntregas()
  }, [materiaId])

  const progreso = progresos.find((p) => String(p.id) === progresoId)
  const disponible = progreso ? Math.round((100 - progreso.cargado) * 100) / 100 : null
  const cambiar = (c) => (e) => setForm({ ...form, [c]: e.target.value })

  const guardar = async (e) => {
    e.preventDefault(); setError(null); setOk('')
    try {
      const r = await api.post('/api/entregas', {
        inscripcion_id: Number(materiaId), progreso_id: Number(progresoId),
        titulo: form.titulo, tipo: form.tipo, peso: Number(form.peso),
        horas_estimadas: Number(form.horas_estimadas), fecha_estimada: form.fecha_estimada || null,
      })
      setOk(`"${r.titulo}" guardada: vale ${r.peso_final} % de la nota final.`)
      setForm(VACIA)
      cargarProgresos(materiaId); cargarEntregas()
    } catch (err) { setError(err) }
  }

  const borrar = async (en) => {
    if (!window.confirm(`¿Borrar "${en.titulo}"?`)) return
    await api.del(`/api/entregas/${en.id}`)
    if (materiaId) cargarProgresos(materiaId)
    cargarEntregas()
  }

  // Estado y nota se guardan al momento; el backend valida (nota dentro de la escala, bloqueo por requisitos…).
  const [errorFila, setErrorFila] = useState(null)
  const actualizar = async (ruta, cuerpo) => {
    setErrorFila(null)
    try { await api.patch(ruta, cuerpo) } catch (err) { setErrorFila(err) }
    cargarEntregas()
  }
  const cambiarEstado = (en) => (e) => actualizar(`/api/entregas/${en.id}/estado`, { estado: e.target.value })
  const guardarNota = (en) => (e) => {
    const valor = e.target.value.trim().replace(',', '.')
    const nota = valor === '' ? null : Number(valor)
    if (nota === en.nota) return
    actualizar(`/api/entregas/${en.id}/nota`, { nota })
  }

  const nombreMateria = (id) => materias.find((m) => m.id === id)?.asignatura.nombre ?? ''
  const columnas = materiaId ? 6 : 7

  return (
    <>
      <h1>Entregas</h1>
      <p className="sub">Carga las evaluaciones del sílabo de cada materia y qué entrega necesita de otra.</p>

      {materias.length === 0 ? (
        <div className="tarjeta vacio">Primero inscribe una materia en la pestaña Materias.</div>
      ) : (
        <div className="dos-columnas dos-columnas--lista">
          <form className="tarjeta" onSubmit={guardar}>
            <h2>Nueva entrega</h2>
            <p className="sub sub--chica">El progreso se elige entre los de la materia seleccionada</p>
            <ErrorServidor error={error} />
            {ok && <div className="aviso aviso--ok">{ok}</div>}

            <Campo paso="1" etiqueta="Materia">
              <select required value={materiaId} onChange={(e) => setMateriaId(e.target.value)}>
                <option value="">Elegir materia…</option>
                {materias.map((m) => <option key={m.id} value={m.id}>{m.asignatura.nombre} · {m.periodo.nombre}</option>)}
              </select>
            </Campo>
            <Campo paso="2" etiqueta="Progreso" ayuda={materiaId ? null : 'Primero elige una materia.'}>
              <select required value={progresoId} onChange={(e) => setProgresoId(e.target.value)} disabled={!materiaId}>
                <option value="">Elegir progreso…</option>
                {progresos.map((p) => (
                  <option key={p.id} value={p.id}>
                    Progreso {p.numero} · {p.peso} % de la nota · {p.cargado}/100 cargado
                  </option>
                ))}
              </select>
            </Campo>
            <Campo etiqueta="Título"><input value={form.titulo} onChange={cambiar('titulo')} placeholder="Documento de Análisis" /></Campo>
            <div className="fila fila--3">
              <Campo etiqueta="Tipo">
                <select value={form.tipo} onChange={cambiar('tipo')}>
                  <option value="tarea">Tarea</option><option value="proyecto">Proyecto</option><option value="examen">Examen</option>
                </select>
              </Campo>
              <Campo etiqueta="Peso en el progreso (%)" ayuda={disponible != null ? `Disponible: ${disponible} %` : null}>
                <input type="number" step="any" value={form.peso} onChange={cambiar('peso')} />
              </Campo>
              <Campo etiqueta="Horas estimadas"><input type="number" step="0.5" value={form.horas_estimadas} onChange={cambiar('horas_estimadas')} /></Campo>
            </div>
            <Campo etiqueta="Fecha estimada (según el sílabo)" ayuda="Cuando el profesor la active en Brightspace, se reemplaza por la fecha real.">
              <input type="date" value={form.fecha_estimada} onChange={cambiar('fecha_estimada')} />
            </Campo>
            <div className="acciones"><button className="btn btn--primario" disabled={!progresoId}>Guardar entrega</button></div>
          </form>

          <div className="tarjeta">
            <h2>{materiaId ? `Entregas de ${nombreMateria(Number(materiaId))}` : 'Todas mis entregas'}</h2>
            <ErrorServidor error={errorFila} />
            <div className="tabla-scroll">
              <table>
                <thead><tr><th>Entrega</th>{!materiaId && <th>Materia</th>}<th>Vence</th><th>Peso</th><th>Estado</th><th>Nota</th><th></th></tr></thead>
                <tbody>
                  {entregas.map((en) => (
                    <Fragment key={en.id}>
                      <tr>
                        <td>
                          <b>{en.titulo}</b><br />
                          <span className="tenue">{en.tipo} · {en.horas_estimadas} h</span>
                          <div className="insignias">
                            {en.bloqueada && <span className="insignia insignia--bloqueada" title="Tiene requisitos sin entregar">bloqueada</span>}
                            {en.critica && <span className="insignia insignia--critica" title="Está en la cadena de requisitos más larga">crítica</span>}
                          </div>
                        </td>
                        {!materiaId && <td>{nombreMateria(en.inscripcion_id)}</td>}
                        <td className="sin-salto">
                          {corta(en.fecha_limite || en.fecha_estimada) ?? <span className="tenue">sin fecha</span>}<br />
                          {en.fecha_limite
                            ? <span className="insignia insignia--solida">{en.de_brightspace ? 'Brightspace' : 'activada'}</span>
                            : <span className="insignia">no activada</span>}
                        </td>
                        <td className="sin-salto">{en.peso} % del P{en.progreso.numero}<br /><span className="tenue">{en.peso_final} % de la nota final</span></td>
                        <td>
                          <select className="select--mini" value={en.estado} onChange={cambiarEstado(en)}>
                            <option value="pendiente">Pendiente</option>
                            <option value="en_progreso">En progreso</option>
                            <option value="entregada">Entregada</option>
                          </select>
                        </td>
                        <td>
                          <input key={`${en.id}-${en.nota}`} className="input--nota" inputMode="decimal"
                            defaultValue={en.nota ?? ''} placeholder="—" onBlur={guardarNota(en)}
                            onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
                        </td>
                        <td>
                          <div className="celda-acciones">
                            <button className="btn btn--suave btn--mini" onClick={() => setAbierta(abierta === en.id ? null : en.id)}>
                              Requisitos{en.requisitos.length ? ` (${en.requisitos.length})` : ''}
                            </button>
                            <button className="btn btn--peligro btn--mini" onClick={() => borrar(en)}>Borrar</button>
                          </div>
                        </td>
                      </tr>
                      {abierta === en.id && (
                        <tr className="fila--activa">
                          <td colSpan={columnas}><Requisitos entrega={en} todas={todas} alCambiar={cargarEntregas} /></td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                  {entregas.length === 0 && <tr><td colSpan={columnas} className="vacio">Sin entregas todavía.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

import { useEffect, useState } from 'react'
import { api } from '../../api'
import Campo from '../../components/Campo'
import ErrorServidor from '../../components/ErrorServidor'

const DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const CLASE_VACIA = { dia_semana: '0', hora_inicio: '18:50', hora_fin: '21:50', inscripcion_id: '' }

// Una fila por día: si "estudio" está marcado, se manda esa ventana al backend.
const filasDesde = (ventanas) => DIAS.map((_, dia) => {
  const v = ventanas.find((x) => x.dia_semana === dia)
  return { activo: !!v, hora_inicio: v?.hora_inicio ?? '16:00', hora_fin: v?.hora_fin ?? '23:00' }
})

export default function Horario() {
  const [materias, setMaterias] = useState([])
  const [clases, setClases] = useState([])
  const [clase, setClase] = useState(CLASE_VACIA)
  const [errorClase, setErrorClase] = useState(null)

  const [filas, setFilas] = useState(filasDesde([]))
  const [libres, setLibres] = useState(null)
  const [errorDisp, setErrorDisp] = useState(null)
  const [ok, setOk] = useState('')

  const cargarClases = () => api.get('/api/horario').then(setClases)
  const cargarDisponibilidad = () => api.get('/api/disponibilidad').then((d) => { setFilas(filasDesde(d.ventanas)); setLibres(d) })

  useEffect(() => {
    api.get('/api/inscripciones').then(setMaterias)
    cargarClases(); cargarDisponibilidad()
  }, [])

  const agregarClase = async (e) => {
    e.preventDefault(); setErrorClase(null)
    try {
      await api.post('/api/horario', {
        dia_semana: Number(clase.dia_semana), hora_inicio: clase.hora_inicio, hora_fin: clase.hora_fin,
        inscripcion_id: clase.inscripcion_id ? Number(clase.inscripcion_id) : null,
      })
      cargarClases(); cargarDisponibilidad()   // los huecos libres cambian
    } catch (err) { setErrorClase(err) }
  }
  const quitarClase = async (c) => {
    await api.del(`/api/horario/${c.id}`)
    cargarClases(); cargarDisponibilidad()
  }

  const cambiarFila = (dia, campo, valor) => setFilas(filas.map((f, i) => (i === dia ? { ...f, [campo]: valor } : f)))
  const guardarDisponibilidad = async (e) => {
    e.preventDefault(); setErrorDisp(null); setOk('')
    const ventanas = filas
      .map((f, dia) => ({ dia_semana: dia, hora_inicio: f.hora_inicio, hora_fin: f.hora_fin, activo: f.activo }))
      .filter((v) => v.activo)
      .map(({ activo, ...v }) => v)
    try {
      const d = await api.put('/api/disponibilidad', ventanas)
      setLibres(d); setOk(`Guardado: ${d.horas_semana} h libres para estudiar por semana. El plan ya se recalculó.`)
    } catch (err) { setErrorDisp(err) }
  }

  return (
    <>
      <h1>Horario y disponibilidad</h1>
      <p className="sub">El planificador usa tus huecos libres: el tiempo en que puedes estudiar menos tus clases.</p>

      <div className="dos-columnas">
        <form className="tarjeta" onSubmit={guardarDisponibilidad}>
          <h2>¿Cuándo puedes estudiar?</h2>
          <p className="sub sub--chica">Una ventana por día. Las clases que caigan dentro se descuentan solas.</p>
          <ErrorServidor error={errorDisp} />
          {ok && <div className="aviso aviso--ok">{ok}</div>}
          <div className="tabla-scroll">
            <table className="tabla-disponibilidad">
              <thead><tr><th>Día</th><th>Desde</th><th>Hasta</th><th>Libre para estudiar</th></tr></thead>
              <tbody>
                {filas.map((f, dia) => {
                  const l = libres?.libres[dia]
                  return (
                    <tr key={dia} className={f.activo ? '' : 'fila--apagada'}>
                      <td>
                        <label className="check check--fila">
                          <input type="checkbox" checked={f.activo} onChange={(e) => cambiarFila(dia, 'activo', e.target.checked)} />
                          {DIAS[dia]}
                        </label>
                      </td>
                      <td><input type="time" value={f.hora_inicio} disabled={!f.activo} onChange={(e) => cambiarFila(dia, 'hora_inicio', e.target.value)} /></td>
                      <td><input type="time" value={f.hora_fin} disabled={!f.activo} onChange={(e) => cambiarFila(dia, 'hora_fin', e.target.value)} /></td>
                      <td className="tenue">
                        {l && l.horas_libres > 0 ? <><b>{l.horas_libres} h</b> · {l.huecos.map(([a, b]) => `${a}–${b}`).join(', ')}</> : '—'}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="acciones">
            {libres && <span className="tenue">Total: {libres.horas_semana} h por semana</span>}
            <button className="btn btn--primario">Guardar disponibilidad</button>
          </div>
        </form>

        <div className="tarjeta">
          <h2>Clases</h2>
          <form onSubmit={agregarClase}>
            <ErrorServidor error={errorClase} />
            <div className="fila">
              <Campo etiqueta="Día">
                <select value={clase.dia_semana} onChange={(e) => setClase({ ...clase, dia_semana: e.target.value })}>
                  {DIAS.map((d, i) => <option key={d} value={i}>{d}</option>)}
                </select>
              </Campo>
              <Campo etiqueta="Materia (opcional)">
                <select value={clase.inscripcion_id} onChange={(e) => setClase({ ...clase, inscripcion_id: e.target.value })}>
                  <option value="">Sin materia</option>
                  {materias.map((m) => <option key={m.id} value={m.id}>{m.asignatura.nombre}</option>)}
                </select>
              </Campo>
            </div>
            <div className="fila">
              <Campo etiqueta="Inicio"><input type="time" value={clase.hora_inicio} onChange={(e) => setClase({ ...clase, hora_inicio: e.target.value })} /></Campo>
              <Campo etiqueta="Fin"><input type="time" value={clase.hora_fin} onChange={(e) => setClase({ ...clase, hora_fin: e.target.value })} /></Campo>
            </div>
            <div className="acciones"><button className="btn btn--primario">Agregar clase</button></div>
          </form>

          <ul className="lista-materias">
            {clases.map((c) => (
              <li key={c.id} style={{ borderLeftColor: c.materia?.color ?? '#c9ced6' }}>
                <div>
                  <b>{DIAS[c.dia_semana]} {c.hora_inicio}–{c.hora_fin}</b>
                  <span>{c.materia?.nombre ?? 'Sin materia'}</span>
                </div>
                <button className="btn btn--peligro btn--mini" onClick={() => quitarClase(c)}>Quitar</button>
              </li>
            ))}
            {clases.length === 0 && <li className="vacio">Sin clases registradas.</li>}
          </ul>
        </div>
      </div>
    </>
  )
}

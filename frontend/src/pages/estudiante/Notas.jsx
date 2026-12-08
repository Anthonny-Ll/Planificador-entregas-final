import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import ErrorServidor from '../../components/ErrorServidor'

// Los cálculos los hace el backend (services/notas.py). Aquí solo se muestran.

const ESTADOS = {
  asegurada: ['Meta asegurada', 'estado--ok'],
  alcanzable: ['Meta alcanzable', 'estado--alerta'],
  inalcanzable: ['Meta inalcanzable', 'estado--mal'],
  sin_meta: ['Sin meta', ''],
}

const num = (n) => (n == null ? '—' : n.toLocaleString('es-EC', { maximumFractionDigits: 2 }))

// Frase principal de cada materia según el estado de la meta.
function mensaje(m) {
  if (m.estado === 'sin_meta') return 'Ponle una meta a esta materia para saber cuánto necesitas.'
  if (m.estado === 'asegurada') return `Ya llegaste a tu meta de ${num(m.meta)}: aunque saques 0 en lo que falta, no bajas de ahí.`
  if (m.estado === 'inalcanzable') {
    return m.peso_por_calificar > 0
      ? `Aunque saques ${num(m.escala)} en todo lo que falta, lo máximo es ${num(m.maxima_posible)}. Considera ajustar tu meta.`
      : `Ya no queda nada por calificar y terminaste con ${num(m.acumulada)}.`
  }
  return `Necesitas ${num(m.nota_necesaria)} de promedio en lo que falta para llegar a ${num(m.meta)}.`
}

function TarjetaMateria({ materia: m, alGuardarMeta }) {
  const [meta, setMeta] = useState(m.meta ?? '')
  const [error, setError] = useState(null)
  const [etiqueta, clase] = ESTADOS[m.estado]

  const guardarMeta = async (e) => {
    e.preventDefault(); setError(null)
    try {
      await api.put(`/api/inscripciones/${m.inscripcion_id}/meta`, { nota_meta: meta === '' ? null : Number(meta) })
      alGuardarMeta()
    } catch (err) { setError(err) }
  }

  return (
    <div className="tarjeta materia-notas" style={{ borderTopColor: m.color }}>
      <div className="cabecera-tabla">
        <div>
          <h2>{m.materia}</h2>
          <span className="tenue">{m.codigo} · escala de 0 a {num(m.escala)}</span>
        </div>
        <span className={`estado ${clase}`}>{etiqueta}</span>
      </div>

      <p className="mensaje-meta">{mensaje(m)}</p>

      <div className="cifras">
        <div><span>Nota acumulada</span><b>{num(m.acumulada)}</b></div>
        <div><span>Promedio actual</span><b>{num(m.promedio_actual)}</b></div>
        <div><span>Máxima posible</span><b>{num(m.maxima_posible)}</b></div>
        <div><span>Necesitas en lo que falta</span><b>{num(m.nota_necesaria)}</b></div>
      </div>

      {/* Barra: cuánto de la nota final ya está calificado, cargado o sin cargar */}
      <div className="barra" title="Nota final">
        <span className="barra__calificado" style={{ width: `${m.peso_calificado}%` }} />
        <span className="barra__pendiente" style={{ width: `${m.peso_por_calificar - m.peso_sin_cargar}%` }} />
      </div>
      <p className="tenue leyenda">
        <i className="punto punto--calificado" /> {num(m.peso_calificado)} % calificado ·{' '}
        <i className="punto punto--pendiente" /> {num(m.peso_por_calificar - m.peso_sin_cargar)} % por calificar
        {m.peso_sin_cargar > 0 && <> · {num(m.peso_sin_cargar)} % del sílabo sin cargar</>}
      </p>

      <table>
        <thead><tr><th>Progreso</th><th>Peso en la nota</th><th>Entregas cargadas</th><th>Calificado</th><th>Promedio</th></tr></thead>
        <tbody>
          {m.progresos.map((p) => (
            <tr key={p.numero}>
              <td>P{p.numero}</td>
              <td>{num(p.peso)} %</td>
              <td>{num(p.cargado)}/100</td>
              <td>{num(p.calificado)}/100</td>
              <td><b>{num(p.promedio)}</b></td>
            </tr>
          ))}
        </tbody>
      </table>

      <form className="fila-meta" onSubmit={guardarMeta}>
        <label>Mi meta
          <input type="number" step="0.01" value={meta} onChange={(e) => setMeta(e.target.value)} placeholder="Sin meta" />
        </label>
        <button className="btn btn--suave btn--mini">Guardar meta</button>
        <Link className="btn btn--suave btn--mini" to={`/entregas?materia=${m.inscripcion_id}`}>Registrar notas</Link>
      </form>
      <ErrorServidor error={error} />
    </div>
  )
}

export default function Notas() {
  const [materias, setMaterias] = useState(null)
  const cargar = () => api.get('/api/notas').then(setMaterias)
  useEffect(() => { cargar() }, [])

  return (
    <>
      <h1>Notas</h1>
      <p className="sub">Cuánto llevas en cada materia y qué necesitas en lo que falta para llegar a tu meta.</p>
      {materias?.length === 0 && <div className="tarjeta vacio">Primero inscribe una materia en la pestaña Materias.</div>}
      <div className="grilla-notas">
        {materias?.map((m) => <TarjetaMateria key={m.inscripcion_id} materia={m} alGuardarMeta={cargar} />)}
      </div>
    </>
  )
}

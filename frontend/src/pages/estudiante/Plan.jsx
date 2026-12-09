import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import ErrorServidor from '../../components/ErrorServidor'

const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

// Fechas como texto AAAA-MM-DD (así las manda FastAPI) sin problemas de zona horaria.
const hoyLocal = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const aFecha = (texto) => new Date(texto + 'T00:00')
const corta = (texto) => (texto ? aFecha(texto).toLocaleDateString('es-EC', { day: '2-digit', month: 'short' }) : '—')
const diaSemana = (texto) => DIAS[(aFecha(texto).getDay() + 6) % 7]  // getDay(): 0 = domingo
const horas = (h) => `${Math.round(h * 10) / 10} h`

export default function Plan() {
  const [hoy, setHoy] = useState(hoyLocal())
  const [semana, setSemana] = useState(0)          // 0 = esta semana, 1 = la siguiente…
  const [plan, setPlan] = useState(null)
  const [error, setError] = useState(null)

  // El plan no se guarda: el backend lo calcula cada vez que se pide.
  useEffect(() => {
    setError(null)
    api.get(`/api/planificador?hoy=${hoy}`).then(setPlan).catch(setError)
  }, [hoy])

  const porId = useMemo(() => Object.fromEntries((plan?.entregas ?? []).map((e) => [e.id, e])), [plan])
  const dias = plan ? plan.dias.slice(semana * 7, semana * 7 + 7) : []
  const totalSemanas = plan ? Math.ceil(plan.dias.length / 7) : 1
  const enRiesgo = plan?.entregas.filter((e) => e.en_riesgo) ?? []
  const metasMal = plan?.metas.filter((m) => m.meta_en_peligro || m.estado === 'inalcanzable') ?? []

  if (error) return <><h1>Plan de estudio</h1><ErrorServidor error={error} /></>
  if (!plan) return <p className="vacio">Calculando tu plan…</p>
  // Matriz de riesgo por materia: riesgo = probabilidad × impacto (1 a 9).
  // El backend ya la manda ordenada de la materia más riesgosa a la menos riesgosa.
  const matrizRiesgo = plan.matriz_riesgo ?? []
  const enCelda = (p, i) => matrizRiesgo.filter((m) => m.probabilidad === p && m.impacto === i)
  const colorNivel = (riesgo) => (riesgo >= 6 ? 'alto' : riesgo >= 3 ? 'medio' : 'bajo')

  return (
    <>
      <div className="cabecera-plan">
        <div>
          <h1>Plan de estudio</h1>
          <p className="sub">Qué hacer cada día para llegar a tiempo y a tu meta en cada materia.</p>
        </div>
        <label className="cabecera-plan__hoy">
          <span>Hoy</span>
          <input type="date" value={hoy} onChange={(e) => { setHoy(e.target.value || hoyLocal()); setSemana(0) }} />
        </label>
      </div>

      {plan.avisos.map((a) => <div key={a} className="aviso aviso--alerta">{a}</div>)}

      {matrizRiesgo.length > 0 && (
        <div className="tarjeta">
          <h2>Matriz de riesgo</h2>
          <p className="sub sub--chica">
            Riesgo = probabilidad de no llegar a tu meta × impacto (créditos × lo que falta por calificar).
            Ordenada de la materia con más riesgo a la de menos.
          </p>

          <div className="matriz">
            <div className="matriz__eje matriz__eje--y">Probabilidad</div>
            <div className="matriz__rejilla">
              {[3, 2, 1].map((p) => (
                <div key={p} className="matriz__fila">
                  <span className="matriz__etiqueta">{['', 'Baja', 'Media', 'Alta'][p]}</span>
                  {[1, 2, 3].map((i) => (
                    <div key={i} className={`matriz__celda matriz__celda--${colorNivel(p * i)}`}>
                      <small>{p * i}</small>
                      {enCelda(p, i).map((m) => (
                        <span key={m.inscripcion_id} className="matriz__materia" style={{ borderColor: m.color }}>
                          {m.materia}
                        </span>
                      ))}
                    </div>
                  ))}
                </div>
              ))}
              <div className="matriz__fila matriz__fila--pie">
                <span className="matriz__etiqueta" />
                {['Bajo', 'Medio', 'Alto'].map((t) => <span key={t} className="matriz__etiqueta">{t}</span>)}
              </div>
            </div>
            <div className="matriz__eje matriz__eje--x">Impacto</div>
          </div>

          <div className="tabla-scroll">
            <table>
              <thead>
                <tr>
                  <th>#</th><th>Materia</th><th>Riesgo</th><th>Probabilidad</th><th>Impacto</th>
                  <th>Meta</th><th>Nota necesaria</th><th>Mín. posible</th><th>Máx. posible</th>
                </tr>
              </thead>
              <tbody>
                {matrizRiesgo.map((m, n) => (
                  <tr key={m.inscripcion_id}>
                    <td>{n + 1}</td>
                    <td><span className="punto" style={{ background: m.color }} /> {m.materia}</td>
                    <td><span className={`nivel nivel--${colorNivel(m.riesgo)}`}>{m.nivel} · {m.riesgo}</span></td>
                    <td>{m.probabilidad_texto} ({m.probabilidad})</td>
                    <td>{m.impacto_texto} ({m.impacto})</td>
                    <td>{m.meta ?? '—'}</td>
                    <td>{m.nota_necesaria ?? '—'}</td>
                    <td>{m.minima_posible}</td>
                    <td>{m.maxima_posible}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {metasMal.length > 0 && (
        <div className="tarjeta tarjeta--alerta">
          <h2>Metas en peligro</h2>
          <ul className="lista-metas">
            {metasMal.map((m) => (
              <li key={m.inscripcion_id} style={{ borderColor: m.color }}>
                <b>{m.materia}</b> · meta {m.meta}
                <span>
                  {m.estado === 'inalcanzable'
                    ? `Ya no se alcanza: lo máximo posible es ${m.maxima_posible}. Considera ajustar la meta en Notas.`
                    : `Si no alcanzas a hacer ${m.entregas_en_riesgo === 1 ? 'la entrega' : `las ${m.entregas_en_riesgo} entregas`} en riesgo, lo máximo posible baja a ${m.maxima_si_se_pierde_lo_en_riesgo}.`}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="cifras cifras--plan">
        <div><span>Horas libres (próx. {plan.dias.length} días)</span><b>{horas(plan.horas_libres)}</b></div>
        <div><span>Horas que necesitas</span><b>{horas(plan.horas_necesarias)}</b></div>
        <div><span>Entregas pendientes</span><b>{plan.entregas.length}</b></div>
        <div className={enRiesgo.length ? 'cifras__mal' : ''}><span>En riesgo</span><b>{enRiesgo.length}</b></div>
      </div>

      <div className="tarjeta">
        <div className="cabecera-tabla">
          <h2>{semana === 0 ? 'Esta semana' : `Semana del ${corta(dias[0]?.fecha)}`}</h2>
          <div className="celda-acciones">
            <button className="btn btn--suave btn--mini" disabled={semana === 0} onClick={() => setSemana(semana - 1)}>← Anterior</button>
            <button className="btn btn--suave btn--mini" disabled={semana === 0} onClick={() => setSemana(0)}>Hoy</button>
            <button className="btn btn--suave btn--mini" disabled={semana >= totalSemanas - 1} onClick={() => setSemana(semana + 1)}>Siguiente →</button>
          </div>
        </div>
        <p className="tenue leyenda-plan">
          <span className="muestra muestra--provisional" /> fecha estimada del sílabo (aún no activada en Brightspace)
          <span className="muestra muestra--riesgo" /> en riesgo
        </p>

        <div className="semana">
          {dias.map((d) => (
            <section key={d.fecha} className={'dia' + (d.fecha === plan.hoy ? ' dia--hoy' : '')}>
              <header className="dia__cabecera">
                <b>{d.fecha === plan.hoy ? 'Hoy' : diaSemana(d.fecha)}</b> <span>{corta(d.fecha)}</span>
                <small>{horas(d.horas_planificadas)} de {horas(d.horas_libres)} libres</small>
              </header>
              {d.bloques.length === 0 && <p className="dia__vacio">{d.horas_libres ? 'Libre' : 'Sin tiempo de estudio'}</p>}
              {d.bloques.map((b) => {
                const e = porId[b.entrega_id]
                return (
                  <article key={`${b.entrega_id}-${b.inicio}`} style={{ borderLeftColor: e.color }}
                    className={'bloque' + (e.provisional ? ' bloque--provisional' : '') + (e.en_riesgo ? ' bloque--riesgo' : '')}
                    title={e.motivo || `${e.titulo} · vence ${corta(e.fecha)}`}>
                    <span className="bloque__hora">{b.inicio}–{b.fin}</span>
                    <span className="bloque__titulo">{e.titulo}</span>
                    <span className="bloque__materia">{e.materia}</span>
                  </article>
                )
              })}
            </section>
          ))}
        </div>
      </div>

      <div className="tarjeta">
        <h2>Orden de trabajo</h2>
        <p className="sub sub--chica">
          Primero lo que vence antes (respetando los requisitos). Si el tiempo no alcanza, se deja para después lo que menos aporta a tus metas por cada hora.
        </p>
        <div className="tabla-scroll">
          <table>
            <thead><tr><th>#</th><th>Entrega</th><th>Vence</th><th>Plan</th><th>Peso</th><th>Situación</th></tr></thead>
            <tbody>
              {plan.entregas.map((e, n) => (
                <tr key={e.id} className={e.en_riesgo ? 'fila--riesgo' : ''}>
                  <td>{n + 1}</td>
                  <td>
                    <span className="punto" style={{ background: e.color }} /> <b>{e.titulo}</b>
                    <br /><span className="tenue">{e.materia}</span>
                    {e.critica && <> <span className="insignia insignia--critica">crítica</span></>}
                  </td>
                  <td className="sin-salto">
                    {corta(e.fecha)}
                    {e.provisional && <><br /><span className="insignia">estimada</span></>}
                  </td>
                  <td className="sin-salto">
                    {e.inicio ? `${corta(e.inicio)} → ${corta(e.termina)}` : '—'}
                    <br /><span className="tenue">{horas(e.horas_planificadas)} de {horas(e.horas)}</span>
                  </td>
                  <td className="sin-salto">{e.peso_final} %<br /><span className="tenue">efectivo {e.peso_efectivo}</span></td>
                  <td>
                    {e.en_riesgo
                      ? <><span className="estado estado--mal">En riesgo · faltan {horas(e.horas_faltantes)}</span><br /><span className="tenue">{e.motivo}</span></>
                      : <span className="estado estado--ok">A tiempo</span>}
                  </td>
                </tr>
              ))}
              {plan.entregas.length === 0 && (
                <tr><td colSpan="6" className="vacio">No tienes entregas pendientes. <Link to="/entregas">Carga las de tu sílabo</Link>.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}

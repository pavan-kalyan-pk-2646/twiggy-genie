import { Check, X } from 'lucide-react'
import { useState } from 'react'
import { LoadError } from '../components/ui'
import { api, getToken } from '../lib/api'
import { STATUS, useLoad, useTitle } from '../lib/format'
import type { Evaluation as Data, EvalResult } from '../lib/types'

const SUITES = { official: 'Challenge dataset', report: 'Sample catalogue' } as const
const pct = (n: number) => `${Math.round(n * 100)}%`

function Row({ r }: { r: EvalResult }) {
  return (
    <li className="border-b border-line">
      <details className="group">
        <summary className="grid cursor-pointer grid-cols-[1.5rem_3rem_1fr_auto] items-center gap-3 py-3 hover:text-gold">
          {r.passed ? <Check className="size-5 text-gold" aria-label="Passed" /> : <X className="size-5 text-coral" aria-label="Failed" />}<span className="tabular-nums opacity-75">{r.id}</span><span className="min-w-0 truncate font-semibold">{r.scenario}</span>
          <span className="text-oat max-sm:sr-only">{r.tool_calls} tool {r.tool_calls === 1 ? 'call' : 'calls'}</span>
        </summary>
        <div className="space-y-3 pb-5 pl-[1.5rem] sm:pl-[5.25rem]">
          {r.failures.length > 0 && <p className="font-semibold text-coral">{r.failures.join('; ')}</p>}
          <p className="text-oat">Tools: {r.tools.join(', ') || 'none'}</p>
          <p className="font-semibold">Customer: {r.turns.join(' / ')}</p>
          {r.replies.map((t, i) => <p key={i} className="whitespace-pre-line border-l-2 border-gold/50 pl-3">{t.replaceAll('**', '')}</p>)}
        </div>
      </details>
    </li>
  )
}

const when = (iso: string) => new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', second: '2-digit' })
const Table = ({ head, rows, empty }: { head: string[]; rows: (string | number)[][]; empty: string }) => rows.length ? (
  <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[34rem] text-left"><thead><tr className="border-b border-gold/50">{head.map((h) => <th key={h} scope="col" className="py-2 pr-4 font-semibold">{h}</th>)}</tr></thead><tbody>{rows.map((r, i) => <tr key={i} className="border-b border-line">{r.map((c, k) => <td key={k} className={`py-2 pr-4 ${typeof c === 'number' ? 'tabular-nums' : ''}`}>{c}</td>)}</tr>)}</tbody></table></div>
) : <p className="mt-4 text-oat">{empty}</p>

type Health = { name: string; ok: boolean; detail: string }
/** Asks each part of the system a real question from this browser, when the page opens. */
async function check(): Promise<Health[]> {
  const timed = async (name: string, f: () => Promise<string>): Promise<Health> => { const t = performance.now(); try { const d = await f(); return { name, ok: true, detail: `${d}, ${Math.round(performance.now() - t)} ms` } } catch (e) { return { name, ok: false, detail: (e as Error).message } } }
  return Promise.all([
    timed('API', async () => { await api('/health'); return 'Answering' }),
    timed('Database', async () => { const r = await api<{ restaurants: number }>('/health/ready'); return `Connected, ${r.restaurants} restaurants stored` }),
    timed('MCP server', async () => {
      const r = await fetch(`${import.meta.env.VITE_API_URL ?? ''}/mcp`, { method: 'POST', headers: { Authorization: `Bearer ${getToken()}`, 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list' }) })
      const n = new Set((await r.text()).match(/"name":"[a-z_]+"/g) ?? []).size
      if (!r.ok || !n) throw new Error(`HTTP ${r.status}, no tools listed`)
      return `${n} tools listed`
    }),
  ])
}
function HealthPanel() {
  const { data } = useLoad(check, [])
  return <section className="mt-10"><h2 className="text-3xl">Health right now</h2><ul className="mt-4 grid gap-3 sm:grid-cols-3">{(data ?? [{ name: 'API' }, { name: 'Database' }, { name: 'MCP server' }] as Partial<Health>[]).map((h) => <li key={h.name} className="rounded-xl bg-plum p-4 ring-1 ring-line"><p className="flex items-center gap-2 text-lg font-bold">{h.ok === undefined ? null : h.ok ? <Check className="size-5 text-gold" /> : <X className="size-5 text-coral" />}{h.name}</p><p className="text-oat">{h.detail ?? 'Checking'}</p></li>)}</ul></section>
}

/** What this server has really done. No customer is identified anywhere in it. */
function Activity({ a }: { a: Data['activity'] }) {
  if (!a) return <section className="mt-16"><h2 className="text-3xl">Server activity</h2><p className="mt-3 text-lg">Only administrators can see this.</p></section>
  const who = (s: string) => (s === 'mcp' ? 'MCP client' : 'Genie')
  const n = a.totals
  return (
    <>
      <section className="mt-16"><h2 className="text-3xl">Accounts and orders</h2><p className="mt-3 text-lg">{n.customers} {n.customers === 1 ? 'customer' : 'customers'}, {n.evaluator_accounts} evaluator accounts, {n.orders} {n.orders === 1 ? 'order' : 'orders'}</p><Table head={['Order status', 'Orders']} rows={Object.entries(n.orders_by_status).map(([k, v]) => [STATUS[k as keyof typeof STATUS], v])} empty="" /></section>
      <section className="mt-14"><h2 className="text-3xl">Tool runs</h2><Table head={['Tool', 'Called by', 'Runs', 'Refused', 'Average']} rows={a.tools.totals.map((t) => [t.tool, who(t.source), t.runs, t.refused, `${t.average_ms} ms`])} empty="No tool has run yet. Ask Genie for something." /></section>
      <div className="mt-14 grid gap-14 lg:grid-cols-2">
        <section className="min-w-0"><h2 className="text-3xl">Latest tool runs</h2><Table head={['When', 'Tool', 'Result', 'Time']} rows={a.tools.recent.slice(0, 12).map((t) => [when(t.at), t.tool, t.ok ? 'Done' : t.error_code ?? 'Refused', `${t.ms} ms`])} empty="Nothing yet." /></section>
        <section className="min-w-0"><h2 className="text-3xl">Recent failures</h2><Table head={['When', 'Where', 'Reason']} rows={[...a.tools.refused.map((t) => [t.at, t.tool, t.error_code ?? 'Refused']), ...a.api.failures.map((f) => [f.at, f.route, `HTTP ${f.status}`])].sort((x, y) => (x[0]! < y[0]! ? 1 : -1)).slice(0, 12).map((r) => [when(r[0]!), r[1]!, r[2]!])} empty="Nothing has failed." /></section>
      </div>
      <section className="mt-14"><h2 className="text-3xl">API requests</h2><p className="mt-1 text-oat">Since the server started, {when(a.api.since)}.</p><Table head={['Request', 'Calls', 'Client errors', 'Server errors', 'Average', 'Slowest']} rows={a.api.routes.map((r) => [r.route, r.calls, r.client_errors, r.server_errors, `${r.average_ms} ms`, `${r.slowest_ms} ms`])} empty="No requests yet." /></section>
    </>
  )
}

/** Saved results from the evaluation runner, plus what this server is running right now. Every figure comes from the backend. */
export default function Evaluation() {
  useTitle('Evaluation')
  const { data, error, reload } = useLoad(() => api<Data>('/api/evaluation'), [])
  const [pick, setPick] = useState<keyof typeof SUITES>('official'), [bad, setBad] = useState(false)
  if (error) return <LoadError message={error} retry={reload} />
  if (!data) return <div className="mx-auto w-full max-w-6xl space-y-5 px-4 py-10"><div className="skeleton h-24" /><div className="skeleton h-96" /></div>
  const key = data.suites[pick] ? pick : (Object.keys(data.suites)[0] as keyof typeof SUITES | undefined), suite = key && data.suites[key], s = suite?.summary, c = data.catalogue
  const rows = suite?.results.filter((r) => !bad || !r.passed) ?? []
  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-24 pt-4 sm:px-8">
      <h1 className="text-4xl sm:text-6xl">Evaluation</h1>
      <p className="mt-3 max-w-[60ch] text-lg">Agent in use: <strong>{data.agent.is_language_model ? `${data.agent.provider}, ${data.agent.model}` : 'built-in rule-based planner. No language model is connected.'}</strong></p>
      <HealthPanel />
      {!suite || !s ? <p className="mt-10 text-lg">No evaluation has been run yet. From the backend folder, run <strong>python -m evals.run --source official</strong>.</p> : (
        <>
          <div className="mt-8 flex flex-wrap gap-2" role="group" aria-label="Evaluation suite">{(Object.keys(data.suites) as (keyof typeof SUITES)[]).map((k) => <button key={k} type="button" className="chip" aria-pressed={k === key} onClick={() => setPick(k)}>{SUITES[k]}</button>)}</div>
          <div className="mt-8 grid gap-x-14 gap-y-10 lg:grid-cols-[auto_1fr]">
            <div><p className="gilt font-display text-8xl leading-none">{pct(s.task_success_rate)}</p><p className="mt-3 text-lg">{s.passed} of {s.graded} conversations did what was asked</p><p className="text-oat">{suite.meta.generated_at}, {suite.meta.dishes.toLocaleString('en-IN')} dishes</p></div>
            <dl className="grid content-start gap-x-10 sm:grid-cols-2">
              {([['Conversations that broke a rule', pct(s.constraint_violation_rate)], ['Diet violations', s.dietary_violations], ['Allergen violations', s.allergen_violations], ['Budget violations', s.budget_violations], ['Orders without confirmation', s.confirmation_violations], ['Average tool calls', s.average_tool_calls],
                ['Average reply time', `${Math.round(s.average_turn_latency_ms)} ms`], ['Slowest 5% of replies', `over ${s.p95_turn_latency_ms} ms`], ['Model cost', s.estimated_cost_usd === null ? 'None, no model called' : `$${s.estimated_cost_usd}`]] as const).map(([k, v]) => <div key={k} className="flex justify-between gap-4 border-b border-line py-2.5"><dt>{k}</dt><dd className="font-bold tabular-nums">{v}</dd></div>)}
            </dl>
          </div>
          <div className="mt-14 flex flex-wrap items-center gap-4"><h2 className="mr-auto text-3xl">Every conversation</h2><button type="button" className="chip" aria-pressed={bad} onClick={() => setBad(!bad)}>Only failures</button></div>
          <ul className="mt-4 border-t border-gold/50">{rows.map((r) => <Row key={r.id} r={r} />)}</ul>
          {!rows.length && <p className="mt-5 text-lg">Nothing failed in this run.</p>}
        </>
      )}
      <div className="mt-16 grid gap-14 lg:grid-cols-2">
        <section><h2 className="text-3xl">Live catalogue</h2><dl className="mt-4">{([['Source', c.source === 'official' ? 'Challenge dataset' : 'Invented sample data'], ['Restaurants', c.restaurants], ['Dishes', c.dishes.toLocaleString('en-IN')], ['Closed restaurants', c.closed], ['Descriptions hidden for containing instructions', c.withheld_descriptions], ['Dishes without allergen data', c.dishes_without_allergen_data]] as const).map(([k, v]) => <div key={k} className="flex justify-between gap-4 border-b border-line py-2.5"><dt>{k}</dt><dd className="text-right font-bold">{v}</dd></div>)}</dl></section>
        <section><h2 className="text-3xl">MCP tools</h2><ul className="mt-4">{data.tools.map((t) => <li key={t.name} className="border-b border-line py-2.5"><p className="font-bold">{t.name}<span className="font-normal text-oat">, {t.read_only ? 'reads only' : t.destructive ? 'asks before acting' : 'changes the cart or bill'}</span></p></li>)}</ul></section>
      </div>
      <Activity a={data.activity} />
      {data.history.length > 0 && (
        <section className="mt-16"><h2 className="text-3xl">Past runs</h2>
          <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[40rem] text-left"><thead><tr className="border-b border-gold/50">{['When', 'Suite', 'Agent', 'Passed', 'Rule breaks', 'Reply time'].map((h) => <th key={h} scope="col" className="py-2 pr-4 font-semibold">{h}</th>)}</tr></thead>
            <tbody>{[...data.history].reverse().map((h, i) => <tr key={i} className="border-b border-line"><td className="py-2 pr-4">{h.at}</td><td className="pr-4">{SUITES[h.suite as keyof typeof SUITES] ?? h.suite}</td><td className="pr-4">{h.agent}</td><td className="pr-4 tabular-nums">{h.passed} of {h.graded}</td><td className="pr-4 tabular-nums">{pct(h.constraint_violation_rate)}</td><td className="tabular-nums">{Math.round(h.average_turn_latency_ms)} ms</td></tr>)}</tbody></table></div>
        </section>
      )}
    </div>
  )
}

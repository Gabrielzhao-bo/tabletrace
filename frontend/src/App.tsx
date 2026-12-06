import TasteRecommendations from './TasteRecommendations'
import SampleDemo from './SampleDemo'
import NearbySearch from './NearbySearch'
import { useState, type FormEvent } from 'react'


type Restaurant = {
  id: number
  name: string
  walk_minutes: number
  vegetarian: boolean
  quiet_score: number
  violations?: string[]
}

type Comparison = {
  baseline: Restaurant[]
  filtered: Restaurant[]
  trace?: {
    model: string
    tool: string
    arguments: {
      max_walk_minutes: number
      vegetarian_only: boolean
    }
    filtered_count: number
  }
}

function ResultColumn({
  title,
  restaurants,
}: {
  title: string
  restaurants: Restaurant[]
}) {
  return (
    <section>
      <h2>{title}</h2>
      {restaurants.length === 0 && <p>No restaurants match these filters.</p>}

      {restaurants.map((restaurant, index) => (
        <article
          key={restaurant.id}
          style={{
            border: '1px solid #ccc',
            borderRadius: 12,
            padding: 16,
            marginBottom: 12,
          }}
        >
          <h3>{index + 1}. {restaurant.name}</h3>
          <p>
            {restaurant.walk_minutes} min walk · Quiet score {restaurant.quiet_score}/10
          </p>
          <p>{restaurant.vegetarian ? 'Vegetarian main available' : 'No vegetarian main'}</p>
          {restaurant.violations?.map((violation) => (
            <p key={violation} style={{ color: '#b42318', fontWeight: 700 }}>
              Constraint failed — {violation}
            </p>
          ))}
        </article>
      ))}
    </section>
  )
}

export default function App() {
  const [minutes, setMinutes] = useState('15')
  const [vegetarianOnly, setVegetarianOnly] = useState(true)
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)
    const [diningRequest, setDiningRequest] = useState(
    'Find a quiet place within a 15-minute walk with a vegetarian main.',
  )

  async function runAgent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const message = diningRequest.trim()
    if (!message || loading) return

    setLoading(true)
    setComparison(null)
    setStatus('Gemini is reading your request…')

    try {
      const response = await fetch('/api/agent/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      })

      if (!response.ok) {
        setStatus(`Agent request failed (HTTP ${response.status}). Check the Python terminal.`)
        return
      }

      const data: Comparison = await response.json()
      setComparison(data)
      setStatus('Agent comparison complete.')
    } catch {
      setStatus('Could not reach the API. Check that the Python server is running.')
    } finally {
      setLoading(false)
    }
  }

  async function runComparison(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoading(true)
    setComparison(null)
    setStatus('Comparing…')

    const params = new URLSearchParams({
      max_walk_minutes: minutes,
      vegetarian_only: String(vegetarianOnly),
    })

    try {
      const response = await fetch(`/api/compare?${params}`)
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`)
      }

      const data: Comparison = await response.json()
      setComparison(data)
      setStatus(
        `Run completed for a ${minutes}-minute limit${
          vegetarianOnly ? ' with a vegetarian main required' : ''
        }.`,
      )
    } catch {
      setStatus('Comparison failed. Check the Python terminal.')
    } finally {
      setLoading(false)
    }
  }

   if (import.meta.env.MODE === 'public-demo') {
    return (
      <main style={{ maxWidth: 760, margin: '0 auto', padding: 24 }}>
        <h1>TableTrace</h1>
        <SampleDemo />
      </main>
    )
  }

  return (
    <main style={{ maxWidth: 900, margin: '0 auto', padding: 24 }}>
      <h1>TableTrace</h1>
            <SampleDemo />
            <NearbySearch />
                  <TasteRecommendations />
            <details style={{ marginTop: 32, textAlign: 'left' }}>
        <summary>Retrieval comparison · Sample data</summary>
        <p>
          Compare quiet-score ranking with filtering by walking time
          and vegetarian options.
        </p>
            <form onSubmit={runAgent}>
        <label htmlFor="dining-request">What are you looking for?</label>
        <br />
        <textarea
          id="dining-request"
          rows={3}
          maxLength={500}
          required
          value={diningRequest}
          onChange={(event) => setDiningRequest(event.target.value)}
          style={{ width: '100%', maxWidth: 600 }}
        />
        <br />
        <button disabled={loading || !diningRequest.trim()}>
          Run with Gemini
        </button>
      </form>
      <hr />
      <form onSubmit={runComparison}>
        <label>
          Maximum walk (minutes){' '}
          <input
            type="number"
            min="1"
            max="60"
            required
            value={minutes}
            onChange={(event) => setMinutes(event.target.value)}
          />
        </label>
        <p>
          <label>
            <input
              type="checkbox"
              checked={vegetarianOnly}
              onChange={(event) => setVegetarianOnly(event.target.checked)}
            />
            Requires a vegetarian main
          </label>
        </p>
        <button disabled={loading}>Compare search strategies</button>
      </form>

      <p role="status">{status}</p>
            {comparison?.trace && (
        <details style={{ textAlign: 'left', marginBottom: 16 }}>
          <summary>Tool trace</summary>
          <p>Model: {comparison.trace.model}</p>
          <p>Tool: {comparison.trace.tool}</p>
          <pre style={{ overflowX: 'auto' }}>
            {JSON.stringify(comparison.trace.arguments, null, 2)}
          </pre>
          <p>Filtered results: {comparison.trace.filtered_count}</p>
        </details>
      )}

      {comparison && (
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 280px), 1fr))',
          gap: 24,
          textAlign: 'left',
        }}>
          <ResultColumn title="Rank by quiet score" restaurants={comparison.baseline} />
          <ResultColumn title="Filter, then rank" restaurants={comparison.filtered} />
        </div>
      )}
            </details>
    </main>
  )
}
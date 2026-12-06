import { useState, type FormEvent } from 'react'

type Recommendations = {
  favorite: string
  max_walk_minutes: number
  matches: {
    id: string
    name: string
    walk_seconds: number
    alex_rating: number
    shared_vibes: string[]
  }[]
  excluded: { name: string; reason: string }[]
  trace?: {
    tool: string
    arguments: {
      max_walk_minutes: number
      min_alex_rating: number
    }
    matched_count: number
  }
}

export default function TasteRecommendations() {
  const [minutes, setMinutes] = useState('5')
  const [message, setMessage] = useState(
    'Find somewhere like my usual Friday spot within five minutes that Alex rated at least four stars.',
  )
  const [result, setResult] = useState<Recommendations | null>(null)
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)

  async function search(
    event: FormEvent<HTMLFormElement>,
    mode: 'manual' | 'gemini',
  ) {
    event.preventDefault()
    if (loading || (mode === 'gemini' && !message.trim())) return

    setLoading(true)
    setResult(null)
    setStatus('Finding recommendations…')

    try {
      const params = new URLSearchParams({ max_walk_minutes: minutes })
      const response =
        mode === 'gemini'
          ? await fetch('/api/agent/sample-recommendations', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ message: message.trim() }),
            })
          : await fetch(`/api/sample/recommendations?${params}`)

      if (!response.ok) {
        setStatus(`Recommendation failed (HTTP ${response.status}).`)
        return
      }

      const data: Recommendations = await response.json()
      setResult(data)
      setStatus('')
    } catch {
      setStatus('Could not load recommendations. Check that FastAPI is running.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section aria-labelledby="taste-heading">
      <h2 id="taste-heading">Find a place like your Friday favorite</h2>
      <p>Sample dining history and Alex’s ratings</p>

      <form onSubmit={(event) => search(event, 'manual')}>
        <label>
          Maximum walk (minutes){' '}
          <input
            type="number"
            min={1}
            max={60}
            required
            value={minutes}
            onChange={(event) => setMinutes(event.target.value)}
          />
        </label>{' '}
        <button type="submit" disabled={loading}>
          Find recommendations
        </button>
      </form>

      <form onSubmit={(event) => search(event, 'gemini')}>
        <p>
          <label htmlFor="taste-request">Describe what you want</label>
          <br />
          <textarea
            id="taste-request"
            rows={3}
            maxLength={500}
            required
            value={message}
            onChange={(event) => setMessage(event.target.value)}
            style={{ width: '100%', maxWidth: 600 }}
          />
        </p>
        <button type="submit" disabled={loading || !message.trim()}>
          Find recommendations with Gemini
        </button>
      </form>

      <p role="status">
        {result
          ? `${result.matches.length} matches within ${result.max_walk_minutes} minutes.`
          : status}
      </p>

      {result?.trace && (
        <details style={{ textAlign: 'left' }}>
          <summary>Recommendation tool trace</summary>
          <p>Tool: {result.trace.tool}</p>
          <p>Walking limit: {result.trace.arguments.max_walk_minutes} min</p>
          <p>Minimum Alex rating: {result.trace.arguments.min_alex_rating}/5</p>
        </details>
      )}

      {result && (
        <div style={{ textAlign: 'left' }}>
          {result.matches.length === 0 && <p>No restaurants match these conditions.</p>}

          <ol>
            {result.matches.map((restaurant) => (
              <li key={restaurant.id}>
                <strong>{restaurant.name}</strong>
                {' · '}
                {Math.floor(restaurant.walk_seconds / 60)} min{' '}
                {restaurant.walk_seconds % 60} sec
                <details>
                  <summary>Why this restaurant?</summary>
                  <p>Alex rated it {restaurant.alex_rating}/5.</p>
                  <p>
                    Shared atmosphere with {result.favorite}:{' '}
                    {restaurant.shared_vibes.join(', ') || 'none'}.
                  </p>
                </details>
              </li>
            ))}
          </ol>

          {result.excluded.length > 0 && (
            <details>
              <summary>Why were other restaurants excluded?</summary>
              <ul>
                {result.excluded.map(({ name, reason }) => (
                  <li key={name}>{name} · {reason}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </section>
  )
}
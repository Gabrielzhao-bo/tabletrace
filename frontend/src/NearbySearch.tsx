import { useState, type FormEvent } from 'react'

type NearbyResult = {
  origin: string
  max_walk_minutes: number
  candidate_count: number
  unknown_route_count: number
    trace?: {
    model: string
    tool: string
    arguments: { max_walk_minutes: number }
    previous_max_walk_minutes: number | null
    candidate_count: number
    matched_count: number
  }
  restaurants: {
    name: string | null
    address: string | null
    walk_seconds: number
    walk_minutes: number
  }[]
}

function walkingDirections(address: string) {
  const params = new URLSearchParams({
    api: '1',
    origin: 'Ohio Union, 1739 N High St, Columbus, OH',
    destination: address,
    travelmode: 'walking',
  })

  return `https://www.google.com/maps/dir/?${params}`
}

export default function NearbySearch() {
  const [minutes, setMinutes] = useState('15')
    const [previousLimit, setPreviousLimit] = useState<number | null>(null)
    const [request, setRequest] = useState(
    'Find restaurants within a ten-minute walk of Ohio Union.',
  )
  const [result, setResult] = useState<NearbyResult | null>(null)
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)

    async function search(
    event: FormEvent<HTMLFormElement>,
    mode: 'manual' | 'gemini' = 'manual',
  ) {
    event.preventDefault()
    if (loading || (mode === 'gemini' && !request.trim())) return

    setLoading(true)
    setResult(null)
    setStatus('Searching near Ohio Union…')

    try {
      const params = new URLSearchParams({ max_walk_minutes: minutes })
      const response = mode === 'gemini'
        ? await fetch('/api/agent/nearby-restaurants', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({
              message: request.trim(),
              previous_max_walk_minutes: previousLimit,
            }),
          })
        : await fetch(`/api/nearby-restaurants?${params}`)
      const data = await response.json()

      if (!response.ok) {
        setStatus(
          typeof data.detail === 'string'
            ? data.detail
            : `Search failed (HTTP ${response.status}).`,
        )
        return
      }

      setResult(data)
            setPreviousLimit(data.max_walk_minutes)
      setStatus('')
    } catch {
      setStatus('Could not reach the search API. Check the Python terminal.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <section aria-labelledby="nearby-heading">
      <h2 id="nearby-heading">Restaurants near Ohio Union</h2>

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
          Search near Ohio Union
        </button>
      </form>

      <form onSubmit={(event) => search(event, 'gemini')}>
        <p>
          <label htmlFor="ohio-union-request">
            Describe your walking limit from Ohio Union
          </label>
          <br />
          <input
            id="ohio-union-request"
            value={request}
            onChange={(event) => setRequest(event.target.value)}
            maxLength={500}
            required
            style={{ width: '100%', maxWidth: 540 }}
          />
        </p>
        <button type="submit" disabled={loading || !request.trim()}>
          Search with Gemini
        </button>
      </form>

      {result?.trace && (
        <details style={{ textAlign: 'left', marginTop: 16 }}>
          <summary>Nearby search tool trace</summary>
                    {result.trace.previous_max_walk_minutes != null && (
            <p>
              Walking limit: {result.trace.previous_max_walk_minutes} →{' '}
              {result.trace.arguments.max_walk_minutes} minutes
            </p>
          )}
          <p>Model: {result.trace.model}</p>
          <p>Tool: {result.trace.tool}</p>
          <pre>{JSON.stringify(result.trace.arguments, null, 2)}</pre>
          <p>
            {result.trace.matched_count} matches from{' '}
            {result.trace.candidate_count} Google Places candidates.
          </p>
        </details>
      )}
      <div role="status">
        {status}
        {result && (
          <p>
            {result.restaurants.length} of {result.candidate_count} candidates
            within {result.max_walk_minutes} minutes of {result.origin}.
            {result.unknown_route_count > 0 &&
              ` Walking time unavailable for ${result.unknown_route_count}.`}
          </p>
        )}
      </div>

      {result && (
        <div style={{ textAlign: 'left' }}>
          <p><small translate="no">Google Maps</small></p>

          {result.restaurants.length === 0 && (
            <p>No candidates match this walking limit.</p>
          )}

          {result.restaurants.map((restaurant, index) => (
            <article
              key={`${restaurant.name}-${restaurant.address}-${index}`}
              style={{
                border: '1px solid #ccc',
                borderRadius: 12,
                padding: 16,
                marginBottom: 12,
              }}
            >
              <h3>{restaurant.name ?? 'Unnamed restaurant'}</h3>
              <p>
  Estimated walk: {Math.floor(Math.ceil(restaurant.walk_seconds) / 60)} min{' '}
  {Math.ceil(restaurant.walk_seconds) % 60} sec
</p>
              {restaurant.address && (
                <>
                  <p>{restaurant.address}</p>
                  <a
                    href={walkingDirections(restaurant.address)}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Open walking directions in Google Maps
                  </a>
                </>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
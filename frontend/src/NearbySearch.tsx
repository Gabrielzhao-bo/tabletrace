import './search-panels.css'
import { useState, type FormEvent } from 'react'

type ChatFilters = {
  max_walk_minutes: number
  cuisine: string
  min_rating: number | null
}

type ChatMessage = {
  role: 'user' | 'assistant'
  text: string
}

type NearbyResult = {
  applied_filters?: ChatFilters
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
    rating?: number | null
    rating_count?: number | null
  }[]
}
const embedKey = import.meta.env.VITE_GOOGLE_MAPS_EMBED_KEY

function walkingMap(address: string) {
  const params = new URLSearchParams({
    key: embedKey,
    origin: 'Ohio Union, 1739 N High St, Columbus, OH',
    destination: address,
    mode: 'walking',
  })

  return `https://www.google.com/maps/embed/v1/directions?${params}`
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
      const [request, setRequest] = useState('')
  const [chat, setChat] = useState<ChatMessage[]>([])
  const [previousFilters, setPreviousFilters] = useState<ChatFilters | null>(null)
   
  const [result, setResult] = useState<NearbyResult | null>(null)
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedRoute, setSelectedRoute] = useState<number | null>(null)

  async function search(
    event: FormEvent<HTMLFormElement>,
    mode: 'manual' | 'gemini',
  ) {
    event.preventDefault()
    const message = request.trim()
    if (loading || (mode === 'gemini' && !message)) return

    setLoading(true)
    setStatus('Searching near Ohio Union…')

    if (mode === 'gemini') {
      setChat((messages) => [...messages, { role: 'user', text: message }])
      setRequest('')
    }

    try {
      const params = new URLSearchParams({ max_walk_minutes: minutes })
      const response =
        mode === 'gemini'
          ? await fetch('/api/agent/nearby-restaurants', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                message,
                previous_filters: previousFilters,
              }),
            })
          : await fetch(`/api/nearby-restaurants?${params}`)

      if (!response.ok) {
        const error = await response.json().catch(() => null)
        const detail = error?.detail
        setStatus(
          typeof detail === 'string'
            ? detail
            : `Search failed (HTTP ${response.status}).`,
        )
        return
      }

      const data: NearbyResult = await response.json()
      setSelectedRoute(null)
      setResult(data)
      setStatus('')

      if (mode === 'gemini' && data.applied_filters) {
        const filters = data.applied_filters
        setPreviousFilters(filters)

        const cuisine = filters.cuisine === 'any' ? 'Any cuisine' : filters.cuisine
        const rating = filters.min_rating === null
          ? 'any rating'
          : `${filters.min_rating}+ stars`

        const count = data.restaurants.length
        const text = count === 0
          ? `No matches. ${cuisine} · ${filters.max_walk_minutes} min · ${rating}. Try a longer walk or a lower rating.`
          : `Showing ${count} matches. ${cuisine} · ${filters.max_walk_minutes} min · ${rating}.`

        setChat((messages) => [...messages, { role: 'assistant', text }])
      }
    } catch {
      setStatus('Could not reach the search API. Check the Python terminal.')
    } finally {
      setLoading(false)
    }
  }


  
     return (
    <section className="search-panel" aria-labelledby="nearby-heading">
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

      <div className="nearby-layout">
        <div className="dining-chat">
          <h3>Dining assistant</h3>

          <div className="dining-chat-log" role="log" aria-label="Dining chat">
            {chat.map((message, index) => (
              <p
                key={index}
                className={`dining-message dining-message-${message.role}`}
              >
                <strong>{message.role === 'user' ? 'You' : 'TableTrace'}</strong>
                {' · '}
                {message.text}
              </p>
            ))}
          </div>

          <form
            className="dining-chat-form"
            onSubmit={(event) => search(event, 'gemini')}
          >
            <input
              aria-label="Message the dining assistant"
              placeholder="Korean food within 20 minutes, at least 4.3 stars"
              value={request}
              onChange={(event) => setRequest(event.target.value)}
              maxLength={500}
              required
            />
            <button type="submit" disabled={loading || !request.trim()}>
              {loading ? 'Searching…' : 'Send'}
            </button>
          </form>
        </div>

        <div className="nearby-results">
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

          {result?.trace && (
            <details>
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

          {result && (
            <>
              <p><small translate="no">Google Maps</small></p>

              {result.restaurants.length === 0 && (
                <p>No restaurants match these filters.</p>
              )}

              {result.restaurants.map((restaurant, index) => {
                const seconds = Math.ceil(restaurant.walk_seconds)
                const address = restaurant.address
                const routeOpen = selectedRoute === index

                return (
                  <article key={`${restaurant.name}-${address}-${index}`}>
                    <h3>{restaurant.name ?? 'Unnamed restaurant'}</h3>
                    <p>
                      Estimated walk: {Math.floor(seconds / 60)} min{' '}
                      {seconds % 60} sec
                    </p>
                    <p>
                      {restaurant.rating != null
                        ? `Google rating: ${restaurant.rating.toFixed(1)}/5`
                        : 'Google rating unavailable'}
                      {restaurant.rating_count != null &&
                        ` · ${restaurant.rating_count.toLocaleString()} ratings`}
                    </p>

                    {address && (
                      <>
                        <p>{address}</p>
                        <a
                          href={walkingDirections(address)}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          Open walking directions in Google Maps
                        </a>

                        {embedKey && (
                          <>
                            <button
                              type="button"
                              className="route-button"
                              aria-expanded={routeOpen}
                              onClick={() => setSelectedRoute(routeOpen ? null : index)}
                            >
                              {routeOpen ? 'Hide walking route' : 'Preview walking route'}
                            </button>

                            {routeOpen && (
                              <iframe
                                className="route-map"
                                title={`Walking directions to ${restaurant.name ?? address}`}
                                src={walkingMap(address)}
                                loading="lazy"
                                referrerPolicy="strict-origin-when-cross-origin"
                                allowFullScreen
                              />
                            )}
                          </>
                        )}
                      </>
                    )}
                  </article>
                )
              })}
            </>
          )}
        </div>
      </div>
    </section>
  )
}
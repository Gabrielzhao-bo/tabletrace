import { useState } from 'react'

const sampleRestaurants = [
  { id: 'maple-counter', name: 'Maple Counter', walkSeconds: 150 },
  { id: 'campus-bowl', name: 'Campus Bowl', walkSeconds: 300 },
  { id: 'high-street-kitchen', name: 'High Street Kitchen', walkSeconds: 302 },
]

export default function SampleDemo() {
  const [limit, setLimit] = useState<10 | 5 | null>(null)
    const [saveStatus, setSaveStatus] = useState('')
  const [saving, setSaving] = useState(false)
    const [pendingId, setPendingId] = useState<string | null>(null)
  const canSave = import.meta.env.MODE !== 'public-demo'

  async function saveRestaurant(id: string, name: string) {
        if (saving) return

    setPendingId(null)
    setSaving(true)
    setSaveStatus('Saving…')

    try {
      const response = await fetch('/api/shortlist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ restaurant_id: id }),
      })

      if (!response.ok) {
        setSaveStatus(`Could not save ${name} (HTTP ${response.status}).`)
        return
      }

      const data: { created: boolean } = await response.json()
      setSaveStatus(data.created ? `Saved ${name}.` : `${name} is already saved.`)
    } catch {
      setSaveStatus('Could not reach the API. Check that FastAPI is running.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section aria-labelledby="sample-demo-heading">
      <h2 id="sample-demo-heading">Interactive demo</h2>
      <p>Sample data · Walking-time filter</p>

      <button type="button" onClick={() => setLimit(10)}>
        Try sample demo
      </button>{' '}
      <button type="button" disabled={limit !== 10} onClick={() => setLimit(5)}>
        Actually, make it five
      </button>

      {limit !== null && (
        <>
          <p role="status">
            {limit === 5 ? 'Walking limit changed from 10 to 5 minutes.' : 'Walking limit: 10 minutes.'}
          </p>
          <ul style={{ textAlign: 'left' }}>
                        {sampleRestaurants.map(({ id, name, walkSeconds }) => {
  const overBy = walkSeconds - limit * 60

  return (
    <li key={id}>
      <strong>{name}</strong>
      {' · '}
      {Math.floor(walkSeconds / 60)} min {walkSeconds % 60} sec
      {' · '}
      {overBy > 0 ? `Excluded: ${overBy} sec over limit` : 'Eligible'}

            {canSave && overBy <= 0 && (
        pendingId === id ? (
          <div>
            <p>Save {name} to your shortlist?</p>
            <button
              type="button"
              disabled={saving}
              onClick={() => saveRestaurant(id, name)}
            >
              Confirm save
            </button>{' '}
            <button type="button" onClick={() => setPendingId(null)}>
              Cancel
            </button>
          </div>
        ) : (
          <>
            {' '}
            <button
              type="button"
              disabled={saving}
              onClick={() => {
                setSaveStatus('')
                setPendingId(id)
              }}
            >
              Save to shortlist
            </button>
          </>
        )
      )}
    </li>
  )
})}
          </ul>
        </>
      )}
            {canSave && <p role="status">{saveStatus}</p>}
    </section>
  )
}
import { useState } from 'react'

const sampleRestaurants = [
  { name: 'Maple Counter', walkSeconds: 150 },
  { name: 'Campus Bowl', walkSeconds: 300 },
  { name: 'High Street Kitchen', walkSeconds: 302 },
]

export default function SampleDemo() {
  const [limit, setLimit] = useState<10 | 5 | null>(null)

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
            {sampleRestaurants.map(({ name, walkSeconds }) => {
              const overBy = walkSeconds - limit * 60

              return (
                <li key={name}>
                  <strong>{name}</strong>
                  {' · '}
                  {Math.floor(walkSeconds / 60)} min {walkSeconds % 60} sec
                  {' · '}
                  {overBy > 0 ? `Excluded: ${overBy} sec over limit` : 'Eligible'}
                </li>
              )
            })}
          </ul>
        </>
      )}
    </section>
  )
}
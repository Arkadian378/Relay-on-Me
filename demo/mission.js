// The last sample is an endpoint, so a run of 101 samples spans 10 seconds.
export const hz = 10
export const panels = ['A', 'B', 'C']
export const limit = -72
export const end = run => (run.rows.length - 1) / hz

export function unpack({samples, events}) {
  const rows = samples.map(([x, y, a, u, v, b, sr, rb, sb]) => ({
    scout: [x, y, a], relay: [u, v, b],
    links: {sr: {dbm: sr}, rb: {dbm: rb}, sb: {dbm: sb}}
  }))
  return {rows, events}
}

export function status(event, time) {
  if (event.confirmed != null && time >= event.confirmed) return 'Confirmed'
  if (event.received != null && time >= event.received) return 'At base'
  if (time >= event.capture) return 'In queue'
  return 'Pending'
}

export function at(run, tick) {
  const index = Math.min(tick, run.rows.length - 1)
  const time = index / hz
  const states = panels.map(p => status(run.events[p], time))
  const first = states.indexOf('In queue')
  if (first >= 0 && !states.includes('At base')) states[first] = 'Sending'
  const acks = panels.filter((p, i) => states[i] === 'Confirmed')
  if (index === run.rows.length - 1) {
    states.forEach((s, i) => {
      if (s !== 'Confirmed') states[i] = 'Timed out'
    })
  }
  return {index, time, acks, states, row: run.rows[index]}
}

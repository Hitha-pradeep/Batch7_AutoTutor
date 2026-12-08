export default function AgentMeta({ meta }) {
  if (!meta) return null
  const agents = meta.agents_run || []
  if (agents.length === 0) return null

  return (
    <div style={{ marginTop: 10, display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
      {agents.map((a) => (
        <span
          key={a}
          className="pill"
          style={{ background: 'var(--panel-raised)', color: 'var(--teal)', fontSize: 11 }}
          title="Specialized agent that contributed to this response"
        >
          🤖 {a.replace(/_/g, ' ')}
        </span>
      ))}
    </div>
  )
}

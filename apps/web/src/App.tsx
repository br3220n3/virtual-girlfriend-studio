import { useEffect, useState } from 'react'
import { api, type Character, type User } from './api'
import Login from './pages/Login'
import Shell from './components/Shell'

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const [character, setCharacter] = useState<Character | null>(null)

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null))
  }, [])

  useEffect(() => {
    if (user) api.character().then(setCharacter).catch(() => setCharacter(null))
  }, [user])

  if (user === undefined) return <div className="splash">Caricamento…</div>
  if (user === null) return <Login onLogin={setUser} />
  if (!character) return <div className="splash">Preparo il personaggio…</div>

  return (
    <Shell
      user={user}
      character={character}
      onCharacterChange={setCharacter}
      onLogout={async () => {
        await api.logout().catch(() => undefined)
        setUser(null)
        setCharacter(null)
      }}
    />
  )
}

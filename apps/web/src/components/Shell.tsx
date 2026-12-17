import { useState } from 'react'
import type { Character, User } from '../api'
import Chat from '../pages/Chat'
import Gallery from '../pages/Gallery'
import Identity from '../pages/Identity'
import Memories from '../pages/Memories'
import Settings from '../pages/Settings'

type Page = 'chat' | 'profile' | 'memories' | 'gallery' | 'settings'

const TITLES: Record<Page, string> = {
  chat: 'La vostra conversazione',
  profile: 'Identità del personaggio',
  memories: 'Ricordi',
  gallery: 'Galleria personale',
  settings: 'Impostazioni',
}

type Props = {
  user: User
  character: Character
  onCharacterChange: (c: Character) => void
  onLogout: () => void
}

export default function Shell({ user, character, onCharacterChange, onLogout }: Props) {
  const [page, setPage] = useState<Page>('chat')
  const sheet = character.sheet

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          VIRTUAL <span>GIRLFRIEND</span>
        </div>
        <div className="pill">PROVIDER DI PROVA</div>
      </header>
      <div className="layout">
        <aside className="side">
          <div className="avatar">
            <small>Ritratto provvisorio</small>
          </div>
          <div>
            <div className="name">{sheet.name}</div>
            <div className="sub">{sheet.narrative_age} anni · personaggio AI originale</div>
          </div>
          <nav className="nav">
            {(Object.keys(TITLES) as Page[]).map((p) => (
              <button key={p} className={p === page ? 'active' : ''} onClick={() => setPage(p)}>
                {{ chat: '♡ Conversazione', profile: 'Identità', memories: 'Ricordi', gallery: 'Galleria', settings: 'Impostazioni' }[p]}
              </button>
            ))}
          </nav>
          <div className="note">
            Sei collegato come {user.display_name}. Le risposte arrivano da un provider di prova, senza costi.
          </div>
        </aside>
        <main className="main">
          <div className="mainhead">
            <h2>{TITLES[page]}</h2>
            <span className="status">● Online</span>
          </div>
          {page === 'chat' && <Chat user={user} character={character} />}
          {page === 'profile' && <Identity character={character} onChange={onCharacterChange} />}
          {page === 'memories' && <Memories name={sheet.name} />}
          {page === 'gallery' && <Gallery />}
          {page === 'settings' && <Settings onLogout={onLogout} />}
        </main>
      </div>
    </div>
  )
}

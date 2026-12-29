// Client minimale per l'API. I cookie di sessione viaggiano da soli: stesso dominio.

export type User = { username: string; display_name: string }
export type CharacterSheet = {
  name: string
  narrative_age: number
  appearance: { hair: string; eyes: string; skin: string; freckles: string; face: string; style: string }
  origins: string
  city: string
  job: string
  education: string
  personal_project: string
  core: string
  traits: { name: string; how: string; when: string; level: number }[]
  flaws: { name: string; level: number }[]
  voice: string[]
  tone_examples: { mood: string; text: string }[]
  tastes: { area: string; loves: string; dislikes: string; level: number }[]
  favorite_topics: string[]
  relationship: string[]
  behaviors: string[]
  backstory: string[]
  rules: string[]
  look?: Look | null
}
export type Look = {
  hair_color: string
  hair_length: number
  hair_wave: number
  bangs: boolean
  eye_color: string
  skin_tone: string
  freckles: number
  height: number
  build: number
  tone: number
  bust: number
  hips: number
  waist: number
  makeup: 'nessuno' | 'naturale' | 'glam'
  lip_color: string
  outfit: 'abito' | 'casual' | 'sportivo'
  outfit_color: string
}
export type LookCatalog = Record<string, Record<string, { hex: string; it: string; en: string }>>
export type Character = { version: number; sheet: CharacterSheet }
export type Levels = { traits: Record<string, number>; tastes: Record<string, number>; flaws: Record<string, number> }
export type Personality = Pick<CharacterSheet, 'traits' | 'flaws' | 'behaviors' | 'backstory'>
export type Conversation = { id: string; title: string; updated_at: string }
export type Usage = {
  messages_today: number
  cost_today_usd: number
  cost_month_usd: number
  daily_message_limit: number
  daily_budget_usd: number
  monthly_budget_usd: number
  model: { id: string; name: string; content_policy: string; free: boolean; provider: string; mock: boolean }
}
export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
  model_id?: string | null
  image_url?: string | null
  spontaneous_kind?: string | null
}
export type SpontaneousKind = 'buongiorno' | 'giorno' | 'sera' | 'ricordo'
export type SpontaneousSettings = {
  enabled: boolean
  per_day: number
  days: number[]
  window_start: string
  window_end: string
  quiet_start: string | null
  quiet_end: string | null
  kinds: SpontaneousKind[]
  silent: boolean
}
export type SpontaneousState = SpontaneousSettings & {
  next_at: string | null
  kinds_catalog: Record<SpontaneousKind, string>
  devices: number
  vapid_public_key: string
}

export type MemoryCategory = 'fact' | 'preference' | 'episode' | 'topic' | 'temporary'
export type Memory = {
  id: string
  category: MemoryCategory
  content: string
  importance: number
  status: 'active' | 'archived'
  source: 'auto' | 'manual'
  created_at: string
  updated_at: string
  expires_at: string | null
  last_used_at: string | null
  use_count: number
  similarity: number | null
}
export type MemoryState = {
  enabled: boolean
  total: number
  active: number
  archived: number
  pending_conversations: number
  extract_every: number
  embedding_model: string
  categories: Record<MemoryCategory, string>
  last_run: { at: string; added: number; updated: number; archived: number; error: string | null; model_id: string } | null
}
export type Shot = 'auto' | 'selfie' | 'mirror' | 'outfit' | 'friend' | 'pro'
export type GeneratedImage = { name: string; url: string; created_at: string }
export type Voice = { id: string; label: string; free: boolean; available: boolean }
export type VoiceState = { default: string; voices: Voice[] }
export type Clip = { name: string; url: string }
export type MemoryPatch = Partial<Pick<Memory, 'category' | 'content' | 'importance' | 'status'>> & { clear_expiry?: boolean }

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init.headers ?? {}) },
    credentials: 'same-origin',
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = (await res.json()).detail ?? detail
    } catch {
      /* risposta senza JSON */
    }
    throw new ApiError(res.status, typeof detail === 'string' ? detail : 'Errore')
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

export const api = {
  me: () => request<User>('/api/auth/me'),
  login: (username: string, password: string) =>
    request<User>('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  character: () => request<Character>('/api/character'),
  rename: (name: string) => request<Character>('/api/character/name', { method: 'PATCH', body: JSON.stringify({ name }) }),
  setPersonality: (p: Personality) =>
    request<Character>('/api/character/personality', { method: 'PUT', body: JSON.stringify(p) }),
  setLevels: (levels: Levels) =>
    request<Character>('/api/character/levels', { method: 'PATCH', body: JSON.stringify(levels) }),
  look: () => request<{ look: Look; catalog: LookCatalog }>('/api/character/look'),
  setLook: (look: Look) => request<Character>('/api/character/look', { method: 'PUT', body: JSON.stringify(look) }),
  conversations: () => request<Conversation[]>('/api/conversations'),
  newConversation: () => request<Conversation>('/api/conversations', { method: 'POST' }),
  messages: (id: string) => request<Message[]>(`/api/conversations/${id}/messages`),
  usage: () => request<Usage>('/api/usage'),
  memoryState: () => request<MemoryState>('/api/memories/state'),
  setMemoryEnabled: (enabled: boolean) =>
    request<MemoryState>('/api/memories/settings', { method: 'PUT', body: JSON.stringify({ enabled }) }),
  memories: (q?: string) => request<Memory[]>(`/api/memories${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  addMemory: (m: { category: MemoryCategory; content: string; importance: number }) =>
    request<Memory>('/api/memories', { method: 'POST', body: JSON.stringify(m) }),
  editMemory: (id: string, patch: MemoryPatch) =>
    request<Memory>(`/api/memories/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  deleteMemory: (id: string) => request<void>(`/api/memories/${id}`, { method: 'DELETE' }),
  deleteAllMemories: () => request<void>('/api/memories?confirm=CANCELLA', { method: 'DELETE' }),
  images: () => request<GeneratedImage[]>('/api/images'),
  clips: () => request<Clip[]>('/api/images/clips'),
  createImage: (scene: string, orientation: 'portrait' | 'square' | 'landscape', shot: Shot) =>
    request<GeneratedImage>('/api/images', { method: 'POST', body: JSON.stringify({ scene, orientation, shot }) }),
  spontaneous: () => request<SpontaneousState>('/api/notifications/settings'),
  setSpontaneous: (s: SpontaneousSettings) =>
    request<SpontaneousState>('/api/notifications/settings', { method: 'PUT', body: JSON.stringify(s) }),
  subscribePush: (sub: PushSubscriptionJSON) =>
    request<void>('/api/notifications/subscriptions', { method: 'POST', body: JSON.stringify(sub) }),
  unsubscribePush: (endpoint: string) =>
    request<void>('/api/notifications/subscriptions/remove', { method: 'POST', body: JSON.stringify({ endpoint }) }),
  testPush: () => request<{ delivered: number }>('/api/notifications/test', { method: 'POST' }),
  spontaneousNow: () =>
    request<{ message_id: string; content: string; delivered: number }>('/api/notifications/now', { method: 'POST', body: '{}' }),
  voice: () => request<VoiceState>('/api/voice'),
  extractMemories: () =>
    request<{ added: number; updated: number; archived: number; errors: string[] }>('/api/memories/extract', { method: 'POST' }),
}

type StreamHandlers = {
  onUser: (m: Message) => void
  onToken: (text: string) => void
  onPhoto: () => void
  onDone: (m: Message) => void
  onError: (message: string) => void
}

/** Invia un messaggio e legge la risposta in streaming (Server-Sent Events su POST). */
export async function sendMessage(conversationId: string, content: string, h: StreamHandlers, voice = false): Promise<void> {
  const res = await fetch(`/api/conversations/${conversationId}/messages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: JSON.stringify({ content, voice }),
  })
  if (!res.ok || !res.body) {
    let message = res.status === 401 ? 'Sessione scaduta, rifai il login.' : 'Invio non riuscito.'
    if (res.status === 429) {
      try {
        message = (await res.json()).detail ?? message
      } catch {
        /* risposta senza JSON */
      }
    }
    h.onError(message)
    return
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    let sep: number
    while ((sep = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, sep)
      buffer = buffer.slice(sep + 2)
      let event = 'message'
      let data = ''
      for (const line of block.split('\n')) {
        if (line.startsWith('event: ')) event = line.slice(7)
        else if (line.startsWith('data: ')) data += line.slice(6)
      }
      const payload = data ? JSON.parse(data) : {}
      if (event === 'user') h.onUser(payload)
      else if (event === 'token') h.onToken(payload.text)
      else if (event === 'photo') h.onPhoto()
      else if (event === 'done') h.onDone(payload)
      else if (event === 'error') h.onError(payload.message)
    }
  }
}

async function detail(res: Response, fallback: string): Promise<string> {
  try {
    const d = (await res.json()).detail
    return typeof d === 'string' ? d : fallback
  } catch {
    return fallback
  }
}

/** Trascrive quello che hai detto (WAV mono 16 kHz). */
export async function transcribe(wav: Blob, signal: AbortSignal): Promise<string> {
  const res = await fetch('/api/voice/transcribe', {
    method: 'POST',
    headers: { 'Content-Type': 'audio/wav' },
    credentials: 'same-origin',
    body: wav,
    signal,
  })
  if (!res.ok) throw new ApiError(res.status, await detail(res, 'Non sono riuscita a sentirti.'))
  return (await res.json()).text
}

/** Audio di una frase di Nora, e la voce usata davvero (può essere quella di riserva). null = niente da dire. */
export async function speak(text: string, voice: string, signal: AbortSignal): Promise<{ audio: ArrayBuffer; voice: string } | null> {
  const res = await fetch('/api/voice/speak', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: JSON.stringify({ text, voice }),
    signal,
  })
  if (res.status === 204) return null
  if (!res.ok) throw new ApiError(res.status, await detail(res, 'La voce non è disponibile.'))
  return { audio: await res.arrayBuffer(), voice: res.headers.get('X-Nora-Voice') ?? voice }
}

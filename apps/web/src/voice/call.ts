import { sendMessage, speak, transcribe, type Message } from '../api'
import { SpeechDetector, rms, takeSentences, toWav } from './audio'

export type CallStatus = 'connecting' | 'listening' | 'hearing' | 'thinking' | 'speaking' | 'muted' | 'ended'

type Events = {
  onStatus: (s: CallStatus) => void
  onHeard: (text: string) => void
  onSays: (text: string) => void
  onMessage: (m: Message) => void
  onError: (message: string) => void
  onVoiceUsed: (voice: string) => void
}

type Clip = Promise<AudioBuffer | null>

const PRE_ROLL_BLOCKS = 8 // circa 350 ms prima dell'inizio: non si perde la prima sillaba

/**
 * Una chiamata con Nora: microfono → trascrizione → messaggio in chat → frasi lette una dopo l'altra.
 * Ogni sua risposta è un "turno": se la interrompi il turno cambia e il resto di quello vecchio si scarta.
 */
export class VoiceCall {
  private ctx = new AudioContext()
  private analyser = this.ctx.createAnalyser()
  private levels = new Uint8Array(this.analyser.fftSize)
  private stream: MediaStream | null = null
  private vad = new SpeechDetector()
  private preRoll: Float32Array[] = []
  private recording: Float32Array[] = []
  private status: CallStatus = 'connecting'
  private turn = 0
  private abort = new AbortController()
  private source: AudioBufferSourceNode | null = null
  private sending: Promise<void> = Promise.resolve()
  private muted = false

  constructor(private conversationId: string, public voice: string, private on: Events) {
    this.analyser.connect(this.ctx.destination)
  }

  async start(greeting: string): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('Il microfono funziona solo da localhost o da un indirizzo https.')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      })
      if (this.ended) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      this.stream = stream
    } catch (e) {
      const denied = e instanceof DOMException && e.name === 'NotAllowedError'
      throw new Error(denied ? 'Per chiamare serve il permesso del microfono: attivalo dal lucchetto accanto all’indirizzo.' : 'Non trovo un microfono funzionante.')
    }
    await this.ctx.resume()
    await this.ctx.audioWorklet.addModule('/mic-worklet.js')
    if (this.ended) return
    const mic = new AudioWorkletNode(this.ctx, 'mic-tap', { numberOfOutputs: 0 })
    mic.port.onmessage = (e: MessageEvent<Float32Array>) => this.hear(e.data)
    this.ctx.createMediaStreamSource(this.stream).connect(mic)

    const turn = ++this.turn
    this.on.onSays(greeting)
    await this.play(turn, [this.clip(greeting)], () => true)
  }

  /** Volume della voce di Nora adesso, da 0 a 1. Oggi muove l'alone, domani le labbra. */
  level(): number {
    this.analyser.getByteTimeDomainData(this.levels)
    let sum = 0
    for (const v of this.levels) sum += ((v - 128) / 128) ** 2
    return Math.min(1, Math.sqrt(sum / this.levels.length) * 4)
  }

  setMuted(muted: boolean) {
    this.muted = muted
    this.vad.reset()
    this.recording = []
    this.stream?.getAudioTracks().forEach((t) => (t.enabled = !muted))
    if (this.status === 'listening' || this.status === 'hearing' || this.status === 'muted') this.listen()
  }

  /** Nora smette di parlare e torna ad ascoltarti. */
  interrupt() {
    if (this.status !== 'speaking') return
    this.stopTurn()
    this.listen()
  }

  end() {
    if (this.ended) return
    this.stopTurn()
    this.setStatus('ended')
    this.stream?.getTracks().forEach((t) => t.stop())
    void this.ctx.close()
  }

  private get ended() {
    return this.status === 'ended'
  }

  private setStatus(s: CallStatus) {
    if (this.ended || s === this.status) return
    this.status = s
    this.on.onStatus(s)
  }

  private listen() {
    this.vad.reset()
    this.preRoll = []
    this.setStatus(this.muted ? 'muted' : 'listening')
  }

  private stopTurn() {
    this.turn++
    this.abort.abort()
    this.abort = new AbortController()
    this.source?.stop()
    this.source = null
  }

  private hear(block: Float32Array) {
    if (this.muted || !['listening', 'hearing', 'speaking'].includes(this.status)) return
    const speaking = this.status === 'speaking'
    const event = this.vad.feed(rms(block), (block.length / this.ctx.sampleRate) * 1000, speaking)
    if (event === 'start') {
      if (speaking) this.stopTurn()
      this.recording = [...this.preRoll, block]
      this.preRoll = []
      this.setStatus('hearing')
    } else if (event === 'end') {
      const blocks = this.recording
      this.recording = []
      void this.answer(toWav(blocks, this.ctx.sampleRate))
    } else if (event === 'discard') {
      this.recording = []
      this.listen()
    } else if (this.vad.speaking) {
      this.recording.push(block)
    } else {
      this.preRoll.push(block)
      if (this.preRoll.length > PRE_ROLL_BLOCKS) this.preRoll.shift()
    }
  }

  private async answer(wav: Blob) {
    const turn = ++this.turn
    this.setStatus('thinking')
    try {
      const text = await transcribe(wav, this.abort.signal)
      if (turn !== this.turn) return
      if (!text) return this.listen()
      this.on.onHeard(text)
      // Se l'hai interrotta, la risposta di prima finisce di salvarsi: così i messaggi restano in ordine
      await this.sending
      if (turn !== this.turn) return

      const clips: Clip[] = []
      let buffer = ''
      let said = ''
      let finished = false
      const push = (sentence: string) => {
        if (!sentence || turn !== this.turn) return
        const clip = this.clip(sentence)
        clip.catch(() => undefined) // un errore si gestisce in play, quando tocca a questo pezzo
        clips.push(clip)
      }
      const finish = () => {
        if (!finished) push(buffer.trim())
        finished = true
      }
      this.sending = sendMessage(
        this.conversationId,
        text,
        {
          onUser: this.on.onMessage,
          onToken: (t) => {
            if (turn !== this.turn) return
            said += t
            this.on.onSays(said)
            const cut = takeSentences(buffer + t)
            buffer = cut.rest
            cut.sentences.forEach(push)
          },
          // La foto arriva in chat con calma: intanto lei finisce di parlare
          onPhoto: finish,
          onDone: (m) => {
            finish()
            this.on.onMessage(m)
          },
          onError: (message) => {
            finish()
            if (!this.ended) this.on.onError(message)
          },
        },
        true,
      )
        .catch(() => {
          if (!this.ended) this.on.onError('Connessione interrotta.')
        })
        .finally(finish)
      await this.play(turn, clips, () => finished)
    } catch (e) {
      this.fail(turn, e)
    }
  }

  private async clip(text: string): Clip {
    const spoken = await speak(text, this.voice, this.abort.signal)
    if (!spoken || this.ended) return null
    this.on.onVoiceUsed(spoken.voice)
    return this.ctx.decodeAudioData(spoken.audio)
  }

  /** Suona i pezzi in ordine, anche mentre ne arrivano altri, poi torna ad ascoltare. */
  private async play(turn: number, clips: Clip[], finished: () => boolean) {
    for (let i = 0; turn === this.turn; ) {
      if (i >= clips.length) {
        if (finished()) break
        await new Promise((r) => setTimeout(r, 40))
        continue
      }
      try {
        const audio = await clips[i++]
        if (turn !== this.turn) return
        if (audio) await this.playBuffer(audio)
      } catch (e) {
        return this.fail(turn, e)
      }
    }
    if (turn === this.turn) this.listen()
  }

  private playBuffer(audio: AudioBuffer): Promise<void> {
    return new Promise((resolve) => {
      const node = this.ctx.createBufferSource()
      node.buffer = audio
      node.connect(this.analyser)
      node.onended = () => resolve()
      this.source = node
      if (this.status !== 'speaking') this.vad.reset()
      this.setStatus('speaking')
      node.start()
    })
  }

  private fail(turn: number, e: unknown) {
    if (turn !== this.turn || this.ended) return
    this.on.onError(e instanceof Error ? e.message : 'Qualcosa non ha funzionato.')
    this.listen()
  }
}

// Funzioni pure per la chiamata: riconoscere quando parli, preparare il WAV, dividere le frasi.

const TARGET_RATE = 16000

export function rms(block: Float32Array): number {
  let sum = 0
  for (const x of block) sum += x * x
  return Math.sqrt(sum / block.length)
}

/** WAV mono 16 kHz a 16 bit: basta alla trascrizione e pesa poco anche dal telefono. */
export function toWav(blocks: Float32Array[], rate: number): Blob {
  const total = blocks.reduce((n, b) => n + b.length, 0)
  const all = new Float32Array(total)
  let at = 0
  for (const b of blocks) {
    all.set(b, at)
    at += b.length
  }
  const ratio = Math.max(1, rate / TARGET_RATE)
  const outRate = Math.round(rate / ratio)
  const length = Math.floor(total / ratio)
  const view = new DataView(new ArrayBuffer(44 + length * 2))
  const text = (o: number, s: string) => [...s].forEach((c, i) => view.setUint8(o + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, outRate, true)
  view.setUint32(28, outRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, length * 2, true)
  for (let i = 0; i < length; i++) {
    // Media dei campioni che cadono nello stesso punto: un filtro semplice contro i disturbi
    const from = Math.floor(i * ratio)
    const to = Math.max(from + 1, Math.floor((i + 1) * ratio))
    let sum = 0
    for (let j = from; j < to; j++) sum += all[j]
    const v = Math.max(-1, Math.min(1, sum / (to - from)))
    view.setInt16(44 + i * 2, v * 32767, true)
  }
  return new Blob([view.buffer], { type: 'audio/wav' })
}

/** Stacca le frasi complete dal testo in arrivo: ognuna si fa leggere subito, senza aspettare la fine. */
export function takeSentences(buffer: string): { sentences: string[]; rest: string } {
  const sentences: string[] = []
  let rest = buffer
  for (;;) {
    // Almeno 20 caratteri: "Mmh." da solo suona staccato dal resto
    const m = /^([\s\S]{20,}?(?:[.!?…]+["»”)]*(?=\s)|\n))\s*/.exec(rest)
    if (!m) return { sentences, rest }
    sentences.push(m[1].trim())
    rest = rest.slice(m[0].length)
  }
}

export type VadEvent = 'start' | 'end' | 'discard' | null

/** Riconosce inizio e fine di quello che dici dal volume, adattandosi al rumore della stanza. */
export class SpeechDetector {
  private noise = 0.004
  private loud = 0
  private quietMs = 0
  private voicedMs = 0
  private totalMs = 0
  speaking = false

  /** `strict` mentre Nora parla: per interromperla serve una voce decisa, non l'eco delle casse. */
  feed(level: number, ms: number, strict: boolean): VadEvent {
    if (!this.speaking) {
      const threshold = Math.max(strict ? 0.035 : 0.012, this.noise * (strict ? 6 : 3))
      if (level < threshold) {
        this.loud = 0
        if (!strict) this.noise = Math.min(0.03, this.noise * 0.95 + level * 0.05)
        return null
      }
      this.loud += ms
      if (this.loud < (strict ? 300 : 120)) return null
      this.speaking = true
      this.voicedMs = this.loud
      this.totalMs = this.loud
      this.quietMs = 0
      return 'start'
    }
    this.totalMs += ms
    if (level > Math.max(0.008, this.noise * 2)) {
      this.voicedMs += ms
      this.quietMs = 0
    } else {
      this.quietMs += ms
    }
    if (this.quietMs < 900 && this.totalMs < 45000) return null
    const enough = this.voicedMs >= 300
    this.reset()
    return enough ? 'end' : 'discard'
  }

  reset() {
    this.speaking = false
    this.loud = 0
  }
}

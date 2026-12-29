// Passa i campioni del microfono alla pagina, a blocchi da 2048 (circa 43 ms a 48 kHz).
class MicTap extends AudioWorkletProcessor {
  constructor() {
    super()
    this.block = new Float32Array(2048)
    this.used = 0
  }

  process(inputs) {
    const input = inputs[0] && inputs[0][0]
    if (input) {
      for (let i = 0; i < input.length; i++) {
        this.block[this.used++] = input[i]
        if (this.used === this.block.length) {
          this.port.postMessage(this.block)
          this.block = new Float32Array(2048)
          this.used = 0
        }
      }
    }
    return true
  }
}

registerProcessor('mic-tap', MicTap)

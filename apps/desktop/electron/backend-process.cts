import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdirSync, createWriteStream } from 'node:fs'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { setTimeout as delay } from 'node:timers/promises'

const STARTUP_MS = 30_000
const SHUTDOWN_MS = 7_000

export function launchBackend(resources: string, profile: string) {
  const logDir = join(profile, 'logs')
  mkdirSync(logDir, { recursive: true })
  const log = createWriteStream(join(logDir, 'backend.log'), { flags: 'w' })
  log.on('error', () => { /* The log must not prevent the backend from running. */ })
  const exe = join(resources, 'backend', 'unidesk-backend.exe')
  const key = randomBytes(32).toString('hex')
  const child = spawn(exe, [
    '--data-dir', join(profile, 'data'), 'serve', '--ui-dir', join(resources, 'frontend'),
  ], { cwd: resources, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] })
  child.stderr.pipe(log, { end: false })
  child.stdin.on('error', () => { /* Child exit is handled through close. */ })
  let initialPassword = 'Aa1!' + randomBytes(24).toString('base64url')
  child.stdin.write(key + '\n' + initialPassword + '\n')

  let finished = false
  const closed = new Promise<void>(resolve => {
    child.once('error', error => { log.write(String(error) + '\n') })
    child.once('close', (code, signal) => {
      finished = true
      log.end(`Backend exited (${code ?? signal}).\n`)
      resolve()
    })
  })

  const controller = new AbortController()
  const reader = createInterface({ input: child.stdout })
  let initialAdmin: string | undefined
  const port = new Promise<number>((resolve, reject) => {
    reader.on('line', line => {
      const provisioned = /^UNIDESK_ADMIN_CREATED=(admin(?:-[0-9a-f]{12})?)$/.exec(line)
      if (provisioned) {
        initialAdmin = provisioned[1]
        return
      }
      const match = /^UNIDESK_PORT=(\d{1,5})$/.exec(line)
      if (match) {
        const value = Number(match[1])
        if (value > 0 && value <= 65535) resolve(value)
      } else {
        log.write(line + '\n')
      }
    })
    reader.once('close', () => reject(new Error('Backend closed before reporting its port.')))
  })

  const ready = (async () => {
    const timer = setTimeout(() => controller.abort(), STARTUP_MS)
    const deadline = new Promise<never>((_, reject) => {
      controller.signal.addEventListener('abort', () => reject(new Error('Backend startup cancelled or timed out.')), { once: true })
    })
    try {
      const origin = `http://127.0.0.1:${await Promise.race([port, deadline])}`
      while (!controller.signal.aborted && !finished) {
        try {
          const response = await fetch(origin + '/health', {
            headers: { 'X-UniDesk-Desktop': key },
            signal: AbortSignal.any([controller.signal, AbortSignal.timeout(800)]),
            redirect: 'error',
          })
          if (response.ok && (await response.json()).status === 'ok') {
            const setup = initialAdmin ? { username: initialAdmin, password: initialPassword } : undefined
            initialPassword = ''
            return { origin, key, setup }
          }
        } catch {
          // The bound socket may become reachable before the application is ready.
        }
        await delay(100)
      }
      throw new Error('Backend stopped or did not become ready.')
    } finally {
      initialPassword = ''
      clearTimeout(timer)
    }
  })()

  async function stop() {
    controller.abort()
    child.stdin.end()
    let timer: ReturnType<typeof setTimeout> | undefined
    try {
      await Promise.race([
        closed,
        new Promise<void>(resolve => {
          timer = setTimeout(() => { if (!finished) child.kill(); resolve() }, SHUTDOWN_MS)
        }),
      ])
      if (!finished) await closed
    } finally {
      clearTimeout(timer)
    }
  }

  return { ready, stop, closed }
}

import { app, BrowserWindow, dialog, session } from 'electron'
import { isAbsolute, join, resolve } from 'node:path'
import { loadEnvFile } from 'node:process'
import { existsSync, mkdirSync } from 'node:fs'
import { launchBackend } from './backend-process.cjs'

let window: BrowserWindow | null = null
let splash: BrowserWindow | null = null
let sidecar: ReturnType<typeof launchBackend> | undefined
let stopping = false
let stopped = false

function brandingPath(name: string) {
  const directory = app.isPackaged ? join(process.resourcesPath, 'branding') : resolve(__dirname, '../branding')
  return join(directory, name)
}

function openSplash() {
  const loadingWindow = new BrowserWindow({
    width: 460,
    height: 360,
    title: 'UniDesk',
    icon: brandingPath('icon-256.png'),
    backgroundColor: '#F7F7FC',
    resizable: false,
    maximizable: false,
    autoHideMenuBar: true,
    show: false,
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true },
  })
  splash = loadingWindow
  loadingWindow.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  loadingWindow.webContents.on('will-navigate', event => event.preventDefault())
  loadingWindow.on('closed', () => { splash = null })
  loadingWindow.once('ready-to-show', () => {
    if (!stopping && !window?.isVisible()) loadingWindow.show()
  })
  void loadingWindow.loadFile(brandingPath('splash.html')).catch(() => {
    if (!loadingWindow.isDestroyed() && !stopping) {
      // A missing splash asset must not prevent the backend from starting.
      if (window) loadingWindow.destroy()
    }
  })
}

function openWindow(origin: string, key?: string) {
  const isolatedSession = session.fromPartition('unidesk-desktop')
  isolatedSession.setPermissionRequestHandler((_contents, _permission, callback) => callback(false))
  isolatedSession.setPermissionCheckHandler(() => false)
  if (key) {
    isolatedSession.webRequest.onBeforeSendHeaders((details, callback) => {
      if (new URL(details.url).origin === origin) details.requestHeaders['X-UniDesk-Desktop'] = key
      callback({ requestHeaders: details.requestHeaders })
    })
  }
  window = new BrowserWindow({
    width: 1000,
    height: 680,
    minWidth: 360,
    minHeight: 320,
    title: 'Campus Support Desk',
    icon: brandingPath('icon-256.png'),
    autoHideMenuBar: true,
    show: false,
    webPreferences: {
      session: isolatedSession,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  })
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', (event, url) => {
    if (new URL(url).origin !== origin) event.preventDefault()
  })
  window.webContents.on('will-redirect', (event, url) => {
    if (new URL(url).origin !== origin) event.preventDefault()
  })
  window.once('ready-to-show', () => {
    if (stopping) return
    window?.show()
    splash?.destroy()
  })
  window.on('closed', () => { window = null })
  return window.loadURL(origin)
}

async function start() {
  if (app.isPackaged) {
    sidecar = launchBackend(process.resourcesPath, app.getPath('userData'))
    openSplash()
    const { origin, key, setup } = await sidecar.ready
    void sidecar.closed.then(() => {
      if (!stopping) {
        dialog.showErrorBox('UniDesk backend stopped', `See ${join(app.getPath('userData'), 'logs', 'backend.log')}.`)
        app.quit()
      }
    })
    if (setup && !stopping) {
      const options = {
        type: 'info' as const,
        title: 'UniDesk — первый запуск',
        message: 'Создан локальный администратор',
        detail: `Логин: ${setup.username}\nПароль: ${setup.password}\n\nСохраните пароль в надёжном месте. UniDesk показывает его только при создании аккаунта.`,
        buttons: ['Продолжить'],
        noLink: true,
      }
      if (splash) await dialog.showMessageBox(splash, options)
      else await dialog.showMessageBox(options)
    }
    if (!stopping) await openWindow(origin, key)
    return
  }
  const envPath = resolve(__dirname, '../../..', '.env')
  if (existsSync(envPath)) loadEnvFile(envPath)
  await openWindow(`http://127.0.0.1:${process.env.UNIDESK_UI_PORT || '5173'}`)
}

function run() {
  if (app.isPackaged) {
    const profile = process.env.UNIDESK_PROFILE_DIR || join(app.getPath('appData'), 'UniDesk')
    if (!isAbsolute(profile)) throw new Error('UNIDESK_PROFILE_DIR must be absolute.')
    mkdirSync(profile, { recursive: true })
    app.setPath('userData', profile)
  }
  if (!app.requestSingleInstanceLock()) { app.quit(); return }
  app.on('second-instance', () => {
    const activeWindow = window?.isVisible() ? window : splash
    if (activeWindow?.isMinimized()) activeWindow.restore()
    activeWindow?.focus()
  })
  app.on('window-all-closed', () => app.quit())
  app.on('before-quit', event => {
    if (!sidecar || stopped) return
    event.preventDefault()
    if (stopping) return
    stopping = true
    void sidecar.stop().finally(() => {
      stopped = true
      app.quit()
    })
  })
  void app.whenReady().then(start).catch(error => {
    if (stopping) return
    const hint = app.isPackaged
      ? `Backend log: ${join(app.getPath('userData'), 'logs', 'backend.log')}`
      : 'Start the Vite dev server first.'
    splash?.hide()
    dialog.showErrorBox('Не удалось запустить UniDesk', `${String(error)}\n\n${hint}`)
    app.quit()
  })
}

try {
  run()
} catch (error) {
  dialog.showErrorBox('UniDesk could not start', String(error))
  app.quit()
}

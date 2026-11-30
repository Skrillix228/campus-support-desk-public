export const statuses = { open: 'Open', in_progress: 'In progress', resolved: 'Resolved', closed: 'Closed' } as const
export type Status = keyof typeof statuses
export type User = { id: string; username: string; role: 'student' | 'admin' }
export type Ticket = { id: string; owner_id: string; subject: string; description: string; status: Status; created_at: string; updated_at: string }
export type Message = { id: string; author_id: string; body: string; created_at: string }
export type Detail = Ticket & { messages: Message[] }

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message) }
}

export async function request<T>(path: string, options: {
  method?: string; body?: object; token?: string; signal?: AbortSignal
} = {}): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' })
  if (options.body) headers.set('Content-Type', 'application/json')
  if (options.token) headers.set('Authorization', `Bearer ${options.token}`)
  let response: Response
  try {
    response = await fetch(path, {
      headers, method: options.method, body: options.body && JSON.stringify(options.body),
      signal: options.signal, redirect: 'error', cache: 'no-store',
    })
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError(0, 'Could not reach UniDesk. Check that the backend is running.')
  }
  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    throw new ApiError(response.status, typeof data?.detail === 'string' ? data.detail
      : response.status === 422 ? 'Some fields are invalid. Check the form and try again.'
        : `The service could not complete this request (HTTP ${response.status}).`)
  }
  return data as T
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}

const formatter = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
export function date(value: string) {
  const parsed = new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : value + 'Z')
  return Number.isNaN(parsed.valueOf()) ? value : formatter.format(parsed)
}

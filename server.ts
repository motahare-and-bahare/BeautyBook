import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import { promisify } from 'node:util'

import cookieParser from 'cookie-parser'
import express, { type NextFunction, type Request, type Response } from 'express'

const scryptAsync = promisify(crypto.scrypt)

type UserStatus = 'pending_approval' | 'active' | 'rejected' | 'suspended'
type Role = 'customer' | 'salon_owner' | 'admin'

interface StoredUser {
  id: string
  full_name: string
  email: string
  phone: string | null
  password_hash: string
  roles: Role[]
  status: UserStatus
  created_at: string
}

interface StoredSession {
  id: string
  user_id: string
  token_hash: string
  created_at: number
  expires_at: number
  revoked_at: number | null
}

const PORT = Number(process.env.PORT || 3000)
const HOST = '0.0.0.0'
const SESSION_TTL_DAYS = Math.min(30, Math.max(1, Number(process.env.SESSION_TTL_DAYS || 7)))
const SESSION_COOKIE_NAME = process.env.SESSION_COOKIE_NAME || 'beautybook_session'
const CSRF_COOKIE_NAME = process.env.CSRF_COOKIE_NAME || 'beautybook_csrf'
const CSRF_HEADER_NAME = process.env.CSRF_HEADER_NAME || 'X-CSRF-Token'

const EMAIL_MAX_LENGTH = 254
const FULL_NAME_MIN_LENGTH = 2
const FULL_NAME_MAX_LENGTH = 100
const PASSWORD_MIN_LENGTH = 12
const PASSWORD_MAX_LENGTH = 128
const DEFAULT_PAGE_LIMIT = 20
const MAX_PAGE_LIMIT = 100
const CURSOR_MAX_LENGTH = 512
const GROWTH_WINDOW_MONTHS = 6
const AUTH_RATE_WINDOW_MS = 60_000
const AUTH_RATE_MAX = 30

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
const CONTROL_CHARS = /[\x00-\x1f\x7f]/
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const VALID_ROLES: readonly Role[] = ['customer', 'salon_owner', 'admin']
const VALID_STATUSES: readonly UserStatus[] = [
  'pending_approval',
  'active',
  'rejected',
  'suspended',
]

class ApiHttpError extends Error {
  readonly code: string
  readonly statusCode: number
  readonly fields: Record<string, string>

  constructor(
    code: string,
    message: string,
    statusCode: number,
    fields: Record<string, string> = {},
  ) {
    super(message)
    this.code = code
    this.statusCode = statusCode
    this.fields = fields
  }
}

function invalidCursorError(): ApiHttpError {
  const detail = 'The pagination cursor is not valid. Start again without a cursor.'
  return new ApiHttpError('INVALID_CURSOR', detail, 422, { cursor: detail })
}

async function hashPassword(password: string): Promise<string> {
  const salt = crypto.randomBytes(16).toString('hex')
  const derived = (await scryptAsync(password, salt, 64)) as Buffer
  return `scrypt:${salt}:${derived.toString('hex')}`
}

async function verifyPassword(password: string, stored: string): Promise<boolean> {
  const parts = stored.split(':')
  if (parts.length !== 3 || parts[0] !== 'scrypt') {
    return false
  }
  const [, salt, expectedHex] = parts
  const expected = Buffer.from(expectedHex, 'hex')
  const actual = (await scryptAsync(password, salt, expected.length)) as Buffer
  if (actual.length !== expected.length) {
    return false
  }
  return crypto.timingSafeEqual(actual, expected)
}

function generateToken(): string {
  return crypto.randomBytes(32).toString('base64url')
}

function hashSessionToken(rawToken: string): string {
  return crypto.createHash('sha256').update(rawToken, 'utf8').digest('hex')
}

function tokensMatch(expected: string | undefined, provided: string | undefined): boolean {
  if (!expected || !provided) {
    return false
  }
  const a = Buffer.from(expected, 'utf8')
  const b = Buffer.from(provided, 'utf8')
  if (a.length !== b.length) {
    return false
  }
  return crypto.timingSafeEqual(a, b)
}

function normalizeEmail(value: unknown): string {
  if (typeof value !== 'string') {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { email: 'Enter a valid email address of at most 254 characters.' },
    )
  }
  const email = value.trim().toLowerCase()
  const invalid =
    !email ||
    email.length > EMAIL_MAX_LENGTH ||
    email.includes('..') ||
    CONTROL_CHARS.test(email) ||
    !EMAIL_PATTERN.test(email)

  const [localPart, domain] = email.split('@')
  const badParts =
    !localPart ||
    !domain ||
    localPart.startsWith('.') ||
    localPart.endsWith('.') ||
    domain.startsWith('.') ||
    domain.endsWith('.')

  if (invalid || badParts) {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { email: 'Enter a valid email address of at most 254 characters.' },
    )
  }

  return email
}

function normalizeFullName(value: unknown): string {
  if (typeof value !== 'string') {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { full_name: 'Enter a name of 2-100 characters without control characters.' },
    )
  }
  const name = value.trim()
  if (
    name.length < FULL_NAME_MIN_LENGTH ||
    name.length > FULL_NAME_MAX_LENGTH ||
    CONTROL_CHARS.test(name)
  ) {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { full_name: 'Enter a name of 2-100 characters without control characters.' },
    )
  }
  return name
}

function validateNewPassword(value: unknown): string {
  if (
    typeof value !== 'string' ||
    value.length < PASSWORD_MIN_LENGTH ||
    value.length > PASSWORD_MAX_LENGTH ||
    value.trim().length === 0
  ) {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { password: 'The password must be 12-128 characters and must not be blank.' },
    )
  }
  return value
}

function validateLoginPassword(value: unknown): string {
  if (typeof value !== 'string' || value.length < 1 || value.length > PASSWORD_MAX_LENGTH) {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { password: 'Enter a valid password.' },
    )
  }
  return value
}

function monthsAgoIso(monthsAgo: number, day = 12): string {
  const now = new Date()
  const dt = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - monthsAgo, day, 10, 30, 0))
  return dt.toISOString()
}

const sessionsByTokenHash = new Map<string, StoredSession>()
const authAttemptsByIp = new Map<string, { count: number; resetAt: number }>()

function pruneExpiredState(): void {
  const now = Date.now()
  for (const [hash, session] of sessionsByTokenHash.entries()) {
    if (session.revoked_at !== null || session.expires_at <= now) {
      sessionsByTokenHash.delete(hash)
    }
  }
  for (const [ip, entry] of authAttemptsByIp.entries()) {
    if (entry.resetAt <= now) {
      authAttemptsByIp.delete(ip)
    }
  }
}

function toPublicUser(user: StoredUser) {
  return {
    id: user.id,
    full_name: user.full_name,
    email: user.email,
    phone: user.phone,
    roles: [...user.roles],
    status: user.status,
    created_at: user.created_at,
  }
}

function cookieOptions(req: Request, httpOnly: boolean) {
  const isHttps = req.secure || req.headers['x-forwarded-proto'] === 'https'
  return {
    httpOnly,
    path: '/',
    maxAge: SESSION_TTL_DAYS * 24 * 60 * 60 * 1000,
    sameSite: isHttps ? ('none' as const) : ('lax' as const),
    secure: isHttps,
  }
}

function setCsrfCookie(req: Request, res: Response, token: string): void {
  res.cookie(CSRF_COOKIE_NAME, token, cookieOptions(req, false))
}

function setSessionCookie(req: Request, res: Response, rawToken: string): void {
  res.cookie(SESSION_COOKIE_NAME, rawToken, cookieOptions(req, true))
}

function createSession(userId: string): string {
  const rawToken = generateToken()
  const now = Date.now()
  const stored: StoredSession = {
    id: crypto.randomUUID(),
    user_id: userId,
    token_hash: hashSessionToken(rawToken),
    created_at: now,
    expires_at: now + SESSION_TTL_DAYS * 24 * 60 * 60 * 1000,
    revoked_at: null,
  }
  sessionsByTokenHash.set(stored.token_hash, stored)
  return rawToken
}

function resolveCurrentUser(req: Request, users: readonly StoredUser[]): StoredUser {
  const rawToken = req.cookies?.[SESSION_COOKIE_NAME]
  if (typeof rawToken !== 'string' || !rawToken) {
    throw new ApiHttpError('UNAUTHENTICATED', 'Authentication is required.', 401)
  }

  const session = sessionsByTokenHash.get(hashSessionToken(rawToken))
  if (!session || session.revoked_at !== null || session.expires_at <= Date.now()) {
    throw new ApiHttpError('UNAUTHENTICATED', 'Authentication is required.', 401)
  }

  const user = users.find((candidate) => candidate.id === session.user_id)
  if (!user || user.status !== 'active') {
    throw new ApiHttpError('UNAUTHENTICATED', 'Authentication is required.', 401)
  }

  return user
}

function requireCsrf(req: Request, _res: Response, next: NextFunction): void {
  const expected = req.cookies?.[CSRF_COOKIE_NAME]
  const provided = req.get(CSRF_HEADER_NAME)
  if (!tokensMatch(expected, provided)) {
    next(new ApiHttpError('CSRF_INVALID', 'The CSRF token is missing or invalid.', 403))
    return
  }
  next()
}

function requireAdminMiddleware(users: readonly StoredUser[]) {
  return (req: Request, _res: Response, next: NextFunction): void => {
    try {
      const user = resolveCurrentUser(req, users)
      if (!user.roles.includes('admin')) {
        next(
          new ApiHttpError(
            'FORBIDDEN',
            'You do not have permission to perform this action.',
            403,
          ),
        )
        return
      }
      ;(req as Request & { currentUser?: StoredUser }).currentUser = user
      next()
    } catch (err) {
      next(err)
    }
  }
}

function rejectExtraFields(body: unknown, allowedKeys: readonly string[]): Record<string, unknown> {
  if (!body || typeof body !== 'object' || Array.isArray(body)) {
    throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422)
  }
  const record = body as Record<string, unknown>
  const extra = Object.keys(record).filter((key) => !allowedKeys.includes(key))
  if (extra.length > 0) {
    const fields: Record<string, string> = {}
    for (const key of extra) {
      fields[key] = 'Extra inputs are not permitted.'
    }
    throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, fields)
  }
  return record
}

function encodeCursor(createdAt: string, userId: string): string {
  return Buffer.from(`${createdAt}|${userId}`, 'utf8').toString('base64url')
}

function decodeCursor(cursor: string): { momentMs: number; createdAt: string; userId: string } {
  if (cursor.length > CURSOR_MAX_LENGTH || !/^[A-Za-z0-9_-]+$/.test(cursor)) {
    throw invalidCursorError()
  }

  let raw: string
  try {
    raw = Buffer.from(cursor, 'base64url').toString('utf8')
  } catch {
    throw invalidCursorError()
  }

  const sep = raw.indexOf('|')
  if (sep <= 0 || sep === raw.length - 1) {
    throw invalidCursorError()
  }

  const createdAt = raw.slice(0, sep)
  const userId = raw.slice(sep + 1)
  const momentMs = Date.parse(createdAt)
  if (Number.isNaN(momentMs) || !UUID_PATTERN.test(userId)) {
    throw invalidCursorError()
  }

  return { momentMs, createdAt, userId }
}

function parsePageLimit(rawLimit: unknown): number {
  if (rawLimit === undefined) {
    return DEFAULT_PAGE_LIMIT
  }
  if (typeof rawLimit !== 'string' || !/^\d+$/.test(rawLimit)) {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { limit: `Choose a page size between 1 and ${MAX_PAGE_LIMIT}.` },
    )
  }
  const parsed = Number(rawLimit)
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > MAX_PAGE_LIMIT) {
    throw new ApiHttpError(
      'VALIDATION_ERROR',
      'The request contains invalid values.',
      422,
      { limit: `Choose a page size between 1 and ${MAX_PAGE_LIMIT}.` },
    )
  }
  return parsed
}

function parseAdminUserFilters(query: Request['query']): {
  search: string
  role: Role | null
  status: UserStatus | null
} {
  const fields: Record<string, string> = {}

  let search = ''
  if (query.q !== undefined) {
    if (typeof query.q !== 'string' || query.q.length > 100 || CONTROL_CHARS.test(query.q)) {
      fields.q = 'Search query must be at most 100 characters without control characters.'
    } else {
      search = query.q.trim().toLowerCase()
    }
  }

  let role: Role | null = null
  if (query.role !== undefined && query.role !== '') {
    if (typeof query.role !== 'string' || !VALID_ROLES.includes(query.role as Role)) {
      fields.role = 'Invalid role filter.'
    } else {
      role = query.role as Role
    }
  }

  let status: UserStatus | null = null
  if (query.status !== undefined && query.status !== '') {
    if (typeof query.status !== 'string' || !VALID_STATUSES.includes(query.status as UserStatus)) {
      fields.status = 'Invalid status filter.'
    } else {
      status = query.status as UserStatus
    }
  }

  if (Object.keys(fields).length > 0) {
    throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, fields)
  }

  return { search, role, status }
}

function rateLimitAuth(req: Request, _res: Response, next: NextFunction): void {
  const key = req.ip || 'unknown'
  const now = Date.now()
  const entry = authAttemptsByIp.get(key)
  if (!entry || entry.resetAt <= now) {
    authAttemptsByIp.set(key, { count: 1, resetAt: now + AUTH_RATE_WINDOW_MS })
    next()
    return
  }
  entry.count += 1
  if (entry.count > AUTH_RATE_MAX) {
    next(
      new ApiHttpError(
        'RATE_LIMITED',
        'Too many authentication attempts. Please wait a moment and try again.',
        429,
      ),
    )
    return
  }
  next()
}

const BLOCKED_STATUS_RESPONSES: Record<Exclude<UserStatus, 'active'>, [string, string]> = {
  pending_approval: [
    'ACCOUNT_PENDING_APPROVAL',
    'Your account is still under review. You can sign in after approval.',
  ],
  rejected: [
    'ACCOUNT_REJECTED',
    'This account was not approved. Contact support if you think this is a mistake.',
  ],
  suspended: [
    'ACCOUNT_SUSPENDED',
    'This account is suspended. Contact support for help.',
  ],
}

async function seedUsers(): Promise<{ users: StoredUser[]; dummyHash: string }> {
  const defaultDemoUserPass = await hashPassword('BeautyBookUser123!')
  const adminPass = await hashPassword(process.env.DEMO_ADMIN_PASSWORD || 'BeautyBookAdmin123!')
  const dummyHash = await hashPassword('beautybook-timing-protection-dummy-secret')

  const users: StoredUser[] = [
    {
      id: '11111111-1111-4111-8111-111111111101',
      full_name: 'مدیر بیوتی‌بوک',
      email: 'admin@beautybook.com',
      phone: '09121000001',
      password_hash: adminPass,
      roles: ['admin', 'customer'],
      status: 'active',
      created_at: monthsAgoIso(5, 4),
    },
    {
      id: '11111111-1111-4111-8111-111111111102',
      full_name: 'نگار رضایی',
      email: 'negar.rezaei@example.com',
      phone: '09123451002',
      password_hash: defaultDemoUserPass,
      roles: ['salon_owner', 'customer'],
      status: 'active',
      created_at: monthsAgoIso(4, 9),
    },
    {
      id: '11111111-1111-4111-8111-111111111103',
      full_name: 'سارا محمدی',
      email: 'sara.mohammadi@example.com',
      phone: '09123451003',
      password_hash: defaultDemoUserPass,
      roles: ['customer'],
      status: 'active',
      created_at: monthsAgoIso(3, 14),
    },
    {
      id: '11111111-1111-4111-8111-111111111104',
      full_name: 'مهسا کریمی',
      email: 'mahsa.karimi@example.com',
      phone: '09123451004',
      password_hash: defaultDemoUserPass,
      roles: ['customer'],
      status: 'pending_approval',
      created_at: monthsAgoIso(2, 18),
    },
    {
      id: '11111111-1111-4111-8111-111111111105',
      full_name: 'الهام احمدی',
      email: 'elham.ahmadi@example.com',
      phone: '09123451005',
      password_hash: defaultDemoUserPass,
      roles: ['salon_owner'],
      status: 'active',
      created_at: monthsAgoIso(1, 21),
    },
    {
      id: '11111111-1111-4111-8111-111111111106',
      full_name: 'پریسا نادری',
      email: 'parisa.naderi@example.com',
      phone: '09123451006',
      password_hash: defaultDemoUserPass,
      roles: ['customer'],
      status: 'pending_approval',
      created_at: monthsAgoIso(1, 25),
    },
    {
      id: '11111111-1111-4111-8111-111111111107',
      full_name: 'زهرا حسینی',
      email: 'zahra.hosseini@example.com',
      phone: '09123451007',
      password_hash: defaultDemoUserPass,
      roles: ['customer'],
      status: 'active',
      created_at: monthsAgoIso(0, 2),
    },
    {
      id: '11111111-1111-4111-8111-111111111108',
      full_name: 'آرزو مرادی',
      email: 'arezoo.moradi@example.com',
      phone: '09123451008',
      password_hash: defaultDemoUserPass,
      roles: ['customer'],
      status: 'suspended',
      created_at: monthsAgoIso(0, 5),
    },
  ]

  return { users, dummyHash }
}

async function createApp() {
  const { users, dummyHash } = await seedUsers()
  const requireAdmin = requireAdminMiddleware(users)

  setInterval(pruneExpiredState, 5 * 60_000).unref()

  const app = express()
  app.set('trust proxy', 1)
  app.use(cookieParser())
  app.use(express.json({ limit: '32kb' }))

  app.use((_req, res, next) => {
    const requestId = crypto.randomUUID()
    res.locals.requestId = requestId
    res.setHeader('X-Request-Id', requestId)
    res.setHeader('X-Content-Type-Options', 'nosniff')
    res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin')
    next()
  })

  // Health endpoints
  app.get('/health', (_req, res) => {
    res.json({ status: 'ok' })
  })

  app.get('/ready', (_req, res) => {
    res.json({ status: 'ready', database: 'ok' })
  })

  // Auth endpoints
  app.get('/api/v1/auth/csrf', (req, res) => {
    const token = generateToken()
    setCsrfCookie(req, res, token)
    res.json({ csrf_token: token })
  })

  app.post(
    '/api/v1/auth/register/customer',
    rateLimitAuth,
    requireCsrf,
    async (req, res, next) => {
      try {
        const payload = rejectExtraFields(req.body, ['full_name', 'email', 'password'])
        const fullName = normalizeFullName(payload.full_name)
        const email = normalizeEmail(payload.email)
        const password = validateNewPassword(payload.password)

        if (users.some((u) => u.email === email)) {
          throw new ApiHttpError(
            'EMAIL_ALREADY_REGISTERED',
            'An account with this email already exists. Sign in instead.',
            409,
          )
        }

        const newUser: StoredUser = {
          id: crypto.randomUUID(),
          full_name: fullName,
          email,
          phone: null,
          password_hash: await hashPassword(password),
          roles: ['customer'],
          status: 'active',
          created_at: new Date().toISOString(),
        }
        users.push(newUser)

        const sessionToken = createSession(newUser.id)
        setSessionCookie(req, res, sessionToken)
        setCsrfCookie(req, res, generateToken())

        res.status(201).json(toPublicUser(newUser))
      } catch (err) {
        next(err)
      }
    },
  )

  app.post('/api/v1/auth/login', rateLimitAuth, requireCsrf, async (req, res, next) => {
    try {
      const payload = rejectExtraFields(req.body, ['email', 'password'])
      const email = normalizeEmail(payload.email)
      const password = validateLoginPassword(payload.password)

      const user = users.find((u) => u.email === email)
      const passwordMatches = await verifyPassword(
        password,
        user ? user.password_hash : dummyHash,
      )
      if (!user || !passwordMatches) {
        throw new ApiHttpError('INVALID_CREDENTIALS', 'Invalid email or password.', 401)
      }

      if (user.status !== 'active') {
        const [code, message] = BLOCKED_STATUS_RESPONSES[user.status]
        throw new ApiHttpError(code, message, 403)
      }

      const currentToken = req.cookies?.[SESSION_COOKIE_NAME]
      if (typeof currentToken === 'string' && currentToken) {
        const existing = sessionsByTokenHash.get(hashSessionToken(currentToken))
        if (existing && existing.user_id === user.id && existing.revoked_at === null) {
          existing.revoked_at = Date.now()
        }
      }

      const sessionToken = createSession(user.id)
      setSessionCookie(req, res, sessionToken)
      setCsrfCookie(req, res, generateToken())

      res.json(toPublicUser(user))
    } catch (err) {
      next(err)
    }
  })

  app.post('/api/v1/auth/logout', requireCsrf, (req, res) => {
    const rawToken = req.cookies?.[SESSION_COOKIE_NAME]
    if (typeof rawToken === 'string' && rawToken) {
      const session = sessionsByTokenHash.get(hashSessionToken(rawToken))
      if (session && session.revoked_at === null) {
        session.revoked_at = Date.now()
      }
    }
    const clearOpts = cookieOptions(req, true)
    res.clearCookie(SESSION_COOKIE_NAME, {
      path: clearOpts.path,
      sameSite: clearOpts.sameSite,
      secure: clearOpts.secure,
      httpOnly: true,
    })
    setCsrfCookie(req, res, generateToken())
    res.status(204).send()
  })

  app.get('/api/v1/auth/me', (req, res, next) => {
    try {
      const user = resolveCurrentUser(req, users)
      res.json(toPublicUser(user))
    } catch (err) {
      next(err)
    }
  })

  // Admin endpoints
  app.get('/api/v1/admin/users', requireAdmin, (req, res, next) => {
    try {
      const limit = parsePageLimit(req.query.limit)
      const filters = parseAdminUserFilters(req.query)

      const rawCursor = req.query.cursor
      if (rawCursor !== undefined && typeof rawCursor !== 'string') {
        throw invalidCursorError()
      }
      const after = typeof rawCursor === 'string' && rawCursor.length > 0 ? decodeCursor(rawCursor) : null

      const sorted = [...users]
        .filter((u) => {
          if (filters.role && !u.roles.includes(filters.role)) return false
          if (filters.status && u.status !== filters.status) return false
          if (filters.search) {
            const matchesText =
              u.full_name.toLowerCase().includes(filters.search) ||
              u.email.toLowerCase().includes(filters.search) ||
              (u.phone ? u.phone.toLowerCase().includes(filters.search) : false)
            if (!matchesText) return false
          }
          return true
        })
        .sort((a, b) => {
          const timeDiff = Date.parse(b.created_at) - Date.parse(a.created_at)
          if (timeDiff !== 0) return timeDiff
          return b.id.localeCompare(a.id)
        })

      const afterCursor = after
        ? sorted.filter((u) => {
            const uMs = Date.parse(u.created_at)
            if (uMs < after.momentMs) return true
            if (uMs === after.momentMs && u.id < after.userId) return true
            return false
          })
        : sorted

      const hasMore = afterCursor.length > limit
      const visible = afterCursor.slice(0, limit)
      const last = visible[visible.length - 1]
      const nextCursor = hasMore && last ? encodeCursor(last.created_at, last.id) : null

      res.json({
        items: visible.map(toPublicUser),
        next_cursor: nextCursor,
      })
    } catch (err) {
      next(err)
    }
  })

  app.get('/api/v1/admin/dashboard', requireAdmin, (_req, res) => {
    const now = new Date()
    const months: string[] = []
    for (let offset = GROWTH_WINDOW_MONTHS - 1; offset >= 0; offset -= 1) {
      const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - offset, 1))
      const ym = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`
      months.push(ym)
    }

    const growthMap = new Map<string, number>(months.map((m) => [m, 0]))
    const roleCounts: Record<Role, number> = {
      customer: 0,
      salon_owner: 0,
      admin: 0,
    }

    let activeUsers = 0
    let pendingSalonOwners = 0

    for (const u of users) {
      if (u.status === 'active') activeUsers += 1
      if (u.status === 'pending_approval') pendingSalonOwners += 1

      const d = new Date(u.created_at)
      const ym = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`
      if (growthMap.has(ym)) {
        growthMap.set(ym, (growthMap.get(ym) ?? 0) + 1)
      }

      for (const role of u.roles) {
        roleCounts[role] = (roleCounts[role] ?? 0) + 1
      }
    }

    res.json({
      stats: {
        active_users: activeUsers,
        pending_salon_owners: pendingSalonOwners,
        active_services: 0,
        open_tickets: 0,
      },
      user_growth: months.map((month) => ({
        month,
        count: growthMap.get(month) ?? 0,
      })),
      role_breakdown: (['customer', 'salon_owner', 'admin'] as const).map((role) => ({
        role,
        count: roleCounts[role],
      })),
    })
  })

  // Unmatched API routes return structured JSON 404
  app.use('/api', (_req, _res, next) => {
    next(new ApiHttpError('NOT_FOUND', 'The requested endpoint was not found.', 404))
  })

  // Consistent JSON error envelope for all API & middleware errors (including malformed JSON)
  app.use((err: unknown, _req: Request, res: Response, _next: NextFunction) => {
    const requestId = String(res.locals.requestId || '')

    if (err instanceof ApiHttpError) {
      res.status(err.statusCode).json({
        error: {
          code: err.code,
          message: err.message,
          fields: err.fields,
          request_id: requestId,
        },
      })
      return
    }

    if (err instanceof SyntaxError && 'status' in err && err.status === 400) {
      res.status(400).json({
        error: {
          code: 'INVALID_JSON',
          message: 'The request body must be valid JSON.',
          fields: {},
          request_id: requestId,
        },
      })
      return
    }

    console.error('[BeautyBook Server Error]', err)
    res.status(500).json({
      error: {
        code: 'INTERNAL_ERROR',
        message: 'An unexpected error occurred.',
        fields: {},
        request_id: requestId,
      },
    })
  })

  const isProd = process.env.NODE_ENV === 'production'
  const distDir = path.resolve('frontend/dist')

  if (!isProd || !fs.existsSync(distDir)) {
    const { createServer: createViteServer } = await import('vite')
    const vite = await createViteServer({
      configFile: path.resolve('frontend/vite.config.ts'),
      root: path.resolve('frontend'),
      server: {
        middlewareMode: true,
        hmr: false,
      },
      appType: 'spa',
    })
    app.use(vite.middlewares)
  } else {
    app.use(express.static(distDir))
    app.use((_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'))
    })
  }

  app.listen(PORT, HOST, () => {
    console.log(`BeautyBook server listening on http://${HOST}:${PORT}`)
  })
}

createApp().catch((err) => {
  console.error('Failed to start BeautyBook server:', err)
  process.exit(1)
})

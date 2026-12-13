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

type BookingStatus =
  | 'confirmed'
  | 'completed'
  | 'cancelled_by_customer'
  | 'cancelled_by_owner'
  | 'no_show'

interface StoredSalon {
  id: string
  owner_user_id: string
  slug: string
  name: string
  description: string
  city: string
  address: string
  phone: string
  timezone: string
  is_published: boolean
  created_at: string
}

interface StoredService {
  id: string
  salon_id: string
  name: string
  description: string
  duration_minutes: number
  buffer_after_minutes: number
  price_minor: number
  currency: 'IRT'
  is_active: boolean
  created_at: string
}

interface StoredWorkingHour {
  day_of_week: number // 0 = Sunday .. 6 = Saturday (JS Date.getUTCDay)
  is_open: boolean
  start_time: string // HH:MM
  end_time: string // HH:MM
}

interface StoredTimeOff {
  id: string
  salon_id: string
  title: string
  start_at: string
  end_at: string
  created_at: string
}

interface StoredBookingEvent {
  id: string
  event_type: string
  actor_role: Role
  note: string | null
  created_at: string
}

interface StoredBooking {
  id: string
  salon_id: string
  customer_user_id: string
  service_id: string
  salon_name_snapshot: string
  salon_slug_snapshot: string
  salon_timezone: string
  service_name_snapshot: string
  duration_minutes_snapshot: number
  buffer_after_snapshot: number
  price_minor_snapshot: number
  currency_snapshot: 'IRT'
  start_at: string
  end_at: string
  occupied_end_at: string
  status: BookingStatus
  notes: string | null
  cancellation_reason: string | null
  created_at: string
  updated_at: string
  events: StoredBookingEvent[]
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

function requireAuthMiddleware(users: readonly StoredUser[]) {
  return (req: Request, _res: Response, next: NextFunction): void => {
    try {
      const user = resolveCurrentUser(req, users)
      ;(req as Request & { currentUser?: StoredUser }).currentUser = user
      next()
    } catch (err) {
      next(err)
    }
  }
}

function requireOwnerMiddleware(users: readonly StoredUser[]) {
  return (req: Request, _res: Response, next: NextFunction): void => {
    try {
      const user = resolveCurrentUser(req, users)
      if (!user.roles.includes('salon_owner')) {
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

const TIME_HHMM_PATTERN = /^([01]\d|2[0-3]):([0-5]\d)$/
const DATE_YMD_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/
const VALID_OWNER_TRANSITIONS: readonly BookingStatus[] = [
  'completed',
  'no_show',
  'cancelled_by_owner',
]

function isValidTimeZone(tz: string): boolean {
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: tz }).format(new Date())
    return true
  } catch {
    return false
  }
}

function getZonedParts(date: Date, timeZone: string): {
  year: number
  month: number
  day: number
  hour: number
  minute: number
  second: number
  dayOfWeek: number
} {
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    weekday: 'short',
    hourCycle: 'h23',
  })
  const parts = formatter.formatToParts(date)
  const map: Record<string, string> = {}
  for (const part of parts) {
    if (part.type !== 'literal') {
      map[part.type] = part.value
    }
  }
  const weekdayMap: Record<string, number> = {
    Sun: 0,
    Mon: 1,
    Tue: 2,
    Wed: 3,
    Thu: 4,
    Fri: 5,
    Sat: 6,
  }
  return {
    year: Number(map.year),
    month: Number(map.month),
    day: Number(map.day),
    hour: Number(map.hour) % 24,
    minute: Number(map.minute),
    second: Number(map.second),
    dayOfWeek: weekdayMap[map.weekday ?? 'Sun'] ?? 0,
  }
}

function zonedLocalToUtc(
  year: number,
  month: number,
  day: number,
  hour: number,
  minute: number,
  timeZone: string,
): Date | null {
  const targetUtc = Date.UTC(year, month - 1, day, hour, minute, 0)
  let candidate = targetUtc
  for (let i = 0; i < 3; i += 1) {
    const parts = getZonedParts(new Date(candidate), timeZone)
    const asUtc = Date.UTC(
      parts.year,
      parts.month - 1,
      parts.day,
      parts.hour,
      parts.minute,
      parts.second,
    )
    const diff = asUtc - targetUtc
    if (diff === 0) break
    candidate -= diff
  }
  const check = getZonedParts(new Date(candidate), timeZone)
  if (
    check.year !== year ||
    check.month !== month ||
    check.day !== day ||
    check.hour !== hour ||
    check.minute !== minute
  ) {
    return null
  }
  return new Date(candidate)
}

function parseTimeMinutes(hhmm: string): number {
  const match = TIME_HHMM_PATTERN.exec(hhmm)
  if (!match) return -1
  return Number(match[1]) * 60 + Number(match[2])
}

function intervalsOverlap(aStart: number, aEnd: number, bStart: number, bEnd: number): boolean {
  return aStart < bEnd && bStart < aEnd
}

function addDaysIsoDate(dateStr: string, offsetDays: number): string {
  const match = DATE_YMD_PATTERN.exec(dateStr)
  if (!match) return dateStr
  const dt = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]) + offsetDays))
  return dt.toISOString().slice(0, 10)
}

function todayInTimeZone(timeZone: string): string {
  const parts = getZonedParts(new Date(), timeZone)
  return `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`
}

function seedMarketplaceData() {
  const negarSalonId = '22222222-2222-4222-8222-222222222201'
  const elhamSalonId = '22222222-2222-4222-8222-222222222202'

  const salons: StoredSalon[] = [
    {
      id: negarSalonId,
      owner_user_id: '11111111-1111-4111-8111-111111111102', // نگار رضایی
      slug: 'negar-beauty',
      name: 'سالن زیبایی نگار',
      description:
        'تخصص در رنگ و مش، کراتین و احیای مو، میکاپ عروس و خدمات ناخن با برندهای معتبر.',
      city: 'تهران',
      address: 'سعادت‌آباد، بلوار دریا، پلاک ۴۲، واحد ۳',
      phone: '02188694410',
      timezone: 'Asia/Tehran',
      is_published: true,
      created_at: monthsAgoIso(4, 10),
    },
    {
      id: elhamSalonId,
      owner_user_id: '11111111-1111-4111-8111-111111111105', // الهام احمدی
      slug: 'elham-hair-studio',
      name: 'آتلیه موی الهام',
      description: 'کوتاهی تخصصی، براشینگ، اکستنشن و خدمات تخصصی پوست و ابرو در محیطی آرام.',
      city: 'تهران',
      address: 'زعفرانیه، خیابان مقدس اردبیلی، پلاک ۱۸',
      phone: '02122417890',
      timezone: 'Asia/Tehran',
      is_published: true,
      created_at: monthsAgoIso(1, 22),
    },
  ]

  const services: StoredService[] = [
    {
      id: '33333333-3333-4333-8333-333333333301',
      salon_id: negarSalonId,
      name: 'رنگ و لایت تخصصی مو',
      description: 'مش فویلی یا بالیاژ همراه با اولاپلکس و سشوار حرفه‌ای',
      duration_minutes: 90,
      buffer_after_minutes: 15,
      price_minor: 2800000,
      currency: 'IRT',
      is_active: true,
      created_at: monthsAgoIso(4, 11),
    },
    {
      id: '33333333-3333-4333-8333-333333333302',
      salon_id: negarSalonId,
      name: 'مانیکور و ژل‌پولیش ناخن',
      description: 'مرتب‌سازی ناخن، مانیکور روسی و لاک ژل با ماندگاری بالا',
      duration_minutes: 60,
      buffer_after_minutes: 10,
      price_minor: 650000,
      currency: 'IRT',
      is_active: true,
      created_at: monthsAgoIso(4, 11),
    },
    {
      id: '33333333-3333-4333-8333-333333333303',
      salon_id: negarSalonId,
      name: 'پاکسازی و فیشیال پوست',
      description: 'فیشیال کلاسیک، بخور سرد و گرم و آبرسانی عمیق',
      duration_minutes: 60,
      buffer_after_minutes: 15,
      price_minor: 1150000,
      currency: 'IRT',
      is_active: true,
      created_at: monthsAgoIso(3, 5),
    },
    {
      id: '33333333-3333-4333-8333-333333333304',
      salon_id: elhamSalonId,
      name: 'کوتاهی ژورنالی و براشینگ',
      description: 'مشاوره فرم چهره، کوتاهی لایه‌بندی‌شده و براشینگ',
      duration_minutes: 45,
      buffer_after_minutes: 15,
      price_minor: 750000,
      currency: 'IRT',
      is_active: true,
      created_at: monthsAgoIso(1, 22),
    },
    {
      id: '33333333-3333-4333-8333-333333333305',
      salon_id: elhamSalonId,
      name: 'لیفت و لمینت مژه و ابرو',
      description: 'فرم‌دهی طبیعی مژه و ابرو با مواد ارگانیک',
      duration_minutes: 60,
      buffer_after_minutes: 10,
      price_minor: 920000,
      currency: 'IRT',
      is_active: true,
      created_at: monthsAgoIso(1, 23),
    },
  ]

  const defaultWeek = (): StoredWorkingHour[] => [
    { day_of_week: 6, is_open: true, start_time: '09:30', end_time: '19:30' }, // Saturday
    { day_of_week: 0, is_open: true, start_time: '09:30', end_time: '19:30' }, // Sunday
    { day_of_week: 1, is_open: true, start_time: '09:30', end_time: '19:30' }, // Monday
    { day_of_week: 2, is_open: true, start_time: '09:30', end_time: '19:30' }, // Tuesday
    { day_of_week: 3, is_open: true, start_time: '09:30', end_time: '19:30' }, // Wednesday
    { day_of_week: 4, is_open: true, start_time: '10:00', end_time: '17:00' }, // Thursday
    { day_of_week: 5, is_open: false, start_time: '10:00', end_time: '14:00' }, // Friday
  ]

  const workingHoursBySalon = new Map<string, StoredWorkingHour[]>([
    [negarSalonId, defaultWeek()],
    [elhamSalonId, defaultWeek()],
  ])

  const todayTehran = todayInTimeZone('Asia/Tehran')
  const tomorrow = addDaysIsoDate(todayTehran, 1)
  const inThreeDays = addDaysIsoDate(todayTehran, 3)
  const fiveDaysAgo = addDaysIsoDate(todayTehran, -5)
  const twelveDaysAgo = addDaysIsoDate(todayTehran, -12)

  function makeUtc(ymd: string, hour: number, minute: number, tz = 'Asia/Tehran'): string {
    const [y, m, d] = ymd.split('-').map(Number)
    const dt = zonedLocalToUtc(y!, m!, d!, hour, minute, tz) ?? new Date()
    return dt.toISOString()
  }

  const timeOffs: StoredTimeOff[] = [
    {
      id: '44444444-4444-4444-8444-444444444401',
      salon_id: negarSalonId,
      title: 'استراحت ناهار تیم',
      start_at: makeUtc(tomorrow, 13, 0),
      end_at: makeUtc(tomorrow, 14, 0),
      created_at: monthsAgoIso(0, 2),
    },
  ]

  function buildSeedBooking(params: {
    id: string
    salon: StoredSalon
    service: StoredService
    customerUserId: string
    ymd: string
    hour: number
    minute: number
    status: BookingStatus
    notes?: string | null
    cancellationReason?: string | null
    createdAt: string
  }): StoredBooking {
    const startIso = makeUtc(params.ymd, params.hour, params.minute, params.salon.timezone)
    const startMs = Date.parse(startIso)
    const endIso = new Date(startMs + params.service.duration_minutes * 60_000).toISOString()
    const occupiedEndIso = new Date(
      startMs + (params.service.duration_minutes + params.service.buffer_after_minutes) * 60_000,
    ).toISOString()
    const events: StoredBookingEvent[] = [
      {
        id: crypto.randomUUID(),
        event_type: 'created',
        actor_role: 'customer',
        note: 'ثبت اولیه نوبت',
        created_at: params.createdAt,
      },
    ]
    if (params.status !== 'confirmed') {
      events.push({
        id: crypto.randomUUID(),
        event_type: params.status,
        actor_role: params.status === 'cancelled_by_customer' ? 'customer' : 'salon_owner',
        note: params.cancellationReason ?? null,
        created_at: startIso,
      })
    }
    return {
      id: params.id,
      salon_id: params.salon.id,
      customer_user_id: params.customerUserId,
      service_id: params.service.id,
      salon_name_snapshot: params.salon.name,
      salon_slug_snapshot: params.salon.slug,
      salon_timezone: params.salon.timezone,
      service_name_snapshot: params.service.name,
      duration_minutes_snapshot: params.service.duration_minutes,
      buffer_after_snapshot: params.service.buffer_after_minutes,
      price_minor_snapshot: params.service.price_minor,
      currency_snapshot: params.service.currency,
      start_at: startIso,
      end_at: endIso,
      occupied_end_at: occupiedEndIso,
      status: params.status,
      notes: params.notes ?? null,
      cancellation_reason: params.cancellationReason ?? null,
      created_at: params.createdAt,
      updated_at: params.createdAt,
      events,
    }
  }

  const negarSalon = salons[0]!
  const elhamSalon = salons[1]!

  const bookings: StoredBooking[] = [
    buildSeedBooking({
      id: '55555555-5555-4555-8555-555555555501',
      salon: negarSalon,
      service: services[0]!,
      customerUserId: '11111111-1111-4111-8111-111111111103', // سارا محمدی
      ymd: tomorrow,
      hour: 10,
      minute: 30,
      status: 'confirmed',
      notes: 'ترجیحاً رنگ دودی ملایم',
      createdAt: monthsAgoIso(0, 8),
    }),
    buildSeedBooking({
      id: '55555555-5555-4555-8555-555555555502',
      salon: elhamSalon,
      service: services[3]!,
      customerUserId: '11111111-1111-4111-8111-111111111103', // سارا محمدی
      ymd: inThreeDays,
      hour: 15,
      minute: 0,
      status: 'confirmed',
      notes: null,
      createdAt: monthsAgoIso(0, 9),
    }),
    buildSeedBooking({
      id: '55555555-5555-4555-8555-555555555503',
      salon: negarSalon,
      service: services[1]!,
      customerUserId: '11111111-1111-4111-8111-111111111103', // سارا محمدی
      ymd: fiveDaysAgo,
      hour: 11,
      minute: 0,
      status: 'completed',
      notes: null,
      createdAt: monthsAgoIso(0, 3),
    }),
    buildSeedBooking({
      id: '55555555-5555-4555-8555-555555555504',
      salon: negarSalon,
      service: services[2]!,
      customerUserId: '11111111-1111-4111-8111-111111111107', // زهرا حسینی
      ymd: tomorrow,
      hour: 16,
      minute: 0,
      status: 'confirmed',
      notes: 'پوست حساس',
      createdAt: monthsAgoIso(0, 10),
    }),
    buildSeedBooking({
      id: '55555555-5555-4555-8555-555555555505',
      salon: negarSalon,
      service: services[1]!,
      customerUserId: '11111111-1111-4111-8111-111111111107', // زهرا حسینی
      ymd: twelveDaysAgo,
      hour: 12,
      minute: 0,
      status: 'cancelled_by_customer',
      cancellationReason: 'تغییر برنامه سفر',
      createdAt: monthsAgoIso(0, 1),
    }),
  ]

  const idempotencyBookings = new Map<string, { fingerprint: string; booking: StoredBooking }>()

  return { salons, services, workingHoursBySalon, timeOffs, bookings, idempotencyBookings }
}

async function createApp() {
  const { users, dummyHash } = await seedUsers()
  const { salons, services, workingHoursBySalon, timeOffs, bookings, idempotencyBookings } =
    seedMarketplaceData()
  const requireAdmin = requireAdminMiddleware(users)
  const requireAuth = requireAuthMiddleware(users)
  const requireOwner = requireOwnerMiddleware(users)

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
        active_services: services.filter((s) => s.is_active).length,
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

  // Helper functions for marketplace, customer, and owner endpoints
  function resolveOwnerSalon(userId: string): StoredSalon {
    const salon = salons.find((s) => s.owner_user_id === userId)
    if (!salon) {
      throw new ApiHttpError(
        'SALON_NOT_FOUND',
        'No salon profile is associated with this owner account.',
        404,
      )
    }
    return salon
  }

  function computeAvailableSlots(
    salon: StoredSalon,
    service: StoredService,
    ymd: string,
    excludeBookingId?: string,
  ): { start_at: string; end_at: string; local_time: string }[] {
    const match = DATE_YMD_PATTERN.exec(ymd)
    if (!match) {
      throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, {
        date: 'Use YYYY-MM-DD format.',
      })
    }
    const year = Number(match[1])
    const month = Number(match[2])
    const day = Number(match[3])
    const midday = zonedLocalToUtc(year, month, day, 12, 0, salon.timezone)
    if (!midday) {
      return []
    }
    const { dayOfWeek } = getZonedParts(midday, salon.timezone)
    const hours = (workingHoursBySalon.get(salon.id) ?? []).find((h) => h.day_of_week === dayOfWeek)
    if (!hours || !hours.is_open) {
      return []
    }

    const openMinutes = parseTimeMinutes(hours.start_time)
    const closeMinutes = parseTimeMinutes(hours.end_time)
    if (openMinutes < 0 || closeMinutes <= openMinutes) {
      return []
    }

    const totalBlockMinutes = service.duration_minutes + service.buffer_after_minutes
    const nowMs = Date.now()
    const salonBookings = bookings.filter(
      (b) => b.salon_id === salon.id && b.status === 'confirmed' && b.id !== excludeBookingId,
    )
    const salonTimeOffs = timeOffs.filter((t) => t.salon_id === salon.id)

    const slots: { start_at: string; end_at: string; local_time: string }[] = []
    for (let m = openMinutes; m + service.duration_minutes <= closeMinutes; m += 30) {
      const hour = Math.floor(m / 60)
      const minute = m % 60
      const startDate = zonedLocalToUtc(year, month, day, hour, minute, salon.timezone)
      if (!startDate) continue

      const startMs = startDate.getTime()
      if (startMs <= nowMs) continue

      const serviceEndMs = startMs + service.duration_minutes * 60_000
      const occupiedEndMs = startMs + totalBlockMinutes * 60_000

      const closeHour = Math.floor(closeMinutes / 60)
      const closeMin = closeMinutes % 60
      const closeDate = zonedLocalToUtc(year, month, day, closeHour, closeMin, salon.timezone)
      if (closeDate && serviceEndMs > closeDate.getTime()) continue

      const hasBookingConflict = salonBookings.some((b) =>
        intervalsOverlap(startMs, occupiedEndMs, Date.parse(b.start_at), Date.parse(b.occupied_end_at)),
      )
      if (hasBookingConflict) continue

      const hasTimeOffConflict = salonTimeOffs.some((t) =>
        intervalsOverlap(startMs, occupiedEndMs, Date.parse(t.start_at), Date.parse(t.end_at)),
      )
      if (hasTimeOffConflict) continue

      slots.push({
        start_at: startDate.toISOString(),
        end_at: new Date(serviceEndMs).toISOString(),
        local_time: `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`,
      })
    }
    return slots
  }

  function validateSlotBookable(
    salon: StoredSalon,
    service: StoredService,
    startAtIso: string,
    excludeBookingId?: string,
  ): { startMs: number; endIso: string; occupiedEndIso: string } {
    const startMs = Date.parse(startAtIso)
    if (Number.isNaN(startMs) || startMs <= Date.now()) {
      throw new ApiHttpError(
        'SLOT_UNAVAILABLE',
        'The selected time is in the past or invalid.',
        409,
        { start_at: 'Choose an upcoming available time slot.' },
      )
    }

    const startDate = new Date(startMs)
    const parts = getZonedParts(startDate, salon.timezone)
    const hours = (workingHoursBySalon.get(salon.id) ?? []).find(
      (h) => h.day_of_week === parts.dayOfWeek,
    )
    if (!hours || !hours.is_open) {
      throw new ApiHttpError('SLOT_UNAVAILABLE', 'The salon is closed on the selected day.', 409)
    }

    const openMinutes = parseTimeMinutes(hours.start_time)
    const closeMinutes = parseTimeMinutes(hours.end_time)
    const openDate = zonedLocalToUtc(
      parts.year,
      parts.month,
      parts.day,
      Math.floor(openMinutes / 60),
      openMinutes % 60,
      salon.timezone,
    )
    const closeDate = zonedLocalToUtc(
      parts.year,
      parts.month,
      parts.day,
      Math.floor(closeMinutes / 60),
      closeMinutes % 60,
      salon.timezone,
    )
    const serviceEndMs = startMs + service.duration_minutes * 60_000
    const occupiedEndMs =
      startMs + (service.duration_minutes + service.buffer_after_minutes) * 60_000

    if (!openDate || !closeDate || startMs < openDate.getTime() || serviceEndMs > closeDate.getTime()) {
      throw new ApiHttpError(
        'SLOT_UNAVAILABLE',
        'The selected time falls outside salon working hours.',
        409,
      )
    }

    const hasTimeOffConflict = timeOffs.some(
      (t) =>
        t.salon_id === salon.id &&
        intervalsOverlap(startMs, occupiedEndMs, Date.parse(t.start_at), Date.parse(t.end_at)),
    )
    if (hasTimeOffConflict) {
      throw new ApiHttpError(
        'SLOT_UNAVAILABLE',
        'The selected time overlaps a salon unavailable period.',
        409,
      )
    }

    const hasBookingConflict = bookings.some(
      (b) =>
        b.salon_id === salon.id &&
        b.status === 'confirmed' &&
        b.id !== excludeBookingId &&
        intervalsOverlap(startMs, occupiedEndMs, Date.parse(b.start_at), Date.parse(b.occupied_end_at)),
    )
    if (hasBookingConflict) {
      throw new ApiHttpError(
        'SLOT_UNAVAILABLE',
        'The selected time is no longer available.',
        409,
      )
    }

    return {
      startMs,
      endIso: new Date(serviceEndMs).toISOString(),
      occupiedEndIso: new Date(occupiedEndMs).toISOString(),
    }
  }

  function toBookingView(booking: StoredBooking, includeCustomer = false) {
    const customer = includeCustomer ? users.find((u) => u.id === booking.customer_user_id) : null
    return {
      id: booking.id,
      salon_id: booking.salon_id,
      salon_name: booking.salon_name_snapshot,
      salon_slug: booking.salon_slug_snapshot,
      salon_timezone: booking.salon_timezone,
      service_id: booking.service_id,
      service_name: booking.service_name_snapshot,
      duration_minutes: booking.duration_minutes_snapshot,
      buffer_after_minutes: booking.buffer_after_snapshot,
      price_minor: booking.price_minor_snapshot,
      currency: booking.currency_snapshot,
      start_at: booking.start_at,
      end_at: booking.end_at,
      occupied_end_at: booking.occupied_end_at,
      status: booking.status,
      notes: booking.notes,
      cancellation_reason: booking.cancellation_reason,
      created_at: booking.created_at,
      updated_at: booking.updated_at,
      events: [...booking.events],
      ...(includeCustomer
        ? {
            customer: {
              id: booking.customer_user_id,
              full_name: customer?.full_name ?? 'کاربر',
              phone: customer?.phone ?? null,
            },
          }
        : {}),
    }
  }

  // Public discovery endpoints
  app.get('/api/v1/salons', (_req, res) => {
    const publishedSalons = salons
      .filter((s) => s.is_published)
      .map((s) => ({
        id: s.id,
        slug: s.slug,
        name: s.name,
        description: s.description,
        city: s.city,
        address: s.address,
        phone: s.phone,
        timezone: s.timezone,
        services: services
          .filter((svc) => svc.salon_id === s.id && svc.is_active)
          .map((svc) => ({
            id: svc.id,
            name: svc.name,
            description: svc.description,
            duration_minutes: svc.duration_minutes,
            buffer_after_minutes: svc.buffer_after_minutes,
            price_minor: svc.price_minor,
            currency: svc.currency,
          })),
      }))
    res.json({ items: publishedSalons })
  })

  app.get('/api/v1/salons/:slug/availability', (req, res, next) => {
    try {
      const salon = salons.find((s) => s.slug === req.params.slug && s.is_published)
      if (!salon) {
        throw new ApiHttpError('SALON_NOT_FOUND', 'Salon not found.', 404)
      }
      const serviceId = typeof req.query.service_id === 'string' ? req.query.service_id : ''
      const dateStr =
        typeof req.query.date === 'string' && req.query.date
          ? req.query.date
          : todayInTimeZone(salon.timezone)
      const service = services.find((svc) => svc.id === serviceId && svc.salon_id === salon.id && svc.is_active)
      if (!service) {
        throw new ApiHttpError('SERVICE_NOT_FOUND', 'Active service not found.', 404)
      }
      const slots = computeAvailableSlots(salon, service, dateStr)
      res.json({
        salon_slug: salon.slug,
        timezone: salon.timezone,
        date: dateStr,
        slots,
      })
    } catch (err) {
      next(err)
    }
  })

  // Customer dashboard & profile endpoints
  app.get('/api/v1/bookings', requireAuth, (req, res) => {
    const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
    const scope = typeof req.query.scope === 'string' ? req.query.scope : 'all'
    const nowMs = Date.now()

    const mine = bookings
      .filter((b) => b.customer_user_id === currentUser.id)
      .sort((a, b) => Date.parse(b.start_at) - Date.parse(a.start_at))

    const stats = {
      upcoming_count: mine.filter((b) => b.status === 'confirmed' && Date.parse(b.start_at) >= nowMs).length,
      completed_count: mine.filter((b) => b.status === 'completed').length,
      cancelled_count: mine.filter(
        (b) => b.status === 'cancelled_by_customer' || b.status === 'cancelled_by_owner',
      ).length,
      total_spent_minor: mine
        .filter((b) => b.status === 'completed')
        .reduce((acc, b) => acc + b.price_minor_snapshot, 0),
    }

    const filtered = mine.filter((b) => {
      if (scope === 'upcoming') {
        return b.status === 'confirmed' && Date.parse(b.start_at) >= nowMs
      }
      if (scope === 'past') {
        return b.status === 'completed' || b.status === 'no_show' || (b.status === 'confirmed' && Date.parse(b.start_at) < nowMs)
      }
      if (scope === 'cancelled') {
        return b.status === 'cancelled_by_customer' || b.status === 'cancelled_by_owner'
      }
      return true
    })

    res.json({
      stats,
      items: filtered.map((b) => toBookingView(b)),
    })
  })

  app.post('/api/v1/bookings', requireAuth, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const payload = rejectExtraFields(req.body, ['salon_id', 'service_id', 'start_at', 'notes'])

      const salonId = typeof payload.salon_id === 'string' ? payload.salon_id : ''
      const serviceId = typeof payload.service_id === 'string' ? payload.service_id : ''
      const startAt = typeof payload.start_at === 'string' ? payload.start_at : ''
      const notes =
        typeof payload.notes === 'string' && payload.notes.trim() ? payload.notes.trim().slice(0, 300) : null

      const idempotencyHeader = req.get('Idempotency-Key')?.trim()
      const idempotencyKey = idempotencyHeader ? `${currentUser.id}:${idempotencyHeader}` : null
      const fingerprint = `${salonId}|${serviceId}|${startAt}|${notes ?? ''}`

      if (idempotencyKey && idempotencyBookings.has(idempotencyKey)) {
        const saved = idempotencyBookings.get(idempotencyKey)!
        if (saved.fingerprint !== fingerprint) {
          throw new ApiHttpError(
            'IDEMPOTENCY_KEY_REUSED',
            'This Idempotency-Key was already used with a different booking request.',
            409,
          )
        }
        res.status(200).json(toBookingView(saved.booking))
        return
      }

      const salon = salons.find((s) => s.id === salonId && s.is_published)
      if (!salon) {
        throw new ApiHttpError('SALON_NOT_FOUND', 'The selected salon is not available.', 404)
      }
      const service = services.find(
        (svc) => svc.id === serviceId && svc.salon_id === salon.id && svc.is_active,
      )
      if (!service) {
        throw new ApiHttpError('SERVICE_NOT_FOUND', 'The selected service is not active.', 404)
      }

      const { endIso, occupiedEndIso } = validateSlotBookable(salon, service, startAt)
      const nowIso = new Date().toISOString()
      const created: StoredBooking = {
        id: crypto.randomUUID(),
        salon_id: salon.id,
        customer_user_id: currentUser.id,
        service_id: service.id,
        salon_name_snapshot: salon.name,
        salon_slug_snapshot: salon.slug,
        salon_timezone: salon.timezone,
        service_name_snapshot: service.name,
        duration_minutes_snapshot: service.duration_minutes,
        buffer_after_snapshot: service.buffer_after_minutes,
        price_minor_snapshot: service.price_minor,
        currency_snapshot: service.currency,
        start_at: new Date(Date.parse(startAt)).toISOString(),
        end_at: endIso,
        occupied_end_at: occupiedEndIso,
        status: 'confirmed',
        notes,
        cancellation_reason: null,
        created_at: nowIso,
        updated_at: nowIso,
        events: [
          {
            id: crypto.randomUUID(),
            event_type: 'created',
            actor_role: 'customer',
            note: 'رزرو توسط مشتری ثبت شد',
            created_at: nowIso,
          },
        ],
      }

      bookings.unshift(created)
      if (idempotencyKey) {
        idempotencyBookings.set(idempotencyKey, { fingerprint, booking: created })
      }
      res.status(201).json(toBookingView(created))
    } catch (err) {
      next(err)
    }
  })

  app.post('/api/v1/bookings/:id/cancel', requireAuth, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as unknown as Request & { currentUser: StoredUser }).currentUser
      const payload = rejectExtraFields(req.body ?? {}, ['reason'])
      const booking = bookings.find((b) => b.id === req.params.id)
      if (!booking) {
        throw new ApiHttpError('BOOKING_NOT_FOUND', 'Booking not found.', 404)
      }
      if (booking.customer_user_id !== currentUser.id) {
        throw new ApiHttpError('FORBIDDEN', 'You do not have permission to cancel this booking.', 403)
      }
      if (booking.status !== 'confirmed') {
        throw new ApiHttpError(
          'INVALID_STATE_TRANSITION',
          'Only confirmed bookings can be cancelled.',
          409,
        )
      }

      const reason =
        typeof payload.reason === 'string' && payload.reason.trim()
          ? payload.reason.trim().slice(0, 240)
          : null
      const nowIso = new Date().toISOString()
      booking.status = 'cancelled_by_customer'
      booking.cancellation_reason = reason
      booking.updated_at = nowIso
      booking.events.push({
        id: crypto.randomUUID(),
        event_type: 'cancelled_by_customer',
        actor_role: 'customer',
        note: reason ?? 'لغو توسط مشتری',
        created_at: nowIso,
      })

      res.json(toBookingView(booking))
    } catch (err) {
      next(err)
    }
  })

  app.post('/api/v1/bookings/:id/reschedule', requireAuth, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as unknown as Request & { currentUser: StoredUser }).currentUser
      const payload = rejectExtraFields(req.body, ['start_at'])
      const booking = bookings.find((b) => b.id === req.params.id)
      if (!booking) {
        throw new ApiHttpError('BOOKING_NOT_FOUND', 'Booking not found.', 404)
      }
      if (booking.customer_user_id !== currentUser.id) {
        throw new ApiHttpError(
          'FORBIDDEN',
          'You do not have permission to reschedule this booking.',
          403,
        )
      }
      if (booking.status !== 'confirmed') {
        throw new ApiHttpError(
          'INVALID_STATE_TRANSITION',
          'Only confirmed bookings can be rescheduled.',
          409,
        )
      }

      const startAt = typeof payload.start_at === 'string' ? payload.start_at : ''
      const salon = salons.find((s) => s.id === booking.salon_id && s.is_published)
      const service = services.find((svc) => svc.id === booking.service_id)
      if (!salon || !service) {
        throw new ApiHttpError('SALON_NOT_FOUND', 'Salon or service is no longer available.', 409)
      }

      const { endIso, occupiedEndIso } = validateSlotBookable(salon, service, startAt, booking.id)
      const nowIso = new Date().toISOString()
      booking.start_at = new Date(Date.parse(startAt)).toISOString()
      booking.end_at = endIso
      booking.occupied_end_at = occupiedEndIso
      booking.updated_at = nowIso
      booking.events.push({
        id: crypto.randomUUID(),
        event_type: 'rescheduled',
        actor_role: 'customer',
        note: 'تغییر زمان نوبت توسط مشتری',
        created_at: nowIso,
      })

      res.json(toBookingView(booking))
    } catch (err) {
      next(err)
    }
  })

  app.patch('/api/v1/account/profile', requireAuth, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const payload = rejectExtraFields(req.body, ['full_name', 'phone'])
      if (payload.full_name !== undefined) {
        currentUser.full_name = normalizeFullName(payload.full_name)
      }
      if (payload.phone !== undefined) {
        if (payload.phone === null || payload.phone === '') {
          currentUser.phone = null
        } else if (typeof payload.phone === 'string') {
          const cleaned = payload.phone.trim()
          if (!/^[0-9+\-\s]{7,20}$/.test(cleaned)) {
            throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, {
              phone: 'Enter a valid phone number.',
            })
          }
          currentUser.phone = cleaned
        } else {
          throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, {
            phone: 'Enter a valid phone number.',
          })
        }
      }
      res.json(toPublicUser(currentUser))
    } catch (err) {
      next(err)
    }
  })

  // Salon Owner dashboard endpoints
  app.get('/api/v1/owner/dashboard', requireOwner, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const salonBookings = bookings.filter((b) => b.salon_id === salon.id)
      const salonServices = services.filter((s) => s.salon_id === salon.id)
      const nowMs = Date.now()
      const todayYmd = todayInTimeZone(salon.timezone)

      const todayCount = salonBookings.filter((b) => {
        if (b.status !== 'confirmed' && b.status !== 'completed') return false
        const parts = getZonedParts(new Date(b.start_at), salon.timezone)
        const bYmd = `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`
        return bYmd === todayYmd
      }).length

      const upcomingCount = salonBookings.filter(
        (b) => b.status === 'confirmed' && Date.parse(b.start_at) >= nowMs,
      ).length

      const activeServicesCount = salonServices.filter((s) => s.is_active).length

      const monthlyRevenueMinor = salonBookings
        .filter((b) => b.status === 'completed' || b.status === 'confirmed')
        .reduce((sum, b) => sum + b.price_minor_snapshot, 0)

      const statusCounts: Record<BookingStatus, number> = {
        confirmed: 0,
        completed: 0,
        cancelled_by_customer: 0,
        cancelled_by_owner: 0,
        no_show: 0,
      }
      for (const b of salonBookings) {
        statusCounts[b.status] += 1
      }

      res.json({
        salon: { ...salon },
        stats: {
          today_bookings: todayCount,
          upcoming_bookings: upcomingCount,
          active_services: activeServicesCount,
          monthly_revenue_minor: monthlyRevenueMinor,
        },
        status_breakdown: (Object.keys(statusCounts) as BookingStatus[]).map((status) => ({
          status,
          count: statusCounts[status],
        })),
      })
    } catch (err) {
      next(err)
    }
  })

  app.get('/api/v1/owner/bookings', requireOwner, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const statusFilter = typeof req.query.status === 'string' ? req.query.status : 'all'

      const items = bookings
        .filter((b) => b.salon_id === salon.id)
        .filter((b) => (statusFilter === 'all' ? true : b.status === statusFilter))
        .sort((a, b) => Date.parse(b.start_at) - Date.parse(a.start_at))
        .map((b) => toBookingView(b, true))

      res.json({ items })
    } catch (err) {
      next(err)
    }
  })

  app.post('/api/v1/owner/bookings/:id/status', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as unknown as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const payload = rejectExtraFields(req.body, ['status', 'reason'])

      const booking = bookings.find((b) => b.id === req.params.id)
      if (!booking) {
        throw new ApiHttpError('BOOKING_NOT_FOUND', 'Booking not found.', 404)
      }
      if (booking.salon_id !== salon.id) {
        throw new ApiHttpError(
          'FORBIDDEN',
          'You do not have permission to manage bookings for another salon.',
          403,
        )
      }

      const nextStatus = payload.status as BookingStatus
      if (!VALID_OWNER_TRANSITIONS.includes(nextStatus)) {
        throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, {
          status: 'Choose completed, no_show, or cancelled_by_owner.',
        })
      }
      if (booking.status !== 'confirmed') {
        throw new ApiHttpError(
          'INVALID_STATE_TRANSITION',
          'Only confirmed bookings can be updated.',
          409,
        )
      }

      const reason =
        typeof payload.reason === 'string' && payload.reason.trim()
          ? payload.reason.trim().slice(0, 240)
          : null
      const nowIso = new Date().toISOString()
      booking.status = nextStatus
      if (nextStatus === 'cancelled_by_owner') {
        booking.cancellation_reason = reason
      }
      booking.updated_at = nowIso
      booking.events.push({
        id: crypto.randomUUID(),
        event_type: nextStatus,
        actor_role: 'salon_owner',
        note: reason ?? `تغییر وضعیت توسط سالن‌دار به ${nextStatus}`,
        created_at: nowIso,
      })

      res.json(toBookingView(booking, true))
    } catch (err) {
      next(err)
    }
  })

  app.get('/api/v1/owner/salon', requireOwner, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      res.json({ ...salon })
    } catch (err) {
      next(err)
    }
  })

  app.put('/api/v1/owner/salon', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const payload = rejectExtraFields(req.body, [
        'name',
        'description',
        'city',
        'address',
        'phone',
        'timezone',
        'is_published',
      ])

      const fields: Record<string, string> = {}
      if (typeof payload.name !== 'string' || payload.name.trim().length < 2 || payload.name.trim().length > 100) {
        fields.name = 'Salon name must be 2-100 characters.'
      }
      if (typeof payload.description !== 'string' || payload.description.trim().length > 500) {
        fields.description = 'Description must be at most 500 characters.'
      }
      if (typeof payload.city !== 'string' || payload.city.trim().length < 2) {
        fields.city = 'City is required.'
      }
      if (typeof payload.address !== 'string' || payload.address.trim().length < 5) {
        fields.address = 'Address must be at least 5 characters.'
      }
      if (typeof payload.phone !== 'string' || !/^[0-9+\-\s]{7,20}$/.test(payload.phone.trim())) {
        fields.phone = 'Enter a valid phone number.'
      }
      if (typeof payload.timezone !== 'string' || !isValidTimeZone(payload.timezone.trim())) {
        fields.timezone = 'Provide a valid IANA timezone.'
      }
      if (typeof payload.is_published !== 'boolean') {
        fields.is_published = 'Publish flag must be boolean.'
      }

      if (Object.keys(fields).length > 0) {
        throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, fields)
      }

      salon.name = (payload.name as string).trim()
      salon.description = (payload.description as string).trim()
      salon.city = (payload.city as string).trim()
      salon.address = (payload.address as string).trim()
      salon.phone = (payload.phone as string).trim()
      salon.timezone = (payload.timezone as string).trim()
      salon.is_published = payload.is_published as boolean

      res.json({ ...salon })
    } catch (err) {
      next(err)
    }
  })

  app.get('/api/v1/owner/services', requireOwner, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      res.json({
        items: services.filter((s) => s.salon_id === salon.id),
      })
    } catch (err) {
      next(err)
    }
  })

  app.post('/api/v1/owner/services', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const payload = rejectExtraFields(req.body, [
        'name',
        'description',
        'duration_minutes',
        'buffer_after_minutes',
        'price_minor',
        'is_active',
      ])

      const fields: Record<string, string> = {}
      if (typeof payload.name !== 'string' || payload.name.trim().length < 2 || payload.name.trim().length > 100) {
        fields.name = 'Service name must be 2-100 characters.'
      }
      if (
        payload.description !== undefined &&
        (typeof payload.description !== 'string' || payload.description.length > 300)
      ) {
        fields.description = 'Description must be at most 300 characters.'
      }
      if (
        typeof payload.duration_minutes !== 'number' ||
        !Number.isInteger(payload.duration_minutes) ||
        payload.duration_minutes < 5 ||
        payload.duration_minutes > 480
      ) {
        fields.duration_minutes = 'Duration must be an integer between 5 and 480 minutes.'
      }
      const buffer = payload.buffer_after_minutes ?? 0
      if (typeof buffer !== 'number' || !Number.isInteger(buffer) || buffer < 0 || buffer > 120) {
        fields.buffer_after_minutes = 'Buffer must be an integer between 0 and 120 minutes.'
      }
      if (
        typeof payload.price_minor !== 'number' ||
        !Number.isInteger(payload.price_minor) ||
        payload.price_minor < 0
      ) {
        fields.price_minor = 'Price must be a non-negative integer.'
      }

      if (Object.keys(fields).length > 0) {
        throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, fields)
      }

      const created: StoredService = {
        id: crypto.randomUUID(),
        salon_id: salon.id,
        name: (payload.name as string).trim(),
        description: typeof payload.description === 'string' ? payload.description.trim() : '',
        duration_minutes: payload.duration_minutes as number,
        buffer_after_minutes: buffer as number,
        price_minor: payload.price_minor as number,
        currency: 'IRT',
        is_active: typeof payload.is_active === 'boolean' ? payload.is_active : true,
        created_at: new Date().toISOString(),
      }
      services.push(created)
      res.status(201).json(created)
    } catch (err) {
      next(err)
    }
  })

  app.patch('/api/v1/owner/services/:id', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as unknown as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const service = services.find((s) => s.id === req.params.id)
      if (!service) {
        throw new ApiHttpError('SERVICE_NOT_FOUND', 'Service not found.', 404)
      }
      if (service.salon_id !== salon.id) {
        throw new ApiHttpError('FORBIDDEN', 'You cannot modify another salon service.', 403)
      }

      const payload = rejectExtraFields(req.body, [
        'name',
        'description',
        'duration_minutes',
        'buffer_after_minutes',
        'price_minor',
        'is_active',
      ])

      const fields: Record<string, string> = {}
      if (payload.name !== undefined) {
        if (typeof payload.name !== 'string' || payload.name.trim().length < 2 || payload.name.trim().length > 100) {
          fields.name = 'Service name must be 2-100 characters.'
        } else {
          service.name = payload.name.trim()
        }
      }
      if (payload.description !== undefined) {
        if (typeof payload.description !== 'string' || payload.description.length > 300) {
          fields.description = 'Description must be at most 300 characters.'
        } else {
          service.description = payload.description.trim()
        }
      }
      if (payload.duration_minutes !== undefined) {
        if (
          typeof payload.duration_minutes !== 'number' ||
          !Number.isInteger(payload.duration_minutes) ||
          payload.duration_minutes < 5 ||
          payload.duration_minutes > 480
        ) {
          fields.duration_minutes = 'Duration must be an integer between 5 and 480 minutes.'
        } else {
          service.duration_minutes = payload.duration_minutes
        }
      }
      if (payload.buffer_after_minutes !== undefined) {
        if (
          typeof payload.buffer_after_minutes !== 'number' ||
          !Number.isInteger(payload.buffer_after_minutes) ||
          payload.buffer_after_minutes < 0 ||
          payload.buffer_after_minutes > 120
        ) {
          fields.buffer_after_minutes = 'Buffer must be an integer between 0 and 120 minutes.'
        } else {
          service.buffer_after_minutes = payload.buffer_after_minutes
        }
      }
      if (payload.price_minor !== undefined) {
        if (
          typeof payload.price_minor !== 'number' ||
          !Number.isInteger(payload.price_minor) ||
          payload.price_minor < 0
        ) {
          fields.price_minor = 'Price must be a non-negative integer.'
        } else {
          service.price_minor = payload.price_minor
        }
      }
      if (payload.is_active !== undefined) {
        if (typeof payload.is_active !== 'boolean') {
          fields.is_active = 'Active flag must be boolean.'
        } else {
          service.is_active = payload.is_active
        }
      }

      if (Object.keys(fields).length > 0) {
        throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, fields)
      }

      res.json(service)
    } catch (err) {
      next(err)
    }
  })

  app.get('/api/v1/owner/availability', requireOwner, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      res.json({
        timezone: salon.timezone,
        working_hours: workingHoursBySalon.get(salon.id) ?? [],
        time_off: timeOffs
          .filter((t) => t.salon_id === salon.id)
          .sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at)),
      })
    } catch (err) {
      next(err)
    }
  })

  app.put('/api/v1/owner/working-hours', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const payload = rejectExtraFields(req.body, ['working_hours'])

      if (!Array.isArray(payload.working_hours) || payload.working_hours.length !== 7) {
        throw new ApiHttpError('VALIDATION_ERROR', 'The request contains invalid values.', 422, {
          working_hours: 'Provide all 7 days of the week.',
        })
      }

      const seenDays = new Set<number>()
      const validated: StoredWorkingHour[] = []
      for (const item of payload.working_hours) {
        if (!item || typeof item !== 'object') {
          throw new ApiHttpError('VALIDATION_ERROR', 'Invalid working hour entry.', 422)
        }
        const entry = item as Record<string, unknown>
        const day = entry.day_of_week
        const isOpen = entry.is_open
        const startTime = entry.start_time
        const endTime = entry.end_time

        if (
          typeof day !== 'number' ||
          !Number.isInteger(day) ||
          day < 0 ||
          day > 6 ||
          seenDays.has(day) ||
          typeof isOpen !== 'boolean' ||
          typeof startTime !== 'string' ||
          typeof endTime !== 'string'
        ) {
          throw new ApiHttpError('VALIDATION_ERROR', 'Invalid working hour entry.', 422)
        }

        const startMin = parseTimeMinutes(startTime)
        const endMin = parseTimeMinutes(endTime)
        if (startMin < 0 || endMin < 0 || (isOpen && endMin <= startMin)) {
          throw new ApiHttpError(
            'VALIDATION_ERROR',
            'Start time must be earlier than end time for open days.',
            422,
          )
        }

        seenDays.add(day)
        validated.push({
          day_of_week: day,
          is_open: isOpen,
          start_time: startTime,
          end_time: endTime,
        })
      }

      workingHoursBySalon.set(salon.id, validated)
      res.json({ working_hours: validated })
    } catch (err) {
      next(err)
    }
  })

  app.post('/api/v1/owner/time-off', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const payload = rejectExtraFields(req.body, ['title', 'start_at', 'end_at'])

      const title = typeof payload.title === 'string' ? payload.title.trim() : ''
      const startAt = typeof payload.start_at === 'string' ? Date.parse(payload.start_at) : Number.NaN
      const endAt = typeof payload.end_at === 'string' ? Date.parse(payload.end_at) : Number.NaN

      if (!title || title.length > 100 || Number.isNaN(startAt) || Number.isNaN(endAt) || endAt <= startAt) {
        throw new ApiHttpError(
          'VALIDATION_ERROR',
          'Provide a valid title and time range where end_at is after start_at.',
          422,
        )
      }

      const created: StoredTimeOff = {
        id: crypto.randomUUID(),
        salon_id: salon.id,
        title,
        start_at: new Date(startAt).toISOString(),
        end_at: new Date(endAt).toISOString(),
        created_at: new Date().toISOString(),
      }
      timeOffs.push(created)
      res.status(201).json(created)
    } catch (err) {
      next(err)
    }
  })

  app.delete('/api/v1/owner/time-off/:id', requireOwner, requireCsrf, (req, res, next) => {
    try {
      const currentUser = (req as unknown as Request & { currentUser: StoredUser }).currentUser
      const salon = resolveOwnerSalon(currentUser.id)
      const idx = timeOffs.findIndex((t) => t.id === req.params.id)
      if (idx === -1) {
        throw new ApiHttpError('TIME_OFF_NOT_FOUND', 'Time-off entry not found.', 404)
      }
      if (timeOffs[idx]!.salon_id !== salon.id) {
        throw new ApiHttpError('FORBIDDEN', 'You cannot delete another salon time-off.', 403)
      }
      timeOffs.splice(idx, 1)
      res.status(204).send()
    } catch (err) {
      next(err)
    }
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

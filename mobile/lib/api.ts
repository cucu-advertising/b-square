import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { imagesFormData, ProfileImages } from './images';

export type Member = {
  id: string;
  name: string;
  company_name?: string | null;
  industry?: string | null;
  headline?: string | null;
  bio?: string | null;
  city?: string | null;
  distance_km?: number | null;
  verification_status?: string;
  membership_status?: string;
  profilePhoto?: string | null;
  companyLogo?: string | null;
  connection_status?: string;
  request_id?: string | null;
  role_title?: string | null;
  phone?: string | null;
  email?: string | null;
  verification_type?: string | null;
};
export type RequestItem = Member & { request_id: string };
export type Conversation = { other_id: string; other_name: string; other_industry?: string; last_message?: string; last_message_at?: string; unread_count?: number; photo?: string | null };
export type BusinessEvent = { id: string; title: string; description?: string; startDate: string; endDate: string; whenText?: string; city: string; venue?: string; address?: string; url: string; imageUrl?: string | null };
export type EmailEntry =
  | { status: 'signed_in'; accessToken: string; refreshToken: string; user: Member }
  | { status: 'new'; verificationToken: string }
  | { status: 'pending' };
type Applied = { status: string; message: string; imageUploadToken?: string };
export type AdmissionApplicant = {
  id: string;
  firstName?: string;
  lastName?: string;
  email: string;
  businessName?: string;
  roleTitle?: string;
  verificationType?: string;
  linkedinUrl?: string | null;
  emailVerifiedAt?: string;
  createdAt?: string;
};
export type ChatMessage = { id: string; sender_id: string; receiver_id: string; content: string; is_system?: boolean; created_at: string };

const TOKEN_KEY = 'bsquare_access_token';
const REFRESH_KEY = 'bsquare_refresh_token';
const baseURL = (process.env.EXPO_PUBLIC_BSQUARE_API_URL || '').replace(/\/+$/, '');
const DEFAULT_HEADLINE = "I'm a Member of BSquare";
function normalizeMember(value: any): Member {
  return { ...value, role_title: value.role_title || value.role || null, headline: value.headline === DEFAULT_HEADLINE ? null : value.headline, name: value.name || [value.firstName, value.lastName].filter(Boolean).join(' '), company_name: value.companyName || value.businessName || value.company_name || null, verification_status: value.verificationStatus || value.verification_status, membership_status: value.membershipStatus || value.membership_status, verification_type: value.verificationType || value.verification_type };
}
function normalizeRequest(value: any): RequestItem {
  return { ...normalizeMember(value.user || {}), request_id: value.id, status: value.status } as RequestItem;
}
function normalizeConversation(value: any): Conversation {
  return { other_id: value.peerUserId, other_name: value.peerName, other_industry: value.peerCompanyName, last_message: value.lastMessage, last_message_at: value.lastMessageAt, unread_count: value.unreadCount, photo: value.peerProfilePhoto };
}
function normalizeMessage(value: any): ChatMessage {
  return { ...value, sender_id: value.senderId, receiver_id: value.receiverId, created_at: value.createdAt };

}
let webAccess: string | null = null;
let webRefresh: string | null = null;

export function isConfigured() { return /^https?:\/\//.test(baseURL); }
export function getApiURL() { return baseURL; }
/** Uploads are stored as /uploads/... on the API; LinkedIn photos are full URLs. */
export function imageUrl(value?: string | null) {
  if (!value) return null;
  if (value.startsWith('/uploads/')) return baseURL + value;
  return /^(https:|file:|blob:|data:image\/)/i.test(value) ? value : null;
}
async function readKey(key: string) {
  if (Platform.OS === 'web') return key === TOKEN_KEY ? webAccess : webRefresh;
  return SecureStore.getItemAsync(key);
}
async function saveKey(key: string, value: string | null) {
  if (Platform.OS === 'web') {
    if (key === TOKEN_KEY) webAccess = value;
    else webRefresh = value;
    return;
  }
  if (value === null) await SecureStore.deleteItemAsync(key);
  else await SecureStore.setItemAsync(key, value, { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY });
}
export async function storeSession(access: string, refresh: string) {
  await saveKey(TOKEN_KEY, access);
  await saveKey(REFRESH_KEY, refresh);
}
export async function clearSession() {
  await Promise.all([saveKey(TOKEN_KEY, null), saveKey(REFRESH_KEY, null)]);
}
export async function getAccessToken() { return readKey(TOKEN_KEY); }
export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string) { super(message); this.name = 'ApiError'; }
}

// Refresh tokens work once. Requests that expire together must share one refresh,
// or the second one fails and signs the member out.
let refreshing: Promise<string | null> | null = null;
function refreshSession() {
  refreshing ??= (async () => {
    const refreshToken = await readKey(REFRESH_KEY);
    if (!refreshToken) return null;
    try {
      const updated = await request<{ accessToken: string; refreshToken: string }>('/auth/refresh', { method: 'POST', body: { refreshToken }, token: null, retry: false });
      await storeSession(updated.accessToken, updated.refreshToken);
      return updated.accessToken;
    } catch (e) {
      // A bad connection is not a reason to sign anyone out.
      if (!isRejected(e)) throw e;
      await clearSession();
      return null;
    }
  })().finally(() => { refreshing = null; });
  return refreshing;
}
/** The server refused this session, as opposed to being unreachable. */
export function isRejected(e: unknown) { return e instanceof ApiError && [401, 403, 404].includes(e.status); }

async function request<T>(path: string, options: { method?: string; body?: unknown; token?: string | null; retry?: boolean } = {}): Promise<T> {
  if (!isConfigured()) throw new ApiError(0, 'The B Square API has not been configured. Set EXPO_PUBLIC_BSQUARE_API_URL.');
  const token = options.token !== undefined ? options.token : await getAccessToken();
  const isForm = options.body instanceof FormData;
  let res: Response;
  // Without a limit, a stalled connection leaves people on a spinner for ever.
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), isForm ? 90000 : 25000);
  let data: any;
  try {
    res = await fetch(`${baseURL}/api/v1${path}`, {
      method: options.method || 'GET',
      signal: abort.signal,
      headers: { ...(isForm ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      ...(options.body !== undefined ? { body: isForm ? options.body as FormData : JSON.stringify(options.body) } : {}),
    });
    data = await res.json().catch(e => { if (abort.signal.aborted) throw e; return {}; });
  } catch { throw new ApiError(0, 'Cannot reach B Square. Check your internet connection and try again.'); }
  finally { clearTimeout(timer); }
  if (res.status === 401 && options.retry !== false && path !== '/auth/refresh' && path !== '/auth/login') {
    // Another request may have refreshed while this one was in flight.
    const current = await getAccessToken();
    const fresh = current && current !== token ? current : await refreshSession();
    if (fresh) return request<T>(path, { ...options, token: fresh, retry: false });
  }
  if (!res.ok) {
    // A 404 from an older backend commonly means the new LinkedIn route
    // has not yet been deployed; don't mislead users with "Request failed".
    const message = res.status === 404 && path.startsWith('/auth/linkedin/')
      ? 'LinkedIn verification is not installed on the B Square server yet.'
      : typeof data.error === 'string' ? data.error
      : typeof data.message === 'string' ? data.message
      : `Request failed (HTTP ${res.status})`;
    throw new ApiError(res.status, message, data.code);
  }
  return data as T;
}
export const api = {
  linkFirebasePhone: (idToken: string) => request<{ linked: boolean }>('/firebase-phone/link', { method: 'POST', body: { idToken }, retry: false }),
  loginWithFirebasePhone: async (idToken: string) => { const r = await request<{ accessToken: string; refreshToken: string; user: Member }>('/firebase-phone/session', { method: 'POST', body: { idToken }, token: null, retry: false }); return { ...r, user: normalizeMember(r.user) }; },
  login: async (email: string, password: string) => { const r = await request<{ accessToken: string; refreshToken: string; user: Member }>('/auth/login', { method: 'POST', body: { email, password }, token: null, retry: false }); return { ...r, user: normalizeMember(r.user) }; },
  reviewerAccess: () => request<{ canReview: boolean }>('/admin/admission/me', { retry: false }),
  pendingAdmissions: () => request<{ applications: AdmissionApplicant[] }>('/admin/admission/pending', { retry: false }),
  decideAdmission: (id: string, decision: 'approve' | 'reject', evidenceNote: string) => request<{ status: string }>(`/admin/admission/${encodeURIComponent(id)}/${decision}`, { method: 'POST', body: { evidenceNote }, retry: false }),
  startLinkedIn: (platform: 'app' | 'web') => request<{url: string}>(`/auth/linkedin/start?platform=${platform}`, {token: null, retry: false}),
  completeLinkedIn: (ticket: string) => request<any>('/auth/linkedin/complete', {method: 'POST', body: {ticket}, token: null, retry: false}),
  applyLinkedIn: (fields: Record<string, unknown>) => request<Applied>('/auth/linkedin/apply', {method: 'POST', body: fields, token: null, retry: false}),
  register: (data: Record<string, unknown>) => request<{ message: string }>('/auth/register', { method: 'POST', body: data, token: null }),
  savePushToken: (token: string) => request('/notifications/push-token', { method: 'PUT', body: { token } }),
  removePushToken: (token: string) => request('/notifications/push-token', { method: 'DELETE', body: { token }, retry: false }),
  startEmail: (email: string) => request<{ message: string }>('/auth/email/start', { method: 'POST', body: { email }, token: null, retry: false }),
  verifyEmail: async (email: string, code: string): Promise<EmailEntry> => {
    const r = await request<EmailEntry>('/auth/email/verify', { method: 'POST', body: { email, code }, token: null, retry: false });
    return r.status === 'signed_in' ? { ...r, user: normalizeMember(r.user) } : r;
  },
  uploadApplicationImages: (uploadToken: string, images: ProfileImages) => request('/auth/application/images', { method: 'POST', body: imagesFormData(images, { uploadToken }), token: null, retry: false }),
  uploadMyImages: async (images: ProfileImages) => ({ user: normalizeMember(await request<Member>('/users/me/images', { method: 'POST', body: imagesFormData(images) })) }),
  registerVerified: (data: Record<string, unknown>) => request<Applied>('/auth/register-verified', { method: 'POST', body: data, token: null, retry: false }),
  forgotPassword: (email: string) => request<{ message: string }>('/auth/forgot-password', { method: 'POST', body: { email: email.trim().toLowerCase() }, token: null, retry: false }),
  me: async () => ({ user: normalizeMember(await request<Member>('/auth/me')) }),
  updateMe: async (fields: Record<string, unknown>) => ({ user: normalizeMember(await request<Member>('/users/me/profile', { method: 'PATCH', body: fields })) }),
  nearby: async (city?: string) => ({ users: (await request<Member[]>(`/users/discover${city ? `?city=${encodeURIComponent(city)}` : ''}`)).map(normalizeMember) }),
  member: async (id: string) => ({ user: normalizeMember(await request<Member>(`/users/${encodeURIComponent(id)}`)) }),
  connect: (id: string) => request(`/connections/request/${encodeURIComponent(id)}`, { method: 'POST' }),
  connections: async () => ({ users: (await request<Member[]>('/connections')).map(v => normalizeMember({ ...v, city: v.city || (v as any).location, headline: v.headline || (v as any).roleCompany })) }),
  received: async () => ({ requests: (await request<any[]>('/connections/requests/received')).map(normalizeRequest) }),
  sent: async () => ({ requests: (await request<any[]>('/connections/requests/sent')).map(normalizeRequest) }),
  accept: (id: string) => request(`/connections/request/${encodeURIComponent(id)}/accept`, { method: 'PUT' }),
  decline: (id: string) => request(`/connections/request/${encodeURIComponent(id)}/decline`, { method: 'PUT' }),
  conversations: async () => ({ conversations: (await request<any[]>('/messages')).map(normalizeConversation) }),
  messages: async (id: string) => ({ messages: (await request<any[]>(`/messages/${encodeURIComponent(id)}`)).map(normalizeMessage) }),
  sendMessage: (id: string, content: string) => request(`/messages/${encodeURIComponent(id)}`, { method: 'POST', body: { content } }),
  block: (id: string) => request(`/users/${encodeURIComponent(id)}/block`, { method: 'POST' }),
  unblock: (id: string) => request(`/users/${encodeURIComponent(id)}/block`, { method: 'DELETE' }),
  blocks: () => request<{ blocked: Member[] }>('/safety/blocks'),
  report: (id: string, reason: string, details?: string) => request(`/users/${encodeURIComponent(id)}/report`, { method: 'POST', body: { reason } }),
  deleteAccount: (password?: string) => request('/auth/me', { method: 'DELETE', body: { password: password || null } }),
  events: (city: string) => request<{ city: string; events: BusinessEvent[] }>(`/events?city=${encodeURIComponent(city)}`),
  addEvent: (event: { title: string; city: string; startDate: string; whenText: string; venue: string; url: string }) => request('/events', { method: 'POST', body: event }),
  removeEvent: (id: string) => request(`/events/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  logout: async () => { const refreshToken = await readKey(REFRESH_KEY); if (refreshToken) await request('/auth/logout', { method: 'POST', body: { refreshToken } }).catch(() => {}); await clearSession(); },
};

import { create } from 'zustand';
import { api, clearSession, EmailEntry, getAccessToken, isRejected, Member, storeSession } from './api';

type Session = {
  user: Member | null;
  loading: boolean;
  error: string | null;
  /** A saved login exists but the server could not be reached. */
  offline: boolean;
  hydrate: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<void>;
  signInWithPhone: (firebaseToken: string) => Promise<void>;
  verifyEmail: (email: string, code: string) => Promise<EmailEntry>;
  signOut: () => Promise<void>;
  updateUser: (user: Member) => void;
};
export const useSession = create<Session>((set) => ({
  user: null, loading: true, error: null, offline: false,
  hydrate: async () => {
    set({ loading: true });
    const token = await getAccessToken();
    if (!token) { set({ user: null, loading: false, offline: false }); return; }
    try { const { user } = await api.me(); set({ user, loading: false, error: null, offline: false }); }
    catch (e) {
      // Only a refusal ends the session. Being offline must not sign anyone out.
      const rejected = isRejected(e);
      if (rejected) await clearSession();
      set({ user: null, loading: false, offline: !rejected });
    }
  },
  signIn: async (email, password) => {
    set({ loading: true, error: null });
    try {
      const result = await api.login(email.trim(), password);
      await storeSession(result.accessToken, result.refreshToken);
      set({ user: result.user, loading: false });
    } catch (e) {
      set({ loading: false, error: e instanceof Error ? e.message : 'Unable to sign in' });
      throw e;
    }
  },
  verifyEmail: async (email, code) => {
    const result = await api.verifyEmail(email, code);
    if (result.status === 'signed_in') {
      await storeSession(result.accessToken, result.refreshToken);
      set({ user: result.user, loading: false, error: null, offline: false });
    }
    return result;
  },
  signInWithPhone: async firebaseToken => {
    set({ loading: true, error: null });
    try {
      const result = await api.loginWithFirebasePhone(firebaseToken);
      await storeSession(result.accessToken, result.refreshToken);
      set({ user: result.user, loading: false });
    } catch (e) {
      set({ loading: false, error: e instanceof Error ? e.message : 'Phone login failed' });
      throw e;
    }
  },
  signOut: async () => { await api.logout(); set({ user: null, error: null, loading: false }); },
  updateUser: user => set({ user }),
}));

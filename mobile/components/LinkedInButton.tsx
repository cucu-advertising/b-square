import { useState } from 'react';
import { Linking, Platform, Text, View } from 'react-native';
import * as WebBrowser from 'expo-web-browser';
import { useRouter } from 'expo-router';
import { Link2 } from 'lucide-react-native';
import { ScalePressable } from './AnimatedUI';
import { api, isConfigured } from '../lib/api';
import { useThemeColors } from '../lib/theme';

// Any bsquare:// URL ends the sign-in sheet. The backend sends users back to
// bsquare://linkedin-callback?ticket=... (or ?error=...).
const APP_REDIRECT = 'bsquare://';

function paramsFrom(url: string) {
  const query = url.split('?')[1]?.split('#')[0] ?? '';
  const out: Record<string, string> = {};
  for (const part of query.split('&')) {
    if (!part) continue;
    const [k, v = ''] = part.split('=');
    out[decodeURIComponent(k)] = decodeURIComponent(v.replace(/\+/g, ' '));
  }
  return out;
}

export function LinkedInButton({ label = 'Continue with LinkedIn' }: { label?: string }) {
  const c = useThemeColors();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const start = async () => {
    if (busy) return;
    setBusy(true); setError('');
    try {
      const { url } = await api.startLinkedIn(Platform.OS === 'web' ? 'web' : 'app');
      if (Platform.OS === 'web') { await Linking.openURL(url); return; }
      // Opens LinkedIn in a secure sign-in sheet inside the app
      // (ASWebAuthenticationSession on iOS, Custom Tabs on Android). It shares
      // the phone's browser login, so members already signed in to LinkedIn
      // only tap "Allow": no password, and no switching apps.
      const result = await WebBrowser.openAuthSessionAsync(url, APP_REDIRECT, { preferEphemeralSession: false });
      if (result.type === 'success') {
        const { ticket, error: oauthError } = paramsFrom(result.url);
        router.replace({ pathname: '/linkedin-callback', params: ticket ? { ticket } : { error: oauthError || 'LinkedIn did not return a sign-in.' } });
      }
      setBusy(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'LinkedIn verification is currently unavailable.');
      setBusy(false);
    }
  };
  return <View>
    <ScalePressable onPress={start} accessibilityRole="button" accessibilityLabel={label} disabled={busy || !isConfigured()}
      style={{ borderWidth: 1, borderColor: c.accent, borderRadius: 13, backgroundColor: c.voidAlt, padding: 16, flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 10, opacity: busy ? 0.5 : 1 }}>
      <Link2 size={19} color={c.accent} />
      <Text style={{ color: c.accent, fontFamily: 'Ubuntu_700Bold', fontSize: 15 }}>{busy ? 'Opening LinkedIn…' : label}</Text>
    </ScalePressable>
    {error ? <Text style={{ color: '#FFB6B6', fontFamily: 'Ubuntu_400Regular', marginTop: 10 }}>{error}</Text> : null}
  </View>;
}

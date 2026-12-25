import { useCallback, useState } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { api, ApiError, storeSession } from '../lib/api';
import { useSession } from '../lib/session';
import { useThemeColors } from '../lib/theme';
import { PrimaryButton } from '../components/PrimaryButton';

// On Android the sign-in sheet and the deep link can both open this screen with
// the same single-use ticket. They share one request, and whichever screen is
// showing acts on the answer, so neither is left waiting.
const checks = new Map<string, Promise<any>>();
function checkTicket(ticket: string) {
  let check = checks.get(ticket);
  if (!check) {
    check = api.completeLinkedIn(ticket).then(async data => {
      if (data.status === 'approved') await storeSession(data.accessToken, data.refreshToken);
      return data;
    });
    checks.set(ticket, check);
    check.catch(() => checks.delete(ticket));
  }
  return check;
}

export default function LinkedInCallback() {
  const c = useThemeColors();
  const { ticket, error: oauthError } = useLocalSearchParams<{ticket?: string; error?: string}>();
  const router = useRouter();
  const hydrate = useSession(s => s.hydrate);
  const [message, setMessage] = useState('');
  const [reviewing, setReviewing] = useState(false);
  useFocusEffect(useCallback(() => {
    if (oauthError) { setMessage(oauthError); return; }
    if (!ticket) { setMessage('LinkedIn verification did not return a valid session.'); return; }
    let active = true;
    const complete = async () => {
      try {
        const data = await checkTicket(ticket);
        if (!active) return;
        if (data.status === 'approved') {
          await hydrate();
          if (active) router.replace('/(tabs)/nearby');
        } else if (data.status === 'profile_required') {
          router.replace({ pathname: '/linkedin-apply', params: { ticket, name: data.name || '', email: data.email || '' } });
        } else setMessage(data.message || 'LinkedIn verification needs attention.');
      } catch (e) {
        if (!active) return;
        setReviewing(e instanceof ApiError && /being reviewed/i.test(e.message));
        setMessage(e instanceof Error ? e.message : 'LinkedIn verification failed');
      }
    };
    void complete();
    return () => { active = false; };
  }, [ticket, oauthError, router, hydrate]));
  return <View style={{ flex: 1, justifyContent: 'center', padding: 26, gap: 20, backgroundColor: c.void }}>
    {message ? <>
      <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 30 }}>{reviewing ? 'Almost there.' : "That didn't work."}</Text>
      <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 16, lineHeight: 25 }}>{message}</Text>
      <PrimaryButton label={reviewing ? 'Done' : 'Try again or use email'} onPress={() => router.replace('/login')} />
    </> : <View style={{ alignItems: 'center', gap: 18 }}>
      <ActivityIndicator color={c.accent} size="large" />
      <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular' }}>Checking your LinkedIn identity…</Text>
    </View>}
  </View>;
}

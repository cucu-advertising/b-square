import { useEffect } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { BrandMark } from '../components/BrandUI';
import { PrimaryButton } from '../components/PrimaryButton';
import { useSession } from '../lib/session';
import { useThemeColors } from '../lib/theme';

export default function LaunchScreen() {
  const c = useThemeColors();
  const router = useRouter();
  const { user, loading, offline, hydrate } = useSession();
  // The root layout starts loading the session.
  useEffect(() => {
    if (!loading && !offline) router.replace(user ? '/(tabs)/nearby' : '/login');
  }, [loading, offline, user, router]);
  return <View style={{ flex: 1, backgroundColor: c.void, justifyContent: 'center', alignItems: 'center', gap: 18, padding: 32 }}>
    <BrandMark size={93} />
    <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 28 }}>Bsquare</Text>
    {offline && !loading ? <>
      <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 15, lineHeight: 23, textAlign: 'center' }}>We can't reach B Square right now. You're still signed in.</Text>
      <PrimaryButton label="Try again" onPress={() => void hydrate()} />
    </> : <>
      <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 13 }}>The right people. For you.</Text>
      <ActivityIndicator color={c.accent} style={{ marginTop: 18 }} />
    </>}
  </View>;
}

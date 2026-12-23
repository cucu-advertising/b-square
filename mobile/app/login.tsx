import { KeyboardScreen } from '../components/KeyboardScreen';
import { useEffect, useRef, useState } from 'react';
import { Linking, ScrollView, Text, TextInput, View } from 'react-native';
import { useRouter } from 'expo-router';
import { useSession } from '../lib/session';
import { useThemeColors } from '../lib/theme';
import { api, isConfigured } from '../lib/api';
import { LinkedInButton } from '../components/LinkedInButton';
import { PrimaryButton } from '../components/PrimaryButton';
import { BrandMark } from '../components/BrandUI';
import { Field } from '../components/FormUI';
import { ScalePressable } from '../components/AnimatedUI';

type Step = 'start' | 'code' | 'password' | 'pending';
const COPY: Record<Step, [string, string]> = {
  start: ['Meet founders near you.', 'New or returning, start here. It takes about a minute.'],
  code: ['Check your email.', 'Enter the 6-digit code we just sent to'],
  password: ['Welcome back.', 'Sign in with your email and password.'],
  pending: ['Almost there.', "Your application is with our team. We'll email you as soon as you're approved."],
};

/** One door for everyone: the server decides who is a member and who is new. */
export default function LoginScreen() {
  const c = useThemeColors();
  const router = useRouter();
  const signIn = useSession(s => s.signIn);
  const verifyEmail = useSession(s => s.verifyEmail);
  const [step, setStep] = useState<Step>('start');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [wait, setWait] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const passwordInput = useRef<TextInput>(null);
  const cleanEmail = email.trim().toLowerCase();
  const validEmail = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait(s => s - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  const go = (next: Step) => { setError(''); setCode(''); setStep(next); };
  const run = async (work: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setError('');
    try { await work(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.'); }
    finally { setBusy(false); }
  };
  const sendCode = () => run(async () => {
    if (!validEmail) { setError('Please enter a valid email address.'); return; }
    await api.startEmail(cleanEmail);
    setCode(''); setWait(60); setStep('code');
  });
  const checkCode = (value: string) => run(async () => {
    try {
      const result = await verifyEmail(cleanEmail, value);
      if (result.status === 'signed_in') router.replace('/(tabs)/nearby');
      else if (result.status === 'new') router.replace({ pathname: '/register', params: { token: result.verificationToken, email: cleanEmail } });
      else go('pending');
    } catch (e) { setCode(''); throw e; }
  });
  const typeCode = (value: string) => {
    const digits = value.replace(/\D/g, '').slice(0, 6);
    setCode(digits);
    if (digits.length === 6) void checkCode(digits);
  };
  const passwordSignIn = () => run(async () => { await signIn(cleanEmail, password); router.replace('/(tabs)/nearby'); });
  const link = (label: string, onPress: () => void, disabled = false) =>
    <ScalePressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={{ padding: 15, alignItems: 'center', opacity: disabled ? 0.6 : 1 }}>
      <Text style={{ color: c.accent, fontFamily: 'Ubuntu_500Medium' }}>{label}</Text>
    </ScalePressable>;
  const emailField = <Field label="Email" value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoCorrect={false}
    autoComplete="email" textContentType="emailAddress" placeholder="you@company.com" returnKeyType={step === 'start' ? 'go' : 'next'} submitBehavior={step === 'start' ? undefined : 'submit'}
    onSubmitEditing={() => step === 'start' ? void sendCode() : passwordInput.current?.focus()} />;

  return <KeyboardScreen>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1, paddingTop: 66, paddingHorizontal: 26, paddingBottom: 40 }}>
      <BrandMark size={43} />
      <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 38, lineHeight: 45, letterSpacing: -0.8, marginTop: 36 }}>{COPY[step][0]}</Text>
      <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 16, lineHeight: 25, marginTop: 14, marginBottom: 32 }}>
        {COPY[step][1]}{step === 'code' ? <Text style={{ color: c.text }}> {cleanEmail}</Text> : null}
      </Text>
      {step === 'start' ? <>
        <LinkedInButton label="Continue with LinkedIn" />
        <Text style={{ color: c.textFaint, fontFamily: 'Ubuntu_500Medium', textAlign: 'center', marginVertical: 20 }}>or</Text>
        {emailField}
        <PrimaryButton label={busy ? 'Sending code…' : 'Continue with email'} disabled={busy || !isConfigured()} onPress={sendCode} />
      </> : null}
      {step === 'code' ? <>
        <Field label="6-digit code" value={code} onChangeText={typeCode} autoFocus editable={!busy} keyboardType="number-pad" autoComplete="one-time-code"
          textContentType="oneTimeCode" maxLength={6} placeholder="000000" style={{ fontFamily: 'Ubuntu_700Bold', fontSize: 26, letterSpacing: 8, textAlign: 'center' }} />
        <Text style={{ color: c.textFaint, fontFamily: 'Ubuntu_400Regular', fontSize: 13, textAlign: 'center' }}>{busy ? 'Checking…' : "Can't see it? Look in your spam folder."}</Text>
        {link(wait > 0 ? `Resend code in ${wait}s` : 'Resend code', sendCode, busy || wait > 0)}
        {link('Use a different email', () => go('start'), busy)}
      </> : null}
      {step === 'password' ? <>
        {emailField}
        <Field ref={passwordInput} label="Password" value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" autoComplete="current-password" textContentType="password" placeholder="Your password" returnKeyType="go" onSubmitEditing={passwordSignIn} />
        <PrimaryButton label={busy ? 'Signing in…' : 'Sign in'} disabled={busy || !isConfigured() || !validEmail || !password} onPress={passwordSignIn} />
        {link('Forgot password?', () => router.push('/forgot-password'))}
      </> : null}
      {step === 'pending' ? <PrimaryButton label="Done" onPress={() => go('start')} /> : null}
      {!isConfigured() ? <Text style={{ color: '#FFB6B6', fontSize: 12, marginTop: 16 }}>The Bsquare API URL has not been configured.</Text> : null}
      {error ? <Text accessibilityLiveRegion="polite" style={{ color: '#FFB6B6', fontFamily: 'Ubuntu_400Regular', fontSize: 14, lineHeight: 21, marginTop: 16 }}>{error}</Text> : null}
      <View style={{ flex: 1, minHeight: 24 }} />
      {step === 'start' ? link('Sign in with a password', () => go('password')) : step === 'password' ? link('Join, or use an email code', () => go('start')) : null}
      <Text onPress={() => { void Linking.openURL('https://bsquare.club/privacy-policy'); }} accessibilityRole="link" style={{ color: c.textFaint, fontFamily: 'Ubuntu_400Regular', fontSize: 12, textAlign: 'center', padding: 8 }}>Privacy policy</Text>
    </ScrollView>
  </KeyboardScreen>;
}

import { KeyboardScreen } from './KeyboardScreen';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useRouter } from 'expo-router';
import { api } from '../lib/api';
import { INDUSTRIES } from '../lib/industries';
import { ProfileImages } from '../lib/images';
import { useThemeColors } from '../lib/theme';
import { ScalePressable } from './AnimatedUI';
import { Eyebrow } from './BrandUI';
import { ChipGroup, CityPicker, Field } from './FormUI';
import { PrimaryButton } from './PrimaryButton';
import { ProfileCoverEditor } from './ProfileCover';

// Each of these is accepted by is_eligible_role() on the server.
const ROLES = ['Founder', 'Co-founder', 'Business owner', 'Managing Director', 'Partner', 'Proprietor'];

type Props = { via: 'email' | 'linkedin'; token: string; email?: string; name?: string };

/** The whole application: one short form, then an optional photo and logo. */
export function JoinForm({ via, token, email = '', name: knownName = '' }: Props) {
  const c = useThemeColors();
  const router = useRouter();
  const [step, setStep] = useState<'details' | 'photos' | 'done'>('details');
  const [name, setName] = useState(knownName);
  const [businessName, setBusinessName] = useState('');
  const [roleTitle, setRoleTitle] = useState('Founder');
  const [industry, setIndustry] = useState('');
  const [city, setCity] = useState('');
  const [images, setImages] = useState<ProfileImages>({});
  const [uploadToken, setUploadToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const missing = name.trim().length < 2 ? 'your name' : businessName.trim().length < 2 ? 'your company' : city.trim().length < 2 ? 'your city' : '';

  const run = async (work: () => Promise<void>) => {
    if (busy) return;
    setBusy(true); setError('');
    try { await work(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong. Please try again.'); }
    finally { setBusy(false); }
  };
  const submit = () => run(async () => {
    if (missing) { setError(`Please add ${missing}.`); return; }
    const details = { businessName: businessName.trim(), roleTitle, industry, city: city.trim() };
    const result = via === 'linkedin'
      ? await api.applyLinkedIn({ ...details, ticket: token })
      : await api.registerVerified({ ...details, name: name.trim(), email, verificationToken: token, verificationType: 'work_email' });
    setUploadToken(result.imageUploadToken || '');
    setStep(result.imageUploadToken ? 'photos' : 'done');
  });
  const upload = () => run(async () => { await api.uploadApplicationImages(uploadToken, images); setStep('done'); });

  const copy = {
    details: ['LAST STEP', 'Tell us what you build.', 'A few quick details and your application is in.'],
    photos: ['APPLICATION SENT', 'Put a face to the name.', 'Members see your photo and company logo when they discover you. You can change them any time.'],
    done: ['APPLICATION SENT', "You're on the list.", "Our team checks every founder. We'll email you as soon as you're approved, then just sign in the same way."],
  }[step];

  return <KeyboardScreen>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1, paddingHorizontal: 24, paddingTop: 66, paddingBottom: 60 }}>
      <Eyebrow>{copy[0]}</Eyebrow>
      <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 36, lineHeight: 43, marginTop: 16 }}>{copy[1]}</Text>
      <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 15, lineHeight: 24, marginTop: 12, marginBottom: 28 }}>{copy[2]}</Text>
      {step === 'details' ? <>
        {via === 'email' || !knownName ? <Field label="Your name" value={name} onChangeText={setName} autoCapitalize="words" autoComplete="name" textContentType="name" placeholder="Asha Patil" maxLength={150} /> : null}
        <Field label="Company" value={businessName} onChangeText={setBusinessName} autoCapitalize="words" placeholder="Patil Foods" maxLength={120} />
        <ChipGroup label="Your role" options={ROLES} value={roleTitle} onChange={setRoleTitle} />
        <ChipGroup label="Industry (optional)" options={INDUSTRIES} value={industry} onChange={value => setIndustry(value === industry ? '' : value)} />
        <CityPicker value={city} onChange={setCity} />
      </> : null}
      {step === 'photos' ? <View style={{ backgroundColor: c.surface, borderRadius: 20, borderWidth: 1, borderColor: c.glassBorder, overflow: 'hidden', paddingBottom: 22, marginBottom: 24 }}>
        <ProfileCoverEditor name={name} company={businessName} photo={images.profilePhoto?.uri} logo={images.companyLogo?.uri} height={180}
          onPicked={picked => { setError(''); setImages(old => ({ ...old, ...picked })); }} onError={setError} />
        <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 21, textAlign: 'center', marginTop: 12 }}>{name}</Text>
        <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 13, textAlign: 'center', marginTop: 5 }}>{roleTitle} · {businessName}</Text>
      </View> : null}
      {error ? <Text accessibilityLiveRegion="polite" style={{ color: '#FFB6B6', fontFamily: 'Ubuntu_400Regular', lineHeight: 21, marginBottom: 14 }}>{error}</Text> : null}
      {step === 'details' ? <PrimaryButton label={busy ? 'Sending…' : 'Send application'} disabled={busy} onPress={submit} /> : null}
      {step === 'photos' ? <>
        <PrimaryButton label={busy ? 'Uploading…' : 'Save photos'} disabled={busy || (!images.profilePhoto && !images.companyLogo)} onPress={upload} />
        <ScalePressable accessibilityRole="button" disabled={busy} onPress={() => { setError(''); setStep('done'); }} style={{ padding: 18, alignItems: 'center' }}>
          <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_500Medium' }}>Skip for now</Text>
        </ScalePressable>
      </> : null}
      {step === 'done' ? <PrimaryButton label="Done" onPress={() => router.replace('/login')} /> : null}
    </ScrollView>
  </KeyboardScreen>;
}

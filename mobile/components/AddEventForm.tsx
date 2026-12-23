import { useState } from 'react';
import { Text, View } from 'react-native';
import { api } from '../lib/api';
import { useThemeColors } from '../lib/theme';
import { Field } from './FormUI';
import { PrimaryButton } from './PrimaryButton';

/** Admins only; the server enforces it. */
export function AddEventForm({ city, onAdded }: { city: string; onAdded: () => void }) {
  const c = useThemeColors();
  const [event, setEvent] = useState({ title: '', startDate: '', whenText: '', venue: '', url: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const field = (label: string, key: keyof typeof event, placeholder: string) =>
    <Field label={label} value={event[key]} onChangeText={value => setEvent(old => ({ ...old, [key]: value }))} placeholder={placeholder}
      autoCapitalize={key === 'url' ? 'none' : 'sentences'} keyboardType={key === 'url' ? 'url' : 'default'} />;
  const save = async () => {
    if (busy) return;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(event.startDate.trim())) { setError('Write the date as YYYY-MM-DD, for example 2027-01-15.'); return; }
    setBusy(true); setError('');
    try { await api.addEvent({ ...event, startDate: event.startDate.trim(), city }); onAdded(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Unable to add the event'); }
    finally { setBusy(false); }
  };
  return <View style={{ backgroundColor: c.surface, borderWidth: 1, borderColor: c.glassBorder, borderRadius: 20, padding: 18 }}>
    <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 18, marginBottom: 16 }}>Add an event in {city}</Text>
    {field('Title', 'title', 'Pune founders breakfast')}
    {field('Date', 'startDate', 'YYYY-MM-DD')}
    {field('Time (optional)', 'whenText', 'Fri 15 Jan, 9 to 11 AM')}
    {field('Venue (optional)', 'venue', 'Baner Road')}
    {field('Registration link', 'url', 'https://')}
    {error ? <Text style={{ color: '#FFB6B6', marginBottom: 12, lineHeight: 20 }}>{error}</Text> : null}
    <PrimaryButton label={busy ? 'Adding…' : 'Add event'} disabled={busy || !event.title.trim() || !event.url.trim()} onPress={save} />
  </View>;
}

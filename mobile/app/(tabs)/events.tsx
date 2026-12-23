import { KeyboardScreen } from '../../components/KeyboardScreen';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Image, Linking, RefreshControl, ScrollView, Text, View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { ArrowUpRight, CalendarDays, MapPin, Plus, X } from 'lucide-react-native';
import { api, BusinessEvent } from '../../lib/api';
import { CITIES } from '../../lib/cities';
import { useSession } from '../../lib/session';
import { useThemeColors } from '../../lib/theme';
import { AddEventForm } from '../../components/AddEventForm';
import { ScalePressable } from '../../components/AnimatedUI';
import { Chip } from '../../components/FormUI';
import { LoadingState, MessageState, SectionHeading } from '../../components/ScreenStates';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const day = (iso: string) => { const [, m, d] = iso.split('-').map(Number); return `${d} ${MONTHS[m - 1]}`; };
const when = (e: BusinessEvent) => e.whenText || (e.endDate !== e.startDate ? `${day(e.startDate)} – ${day(e.endDate)}` : day(e.startDate));

export default function EventsScreen() {
  const c = useThemeColors();
  const home = useSession(s => s.user?.city) || '';
  const [picked, setPicked] = useState('');
  const city = picked || home || CITIES[0];
  const [events, setEvents] = useState<BusinessEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [isAdmin, setIsAdmin] = useState(false);
  const [adding, setAdding] = useState(false);
  const latest = useRef(0);
  const load = useCallback(async () => {
    // Switching city quickly must not let a slow earlier reply replace the current one.
    const id = ++latest.current;
    setLoading(true); setError('');
    try { const result = await api.events(city); if (id === latest.current) setEvents(result.events); }
    catch (e) { if (id === latest.current) { setEvents([]); setError(e instanceof Error ? e.message : 'Unable to load events'); } }
    finally { if (id === latest.current) setLoading(false); }
  }, [city]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  useEffect(() => { api.reviewerAccess().then(r => setIsAdmin(r.canReview)).catch(() => setIsAdmin(false)); }, []);
  const remove = (event: BusinessEvent) => Alert.alert('Remove this event?', event.title, [
    { text: 'Cancel', style: 'cancel' },
    { text: 'Remove', style: 'destructive', onPress: () => { api.removeEvent(event.id).then(load).catch(e => setError(e instanceof Error ? e.message : 'Unable to remove the event')); } },
  ]);
  const choices = [...new Set([home, ...CITIES].filter(Boolean))];

  return <KeyboardScreen>
    <SectionHeading title={`Events in ${city}.`} subtitle="Business meetups, summits and expos worth your time." />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={{ gap: 8, paddingHorizontal: 22, paddingBottom: 16 }}>
      {choices.map(name => <Chip key={name} label={name} selected={name === city} onPress={() => { setEvents([]); setPicked(name); }} />)}
    </ScrollView>
    {loading && !events.length ? <LoadingState message={`Finding events in ${city}...`} /> : error && !events.length ? <MessageState message={error} retry={load} /> :
      <ScrollView keyboardShouldPersistTaps="handled" refreshControl={<RefreshControl refreshing={loading} onRefresh={load} tintColor={c.accent} />} contentContainerStyle={{ paddingHorizontal: 20, paddingBottom: 45, gap: 14 }}>
        {error ? <Text style={{ color: '#FFB6B6' }}>{error}</Text> : null}
        {isAdmin ? <ScalePressable accessibilityRole="button" onPress={() => setAdding(v => !v)} style={{ flexDirection: 'row', gap: 8, alignItems: 'center', paddingVertical: 8 }}>
          {adding ? <X size={17} color={c.accent} /> : <Plus size={17} color={c.accent} />}
          <Text style={{ color: c.accent, fontFamily: 'Ubuntu_700Bold' }}>{adding ? 'Close' : 'Add an event'}</Text>
        </ScalePressable> : null}
        {adding ? <AddEventForm key={city} city={city} onAdded={() => { setAdding(false); void load(); }} /> : null}
        {!events.length ? <View style={{ backgroundColor: c.surface, borderWidth: 1, borderColor: c.glassBorder, padding: 26, borderRadius: 20 }}>
          <CalendarDays size={36} color={c.accent} strokeWidth={1.4} />
          <Text style={{ fontFamily: 'Ubuntu_700Bold', color: c.text, fontSize: 24, lineHeight: 31, marginTop: 18 }}>Nothing listed in {city} yet.</Text>
          <Text style={{ fontFamily: 'Ubuntu_400Regular', color: c.textDim, fontSize: 15, lineHeight: 24, marginTop: 10 }}>New events are added regularly. Check back soon, or look at another city.</Text>
        </View> : events.map(event => <View key={event.id} style={{ backgroundColor: c.surface, borderWidth: 1, borderColor: c.glassBorder, borderRadius: 20, overflow: 'hidden' }}>
          {event.imageUrl ? <Image source={{ uri: event.imageUrl }} resizeMode="cover" style={{ width: '100%', height: 140, backgroundColor: c.voidAlt }} /> : null}
          <View style={{ padding: 18 }}>
            <Text style={{ color: c.accent, fontFamily: 'Ubuntu_700Bold', fontSize: 12 }}>{when(event)}</Text>
            <Text style={{ color: c.text, fontFamily: 'Ubuntu_700Bold', fontSize: 19, lineHeight: 25, marginTop: 8 }}>{event.title}</Text>
            {event.venue || event.address ? <View style={{ flexDirection: 'row', gap: 6, marginTop: 10 }}>
              <MapPin size={14} color={c.accent} style={{ marginTop: 2 }} />
              <Text numberOfLines={2} style={{ flex: 1, color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 13, lineHeight: 19 }}>{event.address || event.venue}</Text>
            </View> : null}
            {event.description ? <Text numberOfLines={3} style={{ color: c.textDim, fontFamily: 'Ubuntu_400Regular', fontSize: 14, lineHeight: 21, marginTop: 10 }}>{event.description}</Text> : null}
            <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 8 }}>
              <ScalePressable accessibilityRole="link" accessibilityLabel={`View and register for ${event.title}`} onPress={() => { void Linking.openURL(event.url).catch(() => setError('Unable to open this link.')); }} style={{ flexDirection: 'row', gap: 6, alignItems: 'center', paddingVertical: 10 }}>
                <Text style={{ color: c.accent, fontFamily: 'Ubuntu_700Bold' }}>View & register</Text><ArrowUpRight size={16} color={c.accent} />
              </ScalePressable>
              {isAdmin ? <ScalePressable accessibilityRole="button" onPress={() => remove(event)} style={{ padding: 10 }}><Text style={{ color: '#FFB6B6', fontFamily: 'Ubuntu_500Medium' }}>Remove</Text></ScalePressable> : null}
            </View>
          </View>
        </View>)}
      </ScrollView>}
  </KeyboardScreen>;
}

import { Ref, useState } from 'react';
import { Text, TextInput, TextInputProps, View } from 'react-native';
import { CITIES } from '../lib/cities';
import { BSQUARE, useThemeColors } from '../lib/theme';
import { ScalePressable } from './AnimatedUI';

export function FieldLabel({ children }: { children: string }) {
  const c = useThemeColors();
  return <Text style={{ color: c.textDim, fontFamily: 'Ubuntu_500Medium', marginBottom: 8 }}>{children}</Text>;
}

export function Field({ label, style, ...props }: TextInputProps & { label: string; ref?: Ref<TextInput> }) {
  const c = useThemeColors();
  return <View style={{ marginBottom: 18 }}>
    <FieldLabel>{label}</FieldLabel>
    <TextInput accessibilityLabel={label} placeholderTextColor={c.textFaint} {...props}
      style={[{ color: c.text, backgroundColor: BSQUARE.field, borderColor: c.glassBorder, borderWidth: 1, borderRadius: 13, padding: 16, fontFamily: 'Ubuntu_400Regular', fontSize: 16 }, style]} />
  </View>;
}

export function Chip({ label, selected, onPress }: { label: string; selected: boolean; onPress: () => void }) {
  const c = useThemeColors();
  return <ScalePressable accessibilityRole="button" accessibilityState={{ selected }} accessibilityLabel={label} onPress={onPress}
    style={{ borderRadius: 22, borderWidth: 1, borderColor: selected ? c.accent : c.glassBorder, paddingHorizontal: 15, paddingVertical: 11, backgroundColor: selected ? c.accent : c.surface }}>
    <Text style={{ color: selected ? c.onAccent : c.textDim, fontFamily: 'Ubuntu_500Medium', fontSize: 13 }}>{label}</Text>
  </ScalePressable>;
}

export function ChipGroup({ label, options, value, onChange }: { label: string; options: string[]; value: string; onChange: (value: string) => void }) {
  return <View style={{ marginBottom: 20 }}>
    <FieldLabel>{label}</FieldLabel>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
      {options.map(option => <Chip key={option} label={option} selected={value === option} onPress={() => onChange(option)} />)}
    </View>
  </View>;
}

const OTHER = 'Other city';
export function CityPicker({ value, onChange }: { value: string; onChange: (city: string) => void }) {
  const [other, setOther] = useState(!!value && !CITIES.includes(value));
  return <View>
    <ChipGroup label="City" options={[...CITIES, OTHER]} value={other ? OTHER : value}
      onChange={city => { setOther(city === OTHER); onChange(city === OTHER ? '' : city); }} />
    {other ? <Field label="Your city" value={value} onChangeText={onChange} autoCapitalize="words" placeholder="Nashik" maxLength={100} /> : null}
  </View>;
}

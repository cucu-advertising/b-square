import type { ReactNode } from 'react';
import { KeyboardAvoidingView } from 'react-native';
import { useThemeColors } from '../lib/theme';

/**
 * Use as the root of every screen with a text input.
 *
 * The behavior must be set on Android too: Expo apps are edge-to-edge there, so
 * the window no longer resizes for the keyboard and inputs stay hidden under it.
 */
export function KeyboardScreen({ children }: { children: ReactNode }) {
  const c = useThemeColors();
  return <KeyboardAvoidingView behavior="padding" style={{ flex: 1, backgroundColor: c.void }}>{children}</KeyboardAvoidingView>;
}

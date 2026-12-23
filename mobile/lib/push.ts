import { useEffect } from 'react';
import { Platform } from 'react-native';
import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { useRouter } from 'expo-router';
import { api } from './api';

// Show the banner even while the app is open.
Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: true, shouldSetBadge: false }),
});

let phoneToken: string | null = null;

/** Asks permission once, then links this phone to the signed-in member. */
async function register() {
  if (Platform.OS === 'android') {
    // Must exist before asking, or Android never shows the permission prompt.
    // The id matches channelId in backend-mobile/app/services/push_service.py.
    await Notifications.setNotificationChannelAsync('connections', { name: 'Connection requests', importance: Notifications.AndroidImportance.HIGH });
  }
  let permission = await Notifications.getPermissionsAsync();
  if (!permission.granted && permission.canAskAgain) permission = await Notifications.requestPermissionsAsync();
  if (!permission.granted) return;
  const projectId = Constants.expoConfig?.extra?.eas?.projectId;
  const { data } = await Notifications.getExpoPushTokenAsync({ projectId });
  await api.savePushToken(data);
  phoneToken = data;
}

/** Call while still signed in, so the next person on this phone gets nothing meant for you. */
export async function unregisterPush() {
  const token = phoneToken;
  phoneToken = null;
  if (token) await api.removePushToken(token).catch(() => {});
}

/** Registers the phone and opens received requests when a notification is tapped. */
export function usePush(userId?: string) {
  const router = useRouter();
  const response = Notifications.useLastNotificationResponse();
  useEffect(() => {
    // The app works without notifications, so a failure here is not an error for the member.
    if (userId) register().catch(e => console.warn('Push registration failed', e));
  }, [userId]);
  useEffect(() => {
    if (!userId || !response) return;
    const { data } = response.notification.request.content;
    Notifications.clearLastNotificationResponse();
    if (data?.type === 'connection_request') {
      router.navigate({ pathname: '/(tabs)/requests', params: { panel: 'Received', from: response.notification.request.identifier } });
    }
  }, [userId, response, router]);
}

import { Redirect } from 'expo-router';
/** Joining and signing in now start on one screen. Kept so old links still work. */
export default function OnboardingRedirect() { return <Redirect href="/login" />; }

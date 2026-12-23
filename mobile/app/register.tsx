import { Redirect, useLocalSearchParams } from 'expo-router';
import { JoinForm } from '../components/JoinForm';

/** Reached from /login once the applicant's email is verified. */
export default function RegisterScreen() {
  const { token, email } = useLocalSearchParams<{ token?: string; email?: string }>();
  if (!token || !email) return <Redirect href="/login" />;
  return <JoinForm via="email" token={token} email={email} />;
}

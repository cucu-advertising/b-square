import { Redirect, useLocalSearchParams } from 'expo-router';
import { JoinForm } from '../components/JoinForm';

export default function LinkedInApply() {
  const { ticket, name } = useLocalSearchParams<{ ticket?: string; name?: string }>();
  if (!ticket) return <Redirect href="/login" />;
  return <JoinForm via="linkedin" token={ticket} name={name} />;
}

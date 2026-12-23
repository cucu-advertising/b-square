import { Image, Text, View } from 'react-native';
import { Camera, ImagePlus } from 'lucide-react-native';
import { imageUrl } from '../lib/api';
import { pickImage, ProfileImages } from '../lib/images';
import { useThemeColors } from '../lib/theme';
import { ScalePressable } from './AnimatedUI';
import { Avatar } from './BrandUI';

type Props = { name: string; company?: string | null; photo?: string | null; logo?: string | null; height?: number; avatarSize?: number };

/** Company logo as the cover, with the member's photo overlapping it. */
export function ProfileCover({ name, company, photo, logo, height = 150, avatarSize = 108, onEdit }: Props & { onEdit?: (kind: keyof ProfileImages) => void }) {
  const c = useThemeColors();
  const cover = imageUrl(logo);
  const badge = { position: 'absolute' as const, backgroundColor: c.accent, borderRadius: 20, padding: 8 };
  return <View style={{ alignItems: 'center' }}>
    <ScalePressable disabled={!onEdit} scaleTo={1} onPress={() => onEdit?.('companyLogo')} accessibilityRole={onEdit ? 'button' : 'image'}
      accessibilityLabel={onEdit ? 'Choose company logo' : `${company || name} logo`}
      style={{ width: '100%', height, backgroundColor: c.voidAlt, justifyContent: 'center', alignItems: 'center', overflow: 'hidden' }}>
      {cover ? <>
        {/* A blurred copy fills the banner so a logo of any shape is shown whole. */}
        <Image source={{ uri: cover }} blurRadius={24} resizeMode="cover" style={{ position: 'absolute', width: '100%', height: '100%', opacity: 0.45 }} />
        <Image source={{ uri: cover }} resizeMode="contain" style={{ width: '82%', height: height - avatarSize / 2 - 20, marginBottom: avatarSize / 2 - 4 }} />
      </> : <View style={{ alignItems: 'center', gap: 8, marginBottom: avatarSize / 2 - 4, paddingHorizontal: 20 }}>
        {onEdit ? <ImagePlus size={22} color={c.accent} /> : null}
        <Text numberOfLines={1} style={{ color: onEdit ? c.accent : c.textFaint, fontFamily: 'Ubuntu_700Bold', fontSize: onEdit ? 14 : 19 }}>{onEdit ? 'Add company logo' : company || 'B Square'}</Text>
      </View>}
      {onEdit && cover ? <View style={{ ...badge, top: 12, right: 12 }}><ImagePlus size={16} color={c.onAccent} /></View> : null}
    </ScalePressable>
    <ScalePressable disabled={!onEdit} onPress={() => onEdit?.('profilePhoto')} accessibilityRole={onEdit ? 'button' : 'image'}
      accessibilityLabel={onEdit ? 'Choose your photo' : name} style={{ marginTop: -avatarSize / 2, borderRadius: avatarSize, borderWidth: 4, borderColor: c.surface }}>
      <Avatar name={name} photo={photo} size={avatarSize} />
      {onEdit ? <View style={{ ...badge, bottom: 0, right: 0 }}><Camera size={16} color={c.onAccent} /></View> : null}
    </ScalePressable>
  </View>;
}

/** Same cover, but tapping the photo or the logo picks a new one. */
export function ProfileCoverEditor({ onPicked, onError, ...props }: Props & { onPicked: (images: ProfileImages) => void; onError: (message: string) => void }) {
  const edit = async (kind: keyof ProfileImages) => {
    try {
      const image = await pickImage(kind);
      if (image) onPicked({ [kind]: image });
    } catch { onError('That image could not be opened. Please try another one.'); }
  };
  return <ProfileCover {...props} onEdit={kind => void edit(kind)} />;
}

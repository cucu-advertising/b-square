import { Platform } from 'react-native';
import { File as LocalFile } from 'expo-file-system';
import * as ImagePicker from 'expo-image-picker';

export type PickedImage = { uri: string; webFile?: Blob };
export type ProfileImages = { profilePhoto?: PickedImage; companyLogo?: PickedImage };

/** Uses the system photo picker, which needs no photo-library permission. */
export async function pickImage(kind: keyof ProfileImages): Promise<PickedImage | null> {
  const isPhoto = kind === 'profilePhoto';
  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ['images'],
    // Faces are cropped square. Logos come in every shape, so keep them whole.
    allowsEditing: isPhoto,
    aspect: isPhoto ? [1, 1] : undefined,
    quality: 0.7,
    // iPhone photos are often HEIC, which Android members could not see.
    preferredAssetRepresentationMode: ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
  });
  if (result.canceled || !result.assets[0]) return null;
  return { uri: result.assets[0].uri, webFile: result.assets[0].file };
}

export function imagesFormData(images: ProfileImages, fields: Record<string, string> = {}) {
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  for (const [name, image] of Object.entries(images)) {
    if (!image) continue;
    // Expo's fetch rejects React Native's { uri, name, type } parts; it needs a real file.
    if (Platform.OS === 'web') { if (image.webFile) form.append(name, image.webFile); }
    else form.append(name, new LocalFile(image.uri) as unknown as Blob);
  }
  return form;
}

export const ILLUSTRATED_PALETTES = {
  dawn: {
    canvas: '#F5F0E5',
    paper: '#FBF7EF',
    ink: '#253141',
    muted: '#716A60',
    accent: '#C96F52',
    secondary: '#24334A',
    wash: '#E9D9C8',
  },
  sage: {
    canvas: '#F3F1E8',
    paper: '#FBF9F1',
    ink: '#27352E',
    muted: '#6D746C',
    accent: '#6E8C79',
    secondary: '#28352E',
    wash: '#DDE5D8',
  },
  sky: {
    canvas: '#F3F1E9',
    paper: '#FBF9F2',
    ink: '#1F3447',
    muted: '#6A737A',
    accent: '#4E83A8',
    secondary: '#1F3447',
    wash: '#DAE6EC',
  },
  clay: {
    canvas: '#F4EEE4',
    paper: '#FCF7EE',
    ink: '#3B3029',
    muted: '#786D63',
    accent: '#B45C47',
    secondary: '#3B3029',
    wash: '#EAD9CB',
  },
} as const;

export type IllustratedPaletteId = keyof typeof ILLUSTRATED_PALETTES;

export const getIllustratedPalette = (palette?: string) =>
  ILLUSTRATED_PALETTES[(palette as IllustratedPaletteId) || 'dawn'] ??
  ILLUSTRATED_PALETTES.dawn;

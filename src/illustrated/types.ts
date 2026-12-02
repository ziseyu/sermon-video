export type IllustratedMotion =
  | 'push-in'
  | 'pan-left'
  | 'pan-right'
  | 'tilt-up'
  | 'float';

export type IllustratedSceneProps = {
  id: string;
  kicker: string;
  headline: string;
  body: string;
  durationInFrames: number;
  motion: IllustratedMotion;
  accent: string;
  image?: string | null;
};

export type IllustratedVideoProps = {
  title: string;
  subtitle?: string;
  style?: string;
  palette?: string;
  scenes: IllustratedSceneProps[];
};

export const ILLUSTRATED_INTRO_FRAMES = 75;

export type StorySceneProps = {
  id: string;
  caption: string;
  durationInFrames: number;
  image?: string | null;
};

export type StoryVideoProps = {
  title: string;
  subtitle?: string;
  style?: string;
  paperTone?: 'cream' | 'white' | 'kraft';
  scenes: StorySceneProps[];
};

export const STORY_COVER_FRAMES = 75;

/** 场景背景：程序化 / 视频素材 / AI 出图 */
export type Background =
  | {kind: 'ambient'}
  | {kind: 'video'; src: string; query?: string}
  | {kind: 'image'; src: string; query?: string};

export type TitleSceneProps = {
  kind: 'title';
  title: string;
  subtitle?: string;
  durationInFrames: number;
  background?: Background;
};

export type VerseSceneProps = {
  kind: 'verse';
  reference: string;
  text: string;
  durationInFrames: number;
  background?: Background;
};

export type Scene = TitleSceneProps | VerseSceneProps;

export type SermonProps = {
  scenes: Scene[];
};

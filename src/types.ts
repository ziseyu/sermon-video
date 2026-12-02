/** 场景背景：程序化 / 视频素材 / AI 出图 */
export type MaterialProvider = 'pixabay' | 'coverr';

export type Background =
  | {kind: 'ambient'}
  | {kind: 'video'; src: string; query?: string; provider?: MaterialProvider}
  | {kind: 'image'; src: string; query?: string; provider?: MaterialProvider};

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
  /**
   * 视频背景用哪个组件渲染：
   * - 'video'      浏览器原生解码，省内存，适合本机预览（默认）
   * - 'offthread'  Remotion 合成器抽帧，渲染稳定，适合 CI
   */
  videoRenderer?: 'video' | 'offthread';
};

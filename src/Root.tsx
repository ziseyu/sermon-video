import React from 'react';
import {Composition} from 'remotion';
import './fonts';
import {VerseSlide, VerseSlideProps} from './compositions/VerseSlide';
import {SermonVideo, TRANSITION_FRAMES} from './compositions/SermonVideo';
import {TestBackground} from './compositions/TestBackground';
import type {SermonProps} from './types';

const verseDefaults: VerseSlideProps = {
  reference: '马太福音 5:3',
  text: '虚心的人有福了！\n因为天国是他们的。',
};

const demoProps: SermonProps = {
  scenes: [
    {
      kind: 'title',
      title: '虚心的人有福了',
      subtitle: '马太福音 5:1-12',
      durationInFrames: 90,
      background: {kind: 'ambient'},
    },
    {
      kind: 'verse',
      reference: '马太福音 5:3',
      text: '虚心的人有福了！\n因为天国是他们的。',
      durationInFrames: 180,
      background: {kind: 'ambient'},
    },
    {
      kind: 'verse',
      reference: '马太福音 5:6',
      text: '饥渴慕义的人有福了！\n因为他们必得饱足。',
      durationInFrames: 180,
      background: {kind: 'video', src: 'assets/backgrounds/bg_test.mp4'},
    },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* 单页经文：快速预览用 */}
      <Composition
        id="VerseSlide"
        component={VerseSlide}
        durationInFrames={450}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={verseDefaults}
      />

      {/* 多场景成片：长度由 scenes 自动算出 */}
      <Composition
        id="SermonVideo"
        component={SermonVideo}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={demoProps}
        calculateMetadata={({props}) => ({
          durationInFrames:
            props.scenes.reduce((sum, s) => sum + s.durationInFrames, 0) -
            Math.max(0, props.scenes.length - 1) * TRANSITION_FRAMES,
        })}
      />

      {/* 开发用：渲染一段假素材，验证视频背景通道 */}
      <Composition
        id="TestBg"
        component={TestBackground}
        durationInFrames={150}
        fps={30}
        width={1920}
        height={1080}
      />
    </>
  );
};

import React from 'react';
import {Composition} from 'remotion';
import './fonts';
import {VerseSlide, VerseSlideProps} from './compositions/VerseSlide';
import {SermonVideo, TRANSITION_FRAMES} from './compositions/SermonVideo';
import {TestBackground} from './compositions/TestBackground';
import {StoryVideo} from './story/StoryVideo';
import {STORY_COVER_FRAMES} from './story/types';
import type {StoryVideoProps} from './story/types';
import {IllustratedVideo} from './illustrated/IllustratedVideo';
import {ILLUSTRATED_INTRO_FRAMES} from './illustrated/types';
import type {IllustratedVideoProps} from './illustrated/types';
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

const storyDemoProps: StoryVideoProps = {
  title: '归途',
  subtitle: '水墨淡彩 · 4 幕',
  paperTone: 'cream',
  scenes: [
    {
      id: 'scene_001',
      caption: '天刚亮，牧人发现少了一只羊。',
      durationInFrames: 150,
      image: null,
    },
    {
      id: 'scene_002',
      caption: '他留下九十九只，沿着溪谷往回寻找。',
      durationInFrames: 150,
      image: null,
    },
    {
      id: 'scene_003',
      caption: '在山谷最深的阴影里，他听见了微弱的回应。',
      durationInFrames: 165,
      image: null,
    },
    {
      id: 'scene_004',
      caption: '回家的路很长，但他的脚步很稳。',
      durationInFrames: 150,
      image: null,
    },
  ],
};

const illustratedDemoProps: IllustratedVideoProps = {
  title: '灯下的小路',
  subtitle: '编辑插画 · 晨光陶土 · 4 幕',
  palette: 'dawn',
  scenes: [
    {
      id: 'scene_001',
      kicker: 'SCENE 01',
      headline: '夜里的灯',
      body: '山脚的小屋还亮着灯，像一颗安静的星。',
      durationInFrames: 180,
      motion: 'push-in',
      accent: '#C96F52',
      image: null,
    },
    {
      id: 'scene_002',
      kicker: 'SCENE 02',
      headline: '一条小路',
      body: '一条细小的路从门口出发，穿过草地，消失在林边。',
      durationInFrames: 195,
      motion: 'pan-left',
      accent: '#C96F52',
      image: null,
    },
    {
      id: 'scene_003',
      kicker: 'SCENE 03',
      headline: '等候的人',
      body: '有人提着灯站在路口，耐心地望向黑暗深处。',
      durationInFrames: 195,
      motion: 'pan-right',
      accent: '#C96F52',
      image: null,
    },
    {
      id: 'scene_004',
      kicker: 'SCENE 04',
      headline: '一起回家',
      body: '远处终于出现脚步声，两盏灯慢慢并在一起。',
      durationInFrames: 180,
      motion: 'float',
      accent: '#C96F52',
      image: null,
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

      {/* 故事手绘成片：独立于讲道模板，供 /story 工作台使用 */}
      <Composition
        id="StoryVideo"
        component={StoryVideo}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={storyDemoProps}
        calculateMetadata={({props}) => ({
          durationInFrames:
            STORY_COVER_FRAMES +
            props.scenes.reduce(
              (sum, scene) => sum + Math.max(30, scene.durationInFrames),
              0
            ),
        })}
      />

      {/* 干净插画 + 镜头/文字动效 */}
      <Composition
        id="IllustratedVideo"
        component={IllustratedVideo}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={illustratedDemoProps}
        calculateMetadata={({props}) => ({
          durationInFrames:
            ILLUSTRATED_INTRO_FRAMES +
            props.scenes.reduce(
              (sum, scene) => sum + Math.max(45, scene.durationInFrames),
              0
            ),
        })}
      />
    </>
  );
};

import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {SceneBackground} from '../components/SceneBackground';
import {VerseContent} from '../components/VerseContent';
import {theme} from '../theme';
import type {Background} from '../types';

export type VerseSceneProps = {
  reference: string;
  text: string;
  durationInFrames: number;
  background?: Background;
  /** 独立成片时从黑场浮起；放在时间轴里交给转场处理 */
  fadeFromBlack?: boolean;
  renderer?: 'video' | 'offthread';
};

export const VerseScene: React.FC<VerseSceneProps> = ({
  reference,
  text,
  durationInFrames,
  background,
  fadeFromBlack = false,
  renderer,
}) => {
  const frame = useCurrentFrame();

  const openFade = fadeFromBlack
    ? interpolate(frame, [0, 26], [0, 1], {extrapolateRight: 'clamp'})
    : 1;

  return (
    <AbsoluteFill style={{backgroundColor: theme.bgEdge}}>
      <AbsoluteFill style={{opacity: openFade}}>
        <SceneBackground
          background={background}
          durationInFrames={durationInFrames}
          renderer={renderer}
        />
      </AbsoluteFill>
      <VerseContent
        reference={reference}
        text={text}
        durationInFrames={durationInFrames}
      />
    </AbsoluteFill>
  );
};

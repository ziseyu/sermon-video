import React from 'react';
import {useVideoConfig} from 'remotion';
import {VerseScene} from './VerseScene';
import type {Background} from '../types';

export type VerseSlideProps = {
  /** 出处，例如「马太福音 5:3」 */
  reference: string;
  /** 经文正文，用 \n 换行控制断句 */
  text: string;
  background?: Background;
};

/** 单页成片：快速预览一段经文用 */
export const VerseSlide: React.FC<VerseSlideProps> = ({reference, text, background}) => {
  const {durationInFrames} = useVideoConfig();

  return (
    <VerseScene
      reference={reference}
      text={text}
      background={background}
      durationInFrames={durationInFrames}
      fadeFromBlack
    />
  );
};

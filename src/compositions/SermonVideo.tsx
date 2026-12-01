import React, {Fragment} from 'react';
import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {TitleScene} from './TitleScene';
import {VerseScene} from './VerseScene';
import type {SermonProps} from '../types';

/** 场景间交叉淡入的帧数（会被从总时长里扣掉） */
export const TRANSITION_FRAMES = 14;

export const SermonVideo: React.FC<SermonProps> = ({scenes, videoRenderer}) => {
  return (
    <TransitionSeries>
      {scenes.map((scene, i) => (
        <Fragment key={i}>
          {i > 0 ? (
            <TransitionSeries.Transition
              presentation={fade()}
              timing={linearTiming({durationInFrames: TRANSITION_FRAMES})}
            />
          ) : null}

          <TransitionSeries.Sequence durationInFrames={scene.durationInFrames}>
            {scene.kind === 'title' ? (
              <TitleScene
                title={scene.title}
                subtitle={scene.subtitle}
                background={scene.background}
                durationInFrames={scene.durationInFrames}
                renderer={videoRenderer}
              />
            ) : (
              <VerseScene
                reference={scene.reference}
                text={scene.text}
                background={scene.background}
                durationInFrames={scene.durationInFrames}
                renderer={videoRenderer}
              />
            )}
          </TransitionSeries.Sequence>
        </Fragment>
      ))}
    </TransitionSeries>
  );
};

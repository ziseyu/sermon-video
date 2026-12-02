import React from 'react';
import {AbsoluteFill, Series} from 'remotion';
import {IllustratedCover} from './IllustratedCover';
import {IllustratedScene} from './IllustratedScene';
import {getIllustratedPalette} from './palette';
import {ILLUSTRATED_INTRO_FRAMES} from './types';
import type {IllustratedVideoProps} from './types';

export const IllustratedVideo: React.FC<IllustratedVideoProps> = ({
  title,
  subtitle,
  palette,
  scenes,
}) => {
  const colors = getIllustratedPalette(palette);
  const totalFrames =
    ILLUSTRATED_INTRO_FRAMES +
    scenes.reduce(
      (sum, scene) => sum + Math.max(45, scene.durationInFrames),
      0
    );
  let startFrame = ILLUSTRATED_INTRO_FRAMES;

  return (
    <AbsoluteFill style={{backgroundColor: colors.canvas}}>
      <Series>
        <Series.Sequence durationInFrames={ILLUSTRATED_INTRO_FRAMES}>
          <IllustratedCover
            title={title}
            subtitle={subtitle}
            palette={palette}
            durationInFrames={ILLUSTRATED_INTRO_FRAMES}
          />
        </Series.Sequence>
        {scenes.map((scene, index) => {
          const sceneStart = startFrame;
          startFrame += Math.max(45, scene.durationInFrames);
          return (
            <Series.Sequence
              key={`${scene.id}-${index}`}
              durationInFrames={Math.max(45, scene.durationInFrames)}
            >
              <IllustratedScene
                {...scene}
                index={index}
                totalScenes={scenes.length}
                startFrame={sceneStart}
                totalFrames={totalFrames}
                palette={palette}
              />
            </Series.Sequence>
          );
        })}
      </Series>
    </AbsoluteFill>
  );
};

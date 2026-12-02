import React from 'react';
import {AbsoluteFill, Series} from 'remotion';
import {StoryCover} from './StoryCover';
import {StoryScene} from './StoryScene';
import {STORY_COVER_FRAMES} from './types';
import type {StoryVideoProps} from './types';

export const StoryVideo: React.FC<StoryVideoProps> = ({
  title,
  subtitle,
  paperTone,
  scenes,
}) => {
  const paperBase =
    paperTone === 'kraft' ? '#d5bf9a' : paperTone === 'white' ? '#f4f0e7' : '#eee2c8';
  return (
    <AbsoluteFill style={{backgroundColor: paperBase}}>
      <Series>
        <Series.Sequence durationInFrames={STORY_COVER_FRAMES}>
          <StoryCover
            title={title}
            subtitle={subtitle}
            paperTone={paperTone}
            durationInFrames={STORY_COVER_FRAMES}
          />
        </Series.Sequence>
        {scenes.map((scene, index) => (
          <Series.Sequence
            key={`${scene.id}-${index}`}
            durationInFrames={Math.max(30, scene.durationInFrames)}
          >
            <StoryScene
              {...scene}
              index={index}
              paperTone={paperTone}
            />
          </Series.Sequence>
        ))}
      </Series>
    </AbsoluteFill>
  );
};

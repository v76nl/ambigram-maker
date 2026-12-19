import React from "react";

interface SliderHintProps {
  /** decrease: 左へ動かす場合 / increase: 右へ動かす場合 / note: 端の値などの補足 */
  hint: { decrease: string; increase: string; note?: string };
}

/** スライダーの下に、減らす側と増やす側の説明を、つまみを動かす向きに合わせて左右に分けて出す */
export const SliderHint: React.FC<SliderHintProps> = ({ hint }) => (
  <div className="slider-hint">
    <div className="slider-hint-side">
      <span className="slider-hint-direction">← 減らす</span>
      <span>{hint.decrease}</span>
    </div>
    <div className="slider-hint-side increase">
      <span className="slider-hint-direction">増やす →</span>
      <span>{hint.increase}</span>
    </div>
    {hint.note && <span className="slider-hint-note">{hint.note}</span>}
  </div>
);

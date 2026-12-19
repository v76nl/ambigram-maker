import React from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import type { ThinningMethod } from "../services/api";
import { PARAM_LABELS } from "../constants/labels";
import { THINNING_METHODS } from "../hooks/useThinningCompare";

interface ThinningCompareProps {
  isOpen: boolean;
  onToggle: () => void;
  images: Partial<Record<ThinningMethod, string>>;
  selected: ThinningMethod;
  onSelect: (method: ThinningMethod) => void;
  isLoading: boolean;
  failed: boolean;
  onRetry: () => void;
}

export const ThinningCompare: React.FC<ThinningCompareProps> = ({
  isOpen,
  onToggle,
  images,
  selected,
  onSelect,
  isLoading,
  failed,
  onRetry,
}) => (
  <div className="thinning-compare">
    <button type="button" className="thinning-compare-toggle" aria-expanded={isOpen} onClick={onToggle}>
      {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
      <span>{PARAM_LABELS.thinningCompare.title}</span>
    </button>

    {isOpen && (
      <>
        <div className="thinning-compare-grid" role="radiogroup" aria-label={PARAM_LABELS.thinningMethod.title} aria-busy={isLoading}>
          {THINNING_METHODS.map((method) => {
            const label = PARAM_LABELS.thinningMethod[method];
            return (
              <button
                key={method}
                type="button"
                role="radio"
                aria-checked={selected === method}
                className={`thinning-compare-item ${selected === method ? "active" : ""}`}
                onClick={() => onSelect(method)}
              >
                <span className={`thinning-compare-canvas ${isLoading ? "loading" : ""}`}>
                  {images[method] ? (
                    <img src={images[method]} alt={`${label}の完成品`} />
                  ) : (
                    !failed && <span className="thinning-compare-note">生成中…</span>
                  )}
                </span>
                <span className="thinning-compare-label">{label}</span>
              </button>
            );
          })}
        </div>
        {failed && (
          <div className="thinning-compare-note" role="alert">
            生成できませんでした。
            <button type="button" className="swiss-btn swiss-btn-subtle" onClick={onRetry}>もう一度試す</button>
          </div>
        )}
      </>
    )}
  </div>
);

"use client";

import { ChevronDown, Loader2 } from "lucide-react";
import { useState } from "react";

export function Section({ title, icon: Icon, action, children, defaultOpen = true }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="border-b border-line-soft">
      <header className="flex items-center gap-2 px-4 py-3">
        {Icon && <Icon size={14} className="text-muted" />}
        <button
          type="button"
          onClick={() => setOpen((value) => !value)}
          className="flex flex-1 items-center gap-2 text-left"
        >
          <span className="text-[10px] font-semibold uppercase tracking-[0.16em] text-muted">
            {title}
          </span>
          <ChevronDown
            size={13}
            className={`ml-auto text-muted/70 transition-transform ${open ? "" : "-rotate-90"}`}
          />
        </button>
        {action}
      </header>
      {open && <div className="px-4 pb-4">{children}</div>}
    </section>
  );
}

export function Toggle({ checked, onChange, label, hint, disabled }) {
  return (
    <label
      className={`flex items-start justify-between gap-3 py-1.5 ${
        disabled ? "opacity-50" : "cursor-pointer"
      }`}
    >
      <span className="min-w-0">
        <span className="block text-[12.5px] text-ink-text/90">{label}</span>
        {hint && <span className="block text-[11px] text-muted">{hint}</span>}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => !disabled && onChange(!checked)}
        className={`relative mt-0.5 h-[18px] w-8 shrink-0 rounded-full border transition ${
          checked
            ? "border-accent/60 bg-accent/30"
            : "border-line bg-panel-2"
        }`}
      >
        <span
          className={`absolute top-[2px] h-[12px] w-[12px] rounded-full transition-all ${
            checked ? "left-[16px] bg-accent" : "left-[2px] bg-muted"
          }`}
        />
      </button>
    </label>
  );
}

export function SliderField({
  label,
  value,
  min,
  max,
  step = 0.01,
  onChange,
  format = (v) => v,
  disabled,
}) {
  return (
    <div className="py-1.5">
      <div className="mb-1.5 flex items-baseline justify-between">
        <span className="text-[12.5px] text-ink-text/90">{label}</span>
        <span className="font-mono text-[11.5px] tabular-nums text-muted">
          {format(value)}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(Number(event.target.value))}
        className="w-full"
      />
    </div>
  );
}

export function NumberField({ label, value, onChange, suffix, min, max, step = 0.01 }) {
  return (
    <label className="flex items-center justify-between gap-3 py-1.5">
      <span className="text-[12.5px] text-ink-text/90">{label}</span>
      <span className="flex items-center gap-1 rounded border border-line bg-panel-2 px-2 py-1">
        <input
          type="number"
          value={value}
          min={min}
          max={max}
          step={step}
          onChange={(event) => onChange(Number(event.target.value))}
          className="w-14 bg-transparent text-right font-mono text-[12px] tabular-nums text-ink-text outline-none"
        />
        {suffix && <span className="text-[11px] text-muted">{suffix}</span>}
      </span>
    </label>
  );
}

export function Badge({ children, tone = "neutral" }) {
  const tones = {
    neutral: "border-line bg-panel-2 text-muted",
    accent: "border-accent/30 bg-accent/10 text-accent",
    warn: "border-warn/30 bg-warn/10 text-warn",
    danger: "border-danger/30 bg-danger/10 text-danger",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide ${tones[tone]}`}
    >
      {children}
    </span>
  );
}

export function Button({ children, variant = "secondary", className = "", ...props }) {
  const variants = {
    primary:
      "bg-accent text-ink hover:bg-accent/90 border border-accent/60 font-semibold",
    secondary:
      "border border-line bg-panel-2 text-ink-text/90 hover:bg-line/60",
    ghost: "text-muted hover:bg-panel-2 hover:text-ink-text border border-transparent",
    danger:
      "border border-danger/40 bg-danger/10 text-danger hover:bg-danger/20",
  };
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-[12.5px] transition disabled:opacity-50 ${variants[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

export function Spinner({ size = 14 }) {
  return <Loader2 size={size} className="spin" />;
}

export function Stat({ label, value, hint }) {
  return (
    <div className="rounded-md border border-line-soft bg-panel-2/60 px-2.5 py-2">
      <div className="text-[10px] uppercase tracking-wide text-muted">{label}</div>
      <div className="mt-0.5 font-mono text-[13px] tabular-nums text-ink-text">
        {value}
      </div>
      {hint && <div className="text-[10px] text-muted/80">{hint}</div>}
    </div>
  );
}

export function EmptyHint({ children }) {
  return (
    <p className="rounded-md border border-dashed border-line px-3 py-4 text-center text-[11.5px] leading-relaxed text-muted">
      {children}
    </p>
  );
}

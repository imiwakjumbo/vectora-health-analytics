import type { ReactNode } from 'react';

export function Field({
  label,
  htmlFor,
  hint,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: string;
  children: ReactNode;
}) {
  const hintId = hint ? `${htmlFor}-hint` : undefined;
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {hint ? (
        <span className="hint" id={hintId}>
          {hint}
        </span>
      ) : null}
    </div>
  );
}

export interface Option {
  value: string;
  label: string;
  group?: string;
}

/** Group-by-source select; `id` must be passed explicitly so a <label htmlFor> can point at it. */
export interface SelectProps {
  id: string;
  value: string;
  options: Option[];
  onChange: (v: string) => void;
  invalid?: boolean;
  describedBy?: string;
}

export function Select({ id, value, options, onChange, invalid, describedBy }: SelectProps) {
  const groups = new Map<string, Option[]>();
  for (const o of options) {
    const g = o.group ?? '';
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g)!.push(o);
  }
  return (
    <select
      id={id}
      className={`select ${invalid ? 'select-invalid' : ''}`}
      value={value}
      aria-invalid={invalid || undefined}
      aria-describedby={describedBy}
      onChange={(e) => onChange(e.target.value)}
    >
      {[...groups.entries()].map(([g, items]) =>
        g ? (
          <optgroup key={g} label={g}>
            {items.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </optgroup>
        ) : (
          items.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))
        ),
      )}
    </select>
  );
}

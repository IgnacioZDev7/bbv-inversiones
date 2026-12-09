import type { ReactNode } from 'react';

interface GradientTextProps {
  children: ReactNode;
  className?: string;
  colors?: [string, string, string];
}

export default function GradientText({
  children,
  className = '',
  // Variables de index.css: cambian con el tema para mantener el contraste AA.
  colors = ['var(--gradiente-marca-a)', 'var(--gradiente-marca-b)', 'var(--gradiente-marca-a)'],
}: GradientTextProps) {
  return (
    <span
      className={`gradient-text-shimmer bg-clip-text text-transparent ${className}`}
      style={{
        backgroundImage: `linear-gradient(90deg, ${colors[0]}, ${colors[1]}, ${colors[2]})`,
      }}
    >
      {children}
    </span>
  );
}

import type { ComponentProps, ReactNode } from "react";

export function Container({
  className = "",
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`mx-auto w-full max-w-[1440px] px-5 md:px-10 xl:px-[120px] ${className}`}>
      {children}
    </div>
  );
}

const headingSizes = {
  default: "text-[28px] leading-[1.08] tracking-[-0.9px] md:text-[32px] md:tracking-[-1.1px]",
  small: "text-[28px] leading-[1.08] tracking-[-0.7px] md:text-[32px] md:tracking-[-0.8px]",
  feature: "text-[32px] leading-[1.12] tracking-tight md:tracking-[-1.4px]",
};

export function SectionHeading({ children, className = "", size = "default" }: { children: ReactNode; className?: string; size?: keyof typeof headingSizes }) {
  return (
    <h2
      className={`font-display font-bold text-ink ${headingSizes[size]} ${className}`}
    >
      {children}
    </h2>
  );
}

const buttonBase =
  "inline-flex items-center justify-center gap-2 rounded-md font-body font-medium transition-[color,background-color,scale] duration-150 ease-out motion-safe:active:scale-[0.97] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";

export function PrimaryButton({ className = "", ...props }: ComponentProps<"a">) {
  return (
    <a
      className={`${buttonBase} min-h-11 bg-accent px-5 py-3 text-sm text-on-accent hover:bg-accent/90 ${className}`}
      {...props}
    />
  );
}

export function TextLink({ className = "", ...props }: ComponentProps<"a">) {
  return (
    <a
      className={`inline-flex min-h-11 w-fit items-center font-body text-sm font-semibold text-accent underline-offset-4 hover:underline ${className}`}
      {...props}
    />
  );
}

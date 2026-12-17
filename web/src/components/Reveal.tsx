import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

interface ScrollRevealProps {
  children: ReactNode;
  delayMs?: number;
  className?: string;
  as?: "div" | "section" | "aside";
  id?: string;
  ariaLabel?: string;
}

export function ScrollReveal({
  children,
  delayMs = 0,
  className = "",
  as = "div",
  id,
  ariaLabel,
}: ScrollRevealProps) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;

    if (
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      setVisible(true);
      return;
    }

    // Reveal smoothly on next animation frame if already within the initial viewport.
    const rect = el.getBoundingClientRect();
    const inInitialView = rect.top < window.innerHeight * 0.96 && rect.bottom > 0;
    if (inInitialView) {
      const rafId = window.requestAnimationFrame(() => {
        setVisible(true);
      });
      return () => window.cancelAnimationFrame(rafId);
    }

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setVisible(true);
            observer.unobserve(entry.target);
          }
        }
      },
      {
        threshold: 0.08,
        rootMargin: "0px 0px -36px 0px",
      },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const style: CSSProperties | undefined =
    delayMs > 0 ? { transitionDelay: `${delayMs}ms` } : undefined;
  const combinedClass = `scroll-reveal ${visible ? "is-visible" : ""} ${className}`.trim();

  if (as === "section") {
    return (
      <section
        ref={ref as React.RefObject<HTMLElement>}
        id={id}
        aria-label={ariaLabel}
        className={combinedClass}
        style={style}
      >
        {children}
      </section>
    );
  }

  if (as === "aside") {
    return (
      <aside
        ref={ref as React.RefObject<HTMLElement>}
        id={id}
        aria-label={ariaLabel}
        className={combinedClass}
        style={style}
      >
        {children}
      </aside>
    );
  }

  return (
    <div ref={ref} id={id} aria-label={ariaLabel} className={combinedClass} style={style}>
      {children}
    </div>
  );
}

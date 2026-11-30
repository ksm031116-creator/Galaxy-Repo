import * as React from "react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { cn } from "../../lib/utils";

export const TooltipProvider = ({ children }: { children: React.ReactNode }) => (
  <TooltipPrimitive.Provider delayDuration={400}>{children}</TooltipPrimitive.Provider>
);

/** 키캡 모양 단축키 표시 (mono) */
export function Kbd({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <kbd className={cn("rounded-[var(--radius-xs)] border border-line bg-bg3 px-1.5 font-mono text-[11px] leading-4 text-t3", className)}>
      {children}
    </kbd>
  );
}

/** 아이콘 버튼 등을 감싸 툴팁을 붙인다. 접근 가능한 이름(aria-label)은 호출하는 쪽이 따로 준다. */
export function Tip({ label, shortcut, children }: { label: string; shortcut?: string; children: React.ReactElement }) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          sideOffset={6}
          className="z-[60] flex items-center gap-2 rounded-[var(--radius-sm)] bg-bg4 px-2 py-1 text-xs text-t1 shadow-[var(--shadow-md)]"
        >
          {label}
          {shortcut && <Kbd>{shortcut}</Kbd>}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}

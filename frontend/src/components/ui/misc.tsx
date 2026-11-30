import * as React from "react";
import { Toaster as Sonner } from "sonner";
import { Command as CommandPrimitive } from "cmdk";
import { cn } from "../../lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("skeleton h-4 bg-bg3", className)} />;
}

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-4 hover:border-line", className)} {...props} />;
}

/** 토스트: 오른쪽 아래. 오류는 직접 닫을 때까지 남는다(호출 쪽에서 duration 지정). */
export function Toaster() {
  return (
    <Sonner
      position="bottom-right"
      duration={4000}
      theme="dark"
      toastOptions={{
        style: {
          background: "var(--bg-2)",
          color: "var(--text-1)",
          border: "1px solid var(--border)",
          boxShadow: "var(--shadow-md)",
          width: 360,
        },
      }}
    />
  );
}

export const Command = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive>
>(({ className, ...props }, ref) => (
  <CommandPrimitive ref={ref} className={cn("flex w-full flex-col overflow-hidden text-t2", className)} {...props} />
));
Command.displayName = "Command";

export const CommandInput = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Input>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Input>
>(({ className, ...props }, ref) => (
  <CommandPrimitive.Input
    ref={ref}
    className={cn("h-12 w-full border-b border-line bg-transparent px-4 text-[14px] text-t1 outline-none placeholder:text-t3", className)}
    {...props}
  />
));
CommandInput.displayName = "CommandInput";

export const CommandList = ({ className, ...props }: React.ComponentPropsWithoutRef<typeof CommandPrimitive.List>) => (
  <CommandPrimitive.List className={cn("max-h-[360px] overflow-y-auto p-2", className)} {...props} />
);

export const CommandGroup = ({ className, ...props }: React.ComponentPropsWithoutRef<typeof CommandPrimitive.Group>) => (
  <CommandPrimitive.Group
    className={cn("[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-t3", className)}
    {...props}
  />
);

export const CommandItem = ({ className, ...props }: React.ComponentPropsWithoutRef<typeof CommandPrimitive.Item>) => (
  <CommandPrimitive.Item
    className={cn(
      "flex h-9 cursor-pointer items-center gap-2 rounded-[var(--radius-sm)] px-2 text-[13px] text-t2 data-[selected=true]:bg-accent-soft data-[selected=true]:text-t1",
      className,
    )}
    {...props}
  />
);

export const CommandEmpty = CommandPrimitive.Empty;

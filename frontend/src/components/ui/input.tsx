import * as React from "react";
import * as LabelPrimitive from "@radix-ui/react-label";
import { AlertCircle } from "lucide-react";
import { cn } from "../../lib/utils";

const fieldBase =
  "w-full rounded-[var(--radius-sm)] border bg-bg3 text-t1 placeholder:text-t3 transition-colors duration-[var(--dur-fast)] focus:border-accent focus:outline-2 focus:outline-offset-0 focus:outline-[color-mix(in_srgb,var(--focus-ring)_30%,transparent)] disabled:opacity-45 disabled:cursor-not-allowed";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean; large?: boolean }
>(({ className, invalid, large, ...props }, ref) => (
  <input
    ref={ref}
    aria-invalid={invalid || undefined}
    className={cn(fieldBase, large ? "h-10 px-3 text-[14px]" : "h-8 px-3 text-[13px]", invalid ? "border-danger" : "border-line", className)}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement> & { invalid?: boolean }
>(({ className, invalid, ...props }, ref) => (
  <textarea
    ref={ref}
    aria-invalid={invalid || undefined}
    className={cn(fieldBase, "min-h-20 px-3 py-2 text-[13px] leading-5", invalid ? "border-danger" : "border-line", className)}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export const Select = React.forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...props }, ref) => (
    <select ref={ref} className={cn(fieldBase, "h-8 border-line px-2 text-[13px]", className)} {...props} />
  ),
);
Select.displayName = "Select";

export const Label = React.forwardRef<
  React.ElementRef<typeof LabelPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof LabelPrimitive.Root>
>(({ className, ...props }, ref) => (
  <LabelPrimitive.Root ref={ref} className={cn("mb-1 block text-xs leading-4 text-t3", className)} {...props} />
));
Label.displayName = "Label";

/** 입력 오류 안내: 색 외에 아이콘과 글자로 이유를 쓴다. */
export function FieldError({ id, children }: { id?: string; children: React.ReactNode }) {
  return (
    <p id={id} role="alert" className="mt-1 flex items-center gap-1 text-xs text-danger">
      <AlertCircle className="size-3.5 shrink-0" aria-hidden />
      <span>{children}</span>
    </p>
  );
}

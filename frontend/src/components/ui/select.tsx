import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

/** 轻量下拉：原生 <select> 套样式，无额外依赖。 */
export const Select = React.forwardRef<
  HTMLSelectElement,
  React.SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <span className={cn("relative inline-flex items-center", className)}>
    <select
      ref={ref}
      className={cn(
        "h-9 appearance-none rounded-md border border-border bg-surface pl-3 pr-8 text-sm",
        "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-accent",
        "disabled:cursor-not-allowed disabled:opacity-50",
      )}
      {...props}
    >
      {children}
    </select>
    <ChevronDown className="pointer-events-none absolute right-2.5 h-3.5 w-3.5 text-muted-foreground" />
  </span>
));
Select.displayName = "Select";

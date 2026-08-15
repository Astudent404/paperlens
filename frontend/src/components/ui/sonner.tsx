"use client";

import { Toaster as SonnerToaster, toast } from "sonner";

export { toast };

export function Toaster() {
  return (
    <SonnerToaster
      position="bottom-right"
      toastOptions={{
        style: {
          background: "#ffffff",
          border: "1px solid #e7e5e4",
          color: "#1c1c1e",
          borderRadius: "10px",
        },
      }}
    />
  );
}

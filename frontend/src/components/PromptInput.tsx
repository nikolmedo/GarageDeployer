"use client";

import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";

interface PromptInputProps {
  value: string;
  onChange: (v: string) => void;
  onSubmit?: () => void;
  placeholder?: string;
  disabled?: boolean;
}

export function PromptInput({ value, onChange, onSubmit, placeholder, disabled }: PromptInputProps) {
  return (
    <div className="flex flex-col gap-2">
      <Textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder ?? "Describe the app you want to build..."}
        disabled={disabled}
        rows={5}
      />
      {onSubmit && (
        <Button type="button" onClick={onSubmit} disabled={disabled || value.trim().length === 0}>
          Submit
        </Button>
      )}
    </div>
  );
}

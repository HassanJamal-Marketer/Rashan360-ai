import type { ChangeEvent, ReactNode } from 'react';
import { Upload } from 'lucide-react';
import { MEASUREMENT_UNITS, type MeasurementUnit } from '../../types/domain';

interface FormFieldProps {
  id: string;
  label: string;
  hint?: string;
  error?: string | null;
  required?: boolean;
  children: ReactNode;
}

export function FormField({
  id,
  label,
  hint,
  error,
  required = false,
  children,
}: FormFieldProps) {
  return (
    <div className="space-y-1.5">
      <label
        htmlFor={id}
        className="block text-xs font-medium text-[#0F172A] sm:text-sm"
      >
        {label}
        {required && (
          <span className="ms-0.5 text-[#DC2626]" aria-hidden="true">
            *
          </span>
        )}
      </label>
      {children}
      {hint && !error && <p className="text-xs text-[#64748B]">{hint}</p>}
      {error && (
        <p role="alert" className="text-xs font-medium text-[#DC2626]">
          {error}
        </p>
      )}
    </div>
  );
}

interface CurrencyInputProps {
  id: string;
  value: number;
  onChange: (value: number) => void;
  min?: number;
  placeholder?: string;
  ariaLabel?: string;
}

export function CurrencyInput({
  id,
  value,
  onChange,
  min = 0,
  placeholder = '0',
  ariaLabel,
}: CurrencyInputProps) {
  return (
    <div className="relative flex items-center">
      <span className="pointer-events-none absolute start-3 text-xs font-semibold text-[#64748B]">
        PKR
      </span>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        min={min}
        step="any"
        aria-label={ariaLabel}
        placeholder={placeholder}
        value={Number.isFinite(value) ? value : ''}
        onChange={(e) => {
          const parsed = e.target.value === '' ? 0 : Number(e.target.value);
          onChange(Number.isFinite(parsed) ? parsed : 0);
        }}
        className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white py-2 ps-12 pe-3 text-sm tabular-nums text-[#0F172A] focus:border-[#16A34A] focus:outline-none"
      />
    </div>
  );
}

interface QuantityInputProps {
  id: string;
  quantity: number;
  unit: MeasurementUnit;
  onQuantityChange: (quantity: number) => void;
  onUnitChange: (unit: MeasurementUnit) => void;
  ariaLabelPrefix?: string;
}

export function QuantityInput({
  id,
  quantity,
  unit,
  onQuantityChange,
  onUnitChange,
  ariaLabelPrefix = 'Item',
}: QuantityInputProps) {
  return (
    <div className="flex gap-2">
      <input
        id={id}
        type="number"
        inputMode="decimal"
        min={0}
        step="any"
        aria-label={`${ariaLabelPrefix} quantity`}
        value={Number.isFinite(quantity) ? quantity : ''}
        onChange={(e) => {
          const parsed = e.target.value === '' ? 0 : Number(e.target.value);
          onQuantityChange(Number.isFinite(parsed) ? parsed : 0);
        }}
        className="min-h-11 w-24 rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm tabular-nums text-[#0F172A] focus:border-[#16A34A] focus:outline-none"
      />
      <select
        aria-label={`${ariaLabelPrefix} unit`}
        value={unit}
        onChange={(e) => onUnitChange(e.target.value as MeasurementUnit)}
        className="min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-2 text-sm text-[#0F172A] focus:border-[#16A34A] focus:outline-none"
      >
        {MEASUREMENT_UNITS.map((u) => (
          <option key={u} value={u}>
            {u}
          </option>
        ))}
      </select>
    </div>
  );
}

interface DateInputProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  ariaLabel?: string;
}

export function DateInput({ id, value, onChange, ariaLabel }: DateInputProps) {
  return (
    <input
      id={id}
      type="date"
      aria-label={ariaLabel}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="min-h-11 w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm tabular-nums text-[#0F172A] focus:border-[#16A34A] focus:outline-none"
    />
  );
}

interface FileUploadProps {
  id: string;
  label: string;
  description: string;
  accept?: string;
  capture?: 'environment' | 'user';
  onFileSelected: (file: File) => void;
  error?: string | null;
}

export function FileUpload({
  id,
  label,
  description,
  accept = 'image/jpeg,image/png,image/webp,application/pdf',
  capture,
  onFileSelected,
  error,
}: FileUploadProps) {
  const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onFileSelected(file);
    }
    e.target.value = '';
  };

  return (
    <div className="space-y-1.5">
      <label
        htmlFor={id}
        className="flex min-h-14 cursor-pointer items-center gap-3 rounded-xl border border-dashed border-slate-300 bg-[#F8FAFC] p-3.5 transition-colors hover:border-[#16A34A] hover:bg-[#DCFCE7]/25"
      >
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-white text-[#14532D] ring-1 ring-[#E2E8F0]">
          <Upload className="h-4 w-4" aria-hidden="true" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-[#0F172A]">{label}</p>
          <p className="text-xs text-[#64748B]">{description}</p>
        </div>
        <input
          id={id}
          type="file"
          accept={accept}
          capture={capture}
          onChange={handleChange}
          className="sr-only"
        />
      </label>
      {error && (
        <p role="alert" className="text-xs font-medium text-[#DC2626]">
          {error}
        </p>
      )}
    </div>
  );
}

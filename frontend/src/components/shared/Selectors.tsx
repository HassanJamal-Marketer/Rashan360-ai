import { Globe, MapPin } from 'lucide-react';
import { useAppState } from '../../context/AppStateContext';
import { PROVISIONAL_CITIES, type AppLanguage } from '../../types/domain';

export function CitySelector({
  id = 'city-selector',
  value,
  onChange,
  compact = false,
}: {
  id?: string;
  value?: string;
  onChange?: (cityId: string) => void;
  compact?: boolean;
}) {
  const { effectivePrefs, setCity, language, t } = useAppState();
  const current = value ?? effectivePrefs.cityId;
  const handleChange = onChange ?? setCity;

  return (
    <div className="inline-flex items-center gap-1.5">
      <MapPin className="h-4 w-4 shrink-0 text-[#14532D]" aria-hidden="true" />
      <label htmlFor={id} className="sr-only">
        {t.common.city}
      </label>
      <select
        id={id}
        value={current}
        onChange={(e) => handleChange(e.target.value)}
        className={`min-h-11 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-medium text-[#0F172A] focus:border-[#16A34A] focus:outline-none sm:text-sm ${
          compact ? 'max-w-32' : 'w-full'
        }`}
      >
        {PROVISIONAL_CITIES.map((city) => (
          <option key={city.id} value={city.id}>
            {language === 'ur' ? city.nameUr : city.nameEn}
          </option>
        ))}
      </select>
    </div>
  );
}

export function LanguageSelector({ compact = false }: { compact?: boolean }) {
  const { language, setLanguage, t } = useAppState();

  const toggle = (next: AppLanguage) => {
    setLanguage(next);
  };

  if (compact) {
    return (
      <button
        type="button"
        onClick={() => toggle(language === 'en' ? 'ur' : 'en')}
        aria-label={t.common.language}
        data-testid="language-toggle"
        className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-[#E2E8F0] bg-white px-2.5 text-xs font-semibold text-[#0F172A] hover:bg-slate-50"
      >
        <Globe className="h-4 w-4 text-[#14532D]" aria-hidden="true" />
        <span>{language === 'en' ? 'اردو' : 'EN'}</span>
      </button>
    );
  }

  return (
    <div
      role="group"
      aria-label={t.common.language}
      className="inline-flex rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-0.5"
    >
      <button
        type="button"
        onClick={() => toggle('en')}
        aria-pressed={language === 'en'}
        className={`min-h-10 rounded-md px-3 text-xs font-semibold transition-colors ${
          language === 'en'
            ? 'bg-[#14532D] text-white'
            : 'text-[#64748B] hover:text-[#0F172A]'
        }`}
      >
        English
      </button>
      <button
        type="button"
        onClick={() => toggle('ur')}
        aria-pressed={language === 'ur'}
        className={`min-h-10 rounded-md px-3 text-xs font-semibold transition-colors ${
          language === 'ur'
            ? 'bg-[#14532D] text-white'
            : 'text-[#64748B] hover:text-[#0F172A]'
        }`}
      >
        اردو (RTL)
      </button>
    </div>
  );
}

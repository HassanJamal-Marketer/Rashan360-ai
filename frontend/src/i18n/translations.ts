import type { AppLanguage } from '../types/domain';

export interface TranslationDictionary {
  brandTagline: string;
  nav: {
    home: string;
    rescue: string;
    haqcheck: string;
    kiryana: string;
    compare: string;
    prices: string;
    assistant: string;
    settings: string;
    mobileBudget: string;
    mobileScan: string;
    mobileStores: string;
    mobileProfile: string;
    moreMenu: string;
  };
  common: {
    city: string;
    language: string;
    demoMode: string;
    demoActiveBanner: string;
    turnOffDemo: string;
    saveDraft: string;
    reset: string;
    cancel: string;
    confirm: string;
    addItem: string;
    remove: string;
    next: string;
    back: string;
    skip: string;
    loading: string;
    retry: string;
    provisionalCityNote: string;
  };
  home: {
    greeting: string;
    subtitle: string;
    setupCtaTitle: string;
    setupCtaBody: string;
    setupCtaButton: string;
    budgetSummaryTitle: string;
    monthlyBudget: string;
    confirmedSpending: string;
    remainingBudget: string;
    daysUntilReset: string;
    dailyAllowance: string;
    agentStatusTitle: string;
    modulesTitle: string;
    quickAiTitle: string;
    quickAiPlaceholder: string;
    quickAiSubmit: string;
    quickAiPendingNotice: string;
    recentActivityTitle: string;
    recentActivityEmpty: string;
    dataStatusTitle: string;
  };
  pages: {
    rescueTitle: string;
    rescueSubtitle: string;
    haqcheckTitle: string;
    haqcheckSubtitle: string;
    kiryanaTitle: string;
    kiryanaSubtitle: string;
    compareTitle: string;
    compareSubtitle: string;
    pricesTitle: string;
    pricesSubtitle: string;
    assistantTitle: string;
    assistantSubtitle: string;
    settingsTitle: string;
    settingsSubtitle: string;
  };
  onboarding: {
    step1Title: string;
    step1Body: string;
    step2Title: string;
    step2Body: string;
    step3Title: string;
    step3Body: string;
    step4Title: string;
    step4Body: string;
    enterDashboard: string;
    privacyNote: string;
  };
  validation: {
    positiveBudget: string;
    nonNegativeQuantity: string;
    requiredField: string;
  };
}

export const TRANSLATIONS: Record<AppLanguage, TranslationDictionary> = {
  en: {
    brandTagline: 'Every Rupee Matters. Every Household Counts.',
    nav: {
      home: 'Home',
      rescue: 'Rashan Rescue',
      haqcheck: 'HaqCheck 2.0',
      kiryana: 'Kiryana Connect',
      compare: 'MartCompare',
      prices: 'PricePulse',
      assistant: 'Adaptive Agent',
      settings: 'Settings',
      mobileBudget: 'Budget',
      mobileScan: 'Scan',
      mobileStores: 'Stores',
      mobileProfile: 'Profile',
      moreMenu: 'More',
    },
    common: {
      city: 'City',
      language: 'Language',
      demoMode: 'Demo Mode',
      demoActiveBanner:
        'DEMO DATA ACTIVE — Showing synthetic Lahore household fixtures. Not live market or personal records.',
      turnOffDemo: 'Turn off Demo',
      saveDraft: 'Save local draft',
      reset: 'Reset',
      cancel: 'Cancel',
      confirm: 'Confirm',
      addItem: 'Add item',
      remove: 'Remove',
      next: 'Next',
      back: 'Back',
      skip: 'Skip for now',
      loading: 'Loading...',
      retry: 'Retry',
      provisionalCityNote:
        'Provisional city list for Phase 2 UI. Official PBS & retailer coverage arrives in Phases 4–5.',
    },
    home: {
      greeting: 'Household Affordability Overview',
      subtitle:
        'Plan your monthly rashan until payday, audit receipts, and compare local & supermarket prices.',
      setupCtaTitle: 'Set up your household budget',
      setupCtaBody:
        'Add your city, household size, and monthly grocery budget to unlock deterministic daily allowance tracking.',
      setupCtaButton: 'Start quick setup',
      budgetSummaryTitle: 'Household Budget Summary',
      monthlyBudget: 'Monthly Grocery Budget',
      confirmedSpending: 'Confirmed Spending',
      remainingBudget: 'Remaining Budget',
      daysUntilReset: 'Days Until Reset',
      dailyAllowance: 'Estimated Daily Allowance',
      agentStatusTitle: 'Adaptive Agent Status',
      modulesTitle: 'Core Modules',
      quickAiTitle: 'Ask Rashan360 (English, Urdu, or Roman Urdu)',
      quickAiPlaceholder: 'Mere paas 6500 rupay hain, 12 din ka rashan chahiye.',
      quickAiSubmit: 'Ask Agent',
      quickAiPendingNotice:
        'Gemini & Google ADK orchestration is scheduled for Phase 9. Your query was not sent to an external AI service.',
      recentActivityTitle: 'Recent Household Activity',
      recentActivityEmpty:
        'No confirmed plans, receipt audits, or local quotations recorded yet.',
      dataStatusTitle: 'System & Data Integration Status',
    },
    pages: {
      rescueTitle: 'Rashan Rescue',
      rescueSubtitle:
        'Guided salary-cycle grocery budgeting and whole-package planning.',
      haqcheckTitle: 'HaqCheck 2.0',
      haqcheckSubtitle:
        'Three-layer consumer receipt audit: billing math, shelf vs. checkout, and official price compliance.',
      kiryanaTitle: 'Kiryana Connect',
      kiryanaSubtitle:
        'Digitize local neighborhood shop price boards, handwritten lists, and WhatsApp quotations.',
      compareTitle: 'MartCompare',
      compareSubtitle:
        'Compare complete grocery baskets across supermarkets and local shop quotations.',
      pricesTitle: 'PricePulse',
      pricesSubtitle:
        'Official PBS & district price intelligence with personal consistent-basket inflation.',
      assistantTitle: 'Adaptive AI Assistant',
      assistantSubtitle:
        'Task-focused household planning powered by Gemini + Google ADK (integration in Phases 9–10).',
      settingsTitle: 'Settings & Preferences',
      settingsSubtitle:
        'Manage household defaults, language, local privacy controls, and demo mode.',
    },
    onboarding: {
      step1Title: 'Welcome to Rashan360 AI',
      step1Body:
        'Make your grocery budget last until next salary, verify store receipts against shelf & official prices, and include local kiryana shops.',
      step2Title: 'Select your city',
      step2Body:
        'Choose your city manually. Location access is completely optional.',
      step3Title: 'Household preferences',
      step3Body:
        'Set your household size, preferred language, monthly grocery budget, and optional next salary date.',
      step4Title: 'Review & enter dashboard',
      step4Body:
        'Confirm your local preferences. You can change or reset them anytime in Settings.',
      enterDashboard: 'Enter Dashboard',
      privacyNote:
        'No CNIC, phone number, home address, payment card, or account signup required.',
    },
    validation: {
      positiveBudget: 'Enter a valid non-negative PKR amount.',
      nonNegativeQuantity: 'Quantity must be greater than 0.',
      requiredField: 'This field is required.',
    },
  },
  ur: {
    brandTagline: 'ہر روپیہ قیمتی ہے۔ ہر گھرانہ اہم ہے۔',
    nav: {
      home: 'ہوم',
      rescue: 'راشن ریسکیو',
      haqcheck: 'حق چیک 2.0',
      kiryana: 'کریانہ کنیکٹ',
      compare: 'مارٹ کمپیئر',
      prices: 'پرائس پلس',
      assistant: 'ایڈاپٹیو ایجنٹ',
      settings: 'ترتیبات',
      mobileBudget: 'بجٹ',
      mobileScan: 'اسکین',
      mobileStores: 'اسٹورز',
      mobileProfile: 'پروفائل',
      moreMenu: 'مزید',
    },
    common: {
      city: 'شہر',
      language: 'زبان',
      demoMode: 'ڈیمو موڈ',
      demoActiveBanner:
        'ڈیمو ڈیٹا فعال ہے — لاہور کے فرضی گھرانے کا نمونہ دکھایا جا رہا ہے۔ یہ حقیقی مارکیٹ یا ذاتی ریکارڈ نہیں ہے۔',
      turnOffDemo: 'ڈیمو بند کریں',
      saveDraft: 'مقامی ڈرافٹ محفوظ کریں',
      reset: 'ری سیٹ',
      cancel: 'منسوخ کریں',
      confirm: 'تصدیق کریں',
      addItem: 'آئٹم شامل کریں',
      remove: 'ہٹائیں',
      next: 'اگلا',
      back: 'پیچھے',
      skip: 'ابھی چھوڑیں',
      loading: 'لوڈ ہو رہا ہے...',
      retry: 'دوبارہ کوشش کریں',
      provisionalCityNote:
        'فیز 2 کے لیے عارضی شہروں کی فہرست۔ سرکاری پی بی ایس اور ریٹیلر ڈیٹا فیز 4–5 میں شامل ہوگا۔',
    },
    home: {
      greeting: 'گھریلو بجٹ اور راشن کا خلاصہ',
      subtitle:
        'اگلی تنخواہ تک اپنے راشن کی منصوبہ بندی کریں، رسیدیں چیک کریں اور مقامی و سپر مارکیٹ قیمتوں کا موازنہ کریں۔',
      setupCtaTitle: 'اپنے گھرانے کا بجٹ سیٹ کریں',
      setupCtaBody:
        'روزانہ بجٹ کا درست حساب لگانے کے لیے اپنا شہر، افرادِ خانہ اور ماہانہ راشن بجٹ درج کریں۔',
      setupCtaButton: 'فوری سیٹ اپ شروع کریں',
      budgetSummaryTitle: 'گھریلو بجٹ کا خلاصہ',
      monthlyBudget: 'ماہانہ راشن بجٹ',
      confirmedSpending: 'تصدیق شدہ خرچ',
      remainingBudget: 'باقی ماندہ بجٹ',
      daysUntilReset: 'بجٹ ری سیٹ تک دن',
      dailyAllowance: 'روزانہ اندازاً بجٹ',
      agentStatusTitle: 'ایڈاپٹیو ایجنٹ کی صورتحال',
      modulesTitle: 'بنیادی ماڈیولز',
      quickAiTitle: 'Rashan360 سے پوچھیں (انگریزی، اردو یا رومن اردو)',
      quickAiPlaceholder: 'میرے پاس 6500 روپے ہیں، 12 دن کا راشن چاہیے۔',
      quickAiSubmit: 'ایجنٹ سے پوچھیں',
      quickAiPendingNotice:
        'Gemini اور Google ADK انٹیگریشن فیز 9 میں شامل کی جائے گی۔ آپ کا پیغام کسی بیرونی سروس کو نہیں بھیجا گیا۔',
      recentActivityTitle: 'حالیہ گھریلو سرگرمیاں',
      recentActivityEmpty:
        'ابھی تک کوئی تصدیق شدہ پلان، رسید آڈٹ یا مقامی کوٹیشن محفوظ نہیں ہے۔',
      dataStatusTitle: 'سسٹم اور ڈیٹا کی صورتحال',
    },
    pages: {
      rescueTitle: 'راشن ریسکیو',
      rescueSubtitle:
        'تنخواہ کے دورانیے کے مطابق گھریلو راشن بجٹ اور پیکج پلاننگ۔',
      haqcheckTitle: 'حق چیک 2.0',
      haqcheckSubtitle:
        'تین سطحی رسید آڈٹ: بلنگ کا حساب، شیلف بمقابلہ چیک آؤٹ اور سرکاری قیمتیں۔',
      kiryanaTitle: 'کریانہ کنیکٹ',
      kiryanaSubtitle:
        'مقامی دکانوں کے ریٹ بورڈ، ہاتھ سے لکھی فہرستیں اور واٹس ایپ کوٹیشنز محفوظ کریں۔',
      compareTitle: 'مارٹ کمپیئر',
      compareSubtitle:
        'سپر مارکیٹس اور مقامی دکانوں کے درمیان مکمل راشن باسکٹ کا موازنہ۔',
      pricesTitle: 'پرائس پلس',
      pricesSubtitle:
        'سرکاری پی بی ایس قیمتیں اور ذاتی گھریلو مہنگائی کا تجزیہ۔',
      assistantTitle: 'ایڈاپٹیو اے آئی اسسٹنٹ',
      assistantSubtitle:
        'گھریلو راشن پلاننگ کے لیے Gemini + Google ADK اسسٹنٹ (فیز 9–10)۔',
      settingsTitle: 'ترتیبات اور ترجیحات',
      settingsSubtitle:
        'گھریلو بجٹ، زبان، پرائیویسی اور ڈیمو موڈ کی ترتیبات۔',
    },
    onboarding: {
      step1Title: 'Rashan360 AI میں خوش آمدید',
      step1Body:
        'اگلی تنخواہ تک اپنے راشن بجٹ کو بہتر بنائیں، رسیدیں چیک کریں اور مقامی کریانہ دکانوں کو شامل کریں۔',
      step2Title: 'اپنا شہر منتخب کریں',
      step2Body: 'اپنا شہر خود منتخب کریں۔ لوکیشن کی اجازت لازمی نہیں ہے۔',
      step3Title: 'گھریلو ترجیحات',
      step3Body:
        'افرادِ خانہ، پسندیدہ زبان، ماہانہ راشن بجٹ اور اگلی تنخواہ کی تاریخ درج کریں۔',
      step4Title: 'جائزہ لیں اور ڈیش بورڈ کھولیں',
      step4Body:
        'اپنی مقامی ترتیبات کی تصدیق کریں۔ آپ انہیں کسی بھی وقت ترتیبات میں بدل سکتے ہیں۔',
      enterDashboard: 'ڈیش بورڈ کھولیں',
      privacyNote:
        'شناختی کارڈ، فون نمبر، گھر کا پتہ، ادائیگی کارڈ یا اکاؤنٹ کی ضرورت نہیں۔',
    },
    validation: {
      positiveBudget: 'درست غیر منفی رقم (PKR) درج کریں۔',
      nonNegativeQuantity: 'مقدار 0 سے زیادہ ہونی چاہیے۔',
      requiredField: 'یہ خانہ لازمی ہے۔',
    },
  },
};
